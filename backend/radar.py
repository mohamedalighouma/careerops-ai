"""Offline Montpellier review. No external delivery or profile persistence."""

from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from math import isfinite
from typing import Literal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.cohorts import Market
from backend.competition import Snapshot
from backend.employers import Poster, resolve_shortlist
from backend.lexical import iter_hits
from backend.pay import EuroTerm, annual_floor, extract_euros
from backend.ranking import Evidence, Match, Vacancy, evaluate, select_matches
from backend.schema import (
    companies,
    digest_receipts,
    establishments,
    ingestion_runs,
    sources,
)
from backend.skills import Claim

Region = Literal["montpellier", "france", "remote"]


class StaleDigest(Exception):
    """Selection changed during review."""


@dataclass(frozen=True)
class Review:
    """Trusted fixture assessment of a specific posting version."""

    source_id: UUID
    company_id: UUID
    career_at: datetime
    content_hash: str
    reference: str
    montpellier_km: float | None
    direct: bool | None
    market: Market | None = None
    counter: Snapshot | None = None
    workplace: Literal["france", "remote", "outside"] | None = None

    def __post_init__(self) -> None:
        distance = self.montpellier_km
        if (
            self.workplace not in (None, "france", "remote", "outside")
            or not self.reference.strip()
            or not self.content_hash.strip()
            or (
                distance is not None
                and (
                    type(distance) not in (int, float)
                    or not isfinite(distance)
                    or distance < 0
                )
            )
            or (self.direct is not None and type(self.direct) is not bool)
        ):
            raise ValueError("Invalid reviewed evidence")


@dataclass(frozen=True)
class Card:
    match: Match
    title: str
    poster: Poster
    posted_at: datetime | None
    first_seen_at: datetime
    review: Review | None
    employer_conflict: str | None
    terms: tuple[EuroTerm, ...]


@dataclass(frozen=True)
class Digest:
    primary: tuple[Card, ...]
    review: tuple[Card, ...]
    new: tuple[UUID, ...]
    deferred: tuple[Card, ...]


