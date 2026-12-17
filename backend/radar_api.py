"""Opt-in synthetic radar HTTP boundary. Never mounted on the health service."""

import hashlib
import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from uuid import UUID

import sqlalchemy as sa
from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.cohorts import Listing, compare, latest_unambiguous
from backend.collection.digest_store import Eligible
from backend.competition import Snapshot
from backend.competition import compare as crowding
from backend.digest_review import radar_alerts
from backend.radar import Card, Region, Review, StaleDigest, radar
from backend.skills import Claim


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=256, pattern=r"^[^\x00]+$")
    days: int = Field(ge=1, le=90)
    minimum_eur: int | None = Field(default=None, ge=1, le=99999999)
    region: Region = "montpellier"
    direct: bool
    record: bool = False
    selected_jobs: list[str] | None = Field(default=None, min_length=1, max_length=10)
    preview: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


def _card(card: Card) -> dict:
    decision = card.match.decision
    return {
        "id": decision.key,
        "title": card.title,
        "url": card.match.source_url,
        "company": card.poster.legal_name,
        "siren": card.poster.siren,
        "checked": card.poster.observed_at,
        "published": card.posted_at,
        "firstSeen": card.first_seen_at,
        "workplace": card.review.workplace if card.review else None,
        "distance": card.review.montpellier_km if card.review else None,
        "direct": card.review.direct if card.review else None,
        "conflict": card.employer_conflict,
        "terms": [
            {
                "kind": t.kind,
                "basis": t.basis,
                "period": t.period,
                "fixed": t.fixed,
                "lower": t.lower_cents,
                "upper": t.upper_cents,
                "payments": t.payments,
                "bonus": t.bonus_bps,
                "ceiling": t.bonus_ceiling,
                "evidence": card.title[slice(*t.span)],
                "version": t.version,
                "source": t.source,
                "observed": t.observed,
            }
            for t in card.terms
        ],
        "points": round(decision.points, 2),
        "known": decision.known_weight,
        "verify": decision.verify,
        "skills": [
            {"names": group.alternatives, "status": group.status, "level": group.level}
            for group in decision.skills
        ],
        "breakdown": [
            {
                "field": item.field,
                "conflict": card.employer_conflict,
                "points": round(item.points, 2),
                "weight": item.weight,
                "known": item.known,
            }
            for item in decision.components
        ],
    }


def create_fixture_app(
    engine: sa.Engine,
    profile: list[Claim],
    reviews: dict[UUID, Review],
    subscription: UUID,
    catalogue: dict[str, Eligible],
    comparisons: tuple[Listing, ...] = (),
    history: tuple[Snapshot, ...] = (),
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "testserver", "radar-api"],
    )

    # Freeze this fixture snapshot so preview and receipt hash the same evidence.
    cutoff = datetime.now(UTC)
    reports = {}
    for market in {review.market for review in reviews.values() if review.market}:
        attempts = compare(list(comparisons), market, cutoff)
        vacancies = set(attempts[-1].examples)
        reports[market] = {
            "market": asdict(market),
            "attempts": [
                {
                    key: value
                    for key, value in asdict(report).items()
                    if key not in {"sources", "examples"}
                }
                for report in attempts
            ],
            "examples": [
                {
                    "id": row.vacancy,
                    "employer": row.employer,
                    "date": row.observed,
                    "low": row.term.lower_cents,
                    "high": row.term.upper_cents,
                }
                for row in latest_unambiguous(list(comparisons), cutoff)
                if row.vacancy in vacancies and row.term
            ],
        }

    bands = {}
    for review in reviews.values():
        counter = review.counter
        if counter and counter.published and counter.published <= cutoff:
            hours = int((cutoff - counter.published).total_seconds() // 3600)
            if hours in (24, 72, 168):
                result = crowding(counter, history, hours, cutoff)[-1]
                if result.reason == "invalid or stale counter":
                    continue
                bands[counter] = {
                    "hours": hours,
                    "low": counter.low,
                    "high": counter.high,
                    "expires": counter.published + timedelta(hours=hours + 1),
                    "measured": counter.measured,
                    "scope": asdict(counter.scope),
                    "result": asdict(result),
                }

    def render(card: Card) -> dict:
        item = _card(card)
        if card.review and card.review.market in reports:
            item["comparison"] = reports[card.review.market]
        if (
            card.review
            and card.review.counter in bands
            and card.review.workplace in ("france", "remote")
            and card.review.counter.scope.remote is (card.review.workplace == "remote")
            and (
                card.review.counter.area != "Montpellier"
                or (
                    card.review.montpellier_km is not None
                    and card.review.montpellier_km <= 30
                )
            )
            and card.review.counter.listing == card.poster.posting_url
            and card.review.counter.vacancy == card.match.decision.key
            and card.review.counter.employer == str(card.poster.company_id)
            and card.posted_at == card.review.counter.published
        ):
            band = bands[card.review.counter]
            if datetime.now(UTC) < band["expires"]:
                item["crowding"] = band
        return item

    @app.post("/api/radar")
    def results(
        search: Search, response: Response, x_fixture: str = Header(default="")
    ) -> dict:
        if x_fixture != "radar-v1":
            raise HTTPException(403, "Fixture client required")
        selection = search.selected_jobs
        if search.record != bool(selection) or (
            selection and len(set(selection)) != len(selection)
        ):
            raise HTTPException(422, "Select unique shortlist entries before recording")
        response.headers["Cache-Control"] = "no-store"
        try:
            with engine.begin() as conn:
                conn.execute(sa.text("SET LOCAL statement_timeout = '5s'"))
                now = datetime.now(UTC)
                digest = radar(
                    conn,
                    search.query,
                    profile,
                    reviews,
                    now=now,
                    max_age=timedelta(days=search.days),
                    region=search.region,
                    direct_only=search.direct,
                    minimum_eur=search.minimum_eur,
                    subscription=subscription if search.record else None,
                    selected_jobs=frozenset(selection) if selection else None,
                )
                alerts = radar_alerts(
                    conn,
                    catalogue,
                    frozenset({"feed"}),
                    {"Montpellier": 0},
                    search.query,
                    now=now,
                    direct_only=search.direct or search.region == "remote",
                    max_age=timedelta(days=search.days),
                )
                payload = {
                    "alerts": [
                        {
                            "id": str(a.candidate.vacancy.job_id),
                            "title": a.candidate.vacancy.title,
                            "url": a.candidate.url,
                            "publisher": a.candidate.publisher,
                            "observed": a.candidate.observed_at,
                        }
                        for a in alerts
                    ],
                    "primary": list(map(render, digest.primary)),
                    "deferred": list(map(render, digest.deferred)),
                    "review": list(map(render, digest.review)),
                    "recorded": len(digest.new) if search.record else None,
                }
                snapshot = json.dumps(
                    [
                        subscription,
                        search.query,
                        search.region,
                        search.days,
                        search.direct,
                        search.minimum_eur,
                        payload["primary"],
                    ],
                    sort_keys=True,
                    default=str,
                ).encode()
                token = hashlib.sha256(snapshot).hexdigest()
                if search.record and token != search.preview:
                    raise HTTPException(409, "Refresh shortlist before recording")
                payload["preview"] = token
        except StaleDigest:
            raise HTTPException(409, "Refresh shortlist before recording") from None
        except sa.exc.SQLAlchemyError:
            raise HTTPException(503, "Fixture search unavailable") from None
        return payload

    return app
