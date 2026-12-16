from uuid import UUID

import pytest

from backend.source_yield import Sample, measure

FIRST, SECOND = UUID(int=1), UUID(int=2)


def test_incremental_yield_across_sources_and_replay():
    scans = [
        Sample("ATS", 2, 0, (FIRST,)),
        Sample("feed", 1, 25, (FIRST,)),
        Sample("email", 0, None, (FIRST,)),
    ]
    assert sum(r.new for r in measure(scans).values()) == 1
    assert sum(r.new for r in measure(scans, [FIRST]).values()) == 0
    rows = measure(
        [*scans, Sample("feed", 1, 25, (FIRST, SECOND, None)), Sample("feed", 2, 0, ())]
    )
    feed = rows["feed"]
    assert (feed.new, feed.repeats, feed.unresolved) == (1, 2, 1)
    assert (feed.per_100_requests, feed.per_euro) == (25, 2)
    assert rows["ATS"].per_euro is None
    assert rows["email"].per_100_requests is None


def test_unknown_cost_stays_unknown():
    row = measure([Sample("feed", 1, None, ()), Sample("feed", 1, 20, (FIRST,))])[
        "feed"
    ]
    assert row.cost_cents is None and row.per_euro is None


@pytest.mark.parametrize("attempts,cents", [(-1, 0), (1, -1)])
def test_negative_effort(attempts, cents):
    with pytest.raises(ValueError):
        measure([Sample("feed", attempts, cents, ())])


def test_fixture_route_uses_exact_destinations_and_measured_attempts():
    from test_feeds import NOW, OPTIONS, ad
    from test_smartrecruiters import fixture, payloads

    from backend.collection import RequestCounts
    from backend.collection.feeds import Feed, discover
    from backend.source_yield import confirmed_links

    data = payloads()
    data.insert(3, 503)
    counts = RequestCounts()
    first, second = fixture(data, requests=5).scan(counts=counts)
    # Simulate the approved cohort, independently of feed IDs and alert titles.
    links = confirmed_links([(first.url, FIRST), (second.url, SECOND)])
    feed = discover(
        Feed.ADZUNA,
        {
            1: {
                "count": 2,
                "results": [
                    ad("unrelated-id") | {"redirect_url": first.url},
                    ad("10") | {"redirect_url": "https://jobs.invalid/redirect"},
                ],
            }
        },
        NOW,
        **OPTIONS,
    )
    rows = measure(
        [
            Sample(
                "ATS", counts.attempts, 0, (links.get(first.url), links.get(second.url))
            ),
            Sample(
                "feed",
                feed.pages,
                None,
                tuple(links.get(item.url) for item in feed.leads),
            ),
            Sample("email", 0, None, (links.get(first.url),)),
        ]
    )
    assert rows["ATS"].per_100_requests == 40
    assert (rows["feed"].new, rows["feed"].repeats, rows["feed"].unresolved) == (
        0,
        1,
        1,
    )
    assert rows["email"].repeats == 1
    assert sum(row.new for row in rows.values()) == 2


def test_disputed_destination_cannot_be_reinstated_by_replay():
    from backend.source_yield import confirmed_links

    url = "https://jobs.invalid/one"
    assert confirmed_links([(url, FIRST), (url, SECOND), (url, FIRST)]) == {}
