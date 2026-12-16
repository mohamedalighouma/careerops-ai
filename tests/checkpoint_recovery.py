"""Explicit two-process recovery test for a new disposable database."""

import os
from datetime import UTC, date, datetime, timedelta
from email.utils import format_datetime

import httpx2 as http
import pytest
import sqlalchemy as sa
from test_careers import BOARD, PAGES, ROOT, SIREN

from backend.careers import inspect_careers
from backend.collection.accounting import capture_commits
from backend.collection.archive import expire_fixture_exports, fixture_batch
from backend.collection.checkpoint import publish_checkpoint, replay_checkpoint
from backend.collection.worker import run_batch
from backend.database import database_url
from backend.discovery import discover
from backend.registration import register_fixture
from backend.schema import (
    companies,
    fixture_checkpoints,
    fixture_export_blocks,
    fixture_observations,
    ingestion_runs,
    jobs,
    scan_queue,
    scan_quotas,
    sources,
)


def _seed(engine: sa.Engine, grant: timedelta | None) -> date:
    stamp = datetime.now(UTC)
    with engine.begin() as conn:
        for table in (
            companies,
            sources,
            fixture_checkpoints,
            fixture_observations,
            scan_quotas,
        ):
            if conn.scalar(sa.select(sa.exists().select_from(table))):
                raise RuntimeError("Requires empty fixture database")
        conn.execute(
            companies.insert().values(
                siren=SIREN, legal_name="Demo", active=True, last_seen_at=stamp
            )
        )
    discover(
        engine,
        {SIREN: [{"siren": SIREN, "legal_name": "Demo", "url": ROOT + "legal"}]},
        stamp,
        budget=1,
    )
    inspect_careers(engine, SIREN, PAGES, {BOARD: SIREN}, stamp)
    source = register_fixture(engine, SIREN, stamp)
    with engine.begin() as conn:
        conn.execute(
            sources.update()
            .where(sources.c.id == source)
            .values(
                fixture_export_until=sa.func.statement_timestamp() + grant
                if grant is not None
                else None
            )
        )
        conn.execute(
            scan_quotas.insert().values(provider="lever", requests=6, credits=6)
        )
        conn.execute(
            scan_queue.insert().values(
                source_id=source, provider="lever", tier=0, due_at=stamp, enabled=True
            )
        )
    pages = iter([[{"id": "a", "text": "Fixture", "hostedUrl": BOARD + "/a"}], []])
    transport = http.MockTransport(lambda _: http.Response(200, json=next(pages)))
    assert run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) == {
        source: "succeeded"
    }
    assert capture_commits(engine) == 1
    with engine.connect() as conn:
        day = (
            conn.execute(sa.select(fixture_observations.c.committed_at))
            .scalar_one()
            .astimezone(UTC)
            .date()
        )
    return day


@pytest.mark.skipif(
    os.getenv("CHECKPOINT_STEP") != "mixed", reason="Disposable database required"
)
def test_mixed_provider_archive(monkeypatch: pytest.MonkeyPatch) -> None:
    from test_greenhouse import ROW, board

    from backend.collection import archive
    from backend.schema import fixture_checkpoint_runs

    engine = sa.create_engine(database_url())
    day = _seed(engine, timedelta(days=1))
    key = publish_checkpoint(engine, day, enabled=True)
    stamp = datetime.now(UTC)
    siren = "007772009"
    url = "https://boards.greenhouse.io/demo"
    with engine.begin() as conn:
        conn.execute(
            companies.insert().values(
                siren=siren, legal_name="Demo", active=True, last_seen_at=stamp
            )
        )
    discover(
        engine,
        {siren: [{"siren": siren, "legal_name": "Demo", "url": ROOT + "legal"}]},
        stamp,
        budget=1,
    )
    inspect_careers(
        engine,
        siren,
        {k: v.replace(BOARD, url) for k, v in PAGES.items()},
        {url: siren},
        stamp,
    )
    source = register_fixture(engine, siren, stamp)
    with engine.begin() as conn:
        conn.execute(
            scan_quotas.insert().values(provider="greenhouse", requests=2, credits=2)
        )
        conn.execute(
            scan_queue.insert().values(
                source_id=source,
                provider="greenhouse",
                tier=0,
                due_at=stamp,
                enabled=True,
            )
        )
    transport = http.MockTransport(lambda _: http.Response(200, json=board([ROW])))
    assert run_batch(
        engine,
        {source: transport},
        slots=1,
        provider="greenhouse",
        enable_fixtures=True,
    ) == {source: "succeeded"}
    # Even a receipt awaiting commit timestamp resolution must not poison Lever replay.
    assert replay_checkpoint(engine, key, enabled=True)["rows"] == 1
    assert capture_commits(engine) == 1
    monkeypatch.setattr(archive, "_LIMIT", 1)
    with fixture_batch(engine, day, enabled=True) as batch:
        assert batch.replay()["rows"] == 1
    assert publish_checkpoint(engine, day, enabled=True) == key
    assert replay_checkpoint(engine, key, enabled=True)["rows"] == 1
    with engine.connect() as conn:
        assert (
            conn.scalar(sa.select(sa.func.count()).select_from(fixture_observations))
            == 2
        )
        assert (
            conn.execute(
                sa.select(ingestion_runs.c.source_id).join(fixture_checkpoint_runs)
            ).scalar_one()
            != source
        )
    engine.dispose()


