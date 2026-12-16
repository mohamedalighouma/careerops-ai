"""Transactional fixture reservations. No network access or worker launch."""

import hashlib
from datetime import datetime, timedelta
from typing import NamedTuple
from uuid import UUID, uuid4

import sqlalchemy as sa

from backend.careers import current_boards
from backend.collection.planning import ScanBudget, allocate
from backend.discovery import verified_domains
from backend.registration import RECHECK, board_api, board_urls
from backend.schema import (
    career_checks,
    companies,
    ingestion_runs,
    scan_queue,
    scan_quotas,
    scan_reservations,
    source_registrations,
    sources,
)

# SmartRecruiters shares its attempt ceiling across list pages, details and retries.
PAGE_LIMITS = {
    "lever": 3,
    "greenhouse": 1,
    "ashby": 1,
    "recruitee": 1,
    "smartrecruiters": 50,
}
RETRIES = 1


def attempt_limit(provider: str) -> int:
    return PAGE_LIMITS[provider] * (1 + RETRIES)


class Lease(NamedTuple):
    source_id: UUID
    token: UUID


def registered_sources(
    source_id: UUID | sa.Select | None = None, *, provider: str | None = "lever"
) -> sa.Select:
    """Count all current claims before joining registrations, including rivals."""

    def matches(column: sa.Column) -> sa.ColumnElement:
        if source_id is None:
            return sa.true()
        if isinstance(source_id, sa.Select):
            return column.in_(source_id)
        return column == source_id

    domains = verified_domains()
    if source_id is not None:
        # Include every past claimant of this source's boards, even without
        # a registration. Choose their latest decisions only after that.
        history = career_checks.alias()
        links = source_registrations.alias()
        urls = (
            sa.select(history.c.board_url, history.c.provider, history.c.tenant)
            .join_from(links, history)
            .where(matches(links.c.source_id))
        )
        urls = (
            board_urls(urls.cte())
            if provider in (None, "greenhouse")
            else urls.with_only_columns(history.c.board_url)
        )
        candidates = (
            sa.select(career_checks.c.company_id)
            .where(career_checks.c.board_url.in_(urls))
            .correlate(None)
        )
        domains = domains.where(companies.c.id.in_(candidates))
    current = current_boards(domains).subquery()
    board = sa.select(
        current,
        sa.func.count()
        .over(partition_by=(current.c.provider, current.c.tenant))
        .label("claims"),
    ).subquery()
    reg = source_registrations.c
    now = sa.func.statement_timestamp()
    return (
        sa.select(reg.source_id)
        .select_from(source_registrations)
        .join(
            board,
            sa.and_(
                reg.company_id == board.c.company_id,
                reg.career_at == board.c.observed_at,
            ),
        )
        .join(companies, companies.c.id == reg.company_id)
        .join(sources, sources.c.id == reg.source_id)
        .where(
            matches(reg.source_id),
            board.c.claims == 1,
            board.c.owner_siren == companies.c.siren,
            board.c.provider == sources.c.kind,
            board.c.domain_at > now - RECHECK,
            board.c.observed_at <= now,
            sa.or_(
                *(
                    sa.and_(
                        sources.c.kind == kind,
                        sources.c.url == board_api(kind, board.c.tenant),
                    )
                    for kind in PAGE_LIMITS
                    if provider in (None, kind)
                ),
                sa.false(),
            ),
            sources.c.policy == "fixtures only",
        )
        .correlate(None)
    )


def provider_available(
    provider: str | sa.ColumnElement, now: sa.ColumnElement
) -> sa.ColumnElement:
    quotas = scan_quotas.c
    return sa.exists().where(
        quotas.provider == provider,
        ~quotas.suspended,
        sa.or_(quotas.retry_until.is_(None), quotas.retry_until <= now),
    )


def provider_ready(conn: sa.Connection, provider: str) -> bool:
    return bool(
        conn.scalar(sa.select(provider_available(provider, sa.func.clock_timestamp())))
    )


def defer_provider(conn: sa.Connection, provider: str, seconds: int | None) -> None:
    # Each update is serialized by the quota row. Never shorten another worker's delay.
    update = scan_quotas.update().where(scan_quotas.c.provider == provider)
    if seconds is None:
        update = update.values(suspended=True)
    else:
        update = update.values(
            retry_until=sa.func.greatest(
                scan_quotas.c.retry_until,
                sa.func.clock_timestamp() + timedelta(seconds=seconds),
            )
        )
    conn.execute(update)


