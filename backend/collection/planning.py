"""Pure capacity estimates. A plan grants no collection rights."""

from dataclasses import dataclass
from datetime import timedelta
from enum import IntEnum


class Cadence(IntEnum):
    LOCAL = 30
    REGIONAL = 120
    NATIONAL = 360
    STANDARD = 1440
    REVALIDATE = 10080


@dataclass(frozen=True)
class ScanBudget:
    requests: int
    credits: int
    slots: int
    pages: int
    retries: int
    credits_per_request: int

    def __post_init__(self) -> None:
        if any(type(n) is not int or n < 0 for n in vars(self).values()):
            raise ValueError("Invalid budget")
        if not 1 <= self.pages <= 100 or self.retries > 4 or self.slots > 1000:
            raise ValueError("Invalid scan bounds")

    @property
    def attempts(self) -> int:
        return self.pages * (1 + self.retries)

    @property
    def capacity(self) -> int:
        maximum = min(self.slots, self.requests // self.attempts)
        if self.credits_per_request:
            maximum = min(
                maximum, self.credits // (self.attempts * self.credits_per_request)
            )
        return maximum


def interval(cadence: Cadence, jitter_seconds: int) -> timedelta:
    """Caller supplies deterministic nonnegative jitter up to ten percent."""
    if (
        not isinstance(cadence, Cadence)
        or type(jitter_seconds) is not int
        or not 0 <= jitter_seconds <= cadence * 6
    ):
        raise ValueError("Invalid cadence or jitter")
    return timedelta(minutes=int(cadence), seconds=jitter_seconds)


# One ten-slot cycle for the four enabled priority tiers.
_CYCLE = (0, 1, 0, 2, 1, 0, 3, 2, 1, 0)


def allocate(
    available: tuple[int, ...], budget: ScanBudget, cursor: int = 0
) -> tuple[tuple[int, ...], int]:
    """Return per-tier counts and next slot. Persist the slot after dispatch."""
    if len(available) != 4 or any(type(n) is not int or n < 0 for n in available):
        raise ValueError("Invalid queue depths")
    if type(cursor) is not int or not 0 <= cursor < len(_CYCLE):
        raise ValueError("Invalid cycle cursor")
    counts = [0] * 4
    for _ in range(min(sum(available), budget.capacity)):
        for _slot in _CYCLE:
            tier = _CYCLE[cursor]
            cursor = (cursor + 1) % len(_CYCLE)
            if counts[tier] < available[tier]:
                counts[tier] += 1
                break
    return tuple(counts), cursor