@pytest.mark.skipif(
    os.getenv("CHECKPOINT_STEP") != "expiry", reason="Disposable database required"
)
def test_expiry() -> None:
    engine = sa.create_engine(database_url())
    day = _seed(engine, timedelta(seconds=8))
    key = publish_checkpoint(engine, day, enabled=True)
    with pytest.raises(PermissionError):
        expire_fixture_exports(engine)
    assert expire_fixture_exports(engine, enabled=True) == 0
    with engine.connect() as conn:
        conn.exec_driver_sql("""SELECT pg_sleep(greatest(0,extract(epoch from
            fixture_export_until-clock_timestamp()))) FROM sources""")
    with pytest.raises(PermissionError):
        replay_checkpoint(engine, key, enabled=True)
    assert expire_fixture_exports(engine, enabled=True) == 1
    assert expire_fixture_exports(engine, enabled=True) == 0
    with pytest.raises(LookupError):
        replay_checkpoint(engine, key, enabled=True)
    with engine.begin() as conn:
        conn.execute(
            sources.update().values(
                fixture_export_until=sa.func.statement_timestamp() + timedelta(days=1)
            )
        )
    with pytest.raises(PermissionError):
        publish_checkpoint(engine, day, enabled=True)


@pytest.mark.skipif(
    os.getenv("CHECKPOINT_STEP") != "missing", reason="Disposable database required"
)
def test_missing() -> None:
    engine = sa.create_engine(database_url())
    day = _seed(engine, None)
    with pytest.raises(PermissionError):
        publish_checkpoint(engine, day, enabled=True)


@pytest.mark.skipif(
    os.getenv("CHECKPOINT_STEP") != "publish", reason="Disposable database required"
)
def test_publish() -> None:
    engine = sa.create_engine(database_url())
    day = _seed(engine, timedelta(days=1))
    print("PUBLISHED", publish_checkpoint(engine, day, enabled=True))


@pytest.mark.skipif(
    os.getenv("CHECKPOINT_STEP") != "recover", reason="Restart PostgreSQL first"
)
def test_recover() -> None:
    engine = sa.create_engine(database_url())
    with engine.connect() as conn:
        key = conn.execute(sa.select(fixture_checkpoints.c.batch_key)).scalar_one()
        assert (
            conn.scalar(sa.select(sa.func.pg_postmaster_start_time()))
            > conn.execute(sa.select(fixture_observations.c.committed_at)).scalar_one()
        )
    stats = replay_checkpoint(engine, key, enabled=True)
    assert stats["rows"] == stats["jobs"] == stats["listings"] == stats["sources"] == 1
    print("RECOVERED", key)


