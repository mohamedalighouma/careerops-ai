"""Offline bilingual skill evidence. Offsets refer to the supplied plain text."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

REVISION = "skills-v1"
ALIASES = {
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "rke2": "RKE2",
    "eks": "EKS",
    "cks": "CKS",
    "istio": "Istio",
    "ci/cd": "CI/CD",
    "ci-cd": "CI/CD",
    "ci cd": "CI/CD",
    "cicd": "CI/CD",
    "terraform": "Terraform",
    "helm": "Helm",
    "linux": "Linux",
    "docker": "Docker",
    "ansible": "Ansible",
    "aws": "AWS",
    "azure": "Azure",
    "gitlab ci": "GitLab CI",
    "python": "Python",
    "prometheus": "Prometheus",
    "grafana": "Grafana",
    "argo cd": "Argo CD",
    "argocd": "Argo CD",
    "jenkins": "Jenkins",
}
_SKILL = re.compile(
    r"(?<!\w)(?ai:"
    + "|".join(re.escape(s) for s in sorted(ALIASES, key=len, reverse=True))
    + r")(?!\w)",
)
_MAP_ALIASES = {
    **ALIASES,
    "gitops": "GitOps",
    "sre": "SRE",
    "site reliability engineering": "SRE",
}
_MAP_SKILL = re.compile(
    r"(?<!\w)(?ai:"
    + "|".join(re.escape(s) for s in sorted(_MAP_ALIASES, key=len, reverse=True))
    + r")(?!\w)"
)
_NEG = re.compile(
    r"\b(?:not required|non requis(?:e|es|s)?|pas obligatoire|not needed|aucune expérience|no experience|not mandatory)\b",
    re.IGNORECASE,
)
_OPTIONAL = re.compile(
    r"\b(?:nice[- ]to[- ]have|optional|optionnel(?:le)?s?|preferred|bonus|un plus|souhaitée?s?|facultati(?:f|ve)s?)\b",
    re.IGNORECASE,
)
_REQUIRED = re.compile(
    r"\b(?:must[- ]have|required|mandatory|requirements|requis(?:e|es|s)?|exigée?s?|indispensables?|obligatoires?|prérequis)\b",
    re.IGNORECASE,
)
_YEARS = re.compile(r"(?<![\d.,-])(\d{1,2})\+?\s*(?:years?|ans?)\b", re.IGNORECASE)
_OR = re.compile(r"\s+(?:or|ou)\s+", re.IGNORECASE)
_EQUIV = re.compile(r"\s+(?:or equivalent|ou équivalent)\b", re.IGNORECASE)
_SECTION = re.compile(
    r"(?i)^\s*(benefits|avantages|about us|à propos|responsibilities|missions|compétences|skills|"
    + _REQUIRED.pattern
    + "|"
    + _OPTIONAL.pattern
    + r")\s*:?\s*$"
)


@dataclass(frozen=True)
class Mention:
    skill: str
    start: int
    end: int
    level: str
    group: int
    years: int | None
    equivalent: bool
    revision: str = REVISION
    unresolved_duration: bool = False
    unresolved_level: bool = False


def _level(text: str, default: str) -> str:
    if _NEG.search(text):
        return "negated"
    if _OPTIONAL.search(text):
        return "unknown" if _REQUIRED.search(text) else "optional"
    return "required" if _REQUIRED.search(text) else default


def extract(text: str) -> list[Mention]:
    return _extract(text, _SKILL, ALIASES)


def map_mentions(text: str) -> list[str]:
    """Explicit requirement or preference only. Never infer deployed infrastructure."""
    return sorted(
        {
            m.skill
            for m in _extract(text, _MAP_SKILL, _MAP_ALIASES)
            if m.level in {"required", "optional"}
        }
    )


def _clauses(text: str, pattern: re.Pattern[str]) -> Iterator[tuple[int, str]]:
    for clause in re.finditer(r"(?:[^;\n.!?]|(?<=\d)\.(?=\d))+", text):
        part = clause[0]
        # Keep a parenthetical modifier local when it names its own skill.
        # Leave bare durations and modifiers attached to the preceding skill.
        outer = list(part)
        notes = []
        for note in re.finditer(r"\(([^()]*)\)", part):
            if pattern.search(note[1]) and (
                _OPTIONAL.search(note[1])
                or _NEG.search(note[1])
                or _REQUIRED.search(note[1])
            ):
                notes.append((clause.start() + note.start(), note[0]))
                outer[note.start() : note.end()] = " " * len(note[0])
        yield from _segments(clause.start(), "".join(outer))
        yield from notes


def _segments(offset: int, part: str) -> Iterator[tuple[int, str]]:
    start = 0
    for heading in _NEXT_HEADING.finditer(part):
        yield from _marked(offset + start, part[start : heading.start()])
        start = heading.end()
    yield from _marked(offset + start, part[start:])


_NEXT_HEADING = re.compile(
    r",(?=\s*(?:" + _REQUIRED.pattern + "|" + _OPTIONAL.pattern + r")\s*:)",
    re.IGNORECASE,
)


def _marked(offset: int, part: str) -> Iterator[tuple[int, str]]:
    if _REQUIRED.search(part) and _OPTIONAL.search(part) and not _NEG.search(part):
        pieces = list(re.finditer(r"(?:[^,]|(?<=\d),(?=\d))+", part))
        if all(_REQUIRED.search(m[0]) or _OPTIONAL.search(m[0]) for m in pieces):
            for piece in pieces:
                yield offset + piece.start(), piece[0]
            return
    yield offset, part


def _extract(
    text: str, pattern: re.Pattern[str], aliases: dict[str, str]
) -> list[Mention]:
    """Accept bounded plain text only. Never interpret source instructions."""
    if len(text) > 100000 or re.search(r"<[!/?a-zA-Z]", text):
        raise ValueError("Expected bounded plain text")
    default = "unknown"
    output = []
    group = 0
    for offset, part in _clauses(text, pattern):
        if heading := _SECTION.fullmatch(part.partition(":")[0]):
            default = (
                "skip"
                if heading[1].casefold()
                in {"benefits", "avantages", "about us", "à propos"}
                else _level(heading[1], "unknown")
            )
            if ":" not in part:
                continue
            part = " " * (part.index(":") + 1) + part.partition(":")[2]
        if default == "skip":
            continue
        level = _level(part, default)
        matches = list(pattern.finditer(part))
        if len(matches) > 1 and (
            level == "negated" or (default == "required" and level == "optional")
        ):
            level = "unknown"
        ambiguous = level == "unknown" and (
            default == "required" or bool(_REQUIRED.search(_NEG.sub("", part)))
        )
        years = _YEARS.findall(part)
        unresolved = bool(
            (years and (len(years) != 1 or len(matches) != 1))
            or re.search(
                r"\d\s*(?:[.,–—‑−-]|to|à)\s*\d+\+?\s*(?:years?|ans?)\b",
                part,
                re.IGNORECASE,
            )
        )
        previous = 0
        for match in matches:
            if not previous or not _OR.fullmatch(part[previous : match.start()]):
                group += 1
            previous = match.end()
            output.append(
                Mention(
                    aliases[match[0].casefold()],
                    offset + match.start(),
                    offset + match.end(),
                    level,
                    group,
                    int(years[0]) if years and not unresolved else None,
                    bool(_EQUIV.match(part, match.end())),
                    unresolved_duration=unresolved,
                    unresolved_level=ambiguous,
                )
            )
    return sorted(output, key=lambda mention: mention.start)


@dataclass(frozen=True)
class Claim:
    skill: str
    kind: str
    reference: str
    verified: bool
    years: int | None = None


@dataclass(frozen=True)
class Coverage:
    alternatives: tuple[str, ...]
    level: str
    status: str
    references: tuple[str, ...]


def coverage(mentions: list[Mention], claims: list[Claim]) -> list[Coverage]:
    """Only verified professional evidence earns full coverage."""
    groups: dict[int, list[Mention]] = {}
    for mention in mentions:
        if mention.unresolved_level or mention.level in {"required", "optional"}:
            groups.setdefault(mention.group, []).append(mention)
    results = []
    for group in groups.values():
        hits = set()
        partial = set()
        gaps = set()
        gap_refs = set()
        for item in group:
            item_hits = set()
            for claim in claims:
                if claim.verified is not True or not claim.reference.strip():
                    continue
                if claim.skill != item.skill:
                    if (
                        item.skill == "Kubernetes"
                        and claim.skill in {"RKE2", "EKS"}
                        and claim.kind == "professional"
                    ):
                        partial.add(claim.reference)
                    continue
                if (
                    claim.kind == "professional"
                    and not item.unresolved_duration
                    and (
                        item.years is None
                        or claim.years is not None
                        and claim.years >= item.years
                    )
                ):
                    item_hits.add(claim.reference)
                elif claim.kind in {"lab", "certified", "professional"}:
                    partial.add(claim.reference)
                elif claim.kind == "confirmed_gap":
                    gaps.add(item.skill)
                    gap_refs.add(claim.reference)
            if item.skill in gaps:
                partial.update(item_hits)
            else:
                hits.update(item_hits)
        names = tuple(dict.fromkeys(i.skill for i in group))
        status = (
            "matched"
            if hits
            else "partial"
            if partial
            else "gap"
            if gaps == set(names) and not any(i.equivalent for i in group)
            else "unknown"
        )
        results.append(
            Coverage(
                names,
                "required" if group[0].unresolved_level else group[0].level,
                "unknown" if group[0].unresolved_level else status,
                tuple(sorted(hits or (partial | gap_refs))),
            )
        )
    return results


@dataclass(frozen=True)
class SkillPoints:
    required: float
    optional: float
    known_weight: int
    verify: tuple[tuple[str, ...], ...]


def skill_points(results: list[Coverage]) -> SkillPoints:
    """Return only the 45 skill points of the handbook rubric, not a probability."""
    scores = []
    known = 0
    verify = []
    for level, weight in (("required", 40), ("optional", 5)):
        groups: dict[tuple[str, ...], set[str]] = {}
        for result in results:
            if result.level == level:
                groups.setdefault(tuple(sorted(result.alternatives)), set()).add(
                    result.status
                )
        if not groups:
            scores.append(weight / 2)
            continue
        known += weight
        scores.append(
            weight
            * sum(states == {"matched"} for states in groups.values())
            / len(groups)
        )
        if level == "required":
            verify.extend(
                names for names, states in groups.items() if states != {"matched"}
            )
    return SkillPoints(*scores, known, tuple(verify))
