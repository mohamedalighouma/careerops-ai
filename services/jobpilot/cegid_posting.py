"""Read reviewed Cegid vacancies from their official structured data."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from lever import CEGID_POSTINGS, Blocked, NoRedirect, Posting, normalize


class PostingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_json = False
        self.scripts: list[str] = []
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            self.in_json = dict(attrs).get("type") == "application/ld+json"

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.in_json = False

    def handle_data(self, data: str) -> None:
        if self.in_json:
            self.scripts.append(data)
        else:
            self.text.append(data)


def parse_cegid_posting(html: str, ref: str) -> Posting:
    parser = PostingParser()
    parser.feed(html)
    try:
        records = [json.loads(script) for script in parser.scripts]
        matches = [
            record
            for record in records
            if isinstance(record, dict) and record.get("@type") == "JobPosting"
        ]
        if len(matches) != 1:
            raise ValueError
        item = matches[0]
        _, identifier, title = CEGID_POSTINGS[ref]
        address = item["jobLocation"]["address"]
        expires = datetime.fromisoformat(item["validThrough"].replace("Z", "+00:00"))
        if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
            raise Blocked("JOB_CLOSED")
        if (
            item["identifier"]["value"] != identifier
            or item["hiringOrganization"]["name"] != "Cegid"
            or normalize(item["title"]) != normalize(title)
            or address["addressCountry"] != "France"
            or "FULL_TIME" not in item["employmentType"]
            or not re.search(r"\bCDI\b", " ".join(parser.text), re.I)
            or not re.search(r"\bPostuler\b", " ".join(parser.text), re.I)
        ):
            raise Blocked("INVALID_POSTING")
        description = PostingParser()
        description.feed(item["description"])
        # Cegid's structured description omits the separate qualifications block.
        profile = re.search(
            r'<section\b[^>]*\bid="profile"[^>]*>(.*?)</section>', html, re.I | re.S
        )
        if profile:
            description.feed(profile.group(1))
        return Posting(
            "FR0062",
            ref,
            item["title"],
            address["addressLocality"],
            " ".join(description.text),
            "FR",
            "CDI",
        )
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise Blocked("INVALID_POSTING") from error


def verify_cegid(url: str, ref: str) -> Posting:
    try:
        with build_opener(NoRedirect()).open(
            Request(url, headers={"User-Agent": "JobPilot/1.0", "Accept": "text/html"}), timeout=20
        ) as response:
            data = response.read(3_000_001)
        if len(data) > 3_000_000:
            raise Blocked("INVALID_POSTING")
        return parse_cegid_posting(data.decode("utf-8"), ref)
    except HTTPError as error:
        code = {404: "JOB_CLOSED", 410: "JOB_CLOSED", 429: "RATE_LIMITED"}.get(
            error.code, "POSTING_UNAVAILABLE"
        )
        raise Blocked(code) from error
    except (OSError, UnicodeError) as error:
        raise Blocked("POSTING_UNAVAILABLE") from error
