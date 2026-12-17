import pytest

from backend.skills import Claim, coverage, extract, skill_points


def test_french_aliases_alternatives_and_offsets() -> None:
    text = (
        "Prérequis : K8s ou Docker, CI-CD\nTerraform serait un plus. Helm non requis."
    )
    found = extract(text)
    assert [text[m.start : m.end] for m in found] == [
        "K8s",
        "Docker",
        "CI-CD",
        "Terraform",
        "Helm",
    ]
    assert [(m.skill, m.level, m.group) for m in found] == [
        ("Kubernetes", "required", 1),
        ("Docker", "required", 1),
        ("CI/CD", "required", 2),
        ("Terraform", "optional", 3),
        ("Helm", "negated", 4),
    ]


def test_headings_and_explicit_years() -> None:
    text = "About us: AWS\nBenefits: Azure\nRequirements:\n3+ years Kubernetes\nLinux or equivalent\nNice to have:\nGitLab CI\nEKS not required"
    found = extract(text)
    assert [(m.skill, m.level) for m in found] == [
        ("Kubernetes", "required"),
        ("Linux", "required"),
        ("GitLab CI", "optional"),
        ("EKS", "negated"),
    ]
    assert found[0].years == 3 and found[1].equivalent
    assert extract("2 ans de Python indispensables")[0].years == 2


def test_verified_experience_only() -> None:
    text = "Requirements: K8s or Docker, Helm, Linux, Terraform\nOptional: ArgoCD"
    claims = [
        Claim(name, "professional", "ref", True) for name in ("Docker", "Helm", "Linux")
    ]
    claims += [
        Claim("Terraform", "professional", "ref", False),
        Claim("Argo CD", "planned", "ref", True),
    ]
    result = coverage(extract(text), claims)
    assert [r.status for r in result] == ["matched"] * 3 + ["unknown", "unknown"]
    points = skill_points(result)
    assert (points.required, points.optional, points.known_weight) == (30, 0, 45)
    assert points.verify == (("Terraform",),)


def test_partial_specificity_and_gaps() -> None:
    found = extract(
        "Requirements: Kubernetes, EKS, Helm, RKE2; 5 years AWS; Python or equivalent; Linux"
    )
    claims = [
        Claim("RKE2", "professional", "A", True),
        Claim("Helm", "lab", "B", True),
        Claim("AWS", "professional", "C", True, 3),
        Claim("Python", "confirmed_gap", "D", True),
        Claim("Linux", "confirmed_gap", "E", True),
    ]
    assert [r.status for r in coverage(found, claims)] == [
        "partial",
        "unknown",
        "partial",
        "matched",
        "partial",
        "unknown",
        "gap",
    ]


def test_no_alias_double_count_and_unknown_weights() -> None:
    points = skill_points(
        coverage(
            extract("Must have K8s, Kubernetes, Linux"),
            [Claim("Kubernetes", "professional", "cv1", True)],
        )
    )
    assert (points.required, points.optional, points.known_weight) == (20, 2.5, 40)
    assert skill_points([]).known_weight == 0
    assert not extract("AWSome Pythonesque")
    assert extract("Docker not required, Linux mandatory")[0].level == "unknown"
    with pytest.raises(ValueError):
        extract("<script>Docker</script>")


def test_conflicting_verified_claims_require_review() -> None:
    mentions = extract("AWS required")
    claims = [
        Claim("AWS", "professional", "work", True),
        Claim("AWS", "confirmed_gap", "correction", True),
    ]
    (result,) = coverage(mentions, claims)
    assert result.status == "partial" and result.references == ("correction", "work")
    assert skill_points([result]).required == 0
    assert not extract("AWSé")
    assert all(
        m.level == "required" and m.unresolved_duration
        for m in extract("3 years Docker and Python required")
    )


def test_map_mentions_do_not_extend_ranking_or_infer_stack():
    from backend.skills import map_mentions

    text = "Required: K8s, RKE2, GitOps, CI-CD; Optional: Site reliability engineering"
    assert map_mentions(text) == ["CI/CD", "GitOps", "Kubernetes", "RKE2", "SRE"]
    assert [m.skill for m in extract(text)] == ["Kubernetes", "RKE2", "CI/CD"]
    assert map_mentions("GitOps not required; SRE; Benefits: Kubernetes") == []
    assert map_mentions("Required: RKE2") == ["RKE2"]


@pytest.mark.parametrize("heading", ["Required", "Must have", "Requis", "Must-have"])
def test_required_section_until_next_heading(heading: str) -> None:
    text = f"{heading}:\nKubernetes\nDocker\nPreferred:\nHelm"
    assert [m.level for m in extract(text)] == ["required", "required", "optional"]


@pytest.mark.parametrize("duration", ["1.5 years", "1,5 ans"])
def test_fractional_duration_is_not_an_integer(duration: str) -> None:
    text = f"Requirements:\n{duration} Kubernetes. Docker preferred."
    first, second = extract(text)
    assert (
        first.level == "required" and first.years is None and first.unresolved_duration
    )
    assert text[first.start : first.end] == "Kubernetes"
    assert second.level == "optional"
