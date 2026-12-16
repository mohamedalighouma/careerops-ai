"""Exercise physical Parquet output and interrupted publication without a database."""

import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID

import duckdb
import pytest

from backend.collection import archive


def test_partition_layers(monkeypatch: pytest.MonkeyPatch) -> None:
    day = datetime(2026, 1, 1, tzinfo=UTC)
    midnight = int(day.timestamp()) * 1000000
    source, other, first, second, job = (str(UUID(int=n)) for n in range(1, 6))
    rows = [
        (source, first, job, "a" * 64, midnight, midnight - 1),
        (other, second, job, "a" * 64, midnight + 86400000000 - 1, midnight),
    ]
    monkeypatch.setattr(archive, "_snapshot", lambda *_: rows)
    with archive.fixture_batch(Mock(), day.date(), enabled=True) as batch:
        manifest = json.loads(batch._manifest.read_text(encoding="utf-8"))
        assert manifest["schema"] == 2
        assert set(manifest["sha256"]) == {"bronze", "silver", "gold"}
        stats = batch.replay()
        assert stats["sources"] == stats["listings"] == stats["rows"] == 2
        assert stats["jobs"] == 1
        with duckdb.connect(":memory:") as db:
            bronze = db.read_parquet(str(batch._files["bronze"]))
            assert bronze.columns == [
                "source_id",
                "run_id",
                "listing_hash",
                "committed_us",
                "started_us",
            ]
            silver = db.read_parquet(str(batch._files["silver"]))
            assert list(map(str, silver.types)) == [
                "UUID",
                "UUID",
                "UUID",
                "VARCHAR",
                "TIMESTAMP WITH TIME ZONE",
                "TIMESTAMP WITH TIME ZONE",
            ]
            assert db.read_parquet(str(batch._files["gold"])).fetchall() == [
                (day.date(), 2, 2, 1, 2, midnight + 86400000000 - 1)
            ]
        rows.pop()
        with pytest.raises(ValueError, match="Bronze"):
            batch.replay()
        assert not list(batch._manifest.parent.iterdir())


def test_failed_manifest_publish(monkeypatch: pytest.MonkeyPatch) -> None:
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    instant = int(stamp.timestamp()) * 1000000
    key = str(UUID(int=1))
    monkeypatch.setattr(
        archive, "_snapshot", lambda *_: [(key, key, key, "b" * 64, instant, instant)]
    )
    attempts = []

    def interrupt(path: Path, target: Path) -> None:
        assert path.name == "pending.json" and not target.exists()
        attempts.append(path.parent)
        raise OSError("interrupted")

    monkeypatch.setattr(Path, "replace", interrupt)
    with (
        pytest.raises(OSError, match="interrupted"),
        archive.fixture_batch(Mock(), stamp.date(), enabled=True),
    ):
        pytest.fail("Failed batch published")
    assert len(attempts) == 1 and not attempts[0].exists()
