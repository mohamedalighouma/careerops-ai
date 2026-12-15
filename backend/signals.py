"""Read-only, positive evidence from completed synthetic board scans."""

from datetime import datetime, timedelta
from typing import NamedTuple
from uuid import UUID

import sqlalchemy as sa

from backend.registration import RECHECK, ownership_evidence, policy_time
from backend.schema import job_sources, jobs, source_registrations, sources


class HiringSignal(NamedTuple):
    source_id: UUID
    board_url: str
    observed_at: datetime
    visible_postings: int


def fixture_signal(
    conn: sa.Connection, siren: str, now: datetime
) -> HiringSignal | None:
    """No result means insufficient evidence, including an empty board."""
    now = policy_time(now)
    cutoff = now - RECHECK
    board = ownership_evidence(siren).subquery()
    reg, source, post = source_registrations.c, sources.c, job_sources.c
    result = conn.execute(
        sa.select(
            source.id,
            board.c.board_url,
            source.last_success_at,
            sa.func.count(sa.distinct(post.job_id)),
        )
        .select_from(source_registrations)
        .join(
            board,
            sa.and_(
                reg.company_id == board.c.company_id,
                reg.career_at == board.c.observed_at,
            ),
        )
        .join(sources, source.id == reg.source_id)
        .join(job_sources, post.source_id == source.id)
        .join(jobs, jobs.c.id == post.job_id)
        .where(
            ~board.c.contested,
            board.c.domain_at > cutoff,
            board.c.owner_siren == siren,
            board.c.provider == "lever",
            source.kind == "lever",
            source.policy == "fixtures only",
            source.url == "https://api.lever.co/v0/postings/" + board.c.tenant,
            source.last_success_at >= reg.career_at,
            source.last_success_at > now - timedelta(days=1),
            source.last_success_at <= now,
            post.observed_at == source.last_success_at,
            post.closed_at.is_(None),
            post.missing_since.is_(None),
            sa.or_(jobs.c.company_id.is_(None), jobs.c.company_id == reg.company_id),
        )
        .group_by(source.id, board.c.board_url, source.last_success_at)
    ).one_or_none()
    return HiringSignal(*result) if result else None
