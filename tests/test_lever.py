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


def counted(rows: list, total: str) -> http.Response:
    return http.Response(200, json=rows, headers={"X-Total-Count": total})


@pytest.mark.parametrize("total", ["0", "2", "-1", "1.0", "1, 1", "9" * 100])
def test_inconsistent_snapshot_count(total: str) -> None:
    with pytest.raises(IncompleteScan, match="invalid_total"):
        fixture(counted([ROW], total), []).scan()


def test_count_agreement_across_pages_and_retries() -> None:
    assert len(fixture(counted([ROW], "1"), http.Response(503), []).scan()) == 1
    assert fixture(counted([], "0")).scan() == []
    with pytest.raises(IncompleteScan, match="invalid_total"):
        fixture(counted([ROW], "2"), counted([], "1")).scan()
    with pytest.raises(IncompleteScan, match="invalid_total"):
        fixture([ROW], counted([], "3")).scan()


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Length": "3"},
        {"Content-Length": "1"},
        {"Content-Length": "+2"},
        {"Content-Length": "2, 2"},
        {"Content-Length": "2", "Transfer-Encoding": "chunked"},
        {"Content-Encoding": "unknown"},
    ],
)
def test_invalid_terminal_size_cannot_complete_a_scan(headers):
    with pytest.raises(IncompleteScan, match="invalid_response"):
        fixture([ROW], http.Response(200, json=[], headers=headers)).scan()


def test_content_length_measures_utf8_bytes():
    import json

    row = ROW | {"text": "Développeur"}
    body = json.dumps([row], ensure_ascii=False).encode()
    headers = {"Content-Type": "application/json", "Content-Length": str(len(body))}
    assert (
        fixture(http.Response(200, content=body, headers=headers), []).scan()[0].title
        == row["text"]
    )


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


@pytest.mark.parametrize(
    "header",
    [
        "Link",
        "Content-Range",
        "X-Next-Page",
        "X-Next-Cursor",
        "X-Has-More",
        "X-Total-Pages",
    ],
)
def test_ambiguous_end_of_scan(header: str) -> None:
    with pytest.raises(IncompleteScan, match="invalid_response"):
        fixture([ROW], http.Response(200, json=[], headers={header: "2"})).scan()


@pytest.mark.parametrize(
    "extra",
    ['"id":"wrong"', '"other":{"k":1,"k":2}', '"other":NaN', '"other":Infinity'],
)
def test_ambiguous_json(extra: str) -> None:
    body = (
        "[{"
        + extra
        + ',"id":"a","text":"Engineer","hostedUrl":"https://jobs.lever.co/sample/a"}]'
    )
    response = http.Response(
        200, content=body, headers={"content-type": "application/json"}
    )
    with pytest.raises(IncompleteScan, match="malformed_json"):
        fixture(response, []).scan()


@pytest.mark.parametrize(
    "config", [{"requests": True}, {"limit": 1.5}, {"retries": False}]
)
def test_exact_budget_types(config: dict) -> None:
    with pytest.raises(ValueError, match="budget"):
        Lever("sample", http.MockTransport(lambda _: http.Response(200)), **config)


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
