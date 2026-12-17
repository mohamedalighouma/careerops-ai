"""Deterministic bilingual concept vectors. No trained model or real CV."""

from dataclasses import replace

import pytest

from backend.concepts import ConceptEncoder
from backend.ranking import Evidence, Vacancy, measure, shortlist
from backend.retrieval import retrieve
from backend.skills import Claim


class FixtureEncoder:
    def tokens(self, text: str) -> int:
        return len(text.split()) + 2

    def encode(self, text: str) -> tuple[float, ...]:
        assert self.tokens(text) <= 512
        assert text.startswith(("query: ", "passage: "))
        assert "withdrawn" not in text
        terms = text.casefold()
        return (
            float("kubernetes" in terms or "k8s" in terms),
            float("reliability" in terms or "fiabilité" in terms),
            float("sales" in terms or "vente" in terms),
            0.1 if "query: " not in terms else 0.0,
        )


def vacancy(key: str, text: str) -> Vacancy:
    return Vacancy(
        key,
        key,
        "https://example.invalid/" + key,
        text,
        True,
        True,
        (
            Evidence("duties", 1, "fixture-role"),
            Evidence("location", 1, "fixture-city"),
        ),
    )


@pytest.mark.parametrize(
    ("query", "translated"),
    [
        ("Kubernetes reliability", "Requis: K8s\nFiabilité K8s"),
        ("K8s fiabilité", "Required: Kubernetes\nKubernetes reliability"),
    ],
)
def test_bilingual_comparison(query: str, translated: str) -> None:
    jobs = {}
    grades = {}
    for i in range(120):
        key = f"{i:03}"
        if i < 6:
            title, grade = "Required: " + query, 3
        elif i < 12:
            title, grade = translated, 2
        else:
            title, grade = "Sales vente", 0
        jobs[key] = vacancy(key, title)
        grades[key] = grade
    result = retrieve(query, jobs, ConceptEncoder())
    semantic = tuple(hit.key for hit in result.semantic)
    for channel, keys in (
        ("lexical", result.lexical),
        ("concept", semantic),
        ("hybrid", result.hybrid),
    ):
        scores = measure(keys, grades)
        print(query, channel, scores)
        assert scores.recall_at_50 == (0.5 if channel == "lexical" else 1)
        assert scores.precision_at_10 == (0.6 if channel == "lexical" else 1)
    assert measure(result.hybrid, grades).ndcg_at_10 == 1
    profile = [Claim("Kubernetes", "professional", "fixture-cv", True)]
    ranked = shortlist(jobs, profile, result.lexical, semantic)
    assert len(ranked.primary) == 10
    assert len(ranked.deferred) == 2
    assert all(
        "fixture-cv" in hit.decision.skills[0].references for hit in ranked.primary
    )
    assert not shortlist(
        jobs, [replace(profile[0], verified=False)], result.hybrid
    ).primary


def test_exact_technical_terms_recover_concept_misses() -> None:
    jobs = {
        "ops": vacancy("ops", "Required: RKE2 and Istio"),
        "fr": vacancy("fr", "Fiabilité des plateformes"),
        "sales": vacancy("sales", "Reliability product sales"),
    }
    query = "RKE2 Istio reliability"
    grades = {"ops": 3, "fr": 2, "sales": 0}
    baseline = retrieve(query, jobs)
    result = retrieve(query, jobs, FixtureEncoder())
    semantic = tuple(hit.key for hit in result.semantic)
    assert baseline.hybrid == result.lexical == ("ops", "sales")
    assert semantic == ("fr", "sales")
    assert measure(semantic, grades).recall_at_50 == 0.5
    assert measure(result.hybrid, grades).recall_at_50 == 1
    # Agreement on a false positive can outrank either unique hit.
    assert result.hybrid[0] == "sales"
    assert (
        measure(result.hybrid, grades).ndcg_at_10
        < measure(result.lexical, grades).ndcg_at_10
    )
    jobs["sales"] = replace(jobs["sales"], permitted=False)
    ranked = shortlist(
        jobs,
        [Claim(s, "professional", "fixture", True) for s in ("RKE2", "Istio")],
        result.lexical,
        semantic,
    )
    assert [hit.decision.key for hit in ranked.primary] == ["ops"]
    assert [hit.decision.key for hit in ranked.review] == ["fr"]


def test_chunk_offsets_and_exclusion_before_encoding() -> None:
    text = "sales " * 800 + "K8s reliability\nK8s reliability"
    job = vacancy("a", text)
    jobs = {
        "a": job,
        "b": replace(vacancy("b", "withdrawn"), permitted=False),
        "c": replace(vacancy("c", "withdrawn"), active=False),
    }
    result = retrieve("K8s reliability", jobs, FixtureEncoder())
    (hit,) = result.semantic
    assert text[hit.start : hit.end] == "K8s reliability"
    assert result.lexical == result.hybrid == ("a",)
    with pytest.raises(ValueError):
        retrieve("K8s " * 511, jobs, FixtureEncoder())


def test_channel_bounds_ties_and_invalid_vectors() -> None:
    jobs = {str(i): vacancy(str(i), "Kubernetes") for i in reversed(range(105))}
    result = retrieve("Kubernetes", jobs, FixtureEncoder())
    assert result.hybrid == tuple(sorted(jobs)[:100])
    assert len(result.lexical) == len(result.semantic) == 100

    class Broken(FixtureEncoder):
        def encode(self, text: str) -> tuple[float, ...]:
            return (float("nan"),)

    with pytest.raises(ValueError):
        retrieve("Kubernetes", jobs, Broken())


def test_local_concepts_preserve_exact_boundaries_and_original_offsets():
    jobs = {
        "fr": vacancy("fr", "DevOps\nSupervision et déploiement"),
        "other": vacancy("other", "K8s1 networked / CI-CD2"),
        "unknown": vacancy("unknown", "Unrelated"),
    }
    enc = ConceptEncoder()
    hits = retrieve("monitoring deployment", jobs, enc)
    assert hits.lexical == ()
    (hit,) = hits.semantic
    assert hit.key == "fr"
    assert jobs[hit.key].text[hit.start : hit.end] == "Supervision et déploiement"
    assert not retrieve("Kubernetes network CI/CD", jobs, enc).semantic
    assert not retrieve("Unrelated", jobs, enc).semantic
    assert retrieve("Unrelated", jobs, enc).lexical == ("unknown",)
