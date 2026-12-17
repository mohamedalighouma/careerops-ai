"""Synthetic duplicate review evaluation. Each case is a complete candidate set."""

from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from backend.employers import Poster, Resolution, classify, duplicate_suggestions


def listing(number: int, title: str, owner: int = 1) -> Resolution:
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    board = f"https://jobs.lever.co/fixture-{owner}"
    poster = Poster(
        UUID(int=owner),
        str(owner).zfill(9),
        "Fixture",
        UUID(int=100 + owner),
        board,
        stamp,
        stamp,
        f"{board}/{number}",
        "a" * 64,
        "lever",
    )
    return Resolution(
        UUID(int=number),
        (poster,),
        classify(title),
        "verified_poster",
        title,
        "Montpellier",
        "CDI",
    )


def test_duplicate_review_evaluation() -> None:
    first = listing(1, "SRE | Requisition: A-123")
    second = listing(2, "sre | Référence: A-123")
    cases = [
        ("translated label", True, second),
        ("normalized spacing", True, listing(2, "  SRE   | Requisition: A-123 ")),
        (
            "role paraphrase",
            True,
            listing(2, "Site Reliability Engineer | Requisition: A-123"),
        ),
        ("missing reference", True, listing(2, "SRE")),
        ("different owner", False, listing(2, second.title, owner=2)),
        ("different role", False, listing(2, "DBA | Requisition: A-123")),
        ("different city", False, replace(second, location="Paris")),
        ("different contract", False, replace(second, contract="CDD")),
        ("case-sensitive ID", False, listing(2, "SRE | Requisition: a-123")),
        ("incomplete", False, replace(second, posters=())),
        ("multiple IDs", False, listing(2, second.title + " | Requisition: B-345")),
    ]
    results = Counter()
    for label, expected, other in cases:
        page = {item.job_id: item for item in (first, other)}
        proposals = duplicate_suggestions(page)
        assert len(proposals) <= 1, label
        assert list(page.values()) == [first, other]
        results[expected, bool(proposals)] += 1
        assert expected or not proposals, label
    assert results == {(True, True): 2, (True, False): 2, (False, False): 7}


def test_ambiguous_reference_blocks_only_affected_groups() -> None:
    jobs = [
        listing(1, "SRE | Requisition: A-123"),
        listing(2, "SRE | Référence: A-123"),
        listing(3, "DBA | Requisition: B-234"),
        listing(4, "DBA | Référence: B-234"),
    ]
    for field in (
        "Référence: A-123 (ancienne)",
        "Requisition: C-789 / A-123",
        "Requisition: A-123 | Référence: C-789",
    ):
        page = {item.job_id: item for item in [*jobs, listing(5, "SRE | " + field)]}
        assert [p.requisition for p in duplicate_suggestions(page)] == ["B-234"], field
    page = {
        item.job_id: item for item in [*jobs, listing(5, "SRE | Requisition: A-1234")]
    }
    assert len(duplicate_suggestions(page)) == 2


def test_cross_channel_review_requires_one_verified_owner() -> None:
    first = listing(1, "SRE | Requisition: A-123")
    other = listing(2, first.title)
    alert = replace(other, posters=(replace(other.posters[0], channel="gmail"),))
    page = {first.job_id: first, alert.job_id: alert}
    assert len(duplicate_suggestions(page)) == 1
    page[alert.job_id] = replace(alert, posters=())
    assert not duplicate_suggestions(page)
    page[alert.job_id] = replace(
        alert, posters=alert.posters + listing(3, first.title, owner=2).posters
    )
    assert not duplicate_suggestions(page)
