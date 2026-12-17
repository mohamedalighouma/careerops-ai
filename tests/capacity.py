"""Explicit Linux Compose benchmark using only session-local synthetic tables."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter
from uuid import uuid4

import sqlalchemy as sa

from backend.collection.planning import Cadence, ScanBudget, allocate, interval
from backend.collection.reservations import registered_sources, reserve
from backend.database import database_url
from backend.discovery import PROVIDER

BUDGET = ScanBudget(
    requests=1200, credits=900, slots=200, pages=3, retries=1, credits_per_request=1
)


def measure(conn: sa.Connection, count: int, budget: ScanBudget) -> dict:
    if type(count) is not int or not 1 <= count <= 500_000:
        raise ValueError("Invalid company count")
    start = perf_counter()
    conn.exec_driver_sql("SET LOCAL statement_timeout = '120s'")
    conn.exec_driver_sql(
        "CREATE TEMP TABLE bench_companies (LIKE public.companies INCLUDING ALL) ON COMMIT DROP"
    )
    conn.exec_driver_sql(
        "CREATE TEMP TABLE bench_jobs (LIKE public.jobs INCLUDING ALL) ON COMMIT DROP"
    )
    conn.exec_driver_sql("""CREATE TEMP TABLE bench_queue (
        company_id uuid PRIMARY KEY, priority integer NOT NULL,
        due_seconds integer NOT NULL, enabled boolean NOT NULL
    ) ON COMMIT DROP""")
    conn.execute(
        sa.text("""
        INSERT INTO pg_temp.bench_companies(id,siren,legal_name,active,last_seen_at)
        SELECT md5('company-'||n)::uuid, lpad(n::text,9,'0'), 'Fixture '||n,true,'2026-01-01 00:00+00'
        FROM generate_series(1,:count) n
    """),
        {"count": count},
    )
    conn.exec_driver_sql("""
        INSERT INTO pg_temp.bench_jobs(company_id,title,first_seen_at,last_seen_at,status)
        SELECT c.id,'Fixture '||n,'2026-01-01 00:00+00','2026-01-02 00:00+00','CLOSED'
        FROM pg_temp.bench_companies c CROSS JOIN generate_series(1,2) n
    """)
    # Spread the last observation across two periods. Dormant sources stay disabled.
    for rank, cadence in enumerate(Cadence):
        seconds = int(interval(cadence, 0).total_seconds())
        conn.execute(
            sa.text("""
            INSERT INTO pg_temp.bench_queue
            SELECT id,:rank,:period + mod(siren::int,:spread) - mod(siren::int * 97,2 * :period),:enabled
            FROM pg_temp.bench_companies WHERE mod(siren::int,:classes)=:rank
        """),
            {
                "rank": rank,
                "period": seconds,
                "spread": seconds // 10 + 1,
                "enabled": cadence != Cadence.REVALIDATE,
                "classes": len(Cadence),
            },
        )
    conn.exec_driver_sql(
        "CREATE INDEX bench_due ON pg_temp.bench_queue(priority,due_seconds,company_id) WHERE enabled AND due_seconds <= 0"
    )
    conn.exec_driver_sql("ANALYZE pg_temp.bench_queue")
    loaded = perf_counter()
    companies, jobs, queued, overdue, disabled = conn.exec_driver_sql("""
        SELECT (SELECT count(*) FROM pg_temp.bench_companies),
        (SELECT count(*) FROM pg_temp.bench_jobs),count(*),
        count(*) FILTER(WHERE enabled AND due_seconds<=0),
        count(*) FILTER(WHERE NOT enabled) FROM pg_temp.bench_queue
    """).one()
    if (companies, jobs, queued) != (count, count * 2, count):
        raise RuntimeError("Incomplete benchmark")
    query = sa.text("""
        SELECT tier, item.company_id FROM generate_series(0,3) tier
        CROSS JOIN LATERAL (
          SELECT company_id, due_seconds FROM pg_temp.bench_queue
          WHERE enabled AND due_seconds<=0 AND priority=tier
          ORDER BY due_seconds,company_id LIMIT :cap
        ) item ORDER BY tier,item.due_seconds,item.company_id""")
    samples = []
    for _ in range(20):
        before = perf_counter()
        queues = [[] for _ in range(4)]
        for tier, company in conn.execute(query, {"cap": budget.capacity}):
            queues[tier].append(company)
        allocation, _ = allocate(tuple(map(len, queues)), budget)
        selected = [
            company
            for queue, n in zip(queues, allocation, strict=True)
            for company in queue[:n]
        ]
        samples.append((perf_counter() - before) * 1000)
    samples.sort()
    size = conn.exec_driver_sql("""SELECT pg_total_relation_size('pg_temp.bench_companies')
        +pg_total_relation_size('pg_temp.bench_jobs')+pg_total_relation_size('pg_temp.bench_queue')""").scalar_one()
    attempts = len(selected) * budget.attempts
    return {
        "companies": companies,
        "jobs": jobs,
        "queued": queued,
        "disabled": disabled,
        "due": overdue,
        "selected": len(selected),
        "by_priority": allocation,
        "deferred": overdue - len(selected),
        "reserved_requests": attempts,
        "reserved_credits": attempts * budget.credits_per_request,
        "provider_calls": 0,
        "load_seconds": round(loaded - start, 3),
        "storage_bytes": size,
        "select_p50_ms": round(samples[9], 3),
        "select_p95_ms": round(samples[18], 3),
    }


def ownership_sample(conn: sa.Connection) -> dict:
    """Compare equivalent full and targeted reads against temporary tables."""
    conn.exec_driver_sql("ALTER TABLE pg_temp.bench_companies RENAME TO companies")
    for table in SHARED_TABLES:
        if table == "companies":
            continue
        conn.exec_driver_sql(
            f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING ALL) ON COMMIT DROP"
        )
    conn.execute(
        sa.text("""
        INSERT INTO pg_temp.domain_checks
        SELECT id,now(),last_seen_at,siren,legal_name,:provider,'{}','verified','fixture','test.invalid'
        FROM pg_temp.companies ORDER BY siren LIMIT 10000
    """),
        {"provider": PROVIDER},
    )
    conn.exec_driver_sql("""
        INSERT INTO pg_temp.career_checks(company_id,observed_at,domain_at,board_url,provider,tenant,owner_siren,reason)
        SELECT company_id,now(),now(),'https://jobs.lever.co/'||siren,'lever',siren,siren,'corroborated'
        FROM pg_temp.domain_checks
    """)
    source = conn.exec_driver_sql("""
        INSERT INTO pg_temp.sources(kind,url,policy)
        VALUES ('lever','https://api.lever.co/v0/postings/000000001','fixtures only') RETURNING id
    """).scalar_one()
    conn.exec_driver_sql("""
        INSERT INTO pg_temp.source_registrations
        SELECT company_id,observed_at,id FROM pg_temp.career_checks CROSS JOIN pg_temp.sources WHERE tenant='000000001'
    """)
    for table in (
        "companies",
        "career_checks",
        "domain_checks",
        "sources",
        "source_registrations",
    ):
        conn.exec_driver_sql(f"ANALYZE pg_temp.{table}")
    result = {}
    for name, query in [
        ("all", registered_sources()),
        ("target", registered_sources(source)),
    ]:
        times = []
        for _ in range(3):
            start = perf_counter()
            if conn.scalars(query).all() != [source]:
                raise RuntimeError("Ownership mismatch")
            times.append((perf_counter() - start) * 1000)
        result[name + "_median_ms"] = round(sorted(times)[1], 3)
    conn.exec_driver_sql("""
        INSERT INTO pg_temp.scan_quotas(provider,requests,credits) VALUES ('lever',1200,900)
    """)
    conn.exec_driver_sql("""
        INSERT INTO pg_temp.scan_queue(source_id,provider,tier,due_at,enabled)
        SELECT id,'lever',0,now(),true FROM pg_temp.sources
    """)
    samples = []
    for _ in range(3):
        savepoint = conn.begin_nested()
        start = perf_counter()
        leases = reserve(conn, "lever", slots=200)
        samples.append((perf_counter() - start) * 1000)
        if [item.source_id for item in leases] != [source]:
            raise RuntimeError("Unexpected reservation")
        verify_charges(conn, 1)
        savepoint.rollback()
        verify_charges(conn, 0)
    result["reserve_median_ms"] = round(sorted(samples)[1], 3)
    result.update(dense_reservations(conn))
    return result


def verify_charges(conn: sa.Connection, expected: int) -> None:
    """Match every benchmark reservation to its active lease and prepaid budget."""
    total, matched = conn.exec_driver_sql("""
        SELECT count(*), count(q.source_id) FILTER (
            WHERE r.provider = 'lever' AND r.reserved_requests = 6
              AND r.reserved_credits = 6 AND r.completed_at IS NULL AND r.run_id IS NULL
              AND reg.source_id IS NOT NULL
        )
        FROM scan_reservations r
        LEFT JOIN scan_queue q ON q.source_id = r.source_id AND q.provider = r.provider
            AND sha256(uuid_send(q.token)) = r.fingerprint
        LEFT JOIN source_registrations reg ON reg.source_id = r.source_id
            AND reg.company_id = r.company_id AND reg.career_at = r.career_at
    """).one()
    if total != expected or matched != expected:
        raise RuntimeError("Reservation accounting mismatch")


def dense_reservations(conn: sa.Connection) -> dict:
    """Expand the single-source fixture and check actual lease and quota writes."""
    conn.exec_driver_sql("""
        INSERT INTO pg_temp.sources(kind,url,policy)
        SELECT 'lever','https://api.lever.co/v0/postings/'||tenant,'fixtures only'
        FROM pg_temp.career_checks WHERE tenant <> '000000001'
    """)
    conn.exec_driver_sql("""
        INSERT INTO pg_temp.source_registrations(company_id,career_at,source_id)
        SELECT c.company_id,c.observed_at,s.id FROM pg_temp.career_checks c
        JOIN pg_temp.sources s ON s.url='https://api.lever.co/v0/postings/'||c.tenant
        WHERE c.tenant <> '000000001'
    """)
    conn.exec_driver_sql("""
        INSERT INTO pg_temp.scan_queue(source_id,provider,tier,due_at,enabled)
        SELECT id,'lever',mod(right(url,9)::int-1,4),now(),true
        FROM pg_temp.sources WHERE right(url,9)<>'000000001'
    """)
    for table in ("sources", "source_registrations", "scan_queue", "scan_quotas"):
        conn.exec_driver_sql(f"ANALYZE pg_temp.{table}")
    depths = (
        conn.exec_driver_sql("""
        SELECT count(*) FROM pg_temp.scan_queue WHERE enabled AND due_at<=now()
        GROUP BY tier ORDER BY tier
    """)
        .scalars()
        .all()
    )
    if depths != [2500] * 4:
        raise RuntimeError("Incomplete dense queue")
    samples = []
    for _ in range(3):
        savepoint = conn.begin_nested()
        start = perf_counter()
        leases = reserve(conn, "lever", slots=BUDGET.slots)
        samples.append((perf_counter() - start) * 1000)
        claimed = conn.exec_driver_sql("""
            SELECT source_id,token,tier FROM pg_temp.scan_queue WHERE token IS NOT NULL
        """).all()
        counts = [sum(row.tier == tier for row in claimed) for tier in range(4)]
        if (
            len(leases) != 150
            or counts != [60, 45, 30, 15]
            or set(leases) != {(row.source_id, row.token) for row in claimed}
        ):
            raise RuntimeError("Dense lease mismatch")
        remaining = conn.exec_driver_sql(
            "SELECT requests,credits,cursor FROM pg_temp.scan_quotas"
        ).one()
        if tuple(remaining) != (300, 0, 0) or reserve(
            conn, "lever", slots=BUDGET.slots
        ):
            raise RuntimeError("Dense quota mismatch")
        verify_charges(conn, len(leases))
        savepoint.rollback()
        verify_charges(conn, 0)
    return {
        "dense_due": sum(depths),
        "dense_by_priority": counts,
        "dense_median_ms": round(sorted(samples)[1], 3),
    }


SHARED_TABLES = (
    "establishments",
    "ingestion_runs",
    "companies",
    "career_checks",
    "domain_checks",
    "sources",
    "source_registrations",
    "scan_queue",
    "scan_quotas",
    "scan_reservations",
)


def share_fixture(conn: sa.Connection, schema: str) -> None:
    """Copy the generated fixture into isolated tables visible to both sessions."""
    conn.execute(sa.schema.CreateSchema(schema))
    for table in SHARED_TABLES:
        conn.exec_driver_sql(
            f"CREATE TABLE {schema}.{table} (LIKE pg_temp.{table} INCLUDING ALL)"
        )
        conn.exec_driver_sql(
            f"INSERT INTO {schema}.{table} SELECT * FROM pg_temp.{table}"
        )
        conn.exec_driver_sql(f"ANALYZE {schema}.{table}")


def concurrent_sample(engine: sa.Engine, schema: str) -> dict:
    gate = Barrier(2)

    def consumer() -> tuple:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                f"SET LOCAL search_path TO pg_catalog, {schema}, pg_temp"
            )
            conn.exec_driver_sql("SET LOCAL statement_timeout = '60s'")
            gate.wait(timeout=15)
            start = perf_counter()
            leases = reserve(conn, "lever", slots=100)
        return start, perf_counter(), leases

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(consumer) for _ in range(2)]
            runs = [task.result() for task in tasks]
        batches = sorted(len(items) for _, _, items in runs)
        leases = [item for _, _, items in runs for item in items]
        elapsed = max(end for _, end, _ in runs) - min(start for start, _, _ in runs)
        with engine.begin() as conn:
            conn.exec_driver_sql(
                f"SET LOCAL search_path TO pg_catalog, {schema}, pg_temp"
            )
            claimed = conn.exec_driver_sql(
                "SELECT source_id,token,tier FROM scan_queue WHERE token IS NOT NULL"
            ).all()
            counts = [sum(row.tier == tier for row in claimed) for tier in range(4)]
            remaining = conn.exec_driver_sql(
                "SELECT requests,credits,cursor FROM scan_quotas"
            ).one()
            if (
                batches != [50, 100]
                or counts != [60, 45, 30, 15]
                or len({item.source_id for item in leases}) != 150
                or set(leases) != {(row.source_id, row.token) for row in claimed}
                or tuple(remaining) != (300, 0, 0)
                or reserve(conn, "lever", slots=1)
            ):
                raise RuntimeError("Concurrent reservation mismatch")
            verify_charges(conn, len(leases))
        return {
            "concurrent_batches": batches,
            "concurrent_by_priority": counts,
            "concurrent_commit_ms": round(elapsed * 1000, 3),
        }
    finally:
        with engine.begin() as conn:
            for table in SHARED_TABLES:
                conn.exec_driver_sql(f"DROP TABLE {schema}.{table}")
            conn.execute(sa.schema.DropSchema(schema))


if __name__ == "__main__":
    import os
    import resource

    if (
        os.environ.get("POSTGRES_HOST") != "postgres"
        or os.environ.get("POSTGRES_DB") != "careerops"
    ):
        raise SystemExit("Use the disposable Compose project")
    engine = sa.create_engine(database_url())
    namespace = "bench_" + uuid4().hex
    with engine.begin() as connection:
        result = measure(connection, 500_000, BUDGET)
        result.update(ownership_sample(connection))
        share_fixture(connection, namespace)
    result.update(concurrent_sample(engine, namespace))
    result["client_peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(result, sort_keys=True))
