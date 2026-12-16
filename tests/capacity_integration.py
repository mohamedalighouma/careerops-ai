"""Opt-in short acquisition benchmark on a new disposable PostgreSQL database."""

import os
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, Lock
from time import perf_counter, sleep
from uuid import UUID

import httpx2 as http
import pytest
import sqlalchemy as sa

from backend.careers import inspect_careers
from backend.collection.accounting import capture_commits, hourly_count
from backend.collection.archive import fixture_batch
from backend.collection.checkpoint import publish_checkpoint
from backend.collection.reservations import registered_sources
from backend.collection.worker import (
    DispatchReport,
    Pressure,
    dispatch_fixtures,
    measure_pressure,
    run_batch,
)
from backend.database import database_url
from backend.discovery import PROVIDER, discover
from backend.discovery_coverage import Coverage, discovery_coverage
from backend.registration import register_fixture
from backend.schema import (
    companies,
    fixture_checkpoint_runs,
    fixture_observations,
    ingestion_runs,
    job_sources,
    jobs,
    scan_queue,
    scan_quotas,
    source_registrations,
    sources,
)

BOARDS = 20
ROWS = 250


@pytest.mark.skipif(
    os.getenv("FIXTURE_CAPACITY") != "1", reason="Disposable database required"
)
def test_short_capacity() -> None:
    mode = os.getenv("FIXTURE_WINDOW", "short")
    if mode not in {
        "short",
        "diagnostic",
        "sustained",
        "degraded",
        "dispatch",
        "contention",
        "contention_requests",
        "coverage",
    }:
        raise ValueError("Invalid benchmark mode")
    history = int(os.getenv("FIXTURE_HISTORY", "0"))
    if history not in (0, 1000000, 5000000):
        raise ValueError("Unsupported history size")
    if mode == "sustained" and history != 5000000:
        raise ValueError("Full history required")
    engine = sa.create_engine(database_url())
    started = perf_counter()
    stamp = datetime.now(UTC)
    calls: Counter[str] = Counter()
    fixtures: dict[UUID, http.MockTransport] = {}

    offset = 0
    inject = False
    gate = Barrier(2, timeout=15)
    lock = Lock()

    def respond(request: http.Request) -> http.Response:
        tenant = request.url.path.split("/")[-1]
        with lock:
            calls[tenant] += 1
            synchronize = mode == "dispatch" and calls.total() <= 2
        if synchronize:
            gate.wait()
        if mode != "short":
            sleep(0.005)
        skip = int(request.url.params["skip"])
        limit = int(request.url.params["limit"])
        if inject:
            if tenant == "capacity0" and calls[tenant] == 1:
                return http.Response(503)
            if tenant == "capacity1":
                return http.Response(429, headers={"Retry-After": "60"})
            if tenant == "capacity2" and skip == 50:
                raise http.ReadTimeout("fixture interruption")
            if tenant == "capacity3" and skip == 50:
                skip = 0
        prefix = (
            "Partial"
            if inject and tenant in {"capacity0", "capacity1", "capacity2", "capacity3"}
            else "Fixture"
        )
        return http.Response(
            200,
            json=[
                {
                    "id": str(i),
                    "text": f"{prefix} {tenant} {i}",
                    "hostedUrl": f"https://jobs.lever.co/{tenant}/{i}",
                }
                for i in range(skip + offset, min(skip + limit, ROWS) + offset)
            ],
        )

    with engine.begin() as conn:
        for table in (
            companies,
            sources,
            jobs,
            fixture_observations,
            scan_queue,
            scan_quotas,
        ):
            if conn.scalar(sa.select(sa.exists().select_from(table))):
                raise RuntimeError("Requires an empty fixture database")
        conn.execute(
            scan_quotas.insert().values(
                provider="lever", requests=6 * BOARDS, credits=6 * BOARDS
            )
        )
    for n in range(BOARDS):
        tenant = f"capacity{n}"
        siren = f"{n + 1:09}"
        root = f"https://{tenant}.invalid/"
        board = f"https://jobs.lever.co/{tenant}"
        pages = {
            root: '<a href="/recrutement">Jobs</a>',
            root + "recrutement": f'<a href="{board}">Roles</a>',
        }
        with engine.begin() as conn:
            conn.execute(
                companies.insert().values(
                    siren=siren, legal_name=tenant, active=True, last_seen_at=stamp
                )
            )
        discover(
            engine,
            {siren: [{"siren": siren, "legal_name": tenant, "url": root + "legal"}]},
            stamp,
            budget=1,
        )
        inspect_careers(engine, siren, pages, {board: siren}, stamp)
        source = register_fixture(engine, siren, stamp)
        fixtures[source] = http.MockTransport(respond)
        with engine.begin() as conn:
            conn.execute(
                sources.update()
                .where(sources.c.id == source)
                .values(
                    fixture_export_until=sa.func.statement_timestamp()
                    + sa.text("interval '1 day'")
                )
            )
            conn.execute(
                scan_queue.insert().values(
                    source_id=source,
                    provider="lever",
                    tier=0,
                    due_at=stamp,
                    enabled=True,
                )
            )
    if mode == "coverage":
        _seed_history(engine, 0)
        with engine.begin() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql("SET LOCAL statement_timeout = '30s'")
            for _ in range(3):
                before = perf_counter()
                report = discovery_coverage(conn)
                elapsed = perf_counter() - before
                assert report == Coverage(
                    report.observed_at, 500000, 10000, 10000, 0, 10000, 0, 10000, BOARDS
                )
                print("COVERAGE", report, "seconds", round(elapsed, 3), flush=True)
        assert not calls
        return
    if history:
        _seed_history(engine, history)
    print("SETUP", stamp.isoformat(), round(perf_counter() - started, 3))
    if mode in {"contention", "contention_requests"}:
        _contention_test(
            engine, list(fixtures), respond, calls, mode == "contention_requests"
        )
        return
    if mode == "dispatch":
        _dispatch_test(engine, fixtures, calls)
        return
    if mode == "degraded":

        def faults(active: bool) -> None:
            nonlocal inject
            inject = active

        _degraded(engine, fixtures, calls, faults)
        return
    if mode != "short":

        def rotate(index: int) -> None:
            nonlocal offset
            offset = index

        _windows(engine, fixtures, calls, rotate, mode == "sustained", history)
        return
    known: dict[tuple[UUID, str], UUID] = {}
    by_hour: dict[datetime, set[tuple[UUID, str]]] = {}
    previous: set[UUID] = set()
    for phase, offset in (("initial", 0), ("replay", 0), ("rotation", 1)):
        if previous:
            # Accelerate only the disposable queue. Commit clocks remain real.
            with engine.begin() as conn:
                conn.execute(
                    scan_queue.update()
                    .where(scan_queue.c.source_id.in_(fixtures))
                    .values(due_at=stamp)
                )
            assert run_batch(engine, fixtures, slots=BOARDS, enable_fixtures=True) == {}
            with engine.begin() as conn:
                conn.execute(
                    scan_quotas.update()
                    .where(scan_quotas.c.provider == "lever")
                    .values(requests=6 * BOARDS, credits=6 * BOARDS)
                )
        calls.clear()
        ready = perf_counter()
        results = run_batch(engine, fixtures, slots=BOARDS, enable_fixtures=True)
        captured = capture_commits(engine)
        expected = {
            (source, str(i))
            for source in fixtures
            for i in range(offset, ROWS + offset)
        }
        before = len(known)
        with engine.connect() as conn:
            receipt = fixture_observations.c
            runs = ingestion_runs.c
            rows = conn.execute(
                sa.select(
                    runs.id,
                    runs.source_id,
                    receipt.external_id,
                    receipt.job_id,
                    receipt.committed_at,
                )
                .select_from(fixture_observations.join(ingestion_runs))
                .where(runs.id.not_in(previous), runs.status == "succeeded")
            ).all()
            assert {(r.source_id, r.external_id) for r in rows} == expected
            assert len(rows) == len(expected) == captured
            assert len({r.id for r in rows}) == BOARDS
            for row in rows:
                previous.add(row.id)
                key = (row.source_id, row.external_id)
                assert known.setdefault(key, row.job_id) == row.job_id
                hour = row.committed_at.astimezone(UTC).replace(
                    minute=0, second=0, microsecond=0
                )
                by_hour.setdefault(hour, set()).add(key)
            counts = {h.isoformat(): hourly_count(conn, h) for h in by_hour}
            assert counts == {h.isoformat(): len(keys) for h, keys in by_hour.items()}
            actual = dict(
                conn.execute(
                    sa.select(jobs.c.id, jobs.c.status).where(
                        jobs.c.id.in_(known.values())
                    )
                ).all()
            )
            assert conn.scalar(
                sa.select(sa.func.count()).select_from(jobs)
            ) == history + len(known)
            assert set(actual) == set(known.values()) and len(actual) == len(known)
            assert {j for j, status in actual.items() if status == "MISSING"} == {
                known[k] for k in known.keys() - expected
            }
            assert "CLOSED" not in actual.values()
            backlog = conn.scalar(
                sa.select(sa.func.count())
                .select_from(scan_queue)
                .where(scan_queue.c.due_at <= sa.func.now())
            )
            quota = conn.execute(
                sa.select(scan_quotas.c.requests, scan_quotas.c.credits)
            ).one()
        print(
            "CAPACITY",
            phase,
            dict(Counter(results.values())),
            counts,
            "new_jobs",
            len(known) - before,
            "requests",
            calls.total(),
            "remaining",
            quota,
            "due",
            backlog,
            "batch_and_audit_s",
            round(perf_counter() - ready, 3),
        )
        assert results == dict.fromkeys(fixtures, "succeeded")
        assert len(calls) == BOARDS and set(calls.values()) == {6}
        assert quota == (0, 0) and backlog == 0
    total = 0
    for day in {hour.date() for hour in by_hour}:
        with fixture_batch(engine, day, enabled=True) as batch:
            stats = batch.replay()
            print("REPLAY", day, stats)
            total += stats["rows"]
            assert (
                stats["listings"]
                == stats["jobs"]
                == len(
                    set().union(
                        *(keys for hour, keys in by_hour.items() if hour.date() == day)
                    )
                )
            )
    assert total == 3 * BOARDS * ROWS
    # A policy change between reads must survive restoration. Other boards
    # retain their receipts, even when they share the same external IDs.
    source = next(iter(fixtures))
    with engine.begin() as conn:
        for policy in (None, "fixtures only"):
            conn.execute(
                sources.update().where(sources.c.id == source).values(policy=policy)
            )
    remaining = 0
    for day in {hour.date() for hour in by_hour}:
        expected_keys = {
            key
            for hour, keys in by_hour.items()
            if hour.date() == day
            for key in keys
            if key[0] != source
        }
        if not expected_keys:
            with (
                pytest.raises(PermissionError),
                fixture_batch(engine, day, enabled=True),
            ):
                pytest.fail("Excluded partition reopened")
            continue
        with fixture_batch(engine, day, enabled=True) as filtered:
            stats = filtered.replay()
            assert stats["listings"] == stats["jobs"] == len(expected_keys)
            remaining += stats["rows"]
    assert remaining == 3 * (BOARDS - 1) * ROWS
    print("AFTER EXCLUSION", remaining)


