"""Explicit vacancy claims and reversible duplicate hints on verified inputs."""

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

RULES = {
    "direct": {
        "direct employer",
        "employeur direct",
        "hiring for our own team",
        "recrutement pour notre équipe interne",
    },
    "esn": {"esn", "entreprise de services du numérique", "it consulting company"},
    "intermediary": {
        "recruitment agency",
        "cabinet de recrutement",
        "recruiting for our client",
        "recrutement pour notre client",
    },
}


@dataclass(frozen=True)
class ClientClaim:
    name: str
    evidence: str
    siren: str | None = None
    directory_id: UUID | None = None


_CLIENT = re.compile(r"(?i)(?:client(?: final)?|end client)\s*:\s*(.*)")
_PRIVATE = re.compile(
    r"(?i)\b(?:confidentiel(?:le)?|confidential|undisclosed|unnamed|unknown|inconnu|non communiqué|anonyme|anonymous|tbd|n/a)\b"
)


def _client(field: str) -> ClientClaim | None:
    match = _CLIENT.fullmatch(field)
    if not match:
        return None
    name = match[1].strip()
    identifier = re.search(r"(?i)\s+\(SIREN +([0-9]{9})\)$", name)
    if identifier:
        name = name[: identifier.start()].strip()
    if (
        not 2 <= len(name) <= 120
        or _PRIVATE.search(name)
        or "siren" in name.casefold()
        or not any(c.isalpha() for c in name)
        or not all(c.isalnum() or c in " .&'-’" for c in name)
    ):
        return None
    return ClientClaim(name, field, identifier[1] if identifier else None)


@dataclass(frozen=True)
class Assessment:
    category: str
    confidence: str
    evidence: tuple[str, ...]
    reason: str
    client: ClientClaim | None = None

    def conflict_reason(self, direct: bool | None) -> str | None:
        """Declarations can challenge a review but never establish direct hiring."""
        if self.reason == "conflicting_labels":
            return self.reason
        if direct is True:
            if self.reason == "client_disclosure":
                return self.reason
            if self.category in {"esn", "intermediary"}:
                return "direct_review_disputed"
        if direct is False and self.category == "direct":
            return "intermediary_review_disputed"
        return None


def classify(title: str) -> Assessment:
    """Use complete explicit title labels only. Never infer from board identity."""
    parts = [part.strip() for part in title.split("|")]
    matches = [
        (category, part)
        for part in parts
        for category, labels in RULES.items()
        if part.casefold() in labels
    ]
    evidence = tuple(part for _, part in matches)
    classes = {category for category, _ in matches}
    disclosures = [part for part in parts if _CLIENT.match(part)]
    if (
        len(disclosures) > 1
        or (disclosures and "direct" in classes)
        or len(classes) > 1
    ):
        return Assessment("unknown", "none", evidence, "conflicting_labels")
    client = _client(disclosures[0]) if disclosures else None
    if not classes:
        reason = "client_disclosure" if disclosures else "no_explicit_label"
        return Assessment("unknown", "none", (), reason, client)
    return Assessment(
        classes.pop(), "declared", evidence, "explicit_title_label", client
    )


@dataclass(frozen=True)
class Poster:
    company_id: UUID
    siren: str
    legal_name: str
    source_id: UUID
    board_url: str
    checked_at: datetime
    observed_at: datetime
    posting_url: str
    content_hash: str
    channel: str


@dataclass(frozen=True)
class Resolution:
    job_id: UUID
    posters: tuple[Poster, ...]
    relationship: Assessment
    reason: str
    title: str = ""
    location: str | None = None
    contract: str | None = None
    posted_at: datetime | None = None
    first_seen_at: datetime | None = None


@dataclass(frozen=True)
class DuplicateSuggestion:
    first: Resolution
    second: Resolution
    requisition: str
    reason: str = "same_poster_and_declared_requisition"


def _key(value: str | None) -> str:
    return " ".join((value or "").casefold().split())


_REFERENCE_LABEL = re.compile(r"(?i:requisition|référence)\b")
_REFERENCE_ID = re.compile(r"(?<![\w-])[A-Za-z0-9][A-Za-z0-9_-]{2,63}(?![\w-])")
_REFERENCE = re.compile(
    _REFERENCE_LABEL.pattern + r"\s*:\s*(" + _REFERENCE_ID.pattern + ")"
)


def title_identity(title: str) -> tuple[str | None, str] | None:
    """Preserve case-sensitive requisitions and require actual role text."""
    parts = [p.strip() for p in title.split("|")]
    refs = [p for p in parts if _REFERENCE_LABEL.match(p)]
    if len(refs) > 1 or classify(title).reason == "conflicting_labels":
        return None
    ref = None
    if refs:
        match = _REFERENCE.fullmatch(refs[0])
        if not match or not re.search("[0-9]", match[1]):
            return None
        ref = match[1]
    rest = [p for p in parts if p not in refs]
    if not any(
        any(c.isalpha() for c in p)
        and not _CLIENT.match(p)
        and not any(p.casefold() in labels for labels in RULES.values())
        for p in rest
    ):
        return None
    return ref, "|".join(_key(p) for p in rest)


def duplicate_suggestions(page: dict[UUID, Resolution]) -> list[DuplicateSuggestion]:
    """Match a complete cohort of verified posters. Never merge job records."""
    if any(len({p.company_id for p in job.posters}) > 1 for job in page.values()):
        return []
    groups: dict[tuple[UUID, str], list[tuple[Resolution, str]]] = defaultdict(list)
    ambiguous = set()
    for job in page.values():
        if not job.posters:
            continue
        identity = title_identity(job.title)
        if (
            identity is None
            or identity[0] is None
            or job.relationship.reason == "conflicting_labels"
        ):
            # An ambiguous third listing cannot turn a group into a unique pair.
            for field in job.title.split("|"):
                field = field.strip()
                if label := _REFERENCE_LABEL.match(field):
                    # A qualifier or second ID can veto a candidate, but
                    # only a complete single reference can create one.
                    for token in _REFERENCE_ID.finditer(field, label.end()):
                        ambiguous.add((job.posters[0].company_id, token[0]))
            continue
        ref, role = identity
        groups[job.posters[0].company_id, ref].append((job, role))
    proposals = []
    for (owner, ref), pairs in sorted(groups.items()):
        if len(pairs) != 2 or (owner, ref) in ambiguous:
            continue
        (a, role_a), (b, role_b) = sorted(pairs, key=lambda pair: pair[0].job_id)
        if (
            a.job_id == b.job_id
            or role_a != role_b
            or _key(a.location) != _key(b.location)
            or _key(a.contract) != _key(b.contract)
        ):
            continue
        proposals.append(DuplicateSuggestion(a, b, ref))
    return proposals
