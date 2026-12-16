from datetime import UTC, datetime

import httpx2 as http
import pytest

from backend.collection import IncompleteScan, RequestCounts
from backend.collection.smartrecruiters import SmartRecruiters

API = "https://api.smartrecruiters.com/v1/companies/demo/postings"


def payloads() -> list[dict]:
    pages, details = [], []
    for i in range(2):
        key = str(10 + i)
        row = {
            "id": key,
            "name": "Platform engineer",
            "releasedDate": "2026-01-03T01:00:00+02:00",
            "company": {"identifier": "demo"},
            "destination": "PUBLIC",
            "ref": API + "/" + key,
        }
        pages.append({"limit": 1, "offset": i, "totalFound": 2, "content": [row]})
        url = f"https://jobs.smartrecruiters.com/demo/{key}-platform"
        details.append(row | {"postingUrl": url, "applyUrl": url + "?oga=true"})
    return pages + details


def fixture(data: list, **kwargs) -> SmartRecruiters:
    def respond(request: http.Request) -> http.Response:
        assert request.method == "GET" and "authorization" not in request.headers
        if request.url.path.endswith("/postings"):
            assert request.url.params["destination"] == "PUBLIC"
            assert request.url.params["limit"] == "1"
        else:
            assert str(request.url) in (API + "/10", API + "/11")
        item = data.pop(0)
        return (
            http.Response(item) if type(item) is int else http.Response(200, json=item)
        )

    return SmartRecruiters(
        "demo",
        http.MockTransport(respond),
        enable_fixtures=True,
        limit=1,
        sleep=lambda _: None,
        **kwargs,
    )


def test_paged_details_and_retry():
    data = payloads()
    data.insert(3, 503)
    counts = RequestCounts()
    result = fixture(data, requests=5).scan(counts=counts)
    assert counts == RequestCounts(5, 1) and not data
    assert [p.external_id for p in result] == ["10", "11"]
    assert result[1].posted_at == datetime(2026, 1, 2, 23, tzinfo=UTC)
    assert result[1].apply_url == result[1].url + "?oga=true"


@pytest.mark.parametrize(
    ("index", "change"),
    [
        (1, {"offset": False}),
        (1, {"totalFound": 3}),
        (1, {"content": []}),
        (1, {"content": payloads()[0]["content"]}),
        (0, {"next": "other"}),
        (2, {"destination": "INTERNAL"}),
        (2, {"company": {"identifier": "other"}}),
        (3, {"name": "Different"}),
        (3, {"applyUrl": "https://other.invalid"}),
        (3, {"id": "12"}),
        (3, {"releasedDate": "2026-01-01"}),
    ],
)
def test_reject_incomplete_scan(index, change):
    data = payloads()
    data[index].update(change)
    with pytest.raises(IncompleteScan):
        fixture(data, requests=4).scan()


def test_ref_never_followed():
    data = payloads()
    data[0]["content"][0]["ref"] = "https://other.invalid"
    with pytest.raises(IncompleteScan):
        fixture(data, requests=4).scan()
    assert len(data) == 3


def test_total_request_budget():
    data = payloads()
    counts = RequestCounts()
    with pytest.raises(IncompleteScan, match="request_budget"):
        fixture(data, requests=3).scan(counts=counts)
    assert counts == RequestCounts(1, 0)
    data = payloads()
    data.insert(2, 503)
    counts = RequestCounts()
    with pytest.raises(IncompleteScan, match="request_budget"):
        fixture(data, requests=4).scan(counts=counts)
    assert counts == RequestCounts(4, 1) and len(data) == 1


@pytest.mark.parametrize("stop_after", [1, 2, 3])
def test_pause_before_page_detail_or_retry(stop_after: int) -> None:
    data = payloads()
    data.insert(2, 503)
    counts = RequestCounts()

    def guard() -> None:
        if counts.attempts == stop_after:
            raise IncompleteScan("provider_paused")

    with pytest.raises(IncompleteScan, match="provider_paused"):
        fixture(data, requests=5).scan(counts=counts, before_followup=guard)
    assert counts == RequestCounts(stop_after, 0)
    assert len(data) == 5 - stop_after


@pytest.mark.parametrize("retry", [False, True])
def test_scheduled_request_ceiling(retry: bool) -> None:
    from backend.collection.reservations import RETRIES, attempt_limit

    template = payloads()[0]["content"][0]
    rows = [template | {"id": str(i), "ref": f"{API}/{i}"} for i in range(98)]
    calls = []

    def respond(request: http.Request) -> http.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("/postings"):
            offset = int(request.url.params["offset"])
            assert offset in (0, 50)
            return http.Response(
                200,
                json={
                    "offset": offset,
                    "limit": 50,
                    "totalFound": 98,
                    "content": rows[offset : offset + 50],
                },
            )
        if retry and len(calls) == 3:
            return http.Response(503)
        key = request.url.path.split("/")[-1]
        url = f"https://jobs.smartrecruiters.com/demo/{key}-platform"
        return http.Response(
            200,
            json=rows[int(key)] | {"postingUrl": url, "applyUrl": url + "?oga=true"},
        )

    adapter = SmartRecruiters(
        "demo",
        http.MockTransport(respond),
        enable_fixtures=True,
        requests=attempt_limit("smartrecruiters"),
        retries=RETRIES,
        sleep=lambda _: None,
    )
    counts = RequestCounts()
    if retry:
        with pytest.raises(IncompleteScan, match="request_budget"):
            adapter.scan(scheduled=True, counts=counts)
        assert calls[-1].endswith("/96")
    else:
        results = adapter.scan(scheduled=True, counts=counts)
        assert [p.external_id for p in results] == [str(i) for i in range(98)]
    assert len(calls) == 100 and counts == RequestCounts(100, int(retry))
