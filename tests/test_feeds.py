from datetime import UTC, datetime, timedelta

import pytest

from backend.collection import IncompleteScan
from backend.collection.feeds import Checkpoint, Feed, discover

NOW = datetime(2026, 1, 5, tzinfo=UTC)
OPTIONS = {"page_budget": 2, "record_budget": 3, "enable_fixtures": True}


def ad(key: str) -> dict:
    return {
        "id": key,
        "title": " Engineer ",
        "created": "2026-01-03T02:00:00+02:00",
        "redirect_url": "https://jobs.invalid/" + key,
    }


def test_default_disabled() -> None:
    with pytest.raises(PermissionError):
        discover(Feed.ADZUNA, {}, NOW, page_budget=1, record_budget=1)


def test_adzuna_incremental_replay() -> None:
    pages = {
        1: {
            "count": 3,
            "results": [ad("b"), ad("old") | {"created": "2026-01-01T00:00:00Z"}],
        },
        2: {"count": 3, "results": [ad("a")]},
    }
    cursor = Checkpoint(Feed.ADZUNA, NOW - timedelta(days=1))
    result = discover(Feed.ADZUNA, pages, NOW, previous=cursor, **OPTIONS)
    assert result == discover(Feed.ADZUNA, pages, NOW, previous=cursor, **OPTIONS)
    assert [row.external_id for row in result.leads] == ["a", "b"]
    assert result.leads[0].event_time == NOW - timedelta(days=2)
    assert result.pages == 2 and result.records == 3
    assert result.checkpoint == Checkpoint(Feed.ADZUNA, NOW)


def test_theirstack_allowlist() -> None:
    row = {
        "id": 123,
        "job_title": "Developer",
        "url": "https://jobs.invalid/123",
        "discovered_at": NOW.isoformat(),
        "hiring_team": ["ignored"],
    }
    pages = {0: {"metadata": {"total_results": 1}, "data": [row]}}
    result = discover(Feed.THEIRSTACK, pages, NOW, **OPTIONS)
    assert result.leads[0].external_id == "123" and "ignored" not in repr(result)
    with pytest.raises(ValueError):
        discover(Feed.ADZUNA, {}, NOW, previous=result.checkpoint, **OPTIONS)


@pytest.mark.parametrize(
    "change",
    [
        {"created": "2026-01-03"},
        {"created": "2027-01-01T00:00:00Z"},
        {"redirect_url": "https://user:secret@jobs.invalid/a"},
        {"title": " "},
        {"id": True},
    ],
)
def test_bad_row(change: dict) -> None:
    with pytest.raises(IncompleteScan, match="invalid_feed_page") as exc:
        discover(
            Feed.ADZUNA,
            {1: {"count": 1, "results": [ad("a") | change]}},
            NOW,
            **OPTIONS,
        )
    assert "secret" not in str(exc.value)


@pytest.mark.parametrize(
    "second",
    [
        {},
        {"count": 1, "results": [ad("b")]},
        {"count": 2, "results": []},
        {"count": 2, "results": [ad("a")]},
    ],
)
def test_incomplete_window(second: dict) -> None:
    with pytest.raises(IncompleteScan):
        discover(
            Feed.ADZUNA,
            {1: {"count": 2, "results": [ad("a")]}, 2: second},
            NOW,
            **OPTIONS,
        )


def test_budget_and_empty() -> None:
    pages = {1: {"count": 2, "results": [ad("a")]}}
    for field in ("page_budget", "record_budget"):
        with pytest.raises(IncompleteScan, match=field):
            discover(Feed.ADZUNA, pages, NOW, **(OPTIONS | {field: 1}))
    assert (
        discover(Feed.ADZUNA, {1: {"count": 0, "results": []}}, NOW, **OPTIONS).leads
        == ()
    )


@pytest.mark.parametrize("provider", list(Feed))
@pytest.mark.parametrize("extra", [1, 3])
def test_declared_total_cannot_hide_supplied_pages(provider: Feed, extra: int) -> None:
    rows_key, count_key, title, url, stamp, start = provider.value

    def page(identifier: str) -> dict:
        row = {
            "id": identifier,
            title: "Engineer",
            url: "https://jobs.invalid/" + identifier,
            stamp: NOW.isoformat(),
        }
        meta = {count_key: 1}
        return {
            rows_key: [row],
            **(meta if provider is Feed.ADZUNA else {"metadata": meta}),
        }

    with pytest.raises(IncompleteScan, match="invalid_feed_page"):
        discover(provider, {start: page("a"), start + extra: page("b")}, NOW, **OPTIONS)


@pytest.mark.parametrize("key", [True, 1.0])
def test_page_number_must_be_an_integer(key: object) -> None:
    with pytest.raises(IncompleteScan, match="invalid_feed_page"):
        discover(Feed.ADZUNA, {key: {"count": 0, "results": []}}, NOW, **OPTIONS)
