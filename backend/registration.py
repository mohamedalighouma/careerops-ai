"""Offline provenance only. Registration never authorizes collection."""

import re
from datetime import UTC, datetime, timedelta
from typing import NamedTuple
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.careers import BOARD, GREENHOUSE_ROOTS, board_provider, current_boards
from backend.discovery import current_domain, verified_domains
from backend.schema import career_checks, companies, source_registrations, sources

PROVIDERS = ("lever", "greenhouse", "ashby", "recruitee", "smartrecruiters")


def board_api(provider: str, tenant: str | sa.Column) -> str | sa.ColumnElement:
    if provider == "smartrecruiters":
        return "https://api.smartrecruiters.com/v1/companies/" + tenant + "/postings"
    if provider == "recruitee":
        return "https://" + tenant + ".recruitee.com/api/offers/"
    if provider == "lever":
        return "https://api.lever.co/v0/postings/" + tenant
    if provider == "ashby":
        return "https://api.ashbyhq.com/posting-api/job-board/" + tenant
    if provider == "greenhouse":
        return "https://boards-api.greenhouse.io/v1/boards/" + tenant + "/jobs"
    raise ValueError("Unsupported fixture provider")


RECHECK = timedelta(days=30)


def policy_time(now: datetime) -> datetime:
    if now.utcoffset() is None or now > datetime.now(UTC):
        raise ValueError("Invalid policy time")
    return now.astimezone(UTC)


def board_urls(target: sa.CTE) -> sa.CompoundSelect:
    return sa.union_all(
        sa.select(target.c.board_url),
        *(
            sa.select(prefix + target.c.tenant).where(target.c.provider == "greenhouse")
            for prefix in GREENHOUSE_ROOTS
        ),
    )


def ownership_evidence(siren: str) -> sa.Select:
    """Check rival claims even when the other company has no registration."""
    target = current_boards(current_domain(siren)).cte()
    urls = board_urls(target)
    candidates = sa.select(career_checks.c.company_id).where(
        career_checks.c.board_url.in_(urls),
        career_checks.c.reason == "corroborated",
    )
    rivals = current_boards(
        verified_domains().where(companies.c.id.in_(candidates))
    ).subquery()
    contested = (
        sa.select(rivals.c.company_id)
        .where(
            rivals.c.company_id != target.c.company_id,
            rivals.c.provider == target.c.provider,
            rivals.c.tenant == target.c.tenant,
        )
        .exists()
    )
    return sa.select(target, contested.label("contested"))


def register_fixture(engine: sa.Engine, siren: str, now: datetime) -> UUID:
    now = policy_time(now)
    cutoff = now - RECHECK
    with engine.begin() as conn:
        conn.execute(
            sa.select(companies.c.id)
            .where(companies.c.siren == siren)
            .with_for_update()
        ).first()
        board = conn.execute(ownership_evidence(siren)).one_or_none()
        if not board or not cutoff < board.domain_at <= board.observed_at <= now:
            raise ValueError("Fresh corroborated evidence required")
        if board.contested:
            raise ValueError("Conflicting source owner")
        match = BOARD.fullmatch(board.board_url or "")
        if (
            not match
            or (match["subdomain"] or match["tenant"]) != board.tenant
            or board.provider != board_provider(match)
            or board.owner_siren != siren
        ):
            raise ValueError("Inconsistent board evidence")
        url = board_api(board.provider, board.tenant)
        conn.execute(
            insert(sources)
            .values(url=url, kind=board.provider, policy="fixtures only")
            .on_conflict_do_nothing(index_elements=[sources.c.url])
        )
        source = conn.execute(
            sa.select(sources).where(sources.c.url == url).with_for_update()
        ).one()
        reg = source_registrations.c
        if source.kind != board.provider or source.policy != "fixtures only":
            raise ValueError("Incompatible fixture policy")
        if conn.scalar(
            sa.select(reg.company_id)
            .where(reg.source_id == source.id, reg.company_id != board.company_id)
            .limit(1)
        ):
            raise ValueError("Conflicting source owner")
        conn.execute(
            insert(source_registrations)
            .values(
                company_id=board.company_id,
                career_at=board.observed_at,
                source_id=source.id,
            )
            .on_conflict_do_nothing()
        )
        return source.id


class RevalidationKey(NamedTuple):
    domain_at: datetime
    siren: str


def due_for_revalidation(
    conn: sa.Connection, now: datetime, *, budget: int
) -> list[str]:
    """Return oldest due SIRENs for offline review. Superseded evidence is excluded."""
    return [key.siren for key in revalidation_page(conn, now, budget=budget)]


def revalidation_page(
    conn: sa.Connection,
    now: datetime,
    *,
    budget: int,
    after: RevalidationKey | None = None,
) -> list[RevalidationKey]:
    """Resume a fixed-time pass strictly after its last inspected key."""
    now = policy_time(now)
    cutoff = now - RECHECK
    if type(budget) is not int or not 1 <= budget <= 100:
        raise ValueError("Invalid revalidation budget")
    board = current_boards(verified_domains()).subquery()
    reg = source_registrations.c
    query = (
        sa.select(board.c.domain_at, companies.c.siren)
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
            board.c.domain_at <= cutoff,
            board.c.observed_at <= now,
            sources.c.kind == board.c.provider,
            board.c.provider.in_(PROVIDERS),
            sources.c.policy == "fixtures only",
        )
        .order_by(board.c.domain_at, companies.c.siren)
        .limit(budget)
    )
    if after is not None:
        if (
            not isinstance(after, RevalidationKey)
            or not isinstance(after.domain_at, datetime)
            or after.domain_at.utcoffset() is None
            or after.domain_at > cutoff
            or not isinstance(after.siren, str)
            or not re.fullmatch(r"[0-9]{9}", after.siren)
        ):
            raise ValueError("Invalid revalidation cursor")
        query = query.where(
            sa.tuple_(board.c.domain_at, companies.c.siren)
            > (after.domain_at, after.siren)
        )
    return [
        RevalidationKey(at.astimezone(UTC), siren) for at, siren in conn.execute(query)
    ]
