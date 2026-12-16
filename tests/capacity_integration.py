"""Opt-in short acquisition benchmark on a new disposable PostgreSQL database."""

import os
from collections import Counter
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID

import httpx2 as http
import pytest
import sqlalchemy as sa

from backend.careers import inspect_careers
from backend.collection.accounting import capture_commits, hourly_count
from backend.collection.archive import fixture_batch
from backend.collection.worker import run_batch
from backend.database import database_url
from backend.discovery import discover
from backend.registration import register_fixture
from backend.schema import (
    companies,
    fixture_observations,
    ingestion_runs,
    jobs,
    scan_queue,
    scan_quotas,
    sources,
)

BOARDS = 20
ROWS = 250


@pytest.mark.skipif(
    os.getenv("FIXTURE_CAPACITY") != "1", reason="Disposable database required"
)
def test_short_capacity() -> None:
    engine = sa.create_engine(database_url())
    started = perf_counter()
    stamp = datetime.now(UTC)
    calls: Counter[str] = Counter()
    fixtures: dict[UUID, http.MockTransport] = {}

    offset = 0

    def respond(request: http.Request) -> http.Response:
        tenant = request.url.path.split("/")[-1]
        calls[tenant] += 1
        skip = int(request.url.params["skip"])
        limit = int(request.url.params["limit"])
        return http.Response(
            200,
            json=[
                {
                    "id": str(i),
                    "text": f"Fixture {tenant} {i}",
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
                scan_queue.insert().values(
                    source_id=source,
                    provider="lever",
                    tier=0,
                    due_at=stamp,
                    enabled=True,
                )
            )
    print("SETUP", stamp.isoformat(), round(perf_counter() - started, 3))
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
            actual = dict(conn.execute(sa.select(jobs.c.id, jobs.c.status)).all())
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
