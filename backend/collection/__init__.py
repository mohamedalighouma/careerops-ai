"""Read-only vacancy collection contracts."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class IncompleteScan(Exception):
    """The provider did not return a trustworthy complete result."""


@dataclass(frozen=True)
class Posting:
    external_id: str
    title: str
    url: str
    apply_url: str | None
    created_at: datetime | None
    posted_at: datetime | None
    discovered_at: datetime | None = None
    updated_at: datetime | None = None


class Adapter(Protocol):
    kind: str
    url: str

    def scan(self) -> list[Posting]:
        """Return all postings or raise IncompleteScan."""
        ...


@dataclass
class RequestCounts:
    """One counter per scan. Count transport attempts including timeouts."""

    attempts: int = 0
    retries: int = 0

    def record(self, *, retry: bool) -> None:
        self.attempts += 1
        self.retries += int(retry)
