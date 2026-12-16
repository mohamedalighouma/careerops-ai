"""Bounded JSON ATS fixtures. No live transports."""

import random
import re
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import UTC, datetime

import httpx2 as http

from backend.collection import IncompleteScan, Posting, RequestCounts
from backend.collection.retry import DeferredScan, retry_seconds


class FixtureBoard(ABC):
    max_requests = 5
    kind: str
    endpoint: str

    def __init__(
        self,
        board: str,
        transport: http.MockTransport,
        *,
        enable_fixtures: bool = False,
        requests: int = 3,
        retries: int = 2,
        max_rows: int = 1000,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if enable_fixtures is not True:
            raise PermissionError("Board fixtures disabled")
        if not isinstance(transport, http.MockTransport):
            raise TypeError("Only HTTP fixtures are enabled")
        if not isinstance(board, str) or not re.fullmatch(
            r"[a-zA-Z0-9_-]{1,80}", board
        ):
            raise ValueError("Invalid fixture board")
        if any(type(n) is not int for n in (requests, retries, max_rows)) or not (
            1 <= requests <= self.max_requests
            and 0 <= retries <= 4
            and 1 <= max_rows <= 10000
        ):
            raise ValueError("Invalid scan budget")
        self.board = board
        self.url = self.endpoint.format(board=board)
        self.transport = transport
        self.requests, self.retries, self.max_rows = requests, retries, max_rows
        self.sleep = sleep

    def scan(
        self,
        *,
        counts: RequestCounts | None = None,
        before_followup: Callable[[], None] | None = None,
    ) -> list[Posting]:
        if not isinstance(self.transport, http.MockTransport):
            raise TypeError("Only HTTP fixtures are enabled")
        with http.Client(
            transport=self.transport, trust_env=False, follow_redirects=False
        ) as client:
            remaining = self.requests

            def fetch(url: str, params: dict | None = None) -> dict:
                nonlocal remaining
                for attempt in range(self.retries + 1):
                    if not remaining:
                        raise IncompleteScan("request_budget")
                    if remaining < self.requests and before_followup is not None:
                        before_followup()
                    if counts is not None:
                        counts.record(retry=attempt > 0)
                    remaining -= 1
                    wait = None
                    try:
                        response = client.get(url, params=params)
                    except http.TransportError:
                        pass
                    else:
                        if response.status_code == 200:
                            return self._json(response)
                        if response.status_code in (401, 403):
                            raise IncompleteScan("access_denied")
                        if response.status_code not in (429, 500, 502, 503, 504):
                            raise IncompleteScan("http_error")
                        header = response.headers.get("retry-after")
                        if header is not None:
                            wait = retry_seconds(
                                header, datetime.now(UTC), response.headers.get("date")
                            )
                            if wait is None or wait > 30:
                                raise DeferredScan(wait)
                    if not remaining or attempt >= self.retries:
                        break
                    self.sleep(max(float(wait or 0), 2**attempt + random.random()))

                raise IncompleteScan("retry_exhausted")

            try:
                return self._collect(fetch)
            except (KeyError, TypeError, ValueError, RecursionError, OverflowError):
                raise IncompleteScan("invalid_response") from None

    @abstractmethod
    def _collect(self, fetch: Callable[..., dict]) -> list[Posting]: ...

    def _json(self, response: http.Response) -> dict:
        # Only the Lever offset reader reconciles this optional fixture header.
        if "x-total-count" in response.headers:
            raise IncompleteScan("invalid_response")
        body = fixture_json(response)
        if not isinstance(body, dict):
            raise IncompleteScan("invalid_response")
        return body


class SnapshotBoard(FixtureBoard):
    def _collect(self, fetch: Callable[..., dict]) -> list[Posting]:
        return self._postings(fetch(self.url))

    @abstractmethod
    def _postings(self, body: dict) -> list[Posting]: ...


def fixture_json(response: http.Response) -> object:
    """Only complete JSON pages under the fixture pagination contract."""
    # Fixtures use plain JSON. Decoded bytes cannot verify an encoded wire size.
    size = len(response.content)
    declared = response.headers.get("content-length")
    if (
        size > 2_000_000
        or response.headers.get("content-encoding", "identity").strip().lower()
        != "identity"
        or (
            declared is not None
            and (
                "transfer-encoding" in response.headers
                or not re.fullmatch(r"[0-9]+", declared)
                or (declared.lstrip("0") or "0") != str(size)
            )
        )
        or response.headers.get("content-type", "").split(";")[0].strip().lower()
        != "application/json"
        or any(
            header in response.headers
            for header in (
                "link",
                "content-range",
                "x-next-page",
                "x-next-cursor",
                "x-has-more",
                "x-total-pages",
            )
        )
    ):
        raise IncompleteScan("invalid_response")
    return response.json(object_pairs_hook=_unique, parse_constant=_reject_constant)


def _reject_constant(_: str) -> None:
    raise ValueError("Invalid JSON constant")


def _unique(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field")
    return result


def optional_timestamp(value: object) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",
        value,
    ):
        raise IncompleteScan("invalid_listing")
    return datetime.fromisoformat(value).astimezone(UTC)
