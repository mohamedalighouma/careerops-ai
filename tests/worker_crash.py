"""Opt-in fault injection in a disposable, synthetic PostgreSQL project."""

import os
import subprocess
import sys
from datetime import UTC, timedelta
from pathlib import Path
from uuid import UUID

import httpx2 as http
import pytest
import sqlalchemy as sa
from checkpoint_recovery import _seed
from test_careers import BOARD

from backend.collection.accounting import capture_commits, hourly_count
from backend.collection.reservations import Lease, complete
from backend.collection.worker import run_batch
from backend.database import database_url
from backend.schema import (
    fixture_observations,
    ingestion_runs,
    job_sources,
    jobs,
    scan_queue,
    scan_quotas,
)


def _crash(source: UUID, phase: str) -> None:
    engine = sa.create_engine(database_url())
    pages = iter(
        [
            [
                {"id": key, "text": "Changed " + key, "hostedUrl": BOARD + "/" + key}
                for key in ("a", "b")
            ],
            [],
        ]
    )
    transport = http.MockTransport(lambda _: http.Response(200, json=next(pages)))
    if phase == "before":

        @sa.event.listens_for(engine, "after_cursor_execute")
        def stop_after_receipts(
            conn: sa.Connection,
            cursor: object,
            statement: str,
            parameters: object,
            context: sa.engine.ExecutionContext,
            executemany: bool,
        ) -> None:
            if (
                context.isinsert
                and context.compiled.statement.table.name == "fixture_observations"
            ):
                # Terminate only this test subprocess, without normal connection cleanup.
                os._exit(81)

    result = run_batch(engine, {source: transport}, slots=1, enable_fixtures=True)
    if phase == "after" and result == {source: "succeeded"}:
        os._exit(82)
    raise AssertionError("Expected crash point was not reached")


def _run_child(source: UUID, phase: str, expected: int) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "worker_crash", phase, str(source)],
        cwd=Path(__file__).parent,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
        check=False,
        timeout=45,
    )
    assert result.returncode == expected


@pytest.mark.skipif(
    os.getenv("CHECKPOINT_STEP") != "crash", reason="Disposable database required"
)
def test_worker_death() -> None:
    engine = sa.create_engine(database_url())
    _seed(engine, timedelta(days=1))
    with engine.begin() as conn:
        source = conn.execute(sa.select(scan_queue.c.source_id)).scalar_one()
        original = conn.execute(sa.select(jobs.c.id)).scalar_one()
        conn.execute(scan_queue.update().values(due_at=sa.func.now()))
        conn.execute(scan_quotas.update().values(requests=12, credits=12))
    calls = []

    def unexpected(request: http.Request) -> http.Response:
        calls.append(request)
        raise AssertionError("Restart fetched an ineligible board")

    transport = http.MockTransport(unexpected)
    _run_child(source, "before", 81)
    with engine.begin() as conn:
        token = conn.execute(
            sa.select(scan_queue.c.token).with_for_update()
        ).scalar_one()
        assert token is not None
        assert conn.execute(sa.select(jobs.c.id, jobs.c.title)).one() == (
            original,
            "Fixture",
        )
        for table in (ingestion_runs, job_sources, fixture_observations):
            assert conn.scalar(sa.select(sa.func.count()).select_from(table)) == 1
        assert conn.execute(
            sa.select(scan_quotas.c.requests, scan_quotas.c.credits)
        ).one() == (6, 6)
    assert run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) == {}
    with engine.begin() as conn:
        conn.execute(
            scan_queue.update().values(expires_at=sa.func.now() - timedelta(seconds=1))
        )
    _run_child(source, "after", 82)
    with engine.begin() as conn:
        lease = Lease(source, token)
        assert not complete(
            conn,
            lease,
            conn.scalar(sa.select(sa.func.clock_timestamp())) + timedelta(hours=1),
        )
        assert conn.execute(
            sa.select(scan_queue.c.token, scan_queue.c.expires_at)
        ).one() == (None, None)
        assert conn.execute(
            sa.select(scan_quotas.c.requests, scan_quotas.c.credits)
        ).one() == (0, 0)
        assert conn.scalar(sa.select(sa.func.count()).select_from(ingestion_runs)) == 2
        assert conn.scalar(sa.select(sa.func.count()).select_from(jobs)) == 2
        pending = conn.execute(
            sa.text("""
            SELECT run_id, external_id, pg_xact_commit_timestamp(xmin) AS stamp
            FROM fixture_observations WHERE committed_at IS NULL
        """)
        ).all()
        assert len(pending) == 2 and {r.external_id for r in pending} == {"a", "b"}
        assert len({r.run_id for r in pending}) == 1
        stamp = pending[0].stamp
        assert stamp is not None and pending[1].stamp == stamp
        with pytest.raises(RuntimeError, match="Unresolved"):
            hourly_count(
                conn, stamp.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
            )
    assert capture_commits(engine) == 2
    assert capture_commits(engine) == 0
    with engine.begin() as conn:
        receipts = conn.execute(sa.select(fixture_observations)).all()
        assert len(receipts) == 3
        assert [r.committed_at for r in receipts if r.run_id == pending[0].run_id] == [
            stamp,
            stamp,
        ]
        assert {r.job_id for r in receipts if r.external_id == "a"} == {original}
        assert len({r.job_id for r in receipts}) == 2
        hours = {
            r.committed_at.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
            for r in receipts
        }
        for hour in hours:
            assert hourly_count(conn, hour) == len(
                {
                    r.external_id
                    for r in receipts
                    if hour <= r.committed_at < hour + timedelta(hours=1)
                }
            )
        # Restore budget to prove the schedule itself prevents a second fetch.
        conn.execute(scan_quotas.update().values(requests=6, credits=6))
    assert run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) == {}
    assert not calls


if __name__ == "__main__" and os.getenv("CHECKPOINT_STEP") == "crash":
    _crash(UUID(sys.argv[2]), sys.argv[1])
