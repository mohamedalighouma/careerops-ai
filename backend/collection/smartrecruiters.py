"""Public-destination SmartRecruiters synthetic list and detail fixtures."""

import re
from collections.abc import Callable
from datetime import datetime

from backend.collection import IncompleteScan, Posting
from backend.collection.snapshot import FixtureBoard, optional_timestamp


class SmartRecruiters(FixtureBoard):
    kind = "smartrecruiters"
    endpoint = "https://api.smartrecruiters.com/v1/companies/{board}/postings"
    max_requests = 100

    def __init__(self, *args, limit: int = 50, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Invalid fixture page size")
        self.limit = limit

    def _identity(self, row: dict) -> tuple[str, str, datetime]:
        key, title = row["id"], row["name"]
        released = optional_timestamp(row["releasedDate"])
        if (
            not isinstance(key, str)
            or not re.fullmatch(r"[0-9]{1,32}", key)
            or not isinstance(title, str)
            or not title.strip()
            or len(title) > 512
            or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in title)
            or released is None
            or row["company"]["identifier"] != self.board
            or row["destination"] != "PUBLIC"
        ):
            raise IncompleteScan("invalid_listing")
        return key, title.strip(), released

    def _collect(self, fetch: Callable[..., dict]) -> list[Posting]:
        rows: dict[str, tuple[str, str, datetime]] = {}
        total = None
        while total is None or len(rows) < total:
            offset = len(rows)
            page = fetch(
                self.url,
                {"offset": offset, "limit": self.limit, "destination": "PUBLIC"},
            )
            content = page["content"]
            count = page["totalFound"]
            if (
                set(page) != {"offset", "limit", "totalFound", "content"}
                or type(count) is not int
                or not 0 <= count <= self.max_rows
                or (total is not None and count != total)
                or type(page["offset"]) is not int
                or page["offset"] != offset
                or type(page["limit"]) is not int
                or page["limit"] != self.limit
                or not isinstance(content, list)
                or len(content) != min(self.limit, count - offset)
            ):
                raise IncompleteScan("invalid_page")
            total = count
            if count + (count + self.limit - 1) // self.limit > self.requests:
                raise IncompleteScan("request_budget")
            for row in content:
                identity = self._identity(row)
                key = identity[0]
                if key in rows or row["ref"] != f"{self.url}/{key}":
                    raise IncompleteScan("invalid_listing")
                rows[key] = identity
        postings = []
        for key, identity in rows.items():
            detail = fetch(f"{self.url}/{key}")
            url = detail["postingUrl"]
            prefix = f"https://jobs.smartrecruiters.com/{self.board}/{key}-"
            if (
                self._identity(detail) != identity
                or not isinstance(url, str)
                or not url.startswith(prefix)
                or not re.fullmatch(r"[a-z0-9-]{1,200}", url[len(prefix) :])
                or detail["applyUrl"] != url + "?oga=true"
            ):
                raise IncompleteScan("invalid_listing")
            postings.append(
                Posting(key, identity[1], url, detail["applyUrl"], None, identity[2])
            )
        return postings
