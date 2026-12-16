"""Inspect a bounded synthetic home page, career page and board directory."""

import re
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import NamedTuple

import sqlalchemy as sa

from backend.discovery import current_domain
from backend.schema import career_checks, companies

CAREERS = ("/careers", "/jobs", "/recrutement", "/carrieres")
GREENHOUSE_ROOTS = (
    "https://boards.greenhouse.io/",
    "https://job-boards.greenhouse.io/",
)
RECRUITEE_TENANT = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
BOARD = re.compile(
    rf"https://(?P<subdomain>{RECRUITEE_TENANT})\.recruitee\.com/?|"
    r"https://(?P<host>jobs\.lever\.co|jobs\.ashbyhq\.com|(?:job-)?boards\.greenhouse\.io|(?P<smart>careers\.smartrecruiters\.com))/(?P<tenant>[a-zA-Z0-9_-]{1,80})(?(smart)/?)"
)


def board_provider(match: re.Match[str]) -> str:
    if match["smart"]:
        return "smartrecruiters"
    if match["subdomain"]:
        return "recruitee"
    if match["host"] == "jobs.ashbyhq.com":
        return "ashby"
    return "lever" if match["host"] == "jobs.lever.co" else "greenhouse"


class Candidate(NamedTuple):
    reason: str
    career_url: str | None = None
    board_url: str | None = None
    provider: str | None = None
    tenant: str | None = None
    owner_siren: str | None = None


class _Links(HTMLParser):
    """Support plain fixture markup. Reject alternate document bases."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # HTMLParser otherwise reports apparent anchors in legacy raw-text elements.
        if tag not in {
            "html",
            "head",
            "body",
            "main",
            "header",
            "footer",
            "section",
            "nav",
            "div",
            "p",
            "span",
            "ul",
            "li",
            "a",
            "strong",
            "h1",
            "h2",
        }:
            raise ValueError("Unsupported fixture markup")
        if tag != "a":
            return
        values = [value for key, value in attrs if key == "href"]
        if not values:
            return
        if len(values) != 1 or not values[0] or len(values[0]) > 512:
            raise ValueError("Invalid fixture link")
        if len(self.links) >= 64:
            raise ValueError("Link budget exceeded")
        self.links.append(values[0])


def _links(pages: dict[str, str], url: str) -> list[str]:
    html = pages.get(url)
    if not isinstance(html, str) or not html.strip() or len(html) > 65536:
        raise ValueError("Missing or oversized fixture")
    parser = _Links()
    parser.feed(html)
    parser.close()
    return parser.links


def _inspect(
    domain: str, siren: str, pages: dict[str, str], owners: dict[str, str]
) -> Candidate:
    origin = "https://" + domain
    home = _links(pages, origin + "/")
    careers = {
        origin + path for path in CAREERS if path in home or origin + path in home
    }
    if len(careers) != 1:
        return Candidate("ambiguous_careers" if careers else "no_careers")
    career = careers.pop()
    # One identity per provider and tenant. Keep an actual linked URL,
    # choosing the same mirror regardless of link order.
    boards = {}
    for url in sorted(_links(pages, career)):
        if match := BOARD.fullmatch(url):
            key = (board_provider(match), match["subdomain"] or match["tenant"])
            boards.setdefault(key, url.removesuffix("/"))
    if len(boards) != 1:
        return Candidate("ambiguous_boards" if boards else "no_board", career)
    (provider, tenant), board = boards.popitem()
    aliases = [board]
    if provider == "greenhouse":
        aliases = [root + tenant for root in GREENHOUSE_ROOTS]
    elif provider in ("smartrecruiters", "recruitee"):
        aliases.append(board + "/")
    evidence = [owners[url] for url in aliases if url in owners]
    owner = evidence[0] if evidence else None
    if any(value != owner for value in evidence):
        raise ValueError("Conflicting fixture aliases")
    if owner is None:
        reason = "unknown_owner"
    elif not isinstance(owner, str) or not re.fullmatch(r"[0-9]{9}", owner):
        raise ValueError("Invalid owner evidence")
    else:
        reason = "corroborated" if owner == siren else "owner_conflict"
    return Candidate(
        reason,
        career,
        board,
        provider,
        tenant,
        owner,
    )


def inspect_careers(
    engine: sa.Engine,
    siren: str,
    pages: dict[str, str],
    owners: dict[str, str],
    observed: datetime,
) -> Candidate | None:
    """Append one complete fixture decision. Return None on replay or stale input."""
    if not re.fullmatch(r"[0-9]{9}", siren):
        raise ValueError("Invalid SIREN")
    if observed.utcoffset() is None or observed > datetime.now(UTC):
        raise ValueError("Invalid career observation time")
    if len(pages) > 2 or len(owners) > 1:
        raise ValueError("Fixture budget exceeded")
    checks = career_checks.c
    with engine.begin() as conn:
        conn.execute(
            sa.select(companies.c.id)
            .where(companies.c.siren == siren)
            .with_for_update()
        ).first()
        domain = conn.execute(current_domain(siren)).first()
        if domain is None or observed < domain.observed_at:
            raise ValueError("Current domain evidence required")
        latest = conn.execute(
            sa.select(career_checks)
            .where(checks.company_id == domain.company_id)
            .order_by(checks.observed_at.desc())
            .limit(1)
        ).first()
        if latest and latest.observed_at > observed:
            return None
        candidate = _inspect(domain.domain, siren, pages, owners)
        if latest and latest.observed_at == observed:
            if latest.domain_at != domain.observed_at or any(
                latest._mapping[k] != v for k, v in candidate._asdict().items()
            ):
                raise ValueError("Conflicting career replay")
            return None
        conn.execute(
            career_checks.insert().values(
                company_id=domain.company_id,
                domain_at=domain.observed_at,
                observed_at=observed.astimezone(UTC),
                **candidate._asdict(),
            )
        )
        return candidate


def current_boards(domains: sa.Select) -> sa.Select:
    """Choose the latest check per current domain before filtering its verdict."""
    domain = domains.subquery()
    checks = career_checks.c
    latest = (
        sa.select(career_checks)
        .where(
            checks.company_id == domain.c.company_id,
            checks.domain_at == domain.c.observed_at,
        )
        .order_by(checks.observed_at.desc())
        .limit(1)
        .correlate(domain)
        .lateral()
    )
    return (
        sa.select(latest)
        .select_from(domain.join(latest, sa.true()))
        .where(latest.c.reason == "corroborated")
    )


def current_board(conn: sa.Connection, siren: str) -> str | None:
    """Return a corroborated fixture URL only. This grants no collection rights."""
    boards = current_boards(current_domain(siren)).subquery()
    return conn.scalar(sa.select(boards.c.board_url))
