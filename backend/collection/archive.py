"""Short-lived, synthetic Lever metadata only. Single writer, no live archive."""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import sqlalchemy as sa

from backend.collection.reservations import registered_sources
from backend.schema import (
    fixture_export_blocks,
    fixture_observations,
    ingestion_runs,
    sources,
)

_LIMIT = 50000
_Receipt = tuple[str, str, str, str, int, int]


def _snapshot(engine: sa.Engine | sa.Connection, day: date) -> list[_Receipt]:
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
            runs.started_at,
        )
        .select_from(fixture_observations.join(ingestion_runs).join(sources))
        .where(
            # Only Lever has an archive contract. Scope before the row limit,
            # keeping denied Lever rows for the authorization check below.
            sources.c.kind == "lever",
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
        .where(
            sources.c.fixture_export_until > sa.func.statement_timestamp(),
            sa.func.isfinite(sources.c.fixture_export_until),
        )
        .distinct()
        .cte("eligible")
        .prefix_with("MATERIALIZED")
    )
    query = sa.select(
        partition, eligible.c.source_id.is_not(None).label("allowed")
    ).select_from(
        partition.outerjoin(eligible, eligible.c.source_id == partition.c.source_id)
    )
    with (
        nullcontext(engine) if isinstance(engine, sa.Connection) else engine.connect()
    ) as conn:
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
                (row.started_at - epoch) // timedelta(microseconds=1),
            )
        )
    return sorted(result)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate(
    files: dict[str, Path], rows: list[_Receipt], day: date
) -> dict[str, int]:
    expected = (
        day,
        len(rows),
        len({(r[0], r[3]) for r in rows}),
        len({r[2] for r in rows}),
        len({r[0] for r in rows}),
        max(r[4] for r in rows),
    )
    with duckdb.connect(":memory:", config={"threads": 2}) as db:
        bronze = db.execute(
            "SELECT * FROM read_parquet(?) ORDER BY ALL", [str(files["bronze"])]
        ).fetchall()
        if bronze != sorted(
            (source, run, key, commit, started)
            for source, run, _, key, commit, started in rows
        ):
            raise ValueError("Bronze differs from PostgreSQL")
        db.execute(
            "CREATE TEMP TABLE replay AS SELECT * FROM read_parquet(?)",
            [str(files["silver"])],
        )
        silver = db.execute("""
            SELECT source_id::VARCHAR,run_id::VARCHAR,job_id::VARCHAR,listing_hash,
                   epoch_us(committed_at),epoch_us(started_at) FROM replay ORDER BY ALL
        """).fetchall()
        if silver != rows:
            raise ValueError("Silver differs from PostgreSQL")
        gold = db.execute(
            "SELECT * FROM read_parquet(?)", [str(files["gold"])]
        ).fetchall()
        if gold != [expected]:
            raise ValueError("Gold differs from PostgreSQL")
    return {
        "rows": expected[1],
        "listings": expected[2],
        "jobs": expected[3],
        "sources": expected[4],
        "watermark_us": expected[5],
    }


class _FixtureBatch:
    """One immutable partition. Recheck all current evidence on each replay."""

    def __init__(self, engine: sa.Engine, day: date, root: Path):
        self._engine = engine
        self._day = day
        self._files = {
            layer: root / f"{layer}.parquet" for layer in ("bronze", "silver", "gold")
        }
        self._manifest = root / "manifest.json"
        rows = _snapshot(engine, day)
        self._source_ids = sorted({row[0] for row in rows})
        with duckdb.connect(":memory:", config={"threads": 2}) as db:
            db.execute(
                """
                CREATE TEMP TABLE evidence AS SELECT
                unnest(?::VARCHAR[]) AS source_id, unnest(?::VARCHAR[]) AS run_id,
                unnest(?::VARCHAR[]) AS job_id, unnest(?::VARCHAR[]) AS listing_hash,
                unnest(?::BIGINT[]) AS committed_us, unnest(?::BIGINT[]) AS started_us
            """,
                [list(column) for column in zip(*rows, strict=True)],
            )
            db.sql("""
                SELECT source_id,run_id,listing_hash,committed_us,started_us FROM evidence
            """).write_parquet(str(self._files["bronze"]), compression="zstd")
            db.sql("""
                SELECT source_id::UUID AS source_id,run_id::UUID AS run_id,job_id::UUID AS job_id,
                    listing_hash,make_timestamptz(committed_us) AS committed_at,
                    make_timestamptz(started_us) AS started_at FROM evidence
            """).write_parquet(str(self._files["silver"]), compression="zstd")
            db.read_parquet(str(self._files["silver"])).create_view("observations")
            db.sql("""
                SELECT (committed_at AT TIME ZONE 'UTC')::DATE AS utc_day,
                       count(*) AS receipts,count(distinct (source_id,listing_hash)) AS listings,
                       count(distinct job_id) AS jobs,count(distinct source_id) AS sources,
                       max(epoch_us(committed_at)) AS watermark_us
                FROM observations GROUP BY utc_day
            """).write_parquet(str(self._files["gold"]), compression="zstd")
        stats = _validate(self._files, rows, day)
        self._checksums = {name: _digest(path) for name, path in self._files.items()}
        self._metadata = json.dumps(
            dict(
                schema=2,
                provider="lever",
                day=day.isoformat(),
                sha256=self._checksums,
                **stats,
            ),
            sort_keys=True,
        )
        temp = root / "pending.json"
        temp.write_text(self._metadata, encoding="utf-8")
        temp.replace(self._manifest)

    def replay(self) -> dict[str, int]:
        try:
            if self._manifest.read_text(encoding="utf-8") != self._metadata or any(
                _digest(path) != self._checksums[name]
                for name, path in self._files.items()
            ):
                raise ValueError("Fixture archive integrity failure")
            return _validate(self._files, _snapshot(self._engine, self._day), self._day)
        except Exception:
            self._manifest.unlink(missing_ok=True)
            for path in self._files.values():
                path.unlink(missing_ok=True)
            raise


@contextmanager
def fixture_batch(
    engine: sa.Engine, day: date, *, enabled: bool = False
) -> Iterator[_FixtureBatch]:
    if enabled is not True:
        raise PermissionError("Fixture archive disabled")
    with TemporaryDirectory(prefix="careerops-") as directory:
        yield _FixtureBatch(engine, day, Path(directory))


def expire_fixture_exports(engine: sa.Engine, *, enabled: bool = False) -> int:
    """Retire expired grants and purge affected checkpoints in one transaction."""
    if enabled is not True:
        raise PermissionError("Fixture cleanup disabled")
    deadline = sources.c.fixture_export_until
    with engine.begin() as conn:
        return conn.execute(
            sources.update()
            .where(
                sources.c.kind == "lever",
                deadline.is_not(None),
                sa.or_(
                    deadline <= sa.func.statement_timestamp(),
                    ~sa.func.isfinite(deadline),
                ),
            )
            .values(fixture_export_until=None)
        ).rowcount
