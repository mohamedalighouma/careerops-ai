from datetime import timedelta

import pytest

from backend.collection.planning import Cadence, ScanBudget, allocate, interval


@pytest.mark.parametrize(
    ("requests", "credits", "slots", "rate", "expected"),
    [
        (23, 100, 10, 1, 3),
        (100, 23, 10, 2, 1),
        (100, 100, 2, 1, 2),
        (100, 0, 10, 0, 10),
        (5, 100, 1, 1, 0),
        (100, 0, 10, 1, 0),
        (100, 100, 0, 1, 0),
    ],
)
def test_reserve_all_retries(
    requests: int, credits: int, slots: int, rate: int, expected: int
) -> None:
    budget = ScanBudget(requests, credits, slots, 3, 1, rate)
    assert budget.attempts == 6 and budget.capacity == expected


@pytest.mark.parametrize(
    "values",
    [
        (True, 1, 1, 1, 1, 1),
        (1, -1, 1, 1, 1, 1),
        (1, 1, 1001, 1, 1, 1),
        (1, 1, 1, 0, 1, 1),
        (1, 1, 1, 1, 5, 1),
    ],
)
def test_invalid_budget(values: tuple[int, ...]) -> None:
    with pytest.raises(ValueError):
        ScanBudget(*values)


def test_cadence_bounds() -> None:
    for cadence in Cadence:
        assert interval(cadence, 0) == timedelta(minutes=int(cadence))
        assert interval(cadence, 6 * cadence) == timedelta(seconds=66 * cadence)
        for jitter in (-1, 6 * cadence + 1):
            with pytest.raises(ValueError):
                interval(cadence, jitter)


def test_small_batches_do_not_starve_lower_priorities() -> None:
    cursor = 0
    totals = [0] * 4
    for _ in range(10):
        counts, cursor = allocate(
            (100, 100, 100, 100), ScanBudget(1, 1, 1, 1, 0, 1), cursor
        )
        assert sum(counts) == 1
        totals = [a + b for a, b in zip(totals, counts, strict=True)]
    assert totals == [4, 3, 2, 1] and cursor == 0


def test_empty_tiers_and_backpressure() -> None:
    budget = ScanBudget(10, 10, 10, 1, 0, 1)
    assert allocate((0, 0, 1, 20), budget)[0] == (0, 0, 1, 9)
    assert allocate((0, 0, 0, 0), budget, 5) == ((0, 0, 0, 0), 5)
    assert allocate((1, 1, 1, 1), ScanBudget(0, 10, 10, 1, 0, 1), 5) == (
        (0, 0, 0, 0),
        5,
    )
    with pytest.raises(ValueError):
        allocate((1, -1, 1, 1), budget)
    with pytest.raises(ValueError):
        allocate((1, 1, 1, 1), budget, 10)
