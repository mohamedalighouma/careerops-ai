"""Offline rubric over authorized, canonical fixture vacancies."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import islice
from math import log2

from backend.skills import Claim, Coverage, coverage, extract, skill_points

REVISION = "rubric-v1"
WEIGHTS = {
    "duties": 20,
    "location": 15,
    "employer": 10,
    "seniority_contract": 5,
    "freshness": 5,
}


@dataclass(frozen=True)
class Evidence:
    field: str
    value: float
    reference: str


@dataclass(frozen=True)
class Vacancy:
    key: str
    employer_id: str | None
    source_url: str
    text: str
    active: bool
    permitted: bool
    evidence: tuple[Evidence, ...] = ()


@dataclass(frozen=True)
class Component:
    field: str
    points: float
    weight: int
    known: bool
    reference: str | None


@dataclass(frozen=True)
class Decision:
    key: str
    lane: str
    conflicts: tuple[str, ...]
    verify: tuple[str, ...]
    components: tuple[Component, ...]
    skills: tuple[Coverage, ...]
    hard_evidence: tuple[Evidence, ...] = ()
    revision: str = REVISION

    @property
    def points(self) -> float:
        return sum(c.points for c in self.components)

    @property
    def known_weight(self) -> int:
        return sum(c.weight for c in self.components if c.known)


def evaluate(
    job: Vacancy, profile: list[Claim], hard: frozenset[str] = frozenset()
) -> Decision:
    """Inputs are reviewed compatibility values. A hard condition needs an explicit 1."""
    if (
        job.active is not True
        or job.permitted is not True
        or not job.source_url.strip()
    ):
        return Decision(job.key, "excluded", ("unavailable",), (), (), ())
    allowed = WEIGHTS.keys() | {"salary", "remote", "contract"}
    if not hard.issubset(allowed):
        raise ValueError("Unsupported hard constraint")
    facts = {}
    for item in job.evidence:
        if (
            item.field not in allowed
            or item.field in facts
            or not item.reference.strip()
            or not 0 <= item.value <= 1
        ):
            raise ValueError("Invalid or conflicting evidence")
        facts[item.field] = item
    conflicts = tuple(sorted(k for k in hard if k in facts and facts[k].value == 0))
    hard_evidence = tuple(facts[k] for k in sorted(hard) if k in facts)
    if conflicts:
        return Decision(job.key, "excluded", conflicts, (), (), (), hard_evidence)
    unresolved = sorted(k for k in hard if k not in facts or facts[k].value != 1)
    try:
        mentions = extract(job.text)
    except ValueError:
        return Decision(
            job.key, "excluded", ("unsupported source text",), (), (), (), hard_evidence
        )
    groups = coverage(mentions, profile)
    skills = skill_points(groups)
    components = [
        Component(level, points, weight, any(g.level == level for g in groups), None)
        for level, points, weight in (
            ("required", skills.required, 40),
            ("optional", skills.optional, 5),
        )
    ]
    for field, weight in WEIGHTS.items():
        fact = facts.get(field)
        components.append(
            Component(
                field,
                weight * (fact.value if fact else 0.5),
                weight,
                fact is not None,
                fact.reference if fact else None,
            )
        )
    known = sum(c.weight for c in components if c.known)
    checks = unresolved + [" or ".join(names) for names in skills.verify]
    if known < 60:
        checks.append("insufficient evidence")
    lane = "review" if checks else "primary"
    checks.extend(c.field for c in components if not c.known and c.field not in checks)
    return Decision(
        job.key,
        lane,
        (),
        tuple(checks),
        tuple(components),
        tuple(groups),
        hard_evidence,
    )


def fuse(*rankings: Iterable[str]) -> dict[str, float]:
    """Fuse up to 100 positions per channel. A duplicate votes only once per channel."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        seen = set()
        for rank, key in enumerate(islice(ranking, 100), 1):
            if key and key not in seen:
                scores[key] = scores.get(key, 0.0) + 1 / (60 + rank)
                seen.add(key)
    return scores


@dataclass(frozen=True)
class Match:
    decision: Decision
    source_url: str
    retrieval: float


@dataclass(frozen=True)
class Shortlist:
    primary: tuple[Match, ...]
    review: tuple[Match, ...]
    excluded: tuple[Decision, ...]
    deferred: tuple[Match, ...]


def shortlist(
    jobs: dict[str, Vacancy],
    profile: list[Claim],
    lexical: Iterable[str],
    semantic: Iterable[str] = (),
    *,
    hard: frozenset[str] = frozenset(),
    per_employer: int = 2,
) -> Shortlist:
    """Use rubric first, fusion for ties, then canonical ID for reproducibility."""
    if type(per_employer) is not int or not 1 <= per_employer <= 10:
        raise ValueError("Invalid diversity cap")
    matches = []
    excluded = []
    for key, score in fuse(lexical, semantic).items():
        job = jobs.get(key)
        if not job or job.key != key:
            continue
        decision = evaluate(job, profile, hard)
        if decision.lane == "excluded":
            if decision.conflicts != ("unavailable",):
                excluded.append(decision)
            continue
        matches.append(Match(decision, job.source_url, score))
    return select_matches(jobs, matches, excluded, per_employer=per_employer)


def select_matches(
    jobs: dict[str, Vacancy],
    matches: list[Match],
    excluded: list[Decision],
    *,
    per_employer: int = 2,
) -> Shortlist:
    """Apply the same ordering and diversity rule to pre-evaluated matches."""
    matches.sort(
        key=lambda hit: (-hit.decision.points, -hit.retrieval, hit.decision.key)
    )
    counts: Counter[str] = Counter()
    primary = []
    review = []
    deferred = []
    for hit in matches:
        employer = jobs[hit.decision.key].employer_id
        if hit.decision.lane == "review":
            review.append(hit)
        elif len(primary) >= 10 or (employer and counts[employer] >= per_employer):
            deferred.append(hit)
        else:
            primary.append(hit)
            if employer:
                counts[employer] += 1
    return Shortlist(tuple(primary), tuple(review), tuple(excluded), tuple(deferred))


@dataclass(frozen=True)
class Metrics:
    recall_at_50: float | None
    precision_at_10: float
    ndcg_at_10: float | None


def measure(ranking: Iterable[str], judgments: dict[str, int]) -> Metrics:
    """One fully judged query, canonical IDs, 0 to 3 grades. Any positive grade is relevant."""
    if not judgments or any(
        type(v) is not int or not 0 <= v <= 3 for v in judgments.values()
    ):
        raise ValueError("Expected relevance grades from zero to three")
    keys = list(islice(ranking, 50))
    if len(set(keys)) != len(keys) or any(key not in judgments for key in keys):
        raise ValueError("Expected distinct judged vacancies")
    grades = [judgments[key] for key in keys]
    positives = sum(v > 0 for v in judgments.values())

    def dcg(values: list[int]) -> float:
        return sum((2**v - 1) / log2(i + 2) for i, v in enumerate(values[:10]))

    ideal = dcg(sorted(judgments.values(), reverse=True))
    return Metrics(
        sum(v > 0 for v in grades) / positives if positives else None,
        sum(v > 0 for v in grades[:10]) / 10,
        dcg(grades) / ideal if ideal else None,
    )
