"""Offline attribution for one ordered, prefiltered DevOps market cohort."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

import sqlalchemy as sa

from backend.schema import job_sources, jobs, sources


@dataclass(frozen=True)
class Sample:
    source: str
    attempts: int
    cost_cents: int | None
    # Active, relevant vacancies only. Unresolved identities receive no credit.
    job_ids: tuple[UUID | None, ...]


@dataclass
class Yield:
    attempts: int = 0
    cost_cents: int | None = 0
    new: int = 0
    repeats: int = 0
    unresolved: int = 0

    @property
    def per_100_requests(self) -> Decimal | None:
        return Decimal(100 * self.new) / self.attempts if self.attempts else None

    @property
    def per_euro(self) -> Decimal | None:
        return Decimal(100 * self.new) / self.cost_cents if self.cost_cents else None


def measure(
    samples: Iterable[Sample], baseline: Iterable[UUID] = ()
) -> dict[str, Yield]:
    """First confirmed observation wins. Include failed attempts and empty scans."""
    seen = set(baseline)
    totals: dict[str, Yield] = {}
    for sample in samples:
        if sample.attempts < 0 or (
            sample.cost_cents is not None and sample.cost_cents < 0
        ):
            raise ValueError("Negative effort")
        row = totals.setdefault(sample.source, Yield())
        row.attempts += sample.attempts
        if sample.cost_cents is None or row.cost_cents is None:
            row.cost_cents = None
        else:
            row.cost_cents += sample.cost_cents
        for job in sample.job_ids:
            if job is None:
                row.unresolved += 1
            elif job in seen:
                row.repeats += 1
            else:
                seen.add(job)
                row.new += 1
    return totals


def confirmed_links(aliases: Iterable[tuple[str, UUID]]) -> dict[str, UUID]:
    """Index the active cohort's verified destinations without following redirects."""
    unique: dict[str, UUID] = {}
    disputed: set[str] = set()
    for url, job in aliases:
        if not url.startswith("https://") or url in disputed:
            continue
        if unique.setdefault(url, job) != job:
            disputed.add(url)
            del unique[url]
    return unique


def snapshot_links(
    conn: sa.Connection,
    source_id: UUID,
    observed_at: datetime,
    eligible: set[UUID],
) -> dict[str, UUID]:
    """Resolve one approved SmartRecruiters fixture cohort at its exact scan time."""
    if observed_at.utcoffset() is None:
        raise ValueError("Timezone required")
    if not eligible:
        return {}
    a, s, j = job_sources.c, sources.c, jobs.c
    rows = conn.execute(
        sa.select(a.url, a.job_id)
        .select_from(job_sources.join(sources).join(jobs))
        .where(
            s.id == source_id,
            s.kind == "smartrecruiters",
            s.policy == "fixtures only",
            s.last_success_at == observed_at,
            a.observed_at == observed_at,
            a.closed_at.is_(None),
            a.missing_since.is_(None),
            a.missing_scans == 0,
            j.status.in_(("DISCOVERED", "ACTIVE", "UPDATED", "REOPENED")),
        )
    )
    # Detect conflicts across the board before applying the regional shortlist.
    links = confirmed_links((row.url, row.job_id) for row in rows)
    return {url: job for url, job in links.items() if job in eligible}
