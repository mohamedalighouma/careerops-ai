from datetime import UTC, datetime

import httpx2 as http
import pytest

from backend.collection import IncompleteScan
from backend.collection.lever import Lever

ROW = {"id": "a", "text": "Engineer", "hostedUrl": "https://jobs.lever.co/sample/a"}


def fixture(*pages: object) -> Lever:
    queue = iter(pages)

    def reply(request: http.Request) -> http.Response:
        value = next(queue)
        if isinstance(value, Exception):
            raise value
        if isinstance(value, http.Response):
            return value
        return http.Response(200, json=value)

    return Lever("sample", http.MockTransport(reply), sleep=lambda _: None)


def test_pagination_retry_and_unknowns() -> None:
    delays: list[float] = []
    offsets = []

    def reply(request: http.Request) -> http.Response:
        assert request.method == "GET" and request.url.host == "api.lever.co"
        assert request.url.path == "/v0/postings/sample"
        assert (
            request.url.params["mode"] == "json" and request.url.params["limit"] == "2"
        )
        offsets.append(request.url.params["skip"])
        if len(offsets) == 1:
            return http.Response(429, headers={"Retry-After": "3"})
        if len(offsets) == 2:
            return http.Response(200, json=[ROW])
        if len(offsets) == 3:
            return http.Response(503)
        if len(offsets) == 4:
            return http.Response(
                200,
                json=[
                    {
                        "id": "b",
                        "text": "Second",
                        "hostedUrl": "https://jobs.lever.co/sample/b",
                        "applyUrl": "https://jobs.lever.co/sample/b/apply",
                        "createdAt": 0,
                        "postedAt": 1000,
                    }
                ],
            )
        return http.Response(200, json=[])

    first, second = Lever(
        "sample", http.MockTransport(reply), limit=2, sleep=delays.append
    ).scan()
    assert offsets == ["0", "0", "1", "1", "2"]
    assert delays[0] == 3 and 1 <= delays[1] < 2
    assert first.created_at is first.posted_at is first.apply_url is None
    assert second.created_at == datetime(1970, 1, 1, tzinfo=UTC)
    assert second.posted_at == datetime(1970, 1, 1, 0, 0, 1, tzinfo=UTC)
    assert second.apply_url == "https://jobs.lever.co/sample/b/apply"


@pytest.mark.parametrize(
    "pages",
    [
        ([ROW], [ROW]),
        ([ROW, ROW],),
        ([ROW], {}),
        ([ROW | {"text": " "}],),
        ([ROW | {"id": 123}],),
        ([ROW | {"createdAt": True}],),
        ([ROW | {"hostedUrl": "https://jobs.lever.co.evil.invalid/sample/a"}],),
        ([ROW | {"applyUrl": "http://127.0.0.1/"}],),
        (http.Response(302),),
        (http.Response(429, headers={"Retry-After": "99"}),),
        (
            http.Response(
                200, content=b"[", headers={"Content-Type": "application/json"}
            ),
        ),
        (http.ReadTimeout("timeout"),) * 3,
    ],
)
def test_incomplete(pages: tuple) -> None:
    with pytest.raises(IncompleteScan):
        fixture(*pages).scan()


def test_limits() -> None:
    with pytest.raises(TypeError):
        Lever("sample", None)
    with pytest.raises(ValueError):
        Lever("../other", http.MockTransport(lambda _: http.Response(200)))
    with pytest.raises(IncompleteScan, match="budget"):
        Lever(
            "sample",
            http.MockTransport(lambda _: http.Response(200, json=[ROW])),
            requests=1,
        ).scan()
