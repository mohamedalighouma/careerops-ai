"""Synthetic, per-message CareerOps-Jobs digests. No mailbox or HTTP client."""

import re
from collections.abc import Callable, Collection
from dataclasses import dataclass
from html.parser import HTMLParser

from backend.collection import IncompleteScan

LABEL = "CareerOps-Jobs"
# Only fixture destinations. Drop known marketing tags, never signed queries.
_DESTINATION = re.compile(
    r"(?P<url>https://(?P<publisher>[a-z][a-z0-9-]{0,40})\.invalid/jobs/"
    r"(?P<key>[a-zA-Z0-9_-]{1,100}))"
    r"(?:\?utm_(?:source|medium|campaign)=[a-zA-Z0-9_-]{1,64}"
    r"(?:&utm_(?:source|medium|campaign)=[a-zA-Z0-9_-]{1,64}){0,2})?"
)


@dataclass(frozen=True)
class VacancyLink:
    publisher: str
    external_id: str
    url: str
    channel: str = "gmail"


class _Digest(HTMLParser):
    def __init__(self, publishers: Collection[str]) -> None:
        super().__init__()
        self.publishers = publishers
        self.links: dict[str, VacancyLink] = {}
        self.anchors = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        self.anchors += 1
        if self.anchors > 128:
            raise IncompleteScan("digest_link_budget")
        urls = [value for key, value in attrs if key == "href"]
        if len(urls) != 1 or not urls[0]:
            return
        match = _DESTINATION.fullmatch(urls[0])
        if match and match["publisher"] in self.publishers:
            self.links[match["url"]] = VacancyLink(
                match["publisher"], match["key"], match["url"]
            )


def fixture_digest(
    labels: frozenset[str],
    read_html: Callable[[], str],
    publishers: frozenset[str],
    *,
    enable_fixtures: bool = False,
) -> tuple[VacancyLink, ...]:
    """Extract candidates only. Caller verifies current job eligibility and identity."""
    if enable_fixtures is not True:
        raise PermissionError("Digest fixtures disabled")
    if not isinstance(labels, frozenset) or LABEL not in labels:
        return ()
    html = read_html()
    if not isinstance(html, str) or len(html) > 131072 or len(html.encode()) > 131072:
        raise IncompleteScan("digest_size")
    parser = _Digest(publishers)
    parser.feed(html)
    parser.close()
    return tuple(parser.links.values())
