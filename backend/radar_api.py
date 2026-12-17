"""Opt-in synthetic radar HTTP boundary. Never mounted on the health service."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

import sqlalchemy as sa
from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.collection.digest_store import Eligible
from backend.digest_review import radar_alerts
from backend.radar import Card, Review, StaleDigest, radar
from backend.skills import Claim


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=256, pattern=r"^[^\x00]+$")
    days: int = Field(ge=1, le=90)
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
        "distance": card.review.montpellier_km if card.review else None,
        "direct": card.review.direct if card.review else None,
        "conflict": card.employer_conflict,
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
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "testserver", "radar-api"],
    )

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
                    direct_only=search.direct,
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
                    direct_only=search.direct,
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
                    "primary": list(map(_card, digest.primary)),
                    "review": list(map(_card, digest.review)),
                    "recorded": len(digest.new) if search.record else None,
                }
                snapshot = json.dumps(
                    [
                        subscription,
                        search.query,
                        search.days,
                        search.direct,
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
