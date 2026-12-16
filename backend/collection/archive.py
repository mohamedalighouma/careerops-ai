"""Short-lived, synthetic Lever metadata only. Single writer, no live archive."""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import sqlalchemy as sa

from backend.collection.reservations import registered_sources
from backend.schema import fixture_export_blocks, fixture_observations, ingestion_runs

_LIMIT = 50000


def _snapshot(engine: sa.Engine, day: date) -> list[tuple[str, str, str, str, int]]:
    start = datetime.combine(day, datetime.min.time(), UTC)
    r = fixture_observations.c
    runs = ingestion_runs.c
    partition = (
        sa.select(
            runs.source_id,
            r.run_id,
            r.job_id,
            r.external_id,
            r.committed_at,
        )
        .select_from(fixture_observations.join(ingestion_runs))
        .where(
            runs.status == "succeeded",
            ~sa.exists().where(fixture_export_blocks.c.run_id == runs.id),
            sa.or_(
                r.committed_at.is_(None),
                sa.and_(
                    r.committed_at >= start, r.committed_at < start + timedelta(days=1)
                ),
            ),
        )
        .limit(_LIMIT + 1)
        .cte("partition_rows")
        .prefix_with("MATERIALIZED")
    )
    # Resolve ownership once per partition, including unregistered rival
    # claimants. Preserve denied rows so a policy failure cannot be hidden.
    targets = sa.select(partition.c.source_id).distinct().correlate(None)
    eligible = (
        registered_sources(targets)
        .distinct()
        .cte("eligible")
        .prefix_with("MATERIALIZED")
    )
    query = sa.select(
        partition, eligible.c.source_id.is_not(None).label("allowed")
    ).select_from(
        partition.outerjoin(eligible, eligible.c.source_id == partition.c.source_id)
    )
    with engine.connect() as conn:
        rows = conn.execute(query).all()
    if not rows:
        raise PermissionError("No eligible fixture receipts")
    if len(rows) > _LIMIT:
        raise ValueError("Oversized fixture partition")
    result = []
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    for row in rows:
        if not row.allowed:
            raise PermissionError("Fixture registration unavailable")
        if row.committed_at is None:
            raise ValueError("Unresolved commit timestamp")
        key = hashlib.sha256(row.external_id.encode()).hexdigest()
        result.append(
            (
                str(row.source_id),
                str(row.run_id),
                str(row.job_id),
                key,
                (row.committed_at - epoch) // timedelta(microseconds=1),
            )
        )
    return sorted(result)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate(path: Path, rows: list[tuple[str, str, str, str, int]]) -> dict[str, int]:
    with duckdb.connect(":memory:", config={"threads": 2}) as db:
        db.execute(
            "CREATE TEMP TABLE replay AS SELECT * FROM read_parquet(?)", [str(path)]
        )
        if db.execute("SELECT * FROM replay ORDER BY ALL").fetchall() != rows:
            raise ValueError("Replay differs from PostgreSQL")
        count, listings, jobs, watermark = db.execute("""
            SELECT count(*), count(distinct (source_id, listing_hash)),
                   count(distinct job_id), max(committed_us) FROM replay
        """).fetchone()
        return {
            "rows": count,
            "listings": listings,
            "jobs": jobs,
            "watermark_us": watermark,
        }


class _FixtureBatch:
    """One immutable partition. Recheck all current evidence on each replay."""

    def __init__(self, engine: sa.Engine, day: date, root: Path):
        self._engine = engine
        self._day = day
        self._file = root / "observations.parquet"
        self._manifest = root / "manifest.json"
        rows = _snapshot(engine, day)
        with duckdb.connect(":memory:", config={"threads": 2}) as db:
            db.execute(
                """
                CREATE TEMP TABLE evidence AS SELECT
                unnest(?::VARCHAR[]) AS source_id, unnest(?::VARCHAR[]) AS run_id,
                unnest(?::VARCHAR[]) AS job_id, unnest(?::VARCHAR[]) AS listing_hash,
                unnest(?::BIGINT[]) AS committed_us
            """,
                [list(column) for column in zip(*rows, strict=True)],
            )
            db.table("evidence").write_parquet(str(self._file), compression="zstd")
        stats = _validate(self._file, rows)
        self._checksum = _digest(self._file)
        self._metadata = json.dumps(
            dict(
                schema=1,
                provider="lever",
                day=day.isoformat(),
                sha256=self._checksum,
                **stats,
            ),
            sort_keys=True,
        )
        temp = root / "pending.json"
        temp.write_text(self._metadata, encoding="utf-8")
        temp.replace(self._manifest)

    def replay(self) -> dict[str, int]:
        try:
            if (
                self._manifest.read_text(encoding="utf-8") != self._metadata
                or _digest(self._file) != self._checksum
            ):
                raise ValueError("Fixture archive integrity failure")
            return _validate(self._file, _snapshot(self._engine, self._day))
        except Exception:
            self._manifest.unlink(missing_ok=True)
            self._file.unlink(missing_ok=True)
            raise


@contextmanager
def fixture_batch(
    engine: sa.Engine, day: date, *, enabled: bool = False
) -> Iterator[_FixtureBatch]:
    if enabled is not True:
        raise PermissionError("Fixture archive disabled")
    with TemporaryDirectory(prefix="careerops-") as directory:
        yield _FixtureBatch(engine, day, Path(directory))
