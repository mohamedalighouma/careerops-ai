from dataclasses import replace
from math import log2

import pytest

from backend.ranking import Evidence, Vacancy, evaluate, fuse, measure, shortlist
from backend.skills import Claim, extract

PROFILE = [
    Claim(s, "professional", "fixture-cv", True)
    for s in ["Kubernetes", "Helm", "Linux"]
]
BASE = Vacancy(
    "a",
    "employer",
    "https://example.invalid/a",
    "Required: K8s, Helm, Linux; Optional: Argo CD",
    True,
    True,
    tuple(
        Evidence(k, 1, "fixture-" + k)
        for k in ["duties", "employer", "seniority_contract", "freshness"]
    ),
)


def test_handbook_example() -> None:
    job = replace(BASE, text=BASE.text.replace("Linux", "Linux, Terraform"))
    decision = evaluate(job, PROFILE)
    assert (decision.points, decision.known_weight) == (77.5, 85)
    assert decision.lane == "review"
    assert decision.verify == ("Terraform", "location")
    assert [c.points for c in decision.components] == [30, 0, 20, 7.5, 10, 5, 5]
    assert decision.skills[0].references == ("fixture-cv",)


def test_constraints_before_scoring() -> None:
    hard = frozenset({"remote", "salary"})
    conflict = Evidence("remote", 0, "onsite-clause")
    excluded = evaluate(
        replace(BASE, text="<script>", evidence=(conflict,)), PROFILE, hard
    )
    assert excluded.conflicts == ("remote",) and not excluded.components
    assert excluded.hard_evidence == (conflict,)
    missing = evaluate(BASE, PROFILE, hard)
    assert missing.lane == "review" and "salary" in missing.verify
    confirmed = replace(
        BASE,
        evidence=BASE.evidence
        + (Evidence("remote", 1, "mode"), Evidence("salary", 1, "band")),
    )
    assert evaluate(confirmed, PROFILE, hard).lane == "primary"
    assert evaluate(confirmed, PROFILE, hard).points == missing.points


def test_low_evidence_and_boundary() -> None:
    empty = replace(BASE, evidence=(), text="")
    decision = evaluate(empty, PROFILE)
    assert (decision.points, decision.known_weight, decision.lane) == (50, 0, "review")
    boundary = evaluate(
        replace(empty, text="Required: K8s", evidence=(Evidence("duties", 1, "ref"),)),
        PROFILE,
    )
    assert boundary.known_weight == 60 and boundary.lane == "primary"


@pytest.mark.parametrize(
    "evidence",
    [
        (Evidence("location", 2, "x"),),
        (Evidence("location", float("nan"), "x"),),
        (Evidence("location", 1, " "),),
        BASE.evidence * 2,
    ],
)
def test_bad_evidence(evidence: tuple[Evidence, ...]) -> None:
    with pytest.raises(ValueError):
        evaluate(replace(BASE, evidence=evidence), PROFILE)


def test_fusion_and_cap() -> None:
    assert fuse(["a", "a", "b"], ["b"]) == {"a": 1 / 61, "b": 1 / 63 + 1 / 61}
    assert len(fuse(str(i) for i in range(120))) == 100
    jobs = {
        str(i): replace(BASE, key=str(i), employer_id="same" if i < 4 else str(i))
        for i in range(14)
    }
    result = shortlist(jobs, PROFILE, jobs, ["3", "3", "0"])
    keys = [m.decision.key for m in result.primary]
    assert keys[:2] == ["0", "3"]
    assert len(set(keys)) == 10
    assert len(result.deferred) == 4
    assert all(m.source_url == BASE.source_url for m in result.primary)


def test_no_padding_and_no_withdrawn_hits() -> None:
    jobs = {
        "a": BASE,
        "b": replace(BASE, key="b", active=False),
        "c": replace(BASE, key="c", permitted=False),
        "d": replace(BASE, key="d", text="Required: Python"),
        "e": replace(BASE, key="e", evidence=(Evidence("contract", 0, "fixture"),)),
    }
    result = shortlist(jobs, PROFILE, jobs, ["b", "c", "unknown"])
    assert [r.decision.key for r in result.primary] == ["a"]
    assert [(r.decision.key, r.decision.points) for r in result.review] == [
        ("e", 67.5),
        ("d", 50),
    ]
    assert not result.excluded
    assert [
        r.key
        for r in shortlist(jobs, PROFILE, jobs, hard=frozenset({"contract"})).excluded
    ] == ["e"]


def test_retrieval_cutoffs_and_short_lists() -> None:
    grades = {str(i): int(i in {0, 9, 10, 49, 50}) for i in range(51)}
    scores = measure(grades, grades)
    assert scores.recall_at_50 == 0.8 and scores.precision_at_10 == 0.2
    assert measure(["a"], {"a": 3}).precision_at_10 == 0.1
    assert measure(["a"], {"a": 3}).ndcg_at_10 == 1
    assert measure(["a", "b"], {"a": 1, "b": 3}).ndcg_at_10 == pytest.approx(
        (1 + 7 / log2(3)) / (7 + 1 / log2(3))
    )
    empty = measure([], {"a": 0})
    assert empty.ndcg_at_10 is None and empty.recall_at_50 is None


