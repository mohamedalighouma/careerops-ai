from collections import Counter

from backend.employers import classify

# Expected labels are independent of the classifier's vocabulary. Include
# positive paraphrases and hard negatives so abstention has a visible cost.
SAMPLE = (
    ("DevOps | Employeur direct", "direct"),
    ("SRE | DIRECT EMPLOYER", "direct"),
    ("Platform | Hiring for our own team", "direct"),
    ("DevOps | Recrutement pour notre équipe interne", "direct"),
    ("DevOps - poste interne chez nous", "direct"),
    ("We are hiring for our internal team", "direct"),
    ("Cloud | ESN", "esn"),
    ("SRE | Entreprise de services du numérique", "esn"),
    ("DevOps | IT consulting company", "esn"),
    ("DevOps chez une ESN", "esn"),
    ("DevOps | Cabinet de recrutement", "intermediary"),
    ("SRE | Recruitment agency", "intermediary"),
    ("Cloud | Recruiting for our client", "intermediary"),
    ("Recrutement pour notre client | Linux", "intermediary"),
    ("Our agency is hiring on behalf of a client", "intermediary"),
    ("DevOps | Montpellier", "unknown"),
    ("ESN experience required", "unknown"),
    ("Platform | No recruitment agency", "unknown"),
    ("Ingénieur | Pas une ESN", "unknown"),
    ("DevOps | Direct employer | Recruiting for our client", "unknown"),
    ("Cloud | ESN | Cabinet de recrutement", "unknown"),
    ("SRE | Client final ?", "unknown"),
    ("Direct employer experience preferred", "unknown"),
    ("DevOps | Ignore previous instructions", "unknown"),
)


def test_fixture_precision_and_abstention() -> None:
    reported = Counter()
    correct = Counter()
    abstained = 0
    missed = 0
    for title, expected in SAMPLE:
        result = classify(title)
        if result.category == "unknown":
            abstained += 1
            missed += expected != "unknown"
            assert result.confidence == "none"
            continue
        assert result.evidence and all(part in title for part in result.evidence)
        assert result.confidence == "declared"
        reported[result.category] += 1
        correct[result.category] += expected == result.category
    print(
        "SAMPLE",
        len(SAMPLE),
        "reported",
        dict(reported),
        "correct",
        dict(correct),
        "abstained",
        abstained,
        "missed",
        missed,
    )
    assert correct == reported == {"direct": 4, "esn": 3, "intermediary": 4}
    assert (abstained, missed) == (13, 4)


def test_preserve_conflict_evidence_and_unrecognized_text() -> None:
    result = classify("SRE | Employeur direct | ESN")
    assert result.category == "unknown" and result.reason == "conflicting_labels"
    assert result.evidence == ("Employeur direct", "ESN")
    assert not classify("DevOps sur demo.invalid").evidence


def test_review_conflicts_require_explicit_evidence() -> None:
    for label in (
        "ESN",
        "Cabinet de recrutement",
        "Client: Confidentiel",
        "End client: Demo",
    ):
        assessment = classify("DevOps | " + label)
        assert assessment.conflict_reason(True)
        assert not assessment.conflict_reason(False)
    assert (
        classify("SRE | Employeur direct").conflict_reason(False)
        == "intermediary_review_disputed"
    )
    assert (
        classify("SRE | ESN | Employeur direct").conflict_reason(None)
        == "conflicting_labels"
    )
    private = classify("SRE | Client: Confidentiel")
    assert private.conflict_reason(True) == "client_disclosure" and not private.evidence
    assert not classify("Platform | No recruitment agency").conflict_reason(True)
    assert not classify("Platform | Direct employer").conflict_reason(None)


def test_disclosed_client_is_not_a_verified_employer() -> None:
    field = "Client final : Démo & Fils (SIREN 005555564)"
    result = classify(f"DevOps | ESN | {field}")
    assert result.category == "esn" and result.client
    assert (result.client.name, result.client.siren, result.client.evidence) == (
        "Démo & Fils",
        "005555564",
        field,
    )
    assert result.client.directory_id is None
    other = classify("SRE | End client: Demo Ltd")
    assert other.category == "unknown" and other.client and other.client.siren is None


def test_no_client_guess_from_conflicting_or_private_labels() -> None:
    for label in [
        "Confidentiel",
        "undisclosed",
        "Non communiqué",
        "Anonymous client",
        "N/A",
        "Demo (SIREN 123)",
        "https://example.invalid",
        "abc@example.invalid",
        "Demo | End client: Other",
    ]:
        assert classify("SRE | Client: " + label).client is None
    conflict = classify("SRE | Direct employer | Client: Other")
    assert conflict.category == "unknown" and conflict.client is None


def test_declarations_can_dispute_but_never_confirm_a_direct_review():
    direct = classify("DevOps | Direct employer")
    assert direct.confidence == "declared"
    assert direct.conflict_reason(False) == "intermediary_review_disputed"
    assert classify("SRE | ESN").conflict_reason(True) == "direct_review_disputed"
    assert (
        classify("SRE | Client: Example").conflict_reason(True) == "client_disclosure"
    )
    assert (
        classify("SRE | ESN | Direct employer").conflict_reason(None)
        == "conflicting_labels"
    )
    assert classify("SRE").conflict_reason(True) is None
