"""Listed-only Ashby fixture snapshots, restricted to canonical job links."""

import re
from datetime import UTC, datetime

from backend.collection import IncompleteScan, Posting
from backend.collection.snapshot import SnapshotBoard


class Ashby(SnapshotBoard):
    kind = "ashby"
    endpoint = "https://api.ashbyhq.com/posting-api/job-board/{board}"

    def _postings(self, body: dict) -> list[Posting]:
        rows = body["jobs"]
        if (
            body["apiVersion"] != "1"
            or set(body) != {"apiVersion", "jobs"}
            or not isinstance(rows, list)
            or len(rows) > self.max_rows
        ):
            raise IncompleteScan("invalid_page")
        seen = set()
        postings = []
        prefix = f"https://jobs.ashbyhq.com/{self.board}/"
        for row in rows:
            url = row["jobUrl"]
            listed = row["isListed"]
            if (
                not isinstance(url, str)
                or not url.startswith(prefix)
                or type(listed) is not bool
            ):
                raise IncompleteScan("invalid_listing")
            key = url[len(prefix) :]
            if not re.fullmatch("[a-zA-Z0-9_-]{1,128}", key) or (
                "id" in row and row["id"] != key
            ):
                raise IncompleteScan("invalid_listing")
            if key in seen:
                raise IncompleteScan("duplicate_id")
            seen.add(key)
            if not listed:
                continue
            title, stamp, apply = row["title"], row["publishedAt"], row["applyUrl"]
            if (
                not isinstance(title, str)
                or not title.strip()
                or len(title) > 512
                or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in title)
                or apply != url + "/application"
                or not isinstance(stamp, str)
                or not re.fullmatch(
                    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",
                    stamp,
                )
            ):
                raise IncompleteScan("invalid_listing")
            published = datetime.fromisoformat(stamp).astimezone(UTC)
            postings.append(Posting(key, title.strip(), url, apply, None, published))
        return postings