def test_reject_biased_judgments() -> None:
    for keys, grades in [(["a", "a"], {"a": 1}), (["b"], {"a": 1}), (["a"], {"a": 4})]:
        with pytest.raises(ValueError):
            measure(keys, grades)


def test_bad_markup_cannot_abort_other_results() -> None:
    unsafe = replace(BASE, key="b", text="<b>Required: K8s</b>")
    result = shortlist({"a": BASE, "b": unsafe}, PROFILE, ["b", "a"])
    assert [r.decision.key for r in result.primary] == ["a"]
    assert result.excluded[0].conflicts == ("unsupported source text",)


@pytest.mark.parametrize(
    "text",
    [
        "Required: Kubernetes; 3 years Docker and Python required",
        "Requis : Kubernetes ; 3 ans de Docker et Python obligatoires",
    ],
)
def test_ambiguous_duration_preserves_mandatory_checks(text: str) -> None:
    job = replace(BASE, text=text, evidence=BASE.evidence[:1])
    for claims in (
        PROFILE[:1],
        PROFILE
        + [Claim(s, "professional", "fixture", True, 4) for s in ("Docker", "Python")],
    ):
        result = shortlist({"a": job}, claims, ["a"])
        assert not result.primary
        decision = result.review[0].decision
        assert {"Docker", "Python"} <= set(decision.verify)
        assert decision.points == pytest.approx(53.33, abs=0.01)


@pytest.mark.parametrize(
    "clause",
    [
        "Docker mandatory, Python optional",
        "Docker obligatoire, Python souhaité",
        "Docker mandatory and Python optional",
    ],
)
def test_mixed_markers_cannot_hide_mandatory_skill(clause: str) -> None:
    job = replace(BASE, text=f"Required: Kubernetes; {clause}; Optional: Helm")
    result = shortlist({"a": job}, PROFILE, ["a"])
    assert not result.primary
    assert "Docker" in result.review[0].decision.verify
    if "," in clause:
        assert "Python" not in result.review[0].decision.verify


@pytest.mark.parametrize(
    "duration", ["3-5 years", "3 – 5 ans", "3 to 5 years", "3 à 5 ans"]
)
def test_range_requires_verification(duration: str) -> None:
    job = replace(BASE, text=f"Required: {duration} Kubernetes")
    for years in (None, 1, 5):
        result = evaluate(job, [replace(PROFILE[0], years=years)])
        assert result.lane == "review" and "Kubernetes" in result.verify


@pytest.mark.parametrize(
    "text",
    [
        "Required: Kubernetes (Docker optional)",
        "Required:\nKubernetes (Docker optional)",
        "Requis : Kubernetes (Docker facultatif)",
        "Requis :\nKubernetes (Docker facultatif)",
        "Required: Kubernetes (Docker not required)",
    ],
)
def test_local_preference_preserves_section_requirement(text: str) -> None:
    job = replace(
        BASE, text=text, evidence=BASE.evidence + (Evidence("location", 1, "fixture"),)
    )
    decision = shortlist({"a": job}, [], ["a"]).review[0].decision
    assert decision.lane == "review"
    assert "Kubernetes" in decision.verify and "Docker" not in decision.verify
    assert evaluate(job, PROFILE).lane == "primary"


@pytest.mark.parametrize(
    "text",
    [
        "Required: Kubernetes, Docker, Optional: Python",
        "Requis : Kubernetes, Docker, Facultatif : Python",
        "Requis : Kubernetes, Docker, Optionnel : Python",
    ],
)
def test_heading_after_list_is_local(text: str) -> None:
    job = replace(
        BASE, text=text, evidence=BASE.evidence + (Evidence("location", 1, "fixture"),)
    )
    result = shortlist({"a": job}, [], ["a"])
    assert not result.primary
    decision = result.review[0].decision
    assert decision.verify == ("Kubernetes", "Docker")
    assert decision.points == 55


@pytest.mark.parametrize(
    "heading,note,tail,years,expected",
    [
        ("", "Docker optional", "is required", None, "review"),
        ("", "Docker facultatif", "est obligatoire", None, "review"),
        ("Required: ", "Docker optional", "with 3 years of experience", 1, "review"),
        ("Requis : ", "Docker facultatif", "avec 3 ans d'expérience", 1, "review"),
        ("Required: ", "Docker optional", "or Helm", 1, "primary"),
        ("Requis : ", "Docker facultatif", "ou Helm", 1, "primary"),
    ],
)
def test_local_note_keeps_outer_clause(heading, note, tail, years, expected) -> None:
    profile = [] if years is None else [replace(PROFILE[0], years=years)]
    for suffix in (f"{tail} ({note})", f"({note}) {tail}"):
        text = f"{heading}Kubernetes {suffix}"
        mentions = extract(text)
        assert [m.start for m in mentions] == sorted(m.start for m in mentions)
        assert all(text[m.start : m.end] == m.skill for m in mentions)
        job = replace(
            BASE,
            text=text,
            evidence=BASE.evidence + (Evidence("location", 1, "fixture"),),
        )
        result = shortlist({"a": job}, profile, ["a"])
        decision = getattr(result, expected)[0].decision
        assert decision.points == (95 if expected == "primary" else 55)
        assert ("Kubernetes" in decision.verify) == (expected == "review")
