"""Bind reviewed synthetic CV claims to a specific document and skill mention."""

from dataclasses import dataclass
from hashlib import sha256

from backend.skills import Claim, extract


@dataclass(frozen=True)
class Review:
    revision: str
    start: int
    end: int
    skill: str
    kind: str
    approved: bool
    years: int | None = None


def reviewed_claims(text: str, reviews: tuple[Review, ...]) -> list[Claim]:
    """Accept trusted reviewer decisions only. Never infer experience from a mention."""
    if len(reviews) > 500:
        raise ValueError("Too many reviews")
    mentions = {
        (m.start, m.end, m.skill) for m in extract(text) if m.level != "negated"
    }
    revision = sha256(text.encode("utf-8")).hexdigest()
    result = []
    seen = set()
    for review in reviews:
        if review.approved is not True:
            continue
        coords = (review.start, review.end)
        if (
            review.revision != revision
            or type(review.start) is not int
            or type(review.end) is not int
            or (*coords, review.skill) not in mentions
            or coords in seen
            or review.kind not in {"professional", "lab", "certified", "confirmed_gap"}
            or (
                review.years is not None
                and (
                    review.kind != "professional"
                    or type(review.years) is not int
                    or not 0 <= review.years <= 99
                )
            )
        ):
            raise ValueError("Invalid or stale CV evidence")
        seen.add(coords)
        result.append(
            Claim(
                review.skill,
                review.kind,
                f"cv:{revision}:{review.start}-{review.end}",
                True,
                review.years,
            )
        )
    return result