def reserve(
    conn: sa.Connection,
    provider: str,
    *,
    slots: int,
    source_ids: frozenset[UUID] | None = None,
) -> list[Lease]:
    """Run inside a transaction. Reserve the full provider budget before dispatch."""
    if provider not in PAGE_LIMITS:
        return []
    q = scan_queue.c
    state = conn.execute(
        sa.select(scan_quotas)
        .where(scan_quotas.c.provider == provider)
        .with_for_update()
    ).one()
    budget = ScanBudget(
        state.requests, state.credits, slots, PAGE_LIMITS[provider], RETRIES, 1
    )
    if not budget.capacity or not provider_ready(conn, provider):
        return []
    now = conn.scalar(sa.select(sa.func.clock_timestamp()))
    due = sa.and_(
        q.provider == provider,
        q.enabled,
        q.due_at <= now,
        sa.or_(q.expires_at.is_(None), q.expires_at <= now),
    )
    if source_ids is not None:
        due = sa.and_(due, q.source_id.in_(source_ids))
    pending = sa.select(q.source_id).where(due).correlate(None).cte()
    verified = registered_sources(
        sa.select(pending.c.source_id), provider=provider
    ).cte()
    eligible = q.source_id.in_(sa.select(verified.c.source_id))
    # Bound and lock each priority separately in one statement so all tiers
    # share the same ownership snapshot.
    tiers = sa.values(sa.column("rank", sa.Integer), name="tiers").data(
        [(i,) for i in range(4)]
    )
    batch = (
        sa.select(q.source_id, q.due_at)
        .join_from(scan_queue, sources)
        .where(
            due,
            sources.c.kind == provider,
            sources.c.policy == "fixtures only",
            eligible,
            q.tier == tiers.c.rank,
        )
        .order_by(q.due_at, q.source_id)
        .limit(budget.capacity)
        .with_for_update(skip_locked=True)
        .correlate(tiers)
        .lateral()
    )
    selection = (
        sa.select(tiers.c.rank, batch.c.source_id)
        .select_from(tiers.join(batch, sa.true()))
        .order_by(tiers.c.rank, batch.c.due_at, batch.c.source_id)
    )
    rows: list[list[UUID]] = [[] for _ in range(4)]
    for tier, item in conn.execute(selection):
        rows[tier].append(item)
    counts, cursor = allocate(tuple(map(len, rows)), budget, state.cursor)
    leases = [
        Lease(i, uuid4())
        for group, n in zip(rows, counts, strict=True)
        for i in group[:n]
    ]
    if not leases:
        return []
    conn.execute(
        scan_queue.update()
        .where(q.source_id == sa.bindparam("target"))
        .values(token=sa.bindparam("fence"), expires_at=now + timedelta(minutes=5)),
        [{"target": item.source_id, "fence": item.token} for item in leases],
    )
    conn.execute(
        scan_reservations.insert(),
        [
            {
                "fingerprint": hashlib.sha256(item.token.bytes).digest(),
                "provider": provider,
                "source_id": item.source_id,
                "reserved_at": now,
                "reserved_requests": budget.attempts,
                "reserved_credits": budget.attempts * budget.credits_per_request,
            }
            for item in leases
        ],
    )
    attempts = len(leases) * budget.attempts
    conn.execute(
        scan_quotas.update()
        .where(scan_quotas.c.provider == provider)
        .values(
            requests=state.requests - attempts,
            credits=state.credits - attempts * budget.credits_per_request,
            cursor=cursor,
        )
    )
    return leases


def open_charge(lease: Lease) -> sa.ColumnElement:
    charges = scan_reservations.c
    return sa.and_(
        charges.fingerprint == hashlib.sha256(lease.token.bytes).digest(),
        charges.source_id == lease.source_id,
        charges.completed_at.is_(None),
    )


def complete(
    conn: sa.Connection, lease: Lease, next_due: datetime, *, run_id: UUID | None = None
) -> bool:
    """Advance only the current unexpired reservation, once."""
    if next_due.utcoffset() is None:
        raise ValueError("Timezone required")
    q = scan_queue.c
    charges = scan_reservations.c
    match = open_charge(lease)
    if run_id is not None:
        runs = ingestion_runs.c
        match = sa.and_(
            match,
            sa.exists().where(
                runs.id == run_id,
                runs.source_id == lease.source_id,
                runs.reserved_requests == charges.reserved_requests,
                runs.started_at >= charges.reserved_at,
                runs.finished_at.is_not(None),
            ),
        )
    provider = conn.scalar(
        scan_queue.update()
        .where(
            q.source_id == lease.source_id,
            q.token == lease.token,
            sa.exists().where(match, charges.provider == q.provider),
            q.provider
            == sa.select(sources.c.kind)
            .where(sources.c.id == lease.source_id)
            .scalar_subquery(),
            q.source_id.in_(registered_sources(lease.source_id, provider=None)),
            q.enabled,
            q.expires_at > sa.func.clock_timestamp(),
            next_due > sa.func.clock_timestamp(),
        )
        .values(token=None, expires_at=None, due_at=next_due)
        .returning(q.provider)
    )
    if provider is None:
        return False
    result = conn.execute(
        scan_reservations.update()
        .where(match)
        .values(completed_at=sa.func.clock_timestamp(), run_id=run_id)
    )
    if result.rowcount != 1:
        raise RuntimeError("Reservation completion lost")
    return True
