"""Resolve committed fixture receipts and count distinct source listings."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import sqlalchemy as sa

from backend.collection.receipts import expected_digest
from backend.registration import PROVIDERS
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
        conn.execute(
            sa.text("""
            UPDATE ingestion_runs SET receipt_committed_at=pg_xact_commit_timestamp(xmin)
            WHERE receipt_digest IS NOT NULL AND receipt_committed_at IS NULL
              AND pg_xact_commit_timestamp(xmin) IS NOT NULL
        """)
        )
        result = conn.execute(
            sa.text("""
            UPDATE fixture_observations SET committed_at=pg_xact_commit_timestamp(xmin)
            WHERE committed_at IS NULL AND pg_xact_commit_timestamp(xmin) IS NOT NULL
        """)
        )
        return result.rowcount


def valid_commit() -> sa.ColumnElement:
    """Check a historical board run and its reservation independently of export rights."""
    r, runs = fixture_observations.c, ingestion_runs.c
    charge = scan_reservations.c
    return sa.and_(
        charge.provider.in_(PROVIDERS),
        runs.reserved_requests == charge.reserved_requests,
        charge.source_id == runs.source_id,
        charge.company_id.is_not(None),
        runs.scheduled_observed_at >= charge.career_at,
        # A historical fixture may describe a snapshot older than its lease.
        charge.reserved_at <= runs.started_at,
        runs.scheduled_observed_at <= runs.started_at,
        runs.started_at <= runs.finished_at,
        runs.finished_at <= charge.completed_at,
        charge.completed_at <= runs.receipt_committed_at,
        runs.receipt_committed_at == r.committed_at,
        r.committed_at <= sa.func.statement_timestamp(),
    )


def receipt_window(start: datetime, end: datetime) -> sa.ColumnElement:
    """Include both affected windows if a receipt moves away from its board commit."""
    receipt = fixture_observations.c.committed_at
    board = ingestion_runs.c.receipt_committed_at
    return sa.or_(
        sa.and_(
            receipt.is_(None),
            sa.or_(fixture_observations.c.run_id.is_not(None), board.is_(None)),
        ),
        sa.and_(receipt >= start, receipt < end),
        sa.and_(board >= start, board < end),
    )


def receipt_rows(start: datetime, end: datetime) -> sa.Select:
    """Retain scheduled runs even if their last receipt disappeared."""
    r, runs = fixture_observations.c, ingestion_runs.c
    expected = expected_digest()
    return (
        sa.select(
            runs.source_id,
            runs.id.label("run_id"),
            r.job_id,
            r.external_id,
            r.committed_at,
            runs.started_at,
            scan_reservations.c.provider,
            valid_commit().label("valid_commit"),
            (runs.receipt_digest == expected).label("identity_matches"),
            (
                sa.func.count(r.run_id).over(partition_by=runs.id) == runs.records_seen
            ).label("complete"),
        )
        .select_from(
            ingestion_runs.outerjoin(
                fixture_observations, r.run_id == runs.id
            ).outerjoin(scan_reservations, scan_reservations.c.run_id == runs.id)
        )
        .where(
            runs.status == "succeeded",
            sa.or_(
                r.run_id.is_not(None),
                sa.and_(runs.receipt_digest.is_not(None), runs.records_seen > 0),
            ),
            receipt_window(start, end),
        )
    )


def hourly_count(
    conn: sa.Connection, start: datetime, *, source_id: UUID | None = None
) -> int:
    """Count distinct postings globally or for one stable source identity."""
    if start.utcoffset() is None:
        raise ValueError("Timezone required")
    start = start.astimezone(UTC)
    if start.minute or start.second or start.microsecond:
        raise ValueError("Expected UTC hour boundary")
    query = receipt_rows(start, start + timedelta(hours=1))
    if source_id is not None:
        query = query.where(ingestion_runs.c.source_id == source_id)
    rows = query.subquery().c
    missing, invalid, incomplete, mismatched, count = conn.execute(
        sa.select(
            sa.func.count().filter(rows.committed_at.is_(None)),
            sa.func.count().filter(rows.valid_commit.is_not(True)),
            sa.func.count().filter(~rows.complete),
            sa.func.count().filter(rows.identity_matches.is_not(True)),
            sa.func.count(sa.distinct(sa.tuple_(rows.source_id, rows.external_id))),
        )
    ).one()
    if incomplete:
        raise RuntimeError("Inconsistent fixture receipt count")
    if missing:
        raise RuntimeError("Unresolved fixture commit timestamps")
    if invalid:
        raise RuntimeError("Invalid fixture commit evidence")
    if mismatched:
        raise RuntimeError("Unverified fixture receipt identity")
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
