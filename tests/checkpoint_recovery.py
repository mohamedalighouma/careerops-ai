"""Explicit two-process recovery test for a new disposable database."""

import os
from datetime import UTC, datetime

import httpx2 as http
import pytest
import sqlalchemy as sa
from test_careers import BOARD, PAGES, ROOT, SIREN

from backend.careers import inspect_careers
from backend.collection.accounting import capture_commits
from backend.collection.checkpoint import publish_checkpoint, replay_checkpoint
from backend.collection.worker import run_batch
from backend.database import database_url
from backend.discovery import discover
from backend.registration import register_fixture
from backend.schema import (
    companies,
    fixture_checkpoints,
    fixture_observations,
    scan_queue,
    scan_quotas,
    sources,
)


@pytest.mark.skipif(
    os.getenv("CHECKPOINT_STEP") != "publish", reason="Disposable database required"
)
def test_publish() -> None:
    engine = sa.create_engine(database_url())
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
