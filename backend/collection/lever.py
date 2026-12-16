"""Synthetic-only Lever Postings API adapter."""

import random
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx2 as http
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.collection import IncompleteScan, Posting, RequestCounts
from backend.collection.retry import response_delay
from backend.collection.snapshot import fixture_json


class _Row(BaseModel):
    model_config = ConfigDict(strict=True)
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")
    text: str = Field(min_length=1, max_length=512)
    hostedUrl: str
    applyUrl: str | None = None
    createdAt: int | None = Field(default=None, ge=0, le=253402300799999)
    postedAt: int | None = Field(default=None, ge=0, le=253402300799999)


def _instant(ms: int | None) -> datetime | None:
    if ms is None:
        return None
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=ms)


class Lever:
    kind = "lever"

    def __init__(
        self,
        site: str,
        transport: http.MockTransport,
        *,
        limit: int = 50,
        requests: int = 50,
        retries: int = 2,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not isinstance(transport, http.MockTransport):
            raise TypeError("Only HTTP fixtures are enabled")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", site):
            raise ValueError("Invalid site")
        if any(type(n) is not int for n in (limit, requests, retries)) or not (
            1 <= limit <= 100 and 1 <= requests <= 100 and 0 <= retries <= 4
        ):
            raise ValueError("Invalid scan budget")
        self.site = site
        self.url = f"https://api.lever.co/v0/postings/{site}"
        self.transport = transport
        self.limit, self.requests, self.retries = limit, requests, retries
        self.sleep = sleep

    def _normalize(self, raw: object) -> Posting:
        row = _Row.model_validate(raw)
        expected = f"https://jobs.lever.co/{self.site}/{row.id}"
        if (
            row.hostedUrl != expected
            or row.applyUrl not in (None, expected + "/apply")
            or not row.text.strip()
            or "\x00" in row.text
        ):
            raise IncompleteScan("invalid_listing")
        return Posting(
            row.id,
            row.text.strip(),
            row.hostedUrl,
            row.applyUrl,
            _instant(row.createdAt),
            _instant(row.postedAt),
        )

    def scan(
        self,
        *,
        scheduled: bool = False,
        counts: RequestCounts | None = None,
        before_followup: Callable[[], None] | None = None,
    ) -> list[Posting]:
        if not isinstance(self.transport, http.MockTransport):
            raise TypeError("Only HTTP fixtures are enabled")
        seen: dict[str, Posting] = {}
        total: int | None = None
        attempts = 0
        with http.Client(
            transport=self.transport, trust_env=False, follow_redirects=False
        ) as client:
            for request in range(self.requests):
                if request and before_followup is not None:
                    before_followup()
                retry_after = None
                if counts is not None:
                    counts.record(retry=attempts > 0)
                try:
                    response = client.get(
                        self.url,
                        params={"mode": "json", "skip": len(seen), "limit": self.limit},
                    )
                except http.TransportError:
                    pass
                else:
                    if response.status_code == 200:
                        page = self._page(response)
                        declared = response.headers.get("x-total-count")
                        if declared is not None:
                            if not re.fullmatch(r"0|[1-9][0-9]{0,4}", declared):
                                raise IncompleteScan("invalid_total")
                            count = int(declared)
                            if total is not None and count != total:
                                raise IncompleteScan("invalid_total")
                            total = count
                        if total is not None and (
                            len(seen) + len(page) > total
                            or (not page and len(seen) != total)
                        ):
                            raise IncompleteScan("invalid_total")
                        if not page:
                            return list(seen.values())
                        for posting in page:
                            if posting.external_id in seen:
                                raise IncompleteScan("duplicate_id")
                            seen[posting.external_id] = posting
                        attempts = 0
                        continue
                    if response.status_code in (401, 403):
                        raise IncompleteScan("access_denied")
                    if response.status_code not in (429, 500, 502, 503, 504):
                        raise IncompleteScan("http_error")
                    retry_after = response_delay(
                        response.status_code,
                        response.headers.get("retry-after"),
                        response.headers.get("date"),
                        scheduled=scheduled,
                    )
                if attempts >= self.retries or request + 1 == self.requests:
                    raise IncompleteScan("retry_exhausted")
                delay = max(float(retry_after or 0), 2**attempts + random.random())
                self.sleep(delay)
                attempts += 1
        raise IncompleteScan("request_budget")

    def _page(self, response: http.Response) -> list[Posting]:
        try:
            rows = fixture_json(response)
            if not isinstance(rows, list) or len(rows) > self.limit:
                raise IncompleteScan("invalid_page")
            return [self._normalize(row) for row in rows]
        except (ValueError, ValidationError, RecursionError):
            raise IncompleteScan("malformed_json") from None
