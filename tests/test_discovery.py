from datetime import UTC, datetime

import pytest
import sqlalchemy as sa

from backend.discovery import Reference, decide, discover

SIREN = "009876543"
ROW = {
    "siren": SIREN,
    "legal_name": "  SAMPLE  Lab ",
    "url": "https://sample.invalid/legal",
}


@pytest.mark.parametrize(
    "url",
    [
        "http://sample.invalid/legal",
        "https://sample.invalid@other.invalid/legal",
        "https://127.0.0.1/legal",
        "https://sample.invalid/legal?token=x",
        "https://sample.invalid/legal\n",
        "https://sample.invalid.evil/legal",
        "https://sample.invalid/%2e%2e/legal",
        "https://sample.invalid:443/legal",
    ],
)
def test_reject_unsafe_reference(url: str) -> None:
    with pytest.raises(ValueError):
        Reference.model_validate(ROW | {"url": url})


@pytest.mark.parametrize(
    ("changes", "status", "reason"),
    [
        ({"siren": None}, "uncertain", "missing_identity"),
        ({"siren": "123456789"}, "conflict", "different_siren"),
        ({"legal_name": "Other"}, "conflict", "different_name"),
    ],
)
def test_identity(changes: dict, status: str, reason: str) -> None:
    row = Reference.model_validate(ROW | changes)
    assert decide(SIREN, "Sample Lab", None, [row]) == (status, reason, None)


def test_ambiguity() -> None:
    first = Reference.model_validate(ROW)
    other = Reference.model_validate(ROW | {"url": "https://other.invalid/legal"})
    assert decide(SIREN, "Sample Lab", None, []) == ("uncertain", "no_results", None)
    assert decide(SIREN, "Sample Lab", None, [first, other]) == (
        "uncertain",
        "multiple_domains",
        None,
    )
    assert decide(SIREN, "Sample Lab", None, [first, first]).domain == "sample.invalid"


def test_reject_before_database() -> None:
    engine = sa.create_engine("sqlite://")
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    for results, budget in [
        ({SIREN: [], "123456789": []}, 1),
        ({SIREN: []}, 51),
        ({SIREN: [ROW] * 11}, 1),
        ({SIREN: []}, True),
    ]:
        with pytest.raises(ValueError):
            discover(engine, results, stamp, budget=budget)
    with pytest.raises(ValueError):
        discover(engine, {SIREN: []}, stamp.replace(tzinfo=None), budget=1)
    engine.dispose()
