from datetime import UTC, datetime

import httpx2 as http
import pytest

from backend.collection import IncompleteScan
from backend.collection.ashby import Ashby

BOARD = "https://jobs.ashbyhq.com/ash-demo"
URL = BOARD + "/role-123"
ROW = {
    "jobUrl": URL,
    "applyUrl": URL + "/application",
    "title": " Engineer ",
    "publishedAt": "2026-01-03T01:00:00+02:00",
    "isListed": True,
}
BODY = {
    "apiVersion": "1",
    "jobs": [ROW, {"jobUrl": BOARD + "/hidden", "isListed": False}],
}


def fixture(payload: object, **kwargs) -> Ashby:
    return Ashby(
        "ash-demo",
        http.MockTransport(lambda _: http.Response(200, json=payload)),
        enable_fixtures=True,
        **kwargs,
    )


def test_listed_only():
    (item,) = fixture(BODY).scan()
    assert (item.external_id, item.title, item.url, item.apply_url) == (
        "role-123",
        "Engineer",
        URL,
        URL + "/application",
    )
    assert item.posted_at == datetime(2026, 1, 2, 23, tzinfo=UTC)
    assert item.created_at is item.updated_at is None
    with pytest.raises(IncompleteScan):
        fixture(BODY, max_rows=1).scan()
    with pytest.raises(PermissionError):
        Ashby("ash-demo", http.MockTransport(lambda _: None))
    with pytest.raises(TypeError):
        Ashby("ash-demo", object(), enable_fixtures=True)


@pytest.mark.parametrize(
    "change",
    [
        {"apiVersion": "2"},
        {"next": "more"},
        {"jobs": [ROW, ROW]},
        {"jobs": None},
        {"jobs": [ROW, {"jobUrl": URL, "isListed": False}]},
    ],
)
def test_bad_snapshot(change):
    with pytest.raises(IncompleteScan):
        fixture(BODY | change).scan()


@pytest.mark.parametrize(
    "change",
    [
        {"isListed": 1},
        {"isListed": "false"},
        {"id": "different"},
        {"jobUrl": URL + "?token=x"},
        {"jobUrl": BOARD + "/../test"},
        {"applyUrl": "https://other.invalid/apply"},
        {"publishedAt": "2026-01-03"},
        {"title": " "},
    ],
)
def test_invalid_row(change):
    with pytest.raises(IncompleteScan):
        fixture(BODY | {"jobs": [ROW | change]}).scan()


def test_duplicate_json_keys():
    adapter = Ashby(
        "ash-demo",
        http.MockTransport(
            lambda _: http.Response(
                200,
                headers={"content-type": "application/json"},
                content=b'{"apiVersion":"1","jobs":[],"jobs":[]}',
            )
        ),
        enable_fixtures=True,
    )
    with pytest.raises(IncompleteScan, match="invalid_response"):
        adapter.scan()
