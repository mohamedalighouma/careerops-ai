"""Resolve committed fixture receipts and count distinct source listings."""

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from backend.schema import (
    fixture_observations,
    ingestion_runs,
    scan_queue,
    scan_reservations,
)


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


def reservation_usage(
    conn: sa.Connection, provider: str, start: datetime, end: datetime
) -> list[sa.Row]:
    """Group charges by current outcome for a half-open reservation window."""
    if (
        start.utcoffset() is None
        or end.utcoffset() is None
        or start.astimezone(UTC) >= end.astimezone(UTC)
    ):
        raise ValueError("Ordered timezone-aware bounds required")
    r, q, runs = scan_reservations.c, scan_queue.c, ingestion_runs.c
    active = sa.and_(
        q.provider == r.provider,
        q.expires_at > sa.func.statement_timestamp(),
        sa.func.sha256(sa.func.uuid_send(q.token)) == r.fingerprint,
    )
    state = sa.case(
        (r.completed_at.is_not(None), "completed"),
        (active, "pending"),
        else_="abandoned",
    ).label("outcome")
    return list(
        conn.execute(
            sa.select(
                state,
                sa.func.count().label("reservations"),
                sa.func.sum(r.reserved_requests).label("requests"),
                sa.func.sum(r.reserved_credits).label("credits"),
                sa.func.sum(runs.request_attempts).label("measured_attempts"),
                sa.func.count()
                .filter(runs.request_attempts.is_(None))
                .label("unmeasured"),
            )
            .select_from(
                scan_reservations.outerjoin(
                    scan_queue, q.source_id == r.source_id
                ).outerjoin(ingestion_runs, runs.id == r.run_id)
            )
            .where(r.provider == provider, r.reserved_at >= start, r.reserved_at < end)
            .group_by("outcome")
            .order_by("outcome")
        )
    )
