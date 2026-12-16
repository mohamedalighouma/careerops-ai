from datetime import UTC, datetime

import httpx2 as http
import pytest

from backend.collection import IncompleteScan
from backend.collection.greenhouse import Greenhouse

ROW = {
    "id": 123,
    "internal_job_id": 45,
    "title": " Engineer ",
    "absolute_url": "https://boards.greenhouse.io/demo/jobs/123",
    "updated_at": "2026-01-02T03:04:05+02:00",
}


def board(rows: list) -> dict:
    return {"jobs": rows, "meta": {"total": len(rows)}}


def fixture(payload: object, **kwargs) -> Greenhouse:
    return Greenhouse(
        "demo",
        http.MockTransport(lambda _: http.Response(200, json=payload)),
        enable_fixtures=True,
        **kwargs,
    )


def test_mock_only():
    with pytest.raises(PermissionError):
        Greenhouse("demo", http.MockTransport(lambda _: None))
    with pytest.raises(TypeError):
        Greenhouse("demo", object(), enable_fixtures=True)
    for config in (
        {"requests": True},
        {"requests": 0},
        {"max_rows": 0},
        {"retries": 5},
    ):
        with pytest.raises(ValueError):
            fixture({}, **config)


def test_normalization_and_prospect_exclusion():
    (item,) = fixture(board([ROW, {"id": 456, "internal_job_id": None}])).scan()
    assert (item.external_id, item.title, item.url) == (
        "123",
        "Engineer",
        ROW["absolute_url"],
    )
    assert item.updated_at == datetime(2026, 1, 2, 1, 4, 5, tzinfo=UTC)
    assert item.created_at is item.posted_at is item.apply_url is None


@pytest.mark.parametrize(
    "payload",
    [
        board([ROW, ROW]),
        board([ROW]) | {"meta": {"total": 2}},
        board([]) | {"meta": {"total": False}},
        board([]) | {"next": "another"},
        board([]) | {"errors": ["temporarily unavailable"]},
        board([ROW]) | {"partial": True},
        board([]) | {"meta": {"total": 0, "hasMore": True}},
        board([ROW]) | {"meta": {"total": 1, "nextCursor": "more"}},
        board([ROW | {"absolute_url": "https://boards.greenhouse.io/other/jobs/123"}]),
        board([ROW | {"id": True}]),
        board([ROW | {"internal_job_id": False}]),
        board([ROW | {"updated_at": "2026-01-01"}]),
        board([ROW | {"title": " "}]),
        board([{"id": 12}]),
        board([ROW | {"updated_at": "2026-01-01T00:00:00+00:60"}]),
        {},
        None,
    ],
)
def test_bad_snapshot(payload):
    with pytest.raises(IncompleteScan):
        fixture(payload).scan()


@pytest.mark.parametrize("header", ["X-Total-Count", "Content-Length"])
def test_unhandled_count_header(header):
    adapter = fixture({})
    adapter.transport = http.MockTransport(
        lambda _: http.Response(200, json=board([]), headers={header: "1"})
    )
    with pytest.raises(IncompleteScan, match="invalid_response"):
        adapter.scan()


def test_retry_budget_and_redirect():
    waits = []
    seen = []

    def request(req: http.Request) -> http.Response:
        assert (
            req.method == "GET"
            and str(req.url) == "https://boards-api.greenhouse.io/v1/boards/demo/jobs"
        )
        assert "authorization" not in req.headers
        seen.append(1)
        if len(seen) == 1:
            return http.Response(429, headers={"Retry-After": "5"})
        return http.Response(200, json=board([]))

    adapter = Greenhouse(
        "demo", http.MockTransport(request), enable_fixtures=True, sleep=waits.append
    )
    assert adapter.scan() == [] and waits == [5] and len(seen) == 2
    for status, reason in [(302, "http_error"), (429, "deferred")]:
        adapter.transport = http.MockTransport(
            lambda _, status=status: http.Response(
                status, headers={"Retry-After": "120"}
            )
        )
        with pytest.raises(IncompleteScan, match=reason):
            adapter.scan()

    def offline(req: http.Request) -> http.Response:
        raise http.ReadTimeout("fixture")

    adapter.transport = http.MockTransport(offline)
    with pytest.raises(IncompleteScan, match="retry_exhausted"):
        adapter.scan()
    assert len(waits) == 3


@pytest.mark.parametrize(
    "value,seconds", [("86400", 86400), ("bogus", None), ("604801", None)]
)
def test_retry_delay_on_last_attempt(value, seconds):
    from backend.collection.retry import DeferredScan

    adapter = Greenhouse(
        "demo",
        http.MockTransport(
            lambda _: http.Response(429, headers={"Retry-After": value})
        ),
        enable_fixtures=True,
        requests=1,
    )
    with pytest.raises(DeferredScan) as exc:
        adapter.scan()
    assert exc.value.seconds == seconds
