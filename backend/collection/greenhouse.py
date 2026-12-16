"""Opt-in Greenhouse job list fixtures."""

import re
from datetime import UTC, datetime

from backend.collection import IncompleteScan, Posting
from backend.collection.snapshot import SnapshotBoard


class Greenhouse(SnapshotBoard):
    kind = "greenhouse"
    endpoint = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs"

    def _postings(self, body: dict) -> list[Posting]:
        rows = body["jobs"]
        metadata = body["meta"]
        total = metadata["total"]
        if (
            not isinstance(rows, list)
            or type(total) is not int
            or len(rows) != total
            or total > self.max_rows
            or set(body) != {"jobs", "meta"}
            or set(metadata) != {"total"}
        ):
            raise IncompleteScan("invalid_page")
        seen = set()
        postings = []
        for row in rows:
            key = row["id"]
            if type(key) is not int or not 0 < key < 2**63:
                raise IncompleteScan("invalid_listing")
            if key in seen:
                raise IncompleteScan("duplicate_id")
            seen.add(key)
            internal = row["internal_job_id"]
            if internal is None:
                continue
            title, url, stamp = row["title"], row["absolute_url"], row["updated_at"]
            if (
                type(internal) is not int
                or not 0 < internal < 2**63
                or not isinstance(title, str)
                or not title.strip()
                or len(title) > 512
                or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in title)
                or url
                not in (
                    f"https://boards.greenhouse.io/{self.board}/jobs/{key}",
                    f"https://job-boards.greenhouse.io/{self.board}/jobs/{key}",
                )
                or not isinstance(stamp, str)
                or not re.fullmatch(
                    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",
                    stamp,
                )
            ):
                raise IncompleteScan("invalid_listing")
            updated = datetime.fromisoformat(stamp).astimezone(UTC)
            postings.append(
                Posting(
                    str(key),
                    title.strip(),
                    url,
                    None,
                    None,
                    None,
                    updated_at=updated,
                )
            )
        return postings
