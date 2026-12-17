"""Exact cosine retrieval for small, authorized offline corpora."""

import re
from dataclasses import dataclass
from math import hypot, isfinite
from typing import Protocol

from backend.profile import Review, reviewed_claims
from backend.ranking import Shortlist, Vacancy, fuse, shortlist


class LocalEncoder(Protocol):
    """A reviewed local adapter must count special tokens and never truncate."""

    def tokens(self, text: str) -> int: ...
    def encode(self, text: str) -> tuple[float, ...]: ...


@dataclass(frozen=True)
class Passage:
    key: str
    start: int
    end: int
    similarity: float


@dataclass(frozen=True)
class Retrieval:
    lexical: tuple[str, ...]
    semantic: tuple[Passage, ...]

    @property
    def hybrid(self) -> tuple[str, ...]:
        scores = fuse(self.lexical, (hit.key for hit in self.semantic))
        return tuple(sorted(scores, key=lambda key: (-scores[key], key)))


def _unit(values: tuple[float, ...]) -> tuple[float, ...]:
    if not 1 <= len(values) <= 4096:
        raise ValueError("Invalid embedding size")
    norm = hypot(*values)
    if not isfinite(norm) or not norm:
        raise ValueError("Invalid embedding norm")
    return tuple(value / norm for value in values)


def _terms(text: str) -> set[str]:
    return set(re.findall(r"\w+(?:[/+-]\w+)*", text.casefold()))


def retrieve(
    query: str, jobs: dict[str, Vacancy], encoder: LocalEncoder | None = None
) -> Retrieval:
    """Keep the strongest section per job, with offsets into the original text."""
    if len(query) > 4096 or len(jobs) > 5000:
        raise ValueError("Invalid offline search scope")
    prompt = "query: " + query.strip()
    terms = _terms(query)
    if not terms or (encoder is not None and not 1 <= encoder.tokens(prompt) <= 512):
        raise ValueError("Invalid offline search scope")
    target = _unit(encoder.encode(prompt)) if encoder is not None else ()
    remaining = 20000
    lexical = {}
    semantic = []
    for key, job in jobs.items():
        if (
            not key
            or key != job.key
            or job.active is not True
            or job.permitted is not True
            or not job.source_url.strip()
            or len(job.text) > 100000
            or re.search(r"<[!/?a-zA-Z]", job.text)
        ):
            continue
        overlap = len(terms & _terms(job.text))
        if overlap:
            lexical[key] = overlap
        if encoder is None:
            continue
        best = None
        for section in re.finditer(r"[^\r\n]+", job.text):
            if not section[0].strip():
                continue
            pending = [section.span()]
            while pending:
                if remaining == 0:
                    raise ValueError("Passage budget exceeded")
                remaining -= 1
                start, end = pending.pop()
                text = "passage: " + job.text[start:end]
                size = encoder.tokens(text)
                if size > 512:
                    mid = (start + end) // 2
                    if start == mid:
                        raise ValueError("Cannot fit passage")
                    split = job.text.rfind(" ", (start + mid) // 2, mid + 1)
                    cut = split + 1 if start <= split < end - 1 else mid
                    pending.extend([(cut, end), (start, cut)])
                    continue
                if size < 1:
                    raise ValueError("Invalid token count")
                if not job.text[start:end].strip():
                    continue
                vector = _unit(encoder.encode(text))
                score = sum(a * b for a, b in zip(target, vector, strict=True))
                if score > 0 and (best is None or score > best.similarity):
                    best = Passage(key, start, end, score)
        if best:
            semantic.append(best)
    semantic.sort(key=lambda hit: (-hit.similarity, hit.key))
    return Retrieval(
        tuple(sorted(lexical, key=lambda k: (-lexical[k], k))[:100]),
        tuple(semantic[:100]),
    )


def match_profile(
    query: str,
    jobs: dict[str, Vacancy],
    cv_text: str,
    reviews: tuple[Review, ...],
    *,
    encoder: LocalEncoder | None = None,
    hard: frozenset[str] = frozenset(),
) -> Shortlist:
    """Rank the current approved corpus with revision-bound synthetic evidence."""
    profile = reviewed_claims(cv_text, reviews)
    hits = retrieve(query, jobs, encoder)
    return shortlist(
        jobs, profile, hits.lexical, (p.key for p in hits.semantic), hard=hard
    )
