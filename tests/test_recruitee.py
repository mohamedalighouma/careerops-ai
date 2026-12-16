from datetime import UTC, datetime

import httpx2 as http
import pytest

from backend.collection import IncompleteScan, RequestCounts
from backend.collection.recruitee import Recruitee

URL = "https://demo-fr.recruitee.com/o/devops"
OFFER = {
    "id": 19,
    "slug": "devops",
    "title": " DevOps ",
    "kind": "job",
    "status": "published",
    "careers_url": URL,
    "careers_apply_url": URL + "/c/new",
    "published_at": "2026-01-03T01:00:00+02:00",
}
BODY = {"offers": [OFFER]}


def fixture(payload: object = BODY, status: int = 200) -> Recruitee:
    return Recruitee(
        "demo-fr",
        http.MockTransport(lambda _: http.Response(status, json=payload)),
        enable_fixtures=True,
    )


def test_mock_only():
    with pytest.raises(PermissionError):
        Recruitee("demo", http.MockTransport(lambda _: http.Response(401)))
    with pytest.raises(TypeError):
        Recruitee("demo", None, enable_fixtures=True)
    for name in ("bad_domain", "a.b", "-demo", "a" * 64):
        with pytest.raises(ValueError):
            Recruitee(name, None, enable_fixtures=True)


def test_retry_and_normalize():
    def respond(request: http.Request) -> http.Response:
        assert str(request.url) == "https://demo-fr.recruitee.com/api/offers/"
        assert "x-careers-sites-token" not in request.headers
        if counts.attempts == 1:
            return http.Response(503)
        return http.Response(200, json=BODY)

    counts = RequestCounts()
    adapter = Recruitee(
        "demo-fr",
        http.MockTransport(respond),
        enable_fixtures=True,
        sleep=lambda _: None,
    )
    (item,) = adapter.scan(counts=counts)
    assert counts == RequestCounts(2, 1)
    assert (item.external_id, item.title, item.url, item.apply_url) == (
        "19",
        "DevOps",
        URL,
        URL + "/c/new",
    )
    assert item.posted_at == datetime(2026, 1, 2, 23, tzinfo=UTC)
    assert item.created_at is None and item.updated_at is None


@pytest.mark.parametrize(
    "change",
    [
        {"id": True},
        {"status": "internal"},
        {"kind": "talent_pool"},
        {"careers_url": URL + "?token=x"},
        {"careers_apply_url": "https://elsewhere.invalid/"},
        {"title": "\n"},
        {"published_at": "2026-01-01"},
        {"slug": "../other"},
    ],
)
def test_bad_row_invalidates_snapshot(change):
    with pytest.raises(IncompleteScan):
        fixture({"offers": [OFFER | change]}).scan()


@pytest.mark.parametrize(
    "payload",
    [
        BODY | {"next": 2},
        {"offers": [OFFER, OFFER]},
        {"offers": [OFFER, OFFER | {"id": 20}]},
    ],
)
def test_ambiguous_snapshot(payload):
    with pytest.raises(IncompleteScan):
        fixture(payload).scan()