@pytest.mark.skipif(
    os.getenv("CHECKPOINT_STEP") != "quarantine", reason="Isolated logical restore only"
)
def test_quarantine() -> None:
    url = database_url()
    if url.database != "fixture_restore" or url.host != "postgres":
        pytest.fail("Disposable restore database required")
    engine = sa.create_engine(url)
    with engine.connect() as conn:
        receipt = conn.execute(sa.select(fixture_observations)).one()
        assert conn.scalar(sa.select(jobs.c.id)) == receipt.job_id
        assert (
            conn.execute(sa.select(fixture_export_blocks.c.run_id)).scalar_one()
            == receipt.run_id
        )
        assert not conn.scalar(sa.select(sa.exists().select_from(fixture_checkpoints)))
        assert conn.execute(
            sa.select(scan_queue.c.enabled, scan_queue.c.token, scan_queue.c.expires_at)
        ).one() == (False, None, None)
        assert conn.execute(
            sa.select(sources.c.policy, sources.c.fixture_export_until)
        ).one() == (None, None)
        assert conn.execute(
            sa.select(scan_quotas.c.requests, scan_quotas.c.credits)
        ).one() == (0, 0)
    with pytest.raises(LookupError):
        replay_checkpoint(engine, os.environ["OLD_BATCH_KEY"], enabled=True)
    # Even simulated policy restoration cannot make a historical run eligible.
    with engine.begin() as conn:
        conn.execute(
            sources.update().values(
                policy="fixtures only",
                fixture_export_until=sa.func.statement_timestamp() + timedelta(days=1),
            )
        )
    with pytest.raises(PermissionError, match="eligible"):
        publish_checkpoint(
            engine, receipt.committed_at.astimezone(UTC).date(), enabled=True
        )


@pytest.mark.skipif(
    os.getenv("CHECKPOINT_STEP") != "cadence", reason="Disposable database required"
)
def test_cadence() -> None:
    engine = sa.create_engine(database_url())
    _seed(engine, timedelta(days=1))
    with engine.begin() as conn:
        source = conn.execute(sa.select(sources.c.id)).scalar_one()
        conn.execute(scan_quotas.update().values(requests=60, credits=60))
    floor = 1800 + source.int % 181

    def scan(response: http.Response, delay: int, enabled: bool = True) -> None:
        with engine.begin() as conn:
            conn.execute(scan_queue.update().values(due_at=sa.func.now()))
        pages = iter([response, http.Response(200, json=[])])
        result = run_batch(
            engine,
            {source: http.MockTransport(lambda _: next(pages))},
            slots=1,
            enable_fixtures=True,
        )
        assert result == {
            source: "succeeded"
            if response.status_code == 200 and isinstance(response.json(), list)
            else "failed"
        }
        with engine.connect() as conn:
            due, active, token = conn.execute(
                sa.select(scan_queue.c.due_at, scan_queue.c.enabled, scan_queue.c.token)
            ).one()
            finished = conn.scalar(sa.select(sa.func.max(ingestion_runs.c.finished_at)))
            assert abs((due - finished).total_seconds() - delay) < 2
            assert active == enabled and token is None

    scan(http.Response(429, headers={"Retry-After": "14400"}), 14400)
    with engine.begin() as conn:
        assert conn.scalar(sa.select(scan_quotas.c.retry_until)) > datetime.now(
            UTC
        ) + timedelta(hours=3)
        conn.execute(scan_quotas.update().values(retry_until=sa.func.now()))
    now = datetime.now(UTC).replace(microsecond=0)
    scan(
        http.Response(
            503,
            headers={
                "Date": format_datetime(now, usegmt=True),
                "Retry-After": format_datetime(now + timedelta(hours=6), usegmt=True),
            },
        ),
        21600,
    )
    scan(http.Response(200, json=[]), floor)
    scan(http.Response(200, json=[]), floor * 2)
    scan(
        http.Response(
            200, json=[{"id": "a", "text": "Fixture", "hostedUrl": BOARD + "/a"}]
        ),
        floor,
    )
    scan(http.Response(200, json={}), floor * 2)
    scan(http.Response(200, json={}), floor * 4, False)
    with engine.begin() as conn:
        conn.execute(scan_queue.update().values(due_at=sa.func.now()))
    assert (
        run_batch(
            engine,
            {
                source: http.MockTransport(
                    lambda _: pytest.fail("suspended board fetched")
                )
            },
            slots=1,
            enable_fixtures=True,
        )
        == {}
    )
    with engine.connect() as conn:
        assert conn.scalar(sa.select(scan_quotas.c.requests)) == 18
