"""Synthetic Careers Site offers only. No account access or live requests."""

import re

from backend.collection import IncompleteScan, Posting
from backend.collection.snapshot import SnapshotBoard, optional_timestamp

RECRUITEE_TENANT = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"


class Recruitee(SnapshotBoard):
    kind = "recruitee"
    endpoint = "https://{board}.recruitee.com/api/offers/"

    def __init__(self, board: str, *args, **kwargs) -> None:
        if not isinstance(board, str) or not re.fullmatch(RECRUITEE_TENANT, board):
            raise ValueError("Invalid fixture tenant")
        super().__init__(board, *args, **kwargs)

    def _postings(self, body: dict) -> list[Posting]:
        rows = body["offers"]
        if (
            set(body) != {"offers"}
            or not isinstance(rows, list)
            or len(rows) > self.max_rows
        ):
            raise IncompleteScan("invalid_page")
        ids: set[int] = set()
        links: set[str] = set()
        postings = []
        for row in rows:
            key, slug, title = row["id"], row["slug"], row["title"]
            if (
                type(key) is not int
                or not 0 < key < 2**63
                or not isinstance(slug, str)
                or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)
                or len(slug) > 200
                or not isinstance(title, str)
                or not title.strip()
                or len(title) > 512
                or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in title)
                or row["kind"] != "job"
                or row["status"] != "published"
            ):
                raise IncompleteScan("invalid_listing")
            url = f"https://{self.board}.recruitee.com/o/{slug}"
            if row["careers_url"] != url or row["careers_apply_url"] != url + "/c/new":
                raise IncompleteScan("invalid_listing")
            if key in ids or url in links:
                raise IncompleteScan("duplicate_id")
            ids.add(key)
            links.add(url)
            postings.append(
                Posting(
                    str(key),
                    title.strip(),
                    url,
                    row["careers_apply_url"],
                    optional_timestamp(row.get("created_at")),
                    optional_timestamp(row.get("published_at")),
                    updated_at=optional_timestamp(row.get("updated_at")),
                )
            )
        return postings
