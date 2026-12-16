"""Exercise an existing fixture checkpoint after the 0014 to 0015 upgrade."""

import os

import pytest
import sqlalchemy as sa

from backend.collection.checkpoint import publish_checkpoint
from backend.collection.worker import measure_pressure
from backend.database import database_url
from backend.schema import (
    fixture_checkpoint_runs,
    fixture_checkpoints,
    fixture_observations,
)


@pytest.mark.skipif(
    os.getenv("CHECKPOINT_STEP") != "legacy", reason="Disposable migration drill only"
)
def test_legacy_checkpoint() -> None:
    url = database_url()
    if url.host != "postgres" or url.database != "careerops":
        pytest.fail("Disposable Compose database required")
    engine = sa.create_engine(url)
    coverage = sa.select(fixture_checkpoint_runs)
    with engine.connect() as conn:
        original = conn.execute(sa.select(fixture_checkpoints)).one()
        run = conn.execute(sa.select(fixture_observations.c.run_id)).scalar_one()
        assert conn.execute(coverage).first() is None
    assert measure_pressure(engine).export_lag_seconds > 0
    target = fixture_checkpoints.update().where(
        fixture_checkpoints.c.batch_key == original.batch_key
    )
    with engine.begin() as conn:
        conn.execute(target.values(gold=b"invalid"))
    try:
        with pytest.raises(ValueError, match="integrity"):
            publish_checkpoint(engine, original.utc_day, enabled=True)
        with engine.connect() as conn:
            assert conn.execute(coverage).first() is None
        assert measure_pressure(engine).export_lag_seconds > 0
    finally:
        with engine.begin() as conn:
            conn.execute(target.values(gold=original.gold))
    for _ in range(2):
        assert (
            publish_checkpoint(engine, original.utc_day, enabled=True)
            == original.batch_key
        )
    with engine.connect() as conn:
        assert conn.execute(coverage).one() == (run, original.batch_key)
        assert conn.execute(sa.select(fixture_checkpoints)).one() == original
    assert measure_pressure(engine).export_lag_seconds == 0
