from dataclasses import replace
from hashlib import sha256

import pytest

from backend.profile import Review, reviewed_claims
from backend.ranking import Vacancy, evaluate

TEXT = "Expérience professionnelle : K8s"
APPROVAL = Review(
    sha256(TEXT.encode()).hexdigest(),
    TEXT.index("K8s"),
    len(TEXT),
    "Kubernetes",
    "professional",
    True,
    3,
)


def test_reviewed_evidence_flows_to_score_without_raw_text():
    job = Vacancy(
        "1", None, "https://demo.invalid/1", "Required: Kubernetes 3 years", True, True
    )
    profile = reviewed_claims(TEXT, (APPROVAL,))
    decision = evaluate(job, profile)
    assert decision.skills[0].status == "matched"
    assert profile[0].reference in repr(decision.skills)
    assert TEXT not in repr(decision)
    assert not reviewed_claims(TEXT, (replace(APPROVAL, approved=False),))
    assert evaluate(job, []).skills[0].status == "unknown"
    with pytest.raises(ValueError, match="stale"):
        reviewed_claims(TEXT + "!", (APPROVAL,))
    with pytest.raises(ValueError, match="stale"):
        reviewed_claims(TEXT, (APPROVAL, APPROVAL))


@pytest.mark.parametrize(
    "change",
    [{"start": 0}, {"skill": "Helm"}, {"kind": "lab"}, {"years": True}, {"years": -1}],
)
def test_bad_proof_rejected(change):
    with pytest.raises(ValueError, match="evidence"):
        reviewed_claims(TEXT, (replace(APPROVAL, **change),))


def test_bilingual_reviewed_match_requires_proof_and_current_permission():
    from backend.concepts import ConceptEncoder
    from backend.ranking import Evidence
    from backend.retrieval import match_profile

    role = Vacancy(
        "1",
        "demo",
        "https://demo.invalid/1",
        "Requis: Kubernetes 3 ans",
        True,
        True,
        (Evidence("duties", 1, "sample-role"),),
    )

    def rank(job, reviews):
        return match_profile("K8s", {"1": job}, TEXT, reviews, encoder=ConceptEncoder())

    (hit,) = rank(role, (APPROVAL,)).primary
    assert hit.decision.skills[0].status == "matched"
    assert hit.source_url == role.source_url
    assert rank(role, ()).review[0].decision.verify
    assert not rank(replace(role, permitted=False), (APPROVAL,)).primary
