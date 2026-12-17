from datetime import UTC, datetime

import pytest

from backend.pay import annual_floor, extract_euros

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_separate_terms_and_provenance():
    text = " CDI 48–55 k€ brut annuel fixe ; 450 à 520 € HT/j freelance"
    salary, rate = extract_euros(text, "v1", "fixture", NOW)
    assert (
        salary.lower_cents,
        salary.upper_cents,
        salary.period,
        salary.basis,
        salary.fixed,
    ) == (4800000, 5500000, "year", "gross", True)
    assert (rate.lower_cents, rate.upper_cents, rate.period, rate.basis) == (
        45000,
        52000,
        "day",
        "ht",
    )
    assert text[slice(*rate.span)] == "450 à 520 € HT/j freelance"
    assert (rate.source, rate.version, rate.observed) == ("fixture", "v1", NOW)


@pytest.mark.parametrize(
    ("text", "low", "high", "payments"),
    [
        ("up to €54,000 gross per year", None, 5400000, None),
        ("Dès 45,5 k€ annuels", 4550000, None, None),
        ("4 000 € brut mensuel sur 13 mois", 400000, 400000, 13),
        ("52 k€ annuels sur 13 mois", 5200000, 5200000, 13),
        ("€475–525/day", 47500, 52500, None),
    ],
)
def test_bounds(text, low, high, payments):
    (term,) = extract_euros(text, "v1", "fixture", NOW)
    assert (term.lower_cents, term.upper_cents, term.payments) == (low, high, payments)


@pytest.mark.parametrize(
    "text",
    [
        "not €500/day",
        "€550–450/day",
        "€500 HT per year",
        "€500/day sur 13 mois",
        "recruiter estimate €500/day",
        "500/day",
        "€500",
        "up to €450–500/day",
        "budget projet 500 €/j",
    ],
)
def test_abstain(text):
    assert not extract_euros(text, "v1", "fixture", NOW)


def test_mixed_alternatives_preserve_offsets():
    text = "  CDI 50–55 k€ annuel ou mission 500 €/j"
    a, b = extract_euros(text, "v1", "fixture", NOW)
    assert (a.period, b.period) == ("year", "day")
    assert text[slice(*b.span)] == "mission 500 €/j"


@pytest.mark.parametrize(
    "text",
    [
        "CDI 500 €/j",
        "salary €500/day",
        "freelance €500/year",
        "not €400/day or €500/day",
        "€400/day or unavailable",
    ],
)
def test_conflicting_context(text):
    assert not extract_euros(text, "v1", "fixture", NOW)


@pytest.mark.parametrize(
    ("phrase", "bps", "ceiling"),
    [
        ("CDI 48–55 k€ brut annuel fixe + 10 % variable", 1000, False),
        ("salary €48,000–55,000 gross per year fixed + bonus up to 5.25%", 525, True),
        ("48–55 k€ brut annuel fixe + jusqu’à 7,5 % variable", 750, True),
    ],
)
def test_keep_conditional_bonus_separate(phrase, bps, ceiling):
    (term,) = extract_euros(phrase, "v1", "fixture", NOW)
    assert (term.lower_cents, term.upper_cents) == (4800000, 5500000)
    assert (term.bonus_bps, term.bonus_ceiling) == (bps, ceiling)


@pytest.mark.parametrize(
    ("label", "kind", "recipient"),
    [
        ("supplier rate", "supplier_rate", "supplier"),
        ("TJM fournisseur", "supplier_rate", "supplier"),
        ("budget client", "client_budget", None),
        ("client budget", "client_budget", None),
        ("freelance", "day_rate", None),
    ],
)
def test_rate_recipient_requires_evidence(label, kind, recipient):
    (term,) = extract_euros(label + " 520 € HT/j", "v1", "fixture", NOW)
    assert (term.kind, term.recipient, term.basis) == (kind, recipient, "ht")


@pytest.mark.parametrize(
    "phrase",
    [
        "budget client 500 € brut mensuel",
        "€500/day + bonus up to 5%",
        "45,500 k€ annuel",
        "€500/year fixed + 110 % variable",
        "€500/year fixed + 5 %",
        "CDI €500/day",
        "salary €500/year fixed + bonus up to 0%",
    ],
)
def test_unsupported_or_ambiguous_pay(phrase):
    assert extract_euros(phrase, "v1", "fixture", NOW) == []


@pytest.mark.parametrize(
    ("text", "minimum", "expected"),
    [
        ("CDI 50–55 k€ brut annuel fixe + jusqu’à 10% variable", 56000, False),
        ("CDI 50–55 k€ brut annuel fixe", 50000, True),
        ("CDI 50–55 k€ brut annuel fixe", 55000, None),
        ("Salary up to 55 k€ gross per year fixed", 55001, False),
        ("Salary from 55 k€ gross per year fixed", 56000, None),
        ("Supplier rate 500 € HT/day", 50000, None),
        ("Client budget 700 € HT/day", 50000, None),
        ("5000 € brut mensuel fixe sur 13 mois", 50000, None),
        ("60 k€ net annuel fixe", 50000, None),
        ("60 k€ brut annuel", 50000, None),
        ("60 k€ brut annuel fixe; 65 k€ brut annuel fixe", 50000, None),
        ("undisclosed", 50000, None),
    ],
)
def test_annual_floor(text: str, minimum: int, expected: bool | None) -> None:
    terms = tuple(extract_euros(text, "v1", "fixture", NOW))
    assert annual_floor(terms, minimum) is expected
