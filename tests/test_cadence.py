from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx2 as http
import pytest
from test_lever import fixture

from backend.collection import IncompleteScan
from backend.collection.lever import DeferredScan, retry_seconds
from backend.collection.planning import Cadence, next_scan


def test_failure_cap_and_floor() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    for count, multiplier in enumerate((2, 4, 8, 8)):
        due, paused = next_scan(
            Cadence.LOCAL,
            1,
            now,
            now,
            "retry_exhausted",
            0,
            [("retry_exhausted", 0)] * count,
            0,
        )
        assert due == now + timedelta(seconds=1801 * multiplier)
        assert not paused
    later = now + timedelta(days=2)
    assert next_scan(Cadence.LOCAL, 0, now, later, None, 1, [], 0) == (later, False)


@pytest.mark.parametrize("value", ["invalid", "999999", "-1"])
def test_unusable_defer_suspends(value: str) -> None:
    with pytest.raises(DeferredScan) as exc:
        fixture(http.Response(429, headers={"Retry-After": value})).scan()
    assert exc.value.seconds is None
    now = datetime.now(UTC)
    assert next_scan(Cadence.LOCAL, 0, now, now, "deferred", 0, [], exc.value.seconds)[
        1
    ]


def test_retry_after_on_final_attempt() -> None:
    adapter = fixture(
        http.Response(503), http.Response(429, headers={"Retry-After": "86400"})
    )
    adapter.retries = 1
    with pytest.raises(DeferredScan) as exc:
        adapter.scan()
    assert exc.value.seconds == 86400


@pytest.mark.parametrize("status", [401, 403])
def test_access_denial_suspends(status: int) -> None:
    with pytest.raises(IncompleteScan, match="access_denied"):
        fixture(http.Response(status)).scan()
    now = datetime.now(UTC)
    assert next_scan(Cadence.LOCAL, 0, now, now, "access_denied", 0, [], 0)[1]


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0, 0), (1, 1), (30, 30), (31, 31), (604800, 604800), (604801, None)],
)
def test_retry_date_bounds(seconds: int, expected: int | None) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    value = format_datetime(now + timedelta(seconds=seconds), usegmt=True)
    assert retry_seconds(value, now + timedelta(microseconds=100)) == expected


def test_server_time_never_shortens_retry() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    target = "Thu, 01 Jan 2026 01:00:00 GMT"
    assert retry_seconds(target, now, "Wed, 31 Dec 2025 23:00:00 GMT") == 7200
    assert retry_seconds(target, now, "Thu, 01 Jan 2026 00:30:00 GMT") == 3600
    assert retry_seconds(target, now + timedelta(days=1)) == 0


@pytest.mark.parametrize(
    "value",
    [
        "Thu, 01 Jan 2026 01:00:00 GMT junk",
        "Wed, 01 Jan 2026 01:00:00 GMT",
        "Thu, 01 Jan 2026 01:00:00",
        "Thu, 01 Jan 2026 01:00:00 +0000",
    ],
)
def test_malformed_date_suspends(value: str) -> None:
    with pytest.raises(DeferredScan) as exc:
        fixture(http.Response(503, headers={"Retry-After": value})).scan()
    assert exc.value.seconds is None


@pytest.mark.parametrize("error", ["unexpected_empty", "unexpected_shrink"])
@pytest.mark.parametrize(
    "previous", [None, "invalid_listing", "unexpected_empty", "unexpected_shrink"]
)
def test_board_drop_suspension_requires_consecutive_evidence(
    error: str,
    previous: str | None,
) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    _, paused = next_scan(Cadence.LOCAL, 0, now, now, error, 0, [(previous, 0)], 0)
    assert paused == (previous in ("unexpected_empty", "unexpected_shrink"))
