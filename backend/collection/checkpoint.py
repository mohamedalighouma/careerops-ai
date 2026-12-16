"""Opt-in PostgreSQL persistence for small, synthetic receipt partitions."""

import hashlib
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.collection.archive import _Receipt, _snapshot, _validate, fixture_batch
from backend.schema import fixture_checkpoint_runs, fixture_checkpoints, sources

_LAYERS = ("bronze", "silver", "gold")


def _key(day: date, rows: list[_Receipt]) -> str:
    payload = json.dumps([2, "lever", day.isoformat(), rows], separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _lock(conn: sa.Connection, ids: list[UUID]) -> None:
    # Serialize with source policy updates. Consistent ordering across boards.
    locked = conn.scalars(
        sa.select(sources.c.id)
        .where(sources.c.id.in_(ids))
        .order_by(sources.c.id)
        .with_for_update(read=True)
    ).all()
    if set(locked) != set(ids):
        raise PermissionError("Fixture source unavailable")


def _verify(conn: sa.Connection, key: str) -> dict[str, int]:
    row = conn.execute(
        sa.select(fixture_checkpoints).where(fixture_checkpoints.c.batch_key == key)
    ).one_or_none()
    if row is None:
        raise LookupError("Unknown fixture checkpoint")
    _lock(conn, row.source_ids)
    rows = _snapshot(conn, row.utc_day)
    if _key(row.utc_day, rows) != key or {UUID(r[0]) for r in rows} != set(
        row.source_ids
    ):
        raise ValueError("Stale fixture checkpoint")
    checksums = {
        name: hashlib.sha256(row._mapping[name]).hexdigest() for name in _LAYERS
    }
    metadata = json.loads(row.manifest)
    if metadata.get("sha256") != checksums:
        raise ValueError("Checkpoint integrity failure")
    with TemporaryDirectory(prefix="careerops-restore-") as directory:
        files = {name: Path(directory) / f"{name}.parquet" for name in _LAYERS}
        for name, path in files.items():
            path.write_bytes(row._mapping[name])
        stats = _validate(files, rows, row.utc_day)
    if metadata != dict(
        schema=2,
        provider="lever",
        day=row.utc_day.isoformat(),
        sha256=checksums,
        **stats,
    ):
        raise ValueError("Checkpoint metadata mismatch")
    return stats


def publish_checkpoint(engine: sa.Engine, day: date, *, enabled: bool = False) -> str:
    """Return a stable content key only after commit and replay verification."""
    with fixture_batch(engine, day, enabled=enabled) as batch, engine.begin() as conn:
        ids = [UUID(value) for value in batch._source_ids]
        _lock(conn, ids)
        rows = _snapshot(conn, day)
        _validate(batch._files, rows, day)
        key = _key(day, rows)
        conn.execute(
            insert(fixture_checkpoints)
            .values(
                batch_key=key,
                utc_day=day,
                source_ids=ids,
                manifest=batch._metadata,
                **{name: path.read_bytes() for name, path in batch._files.items()},
            )
            .on_conflict_do_nothing(index_elements=[fixture_checkpoints.c.batch_key])
        )
        _verify(conn, key)
        # Re-publishing a verified legacy checkpoint also indexes its runs.
        conn.execute(
            insert(fixture_checkpoint_runs).on_conflict_do_nothing(),
            [
                {"run_id": UUID(run), "batch_key": key}
                for run in sorted({row[1] for row in rows})
            ],
        )
    return key


def replay_checkpoint(
    engine: sa.Engine, key: str, *, enabled: bool = False
) -> dict[str, int]:
    if enabled is not True:
        raise PermissionError("Fixture archive disabled")
    with engine.begin() as conn:
        return _verify(conn, key)