def _seed_history(engine: sa.Engine, history: int) -> None:
    """Load inactive history alongside the twenty discovered boards."""
    with engine.begin() as conn:
        conn.exec_driver_sql("SET LOCAL statement_timeout = '180s'")
        conn.execute(
            sa.text("""
            INSERT INTO companies(id,siren,legal_name,active,last_seen_at)
            SELECT md5('company-'||n)::uuid,lpad(n::text,9,'0'),'Fixture '||n,true,now()
            FROM generate_series(:first,500000) n
        """),
            {"first": BOARDS + 1},
        )
        conn.execute(
            sa.text("""
            INSERT INTO domain_checks(company_id,observed_at,registry_at,siren,legal_name,
                provider,evidence,status,reason,domain)
            SELECT id,now(),last_seen_at,siren,legal_name,:provider,'{}','verified','fixture',
                'board'||siren||'.invalid'
            FROM companies WHERE siren BETWEEN :first AND '000010000'
        """),
            {"first": str(BOARDS + 1).zfill(9), "provider": PROVIDER},
        )
        conn.exec_driver_sql("""
            INSERT INTO career_checks(company_id,observed_at,domain_at,board_url,provider,tenant,owner_siren,reason)
            SELECT company_id,now(),observed_at,'https://jobs.lever.co/'||siren,'lever',siren,siren,'corroborated'
            FROM domain_checks WHERE reason='fixture' AND domain = 'board'||siren||'.invalid'
        """)
        conn.exec_driver_sql("""
            INSERT INTO sources(id,kind,url,policy)
            SELECT md5('board-'||tenant)::uuid,'lever','https://api.lever.co/v0/postings/'||tenant,'fixtures only'
            FROM career_checks WHERE tenant ~ '^[0-9]{9}$'
        """)
        conn.exec_driver_sql("""
            INSERT INTO source_registrations(company_id,career_at,source_id)
            SELECT company_id,observed_at,md5('board-'||tenant)::uuid
            FROM career_checks WHERE tenant ~ '^[0-9]{9}$'
        """)
        for table in (
            "companies",
            "sources",
            "domain_checks",
            "career_checks",
            "source_registrations",
        ):
            conn.exec_driver_sql(f"ANALYZE {table}")
        eligible = conn.scalar(
            sa.select(sa.func.count()).select_from(registered_sources().subquery())
        )
        assert eligible == 10000
        assert conn.scalar(sa.select(sa.func.count()).select_from(companies)) == 500000
        print("REGISTERED", eligible, flush=True)
    for n in range(history // 500000):
        with engine.begin() as conn:
            conn.exec_driver_sql("SET LOCAL statement_timeout = '180s'")
            conn.execute(
                sa.text("""
                INSERT INTO jobs(id,company_id,title,first_seen_at,last_seen_at,status)
                SELECT md5(siren||'-'||:n)::uuid,id,'History '||:n,
                    '2026-01-01 00:00+00','2026-01-02 00:00+00','CLOSED'
                FROM companies
            """),
                {"n": str(n)},
            )
            print("LOADED", (n + 1) * 500000, flush=True)
    with engine.begin() as conn:
        conn.exec_driver_sql("ANALYZE jobs")
        count, size = conn.exec_driver_sql("""
            SELECT count(*),pg_database_size(current_database()) FROM jobs WHERE status='CLOSED'
        """).one()
        assert count == history
        print("HISTORY", count, "database_bytes", size, flush=True)


def _wait_until(target: datetime) -> None:
    while (delay := (target - datetime.now(UTC)).total_seconds()) > 0:
        sleep(min(60, delay))


def _windows(
    engine: sa.Engine,
    fixtures: dict[UUID, http.MockTransport],
    calls: Counter[str],
    rotate: Callable[[int], None],
    sustained: bool,
    history: int,
) -> None:
    """Compare every successful run with its expected identity set."""
    hour = timedelta(hours=1)
    query = sa.select(ingestion_runs.c.source_id, fixture_observations).select_from(
        fixture_observations.join(ingestion_runs)
    )
    assert run_batch(
        engine, fixtures, slots=BOARDS, enable_fixtures=True
    ) == dict.fromkeys(fixtures, "succeeded")
    assert capture_commits(engine) == BOARDS * ROWS
    with engine.connect() as conn:
        warm = conn.execute(query).all()
        known = {(row.source_id, row.external_id): row.job_id for row in warm}
        assert set(known) == {(key, str(i)) for key in fixtures for i in range(ROWS)}
        assert len(set(known.values())) == BOARDS * ROWS
        assert conn.execute(
            sa.select(scan_quotas.c.requests, scan_quotas.c.credits)
        ).one() == (0, 0)
    now = datetime.now(UTC)
    first = now.replace(minute=0, second=0, microsecond=0) + hour if sustained else now
    hours = 3 if sustained else 1
    allowance = hours * 2 * BOARDS * 6
    with engine.begin() as conn:
        conn.execute(scan_quotas.update().values(requests=allowance, credits=allowance))
        for index, key in enumerate(fixtures):
            due = first + timedelta(seconds=60 + index * 15) if sustained else first
            conn.execute(
                scan_queue.update()
                .where(scan_queue.c.source_id == key)
                .values(due_at=due)
            )
    print("WINDOW PLAN", first.isoformat(), hours, "sustained", sustained, flush=True)
    _wait_until(first)
    began = perf_counter()
    for current in range(hours):
        start = first + current * hour
        end = start + hour
        rotate(current + 1)
        calls.clear()
        latencies = []
        delays = []
        for turn in range(2 * BOARDS):
            if not sustained and turn == BOARDS:
                with engine.begin() as conn:
                    conn.execute(scan_queue.update().values(due_at=first))
            with engine.connect() as conn:
                due = conn.scalar(sa.select(sa.func.min(scan_queue.c.due_at)))
            assert due < end
            _wait_until(due)
            delays.append((datetime.now(UTC) - due).total_seconds())
            assert delays[-1] < 60
            before = perf_counter()
            result = run_batch(engine, fixtures, slots=1, enable_fixtures=True)
            assert list(result.values()) == ["succeeded"]
            assert capture_commits(engine) == ROWS
            latencies.append(perf_counter() - before)
        if sustained:
            _wait_until(end)
        expected = {
            (key, str(i))
            for key in fixtures
            for i in range(current + 1, ROWS + current + 1)
        }
        before_count = len(known)
        with engine.connect() as conn:
            receipt = fixture_observations.c
            rows = conn.execute(
                query.where(receipt.committed_at >= start, receipt.committed_at < end)
            ).all()
            by_run: dict[UUID, set[tuple[UUID, str]]] = {}
            for row in rows:
                key = (row.source_id, row.external_id)
                assert known.setdefault(key, row.job_id) == row.job_id
                by_run.setdefault(row.run_id, set()).add(key)
            assert len(rows) == 2 * BOARDS * ROWS
            assert len(by_run) == 2 * BOARDS and all(
                len(keys) == ROWS for keys in by_run.values()
            )
            assert Counter((row.source_id, row.external_id) for row in rows) == Counter(
                dict.fromkeys(expected, 2)
            )
            assert len(known) - before_count == BOARDS and len(
                set(known.values())
            ) == len(known)
            statuses = dict(
                conn.execute(
                    sa.select(jobs.c.id, jobs.c.status).where(
                        jobs.c.id.in_(known.values())
                    )
                ).all()
            )
            assert len(statuses) == len(known)
            assert {job for job, status in statuses.items() if status == "MISSING"} == {
                known[k] for k in known.keys() - expected
            }
            assert "CLOSED" not in statuses.values()
            assert conn.scalar(
                sa.select(sa.func.count()).select_from(jobs)
            ) == history + len(known)
            backlog = conn.scalar(
                sa.select(sa.func.count())
                .select_from(scan_queue)
                .where(scan_queue.c.due_at <= sa.func.now())
            )
            assert backlog == 0
            allowance -= calls.total()
            assert conn.execute(
                sa.select(scan_quotas.c.requests, scan_quotas.c.credits)
            ).one() == (allowance, allowance)
            assert len(calls) == BOARDS and set(calls.values()) == {12}
            if sustained:
                assert hourly_count(conn, start) == len(expected) == 5000
            size = conn.exec_driver_sql(
                "SELECT pg_database_size(current_database())"
            ).scalar_one()
        print(
            "WINDOW",
            start.isoformat(),
            "sustained",
            sustained,
            "receipts",
            len(rows),
            "distinct",
            len(expected),
            "new",
            len(known) - before_count,
            "requests",
            calls.total(),
            "remaining",
            allowance,
            "due",
            backlog,
            "max_lag_s",
            round(max(delays), 3),
            "p95_s",
            round(sorted(latencies)[37], 3),
            "database_bytes",
            size,
            flush=True,
        )
    assert allowance == 0
    if sustained:
        assert perf_counter() - began >= 3 * 3600 - 1


def _degraded(
    engine: sa.Engine,
    fixtures: dict[UUID, http.MockTransport],
    calls: Counter[str],
    faults: Callable[[bool], None],
) -> None:
    """Compare equal reserved budgets before, during and after fixture faults."""
    keys = list(fixtures)
    failures = dict(
        zip(
            keys[:4],
            ("request_budget", "deferred", "retry_exhausted", "duplicate_id"),
            strict=True,
        )
    )
    previous: set[UUID] = set()
    original = {}
    last = {}
    for phase in ("baseline", "degraded", "recovered"):
        damaged = phase == "degraded"
        faults(damaged)
        calls.clear()
        if previous:
            with engine.begin() as conn:
                conn.execute(
                    scan_queue.update()
                    .where(scan_queue.c.source_id.in_(keys))
                    .values(due_at=sa.func.now() - timedelta(seconds=1))
                )
                # Exercise every independent fault before the provider-wide 429.
                if damaged:
                    conn.execute(
                        scan_queue.update()
                        .where(scan_queue.c.source_id == keys[1])
                        .values(due_at=sa.func.now())
                    )
                else:
                    conn.execute(scan_quotas.update().values(retry_until=sa.func.now()))
                conn.execute(
                    scan_quotas.update()
                    .where(scan_quotas.c.provider == "lever")
                    .values(requests=6 * BOARDS, credits=6 * BOARDS)
                )
        started = perf_counter()
        results = run_batch(engine, fixtures, slots=BOARDS, enable_fixtures=True)
        elapsed = perf_counter() - started
        errors = failures if damaged else {}
        assert results == {
            key: "failed" if key in errors else "succeeded" for key in keys
        }
        limits = [6, 1, 3, 2] if damaged else []
        assert calls == Counter(
            {f"capacity{i}": limits[i] if i < len(limits) else 6 for i in range(BOARDS)}
        )
        expected = {
            (key, str(i)) for key in keys if key not in errors for i in range(ROWS)
        }
        assert capture_commits(engine) == len(expected)
        with engine.connect() as conn:
            runs = conn.execute(
                sa.select(ingestion_runs).where(ingestion_runs.c.id.not_in(previous))
            ).all()
            assert len(runs) == BOARDS
            assert sum(r.request_attempts for r in runs) == calls.total()
            assert sum(r.request_retries for r in runs) == (2 if damaged else 0)
            assert all(r.reserved_requests == 6 for r in runs)
            assert {
                r.source_id: r.error_code for r in runs if r.status == "failed"
            } == errors
            assert all(
                r.records_seen == (0 if r.source_id in errors else ROWS) for r in runs
            )
            receipts = conn.execute(
                sa.select(ingestion_runs.c.source_id, fixture_observations)
                .select_from(fixture_observations.join(ingestion_runs))
                .where(ingestion_runs.c.id.not_in(previous))
            ).all()
            assert len(receipts) == len(expected)
            assert {(r.source_id, r.external_id) for r in receipts} == expected
            previous.update(r.id for r in runs)
            aliases = conn.execute(sa.select(job_sources)).all()
            identities = {(r.source_id, r.external_id): r.job_id for r in aliases}
            if not original:
                original = identities
            assert len(original) == BOARDS * ROWS and identities == original
            assert all(not r.missing_scans and r.closed_at is None for r in aliases)
            assert all(
                r.job_id == original[r.source_id, r.external_id] for r in receipts
            )
            current = {
                r.id: (r.cursor, r.last_success_at)
                for r in conn.execute(sa.select(sources).where(sources.c.id.in_(keys)))
            }
            assert {key for key in keys if current[key] == last.get(key)} == set(errors)
            assert all(r.observed_at == current[r.source_id][1] for r in aliases)
            assert not conn.scalar(
                sa.select(sa.exists().where(jobs.c.title.startswith("Partial ")))
            )
            last = current
            assert conn.execute(
                sa.select(scan_quotas.c.requests, scan_quotas.c.credits)
            ).one() == (0, 0)
            assert not conn.scalar(
                sa.select(
                    sa.exists().where(
                        sa.or_(
                            scan_queue.c.token.is_not(None),
                            scan_queue.c.due_at <= sa.func.now(),
                        )
                    )
                )
            )
        print(
            "FAULTS",
            phase,
            "seconds",
            round(elapsed, 3),
            "committed",
            len(expected),
            "requests",
            calls.total(),
            "failed",
            len(errors),
            "observations_per_second",
            round(len(expected) / elapsed, 2),
            flush=True,
        )


def _contention_test(
    engine: sa.Engine,
    boards: list[UUID],
    respond: Callable[[http.Request], http.Response],
    calls: Counter[str],
    request_limited: bool,
) -> None:
    # Freeze all three in-flight scans before their first result is delivered.
    gate = Barrier(4, timeout=20)
    expected = (0, 6) if request_limited else (6, 0)
    with engine.begin() as conn:
        conn.execute(
            scan_quotas.update().values(
                requests=18 + expected[0], credits=18 + expected[1]
            )
        )

    def blocked(request: http.Request) -> http.Response:
        if int(request.url.params["skip"]) == 0:
            gate.wait()
            gate.wait()
        return respond(request)

    def dispatch() -> DispatchReport:
        return dispatch_fixtures(
            engine,
            {key: http.MockTransport(blocked) for key in boards},
            concurrency=2,
            limits=Pressure(60000, 60000, 0),
            measure=lambda: Pressure(0, 0, 0),
            enable_fixtures=True,
        )

    budget = sa.select(scan_quotas.c.requests, scan_quotas.c.credits)
    leases = sa.select(scan_queue.c.source_id, scan_queue.c.token).where(
        scan_queue.c.token.is_not(None)
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        workers = [pool.submit(dispatch) for _ in range(2)]
        gate.wait()
        try:
            with engine.connect() as conn:
                active = conn.execute(leases).all()
                assert len(active) == len({r.token for r in active}) == 3
                assert conn.execute(budget).one() == expected
                assert not conn.scalar(
                    sa.select(sa.exists().select_from(fixture_observations))
                )
        finally:
            gate.wait()
        reports = [worker.result(timeout=45) for worker in workers]
    assert sorted(len(r.outcomes) for r in reports) == [1, 2]
    assert all(r.stopped == "no_reservation" and r.waves == 1 for r in reports)
    outcomes = {k: v for r in reports for k, v in r.outcomes.items()}
    assert outcomes == dict.fromkeys((r.source_id for r in active), "succeeded")
    assert len(outcomes) == len(calls) == 3 and set(calls.values()) == {6}
    assert capture_commits(engine) == 3 * ROWS
    with engine.connect() as conn:
        assert conn.execute(budget).one() == expected
        assert conn.execute(leases).first() is None
        by_source = conn.execute(
            sa.select(ingestion_runs.c.source_id, sa.func.count())
            .select_from(fixture_observations.join(ingestion_runs))
            .group_by(ingestion_runs.c.source_id)
        ).all()
        assert dict(by_source) == dict.fromkeys(outcomes, ROWS)
        assert (
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(scan_queue)
                .where(scan_queue.c.due_at <= sa.func.now())
            )
            == BOARDS - 3
        )
    print(
        f"CONTENTION dispatchers=2 leases=3 requests=18 remaining={expected} receipts=750 due=17"
    )


def _dispatch_test(
    engine: sa.Engine, fixtures: dict[UUID, http.MockTransport], calls: Counter[str]
) -> None:
    limits = Pressure(5000, 0, 0)

    def publish() -> None:
        with engine.connect() as conn:
            days = {
                stamp.astimezone(UTC).date()
                for stamp in conn.scalars(
                    sa.select(fixture_observations.c.committed_at)
                )
            }
        for day in days:
            publish_checkpoint(engine, day, enabled=True)

    def check(requests: int, credits: int, due: int) -> None:
        with engine.connect() as conn:
            assert conn.execute(
                sa.select(scan_quotas.c.requests, scan_quotas.c.credits)
            ).one() == (requests, credits)
            assert not conn.scalar(
                sa.select(sa.exists().where(scan_queue.c.token.is_not(None)))
            )
            assert (
                conn.scalar(
                    sa.select(sa.func.count())
                    .select_from(scan_queue)
                    .where(scan_queue.c.due_at <= sa.func.now())
                )
                == due
            )

    with engine.begin() as conn:
        conn.execute(scan_quotas.update().values(requests=24, credits=18))
    first = dispatch_fixtures(
        engine,
        fixtures,
        concurrency=2,
        limits=limits,
        enable_fixtures=True,
    )
    assert (first.waves, first.stopped, len(first.outcomes)) == (1, "pressure", 2)
    assert calls.total() == 12
    check(12, 6, 18)
    assert capture_commits(engine) == 2 * ROWS
    lag = measure_pressure(engine)
    assert lag.export_lag_seconds > 0
    # Keep both grants active while withdrawing registry evidence one board at a time.
    owners = sa.select(source_registrations.c.company_id).where(
        source_registrations.c.source_id.in_(first.outcomes)
    )
    with engine.connect() as conn:
        targets = list(conn.scalars(owners))
    assert len(targets) == 2
    for index, owner in enumerate(targets):
        with engine.begin() as conn:
            conn.execute(
                companies.update().where(companies.c.id == owner).values(active=False)
            )
        assert (measure_pressure(engine).export_lag_seconds > 0) == (index == 0)
    with engine.begin() as conn:
        conn.execute(
            companies.update().where(companies.c.id.in_(targets)).values(active=True)
        )
    assert measure_pressure(engine).export_lag_seconds > 0
    publish()
    assert measure_pressure(engine).export_lag_seconds == 0
    limits = Pressure(5000, 60, 0)
    second = dispatch_fixtures(
        engine,
        fixtures,
        concurrency=2,
        limits=limits,
        enable_fixtures=True,
    )
    assert (second.waves, second.stopped, len(second.outcomes)) == (
        1,
        "no_reservation",
        1,
    )
    assert first.outcomes.keys().isdisjoint(second.outcomes)
    assert calls.total() == 18
    check(6, 0, 17)
    assert capture_commits(engine) == ROWS
    with engine.begin() as conn:
        conn.execute(scan_quotas.update().values(requests=24, credits=24))
    failed = dispatch_fixtures(
        engine,
        {
            source: http.MockTransport(lambda _: http.Response(503))
            for source in fixtures
        },
        concurrency=2,
        limits=limits,
        enable_fixtures=True,
    )
    assert (failed.waves, failed.stopped, list(failed.outcomes.values())) == (
        1,
        "scan_failure",
        ["failed", "failed"],
    )
    assert capture_commits(engine) == 0
    check(12, 12, 15)
    pressure = measure_pressure(engine)
    assert pressure.recent_errors == 2 and pressure.export_lag_seconds > 0
    paused = dispatch_fixtures(
        engine, fixtures, concurrency=2, limits=limits, enable_fixtures=True
    )
    assert paused.stopped == "pressure" and not paused.outcomes
    check(12, 12, 15)
    with engine.begin() as conn:
        old = sa.func.statement_timestamp() - timedelta(minutes=6)
        conn.execute(
            ingestion_runs.update()
            .where(ingestion_runs.c.status == "failed")
            .values(started_at=old, finished_at=old)
        )
    assert measure_pressure(engine).recent_errors == 0
    with engine.begin() as conn:
        conn.execute(scan_quotas.update().values(requests=30, credits=30))
        subset = {
            key: fixtures[key]
            for key in conn.scalars(
                sa.select(scan_queue.c.source_id)
                .where(scan_queue.c.due_at <= sa.func.now())
                .limit(5)
            )
        }
    drained = dispatch_fixtures(
        engine,
        subset,
        concurrency=2,
        limits=limits,
        enable_fixtures=True,
    )
    assert drained.outcomes == dict.fromkeys(subset, "succeeded")
    assert drained.waves == 3 and drained.stopped == "drained"
    assert capture_commits(engine) == 5 * ROWS
    assert calls.total() == 48
    check(0, 0, 10)
    publish()
    assert measure_pressure(engine).export_lag_seconds == 0
    with engine.begin() as conn:
        # Revoke a source sharing a partition even if the run crossed midnight.
        partitions: dict[object, set[UUID]] = {}
        for source, stamp in conn.execute(
            sa.select(ingestion_runs.c.source_id, fixture_observations.c.committed_at)
            .select_from(fixture_observations.join(ingestion_runs))
            .where(ingestion_runs.c.source_id.in_(subset))
            .distinct()
        ):
            partitions.setdefault(stamp.astimezone(UTC).date(), set()).add(source)
        shared = max(partitions.values(), key=len)
        assert len(shared) >= 2
        revoked = next(iter(shared))
        conn.execute(
            sources.update().where(sources.c.id == revoked).values(policy=None)
        )
        assert not conn.scalar(
            sa.select(
                sa.exists()
                .select_from(fixture_checkpoint_runs.join(ingestion_runs))
                .where(ingestion_runs.c.source_id == revoked)
            )
        )
    assert measure_pressure(engine).export_lag_seconds > 0
    publish()
    assert measure_pressure(engine).export_lag_seconds == 0
    print("TELEMETRY", lag, pressure)
    print(
        "DISPATCH parallel=2 pressure_due=18 exhausted_due=17 failure_due=15 final_due=10 receipts=2000"
    )
