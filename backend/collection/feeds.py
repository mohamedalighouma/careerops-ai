"""Offline incremental discovery. Search results cannot establish vacancies' closure."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from urllib.parse import urlsplit

from backend.collection import IncompleteScan


class Feed(Enum):
    ADZUNA = ("results", "count", "title", "redirect_url", "created", 1)
    THEIRSTACK = ("data", "total_results", "job_title", "url", "discovered_at", 0)


@dataclass(frozen=True)
class Lead:
    provider: Feed
    external_id: str
    title: str
    url: str
    event_time: datetime


@dataclass(frozen=True)
class Checkpoint:
    provider: Feed
    through: datetime


@dataclass(frozen=True)
class Discovery:
    leads: tuple[Lead, ...]
    checkpoint: Checkpoint
    pages: int
    records: int


def _lead(provider: Feed, row: dict) -> Lead:
    _, _, title, url, stamp, _ = provider.value
    key = row["id"]
    if type(key) not in (int, str):
        raise ValueError
    fields = (str(key), row[title], row[url], row[stamp])
    for value, limit in zip(fields, (128, 512, 2048, 64), strict=True):
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > limit
            or any(ord(c) < 32 for c in value)
        ):
            raise ValueError
    link = urlsplit(row[url])
    if (
        link.scheme != "https"
        or not link.hostname
        or link.username is not None
        or link.port not in (None, 443)
        or "\\" in row[url]
        or any(c.isspace() for c in row[url])
    ):
        raise ValueError
    instant = datetime.fromisoformat(row[stamp])
    if instant.utcoffset() is None:
        raise ValueError
    return Lead(
        provider, str(key), row[title].strip(), row[url], instant.astimezone(UTC)
    )


def discover(
    provider: Feed,
    pages: dict[int, dict],
    through: datetime,
    *,
    page_budget: int,
    record_budget: int,
    previous: Checkpoint | None = None,
    enable_fixtures: bool = False,
) -> Discovery:
    """Read an explicit finite synthetic search window. Never make HTTP calls."""
    if enable_fixtures is not True:
        raise PermissionError("Feed fixtures disabled")
    if (
        not isinstance(provider, Feed)
        or not isinstance(pages, dict)
        or type(page_budget) is not int
        or not 1 <= page_budget <= 100
        or type(record_budget) is not int
        or not 1 <= record_budget <= 10000
        or through.utcoffset() is None
        or through > datetime.now(UTC)
    ):
        raise ValueError("Invalid fixture window or budget")
    through = through.astimezone(UTC)
    if previous and (
        previous.provider != provider
        or previous.through.utcoffset() is None
        or previous.through > through
    ):
        raise ValueError("Invalid feed checkpoint")
    lower = previous.through.astimezone(UTC) - timedelta(days=1) if previous else None
    rows_key, count_key, _, _, _, start = provider.value
    if len(pages) > page_budget:
        raise IncompleteScan("page_budget")
    # Python treats True and 1.0 as aliases of page 1. Require exact integer keys.
    if any(
        type(key) is not int or not start <= key < start + len(pages) for key in pages
    ):
        raise IncompleteScan("invalid_feed_page")
    total = None
    seen = {}
    consumed = 0
    for offset in range(page_budget):
        try:
            page = pages[start + offset]
            metadata = page if provider is Feed.ADZUNA else page["metadata"]
            count = metadata[count_key]
            rows = page[rows_key]
            if (
                type(count) is not int
                or count < 0
                or (total is not None and count != total)
                or not isinstance(rows, list)
                or len(rows) > 100
                or not rows
                and count
            ):
                raise ValueError
            total = count
            consumed += len(rows)
            if total > record_budget or consumed > record_budget:
                raise IncompleteScan("record_budget")
            for row in rows:
                lead = _lead(provider, row)
                if lead.event_time > through or lead.external_id in seen:
                    raise ValueError
                seen[lead.external_id] = lead
            if len(seen) > total:
                raise ValueError
        except (ValueError, TypeError, KeyError, IndexError, OverflowError):
            raise IncompleteScan("invalid_feed_page") from None
        if len(seen) == total:
            if offset + 1 != len(pages):
                raise IncompleteScan("invalid_feed_page")
            leads = sorted(
                (
                    item
                    for item in seen.values()
                    if lower is None or item.event_time >= lower
                ),
                key=lambda item: (item.event_time, item.external_id),
            )
            return Discovery(
                tuple(leads), Checkpoint(provider, through), offset + 1, consumed
            )
    raise IncompleteScan("page_budget")
