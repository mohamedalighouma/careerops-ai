"""Shared retry policy for fixture adapters."""

import re
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime, parsedate_to_datetime
from math import ceil

from backend.collection import IncompleteScan


def _http_date(value: str) -> datetime:
    if len(value) != 29 or not value.endswith(" GMT"):
        raise ValueError("Invalid HTTP date")
    parsed = parsedate_to_datetime(value)
    if (
        parsed.utcoffset() != timedelta(0)
        or format_datetime(parsed, usegmt=True) != value
    ):
        raise ValueError("Noncanonical HTTP date")
    return parsed


def retry_seconds(
    value: str, now: datetime, server_date: str | None = None
) -> int | None:
    """Return a conservative delay, or None when a grant must be reviewed."""
    if re.fullmatch("[0-9]{1,6}", value):
        seconds = int(value)
    else:
        if now.utcoffset() is None:
            raise ValueError("Timezone required")
        try:
            target = _http_date(value)
            reference = (
                now if server_date is None else min(now, _http_date(server_date))
            )
            seconds = max(0, ceil((target - reference).total_seconds()))
        except (ValueError, TypeError, OverflowError):
            return None
    return seconds if seconds <= 604800 else None


class DeferredScan(IncompleteScan):
    """No more requests this scan. None requires manual revalidation."""

    def __init__(self, seconds: int | None) -> None:
        super().__init__("deferred")
        self.seconds = seconds


class ProviderDelay(DeferredScan):
    """A scheduled 429 pauses the shared provider queue."""


def response_delay(
    status: int, header: str | None, server_date: str | None, *, scheduled: bool
) -> int | None:
    """Stop a scheduled scan on any 429, even without a server deadline."""
    if header is None:
        if scheduled and status == 429:
            raise ProviderDelay(60)
        return None
    delay = retry_seconds(header, datetime.now(UTC), server_date)
    if scheduled and status == 429:
        raise ProviderDelay(delay)
    if delay is None or delay > 30:
        raise DeferredScan(delay)
    return delay
