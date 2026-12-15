"""Resolve committed fixture receipts and count distinct source listings."""

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from backend.schema import fixture_observations, ingestion_runs


def capture_commits(engine: sa.Engine) -> int:
    """Resolve the original insert transaction in a separate transaction."""
    with engine.begin() as conn:
        if conn.scalar(sa.text("SHOW track_commit_timestamp")) != "on":
            raise RuntimeError("Commit timestamp tracking unavailable")
        result = conn.execute(
            sa.text("""
            UPDATE fixture_observations SET committed_at=pg_xact_commit_timestamp(xmin)
            WHERE committed_at IS NULL AND pg_xact_commit_timestamp(xmin) IS NOT NULL
        """)
        )
        return result.rowcount


def hourly_count(conn: sa.Connection, start: datetime) -> int:
    if start.utcoffset() is None:
        raise ValueError("Timezone required")
    start = start.astimezone(UTC)
    if start.minute or start.second or start.microsecond:
        raise ValueError("Expected UTC hour boundary")
    receipt = fixture_observations.c
    runs = ingestion_runs.c
    eligible = sa.and_(
        receipt.committed_at >= start, receipt.committed_at < start + timedelta(hours=1)
    )
    missing, count = conn.execute(
        sa.select(
            sa.func.count().filter(receipt.committed_at.is_(None)),
            sa.func.count(
                sa.distinct(sa.tuple_(runs.source_id, receipt.external_id))
            ).filter(eligible),
        )
        .select_from(fixture_observations.join(ingestion_runs))
        .where(runs.status == "succeeded")
    ).one()
    if missing:
        raise RuntimeError("Unresolved fixture commit timestamps")
    return count
