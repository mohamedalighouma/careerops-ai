from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from backend.registration import (
    RevalidationKey,
    due_for_revalidation,
    revalidation_page,
)


@pytest.mark.parametrize("budget", [0, -1, 101, True, 1.5])
def test_bad_budget(budget: int) -> None:
    with pytest.raises(ValueError, match="budget"):
        due_for_revalidation(Mock(), datetime.now(UTC), budget=budget)


@pytest.mark.parametrize(
    "stamp", [datetime(2025, 1, 1), datetime.now(UTC) + timedelta(days=1)]
)
def test_bad_time(stamp: datetime) -> None:
    with pytest.raises(ValueError, match="time"):
        due_for_revalidation(Mock(), stamp, budget=1)


@pytest.mark.parametrize(
    "key",
    [
        RevalidationKey(datetime(2025, 1, 1), "000000001"),
        RevalidationKey(datetime(2025, 1, 1, tzinfo=UTC), "bad"),
        RevalidationKey(datetime(2026, 1, 1, tzinfo=UTC), "000000001"),
    ],
)
def test_bad_cursor(key: RevalidationKey) -> None:
    with pytest.raises(ValueError, match="cursor"):
        revalidation_page(Mock(), datetime(2026, 1, 1, tzinfo=UTC), budget=1, after=key)