def radar(
    conn: sa.Connection,
    query: str,
    profile: list[Claim],
    reviews: dict[UUID, Review],
    *,
    now: datetime,
    max_age: timedelta = timedelta(days=7),
    direct_only: bool = True,
    region: Region = "montpellier",
    minimum_eur: int | None = None,
    subscription: UUID | None = None,
    selected_jobs: frozenset[str] | None = None,
) -> Digest:
    """Preview by default. A subscription records only newly shortlisted canonical IDs."""
    if (
        now.utcoffset() != timedelta(0)
        or max_age <= timedelta(0)
        or region not in ("montpellier", "france", "remote")
        or type(direct_only) is not bool
    ):
        raise ValueError("Expected UTC and positive freshness interval")
    resolutions = {}
    records = {}
    vacancies = {}
    matches = []
    counts = {"primary": 0, "review": 0}
    hard = {"location", "freshness"}
    if minimum_eur is not None:
        hard.add("salary")
    if direct_only:
        hard.add("employer")
    with closing(iter_hits(conn, query)) as hits:
        for hit in hits:
            job = hit.job
            poster = max(job.posters, key=lambda p: p.observed_at)
            if job.first_seen_at is None or poster.observed_at > now:
                continue
            review = reviews.get(job.job_id)
            if review and (
                review.source_id != poster.source_id
                or review.company_id != poster.company_id
                or review.career_at != poster.checked_at
                or review.content_hash != poster.content_hash
            ):
                review = None
            conflict = job.relationship.conflict_reason(
                review.direct if review else None
            )
            if conflict and review:
                review = replace(review, direct=None, market=None, counter=None)
            if direct_only and (not review or review.direct is not True):
                continue
            terms = tuple(
                extract_euros(
                    job.title, "euro-v1", poster.posting_url, poster.observed_at
                )
            )
            evidence = []
            if minimum_eur is not None:
                meets = annual_floor(terms, minimum_eur)
                if meets is not None:
                    evidence.append(
                        Evidence("salary", float(meets), poster.posting_url)
                    )
            if review:
                if review.workplace == "outside":
                    eligible = False
                elif region == "montpellier":
                    eligible = (
                        None
                        if review.montpellier_km is None
                        else review.montpellier_km <= 30
                    )
                elif review.workplace is None:
                    eligible = None
                else:
                    eligible = review.workplace == "remote" or (
                        region == "france" and review.workplace == "france"
                    )
                if eligible is not None:
                    evidence.append(
                        Evidence("location", float(eligible), review.reference)
                    )
            if review and review.direct is not None:
                evidence.append(
                    Evidence("employer", float(review.direct), review.reference)
                )
            if job.posted_at is not None and job.posted_at <= now:
                evidence.append(
                    Evidence(
                        "freshness",
                        float(now - job.posted_at <= max_age),
                        poster.posting_url,
                    )
                )
            key = str(job.job_id)
            vacancy = Vacancy(
                key,
                str(poster.company_id),
                poster.posting_url,
                job.title,
                True,
                True,
                tuple(evidence),
            )
            required = hard | {"employer"} if conflict else hard
            decision = evaluate(vacancy, profile, frozenset(required))
            lane = decision.lane
            if lane == "excluded" or counts[lane] >= 100:
                continue
            counts[lane] += 1
            matches.append(Match(decision, poster.posting_url, 1 / (60 + counts[lane])))
            vacancies[key] = vacancy
            resolutions[job.job_id] = job
            records[key] = (
                job.title,
                poster,
                job.posted_at,
                job.first_seen_at,
                review,
                conflict,
                terms,
            )
            if counts["primary"] == 100:
                break
    result = select_matches(vacancies, matches, [])

    def card(hit: Match) -> Card:
        return Card(hit, *records[hit.decision.key])

    primary = tuple(map(card, result.primary))
    selected = tuple(
        UUID(hit.decision.key)
        for lane in (result.primary, result.review, result.deferred)
        for hit in lane
    )

    def validate() -> None:
        current = resolve_shortlist(conn, selected)
        if any(current[key] != resolutions[key] for key in selected):
            raise StaleDigest

    new = []
    if selected_jobs is not None and (
        subscription is None
        or not selected_jobs
        or not selected_jobs.issubset(item.match.decision.key for item in primary)
    ):
        raise StaleDigest
    if subscription is not None and primary:
        ids = [
            UUID(item.match.decision.key)
            for item in primary
            if selected_jobs is None or item.match.decision.key in selected_jobs
        ]
        with conn.begin_nested():
            inserted = set(
                conn.scalars(
                    insert(digest_receipts)
                    .values(
                        [
                            {"subscription_id": subscription, "job_id": key}
                            for key in sorted(ids)
                        ]
                    )
                    .on_conflict_do_nothing()
                    .returning(digest_receipts.c.job_id)
                )
            )
            # INSERT can wait for a competing digest. Under READ COMMITTED,
            # recheck every selected job, including pre-existing receipts.
            source_ids = {
                poster.source_id
                for key in selected
                for poster in resolutions[key].posters
            }
            owner_ids = {
                poster.company_id
                for key in selected
                for poster in resolutions[key].posters
            }
            # Freeze importer-owned company and site evidence through commit.
            # NOWAIT also avoids waiting on importers that lock a source first.
            try:
                owners = set(
                    conn.scalars(
                        sa.select(companies.c.id)
                        .where(companies.c.id.in_(owner_ids))
                        .order_by(companies.c.id)
                        .with_for_update(read=True, nowait=True)
                    )
                )
                if owners != owner_ids:
                    raise StaleDigest
                source_ids.update(
                    conn.scalars(
                        sa.select(ingestion_runs.c.source_id)
                        .join_from(
                            establishments,
                            ingestion_runs,
                            establishments.c.registry_run_id == ingestion_runs.c.id,
                        )
                        .where(
                            establishments.c.company_id.in_(owners),
                            establishments.c.sirene_snapshot.is_not(None),
                        )
                    )
                )
                locked = set(
                    conn.scalars(
                        sa.select(sources.c.id)
                        .where(sources.c.id.in_(source_ids))
                        .order_by(sources.c.id)
                        .with_for_update(read=True, nowait=True)
                    )
                )
            except sa.exc.DBAPIError as exc:
                if getattr(exc.orig, "sqlstate", None) == "55P03":
                    raise StaleDigest from exc
                raise
            if locked != source_ids:
                raise StaleDigest
            validate()
        new = [key for key in ids if key in inserted]
    else:
        # Preview readers must not wait on a collector's source row lock.
        validate()
    return Digest(
        primary,
        tuple(map(card, result.review)),
        tuple(new),
        tuple(map(card, result.deferred)),
    )
