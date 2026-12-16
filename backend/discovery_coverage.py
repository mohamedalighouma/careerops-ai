"""Read-only company coverage in one PostgreSQL statement. No collection rights."""

from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa

from backend.careers import current_boards
from backend.collection.reservations import registered_sources
from backend.discovery import verified_domains
from backend.registration import RECHECK
from backend.schema import companies, scan_queue, source_registrations, sources


@dataclass(frozen=True)
class Coverage:
    observed_at: datetime
    active: int
    verified: int
    corroborated: int
    disputed: int
    registered: int
    expired: int
    eligible: int
    enabled: int


def discovery_coverage(conn: sa.Connection) -> Coverage:
    """Count companies, including rival claims from outside the registered population."""
    now = sa.func.statement_timestamp()
    domains = verified_domains().cte("verified")
    current = current_boards(sa.select(domains)).subquery()
    boards = sa.select(
        current,
        sa.func.count()
        .over(partition_by=(current.c.provider, current.c.tenant))
        .label("claims"),
    ).subquery()
    reg = source_registrations.c
    # Aggregate independently. Joining the domain and eligibility lists by
    # company makes PostgreSQL rescan the full decision history per employer.
    registered = boards.outerjoin(
        source_registrations,
        sa.and_(
            reg.company_id == boards.c.company_id,
            reg.career_at == boards.c.observed_at,
        ),
    )
    eligible = registered_sources(provider=None).cte("eligible")
    queued = eligible.join(sources, sources.c.id == eligible.c.source_id).outerjoin(
        scan_queue,
        sa.and_(
            scan_queue.c.source_id == eligible.c.source_id,
            scan_queue.c.provider == sources.c.kind,
            scan_queue.c.enabled.is_(True),
        ),
    )
    active = (
        sa.select(sa.func.count())
        .select_from(companies)
        .where(companies.c.active.is_(True))
        .scalar_subquery()
    )
    query = sa.select(
        now,
        active,
        sa.select(sa.func.count()).select_from(domains).scalar_subquery(),
        sa.func.count(boards.c.company_id),
        sa.func.count().filter(boards.c.claims > 1),
        sa.func.count(reg.source_id),
        sa.func.count(reg.source_id).filter(boards.c.domain_at <= now - RECHECK),
        sa.select(sa.func.count()).select_from(eligible).scalar_subquery(),
        sa.select(sa.func.count(scan_queue.c.source_id))
        .select_from(queued)
        .scalar_subquery(),
    ).select_from(registered)
    return Coverage(*conn.execute(query).one())
