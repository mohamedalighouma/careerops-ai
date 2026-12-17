"""Read active synthetic alert candidates without promoting a publisher to employer."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite

import sqlalchemy as sa

from backend.collection import Posting
from backend.collection.digest import _DESTINATION
from backend.collection.digest_store import SOURCE, Eligible
from backend.collection.service import posting_digest
from backend.employers import Resolution, classify
from backend.schema import job_sources, jobs, sources


@dataclass(frozen=True)
class AlertCandidate:
    vacancy: Resolution
    publisher: str
    url: str
    observed_at: datetime
    channel: str = "gmail"


def alert_candidates(
    conn: sa.Connection,
    catalogue: Mapping[str, Eligible],
    publishers: frozenset[str],
    since: datetime,
    through: datetime,
) -> list[AlertCandidate]:
    """Read one bounded, trusted cohort. Require current eligibility at display time."""
    if (
        len(catalogue) > 500
        or since.utcoffset() is None
        or through.utcoffset() is None
        or since > through
    ):
        raise ValueError("Invalid fixture cohort or observation window")
    a, j, s = job_sources.c, jobs.c, sources.c
    rows = conn.execute(
        sa.select(a, j.title, j.location, j.first_seen_at)
        .select_from(job_sources.join(jobs).join(sources))
        .where(
            s.kind == "gmail",
            s.url == SOURCE,
            s.policy == "fixtures only",
            s.last_success_at >= a.observed_at,
            a.observed_at.between(since, through),
            a.url.in_(catalogue.keys()),
            a.closed_at.is_(None),
            a.missing_since.is_(None),
            a.missing_scans == 0,
            j.status.in_(("DISCOVERED", "ACTIVE", "UPDATED", "REOPENED")),
        )
        .order_by(a.observed_at.desc(), a.job_id)
        .limit(501)
    ).all()
    if len(rows) > 500:
        raise ValueError("Ambiguous fixture cohort")
    result = []
    for row in rows:
        role = catalogue[row.url]
        match = _DESTINATION.fullmatch(row.url)
        if (
            not match
            or match["url"] != row.url
            or match["publisher"] not in publishers
            or row.external_id != match["publisher"] + ":" + match["key"]
            or role.mirror_url is not None
            or role.title != row.title
            or role.city != row.location
            or posting_digest(
                Posting(row.external_id, row.title, row.url, None, None, None)
            )
            != row.content_hash
        ):
            continue
        vacancy = Resolution(
            row.job_id,
            (),
            classify(row.title),
            "unverified_poster",
            row.title,
            row.location,
            first_seen_at=row.first_seen_at,
        )
        result.append(
            AlertCandidate(vacancy, match["publisher"], row.url, row.observed_at)
        )
    return result


@dataclass(frozen=True)
class AlertCard:
    candidate: AlertCandidate
    montpellier_km: float


def radar_alerts(
    conn: sa.Connection,
    catalogue: Mapping[str, Eligible],
    publishers: frozenset[str],
    city_distances: Mapping[str, float],
    query: str,
    *,
    now: datetime,
    direct_only: bool = True,
    max_age: timedelta = timedelta(days=7),
) -> tuple[AlertCard, ...]:
    """Preview unverified alerts using trusted city distances and observation time."""
    if (
        type(direct_only) is not bool
        or now.utcoffset() != timedelta(0)
        or max_age <= timedelta(0)
        or not query.strip()
        or len(query) > 256
        or "\x00" in query
    ):
        raise ValueError("Invalid Radar alert filters")
    if direct_only:
        return ()
    terms = query.casefold().split()
    cards = []
    seen = set()
    for item in alert_candidates(conn, catalogue, publishers, now - max_age, now):
        job = item.vacancy
        km = city_distances.get(job.location) if job.location else None
        if (
            type(km) not in (float, int)
            or not isfinite(km)
            or not 0 <= km <= 30
            or job.job_id in seen
            or not all(term in job.title.casefold() for term in terms)
        ):
            continue
        cards.append(AlertCard(item, km))
        seen.add(job.job_id)
    return tuple(cards)
