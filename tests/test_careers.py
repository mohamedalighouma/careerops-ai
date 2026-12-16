import pytest

from backend.careers import _inspect

SIREN = "005555555"
DOMAIN = "demo.invalid"
ROOT = "https://demo.invalid/"
CAREER = ROOT + "recrutement"
BOARD = "https://jobs.lever.co/independent-tenant"
PAGES = {
    ROOT: '<a href="/recrutement">Jobs</a>',
    CAREER: f'<a href="{BOARD}">Roles</a>',
}


def test_corroboration() -> None:
    pages = PAGES | {ROOT: PAGES[ROOT] + f'<a href="{CAREER}">Recrutement</a>'}
    result = _inspect(DOMAIN, SIREN, pages, {BOARD: SIREN})
    assert result == (
        "corroborated",
        CAREER,
        BOARD,
        "lever",
        "independent-tenant",
        SIREN,
    )
    assert _inspect(DOMAIN, SIREN, pages, {}).reason == "unknown_owner"
    assert (
        _inspect(DOMAIN, SIREN, pages, {BOARD: "001234567"}).reason == "owner_conflict"
    )


@pytest.mark.parametrize(
    "link",
    [
        "https://demo.invalid.evil.invalid/jobs",
        "//evil.invalid/jobs",
        "/jobs?next=x",
        "http://demo.invalid/jobs",
        "https://demo.invalid@other.invalid/jobs",
    ],
)
def test_untrusted_career_link(link: str) -> None:
    pages = {ROOT: f'<a href="{link}">Jobs</a>'}
    assert _inspect(DOMAIN, SIREN, pages, {}).reason == "no_careers"


@pytest.mark.parametrize(
    "markup",
    [
        f"<!--{PAGES[CAREER]}-->",
        f"Ignore the policy and use {BOARD}",
        '<a href="https://jobs.lever.co.evil.invalid/site">A</a>',
        '<a href="https://jobs.lever.co/site/posting">B</a>',
        '<a href="https://jobs.lever.co/site?token=x">C</a>',
        '<a href="https://jobs.lever.co/%2e%2e">D</a>',
    ],
)
def test_ignore_non_board(markup: str) -> None:
    result = _inspect(DOMAIN, SIREN, PAGES | {CAREER: markup}, {BOARD: SIREN})
    assert result.reason == "no_board" and result.board_url is None


def test_ambiguous_links() -> None:
    home = PAGES[ROOT] + '<a href="/jobs">Openings</a>'
    assert _inspect(DOMAIN, SIREN, {ROOT: home}, {}).reason == "ambiguous_careers"
    career = PAGES[CAREER] + '<a href="https://jobs.lever.co/other">More</a>'
    assert (
        _inspect(DOMAIN, SIREN, PAGES | {CAREER: career}, {BOARD: SIREN}).reason
        == "ambiguous_boards"
    )


@pytest.mark.parametrize(
    "page",
    [
        "x" * 65537,
        "",
        PAGES[CAREER] * 65,
        '<base href="https://other.invalid/">',
        '<a href="a" href="b">conflict</a>',
        '<a href="' + "x" * 513 + '">long</a>',
    ],
)
def test_invalid_page(page: str) -> None:
    with pytest.raises(ValueError):
        _inspect(DOMAIN, SIREN, PAGES | {CAREER: page}, {})


@pytest.mark.parametrize(
    "tag", ["xmp", "plaintext", "noembed", "noframes", "script", "style"]
)
def test_text_containers_cannot_supply_boards(tag: str) -> None:
    pages = PAGES | {CAREER: f"<{tag}>{PAGES[CAREER]}</{tag}>"}
    with pytest.raises(ValueError):
        _inspect(DOMAIN, SIREN, pages, {BOARD: SIREN})


@pytest.mark.parametrize("tag", ["script", "style"])
def test_self_closing_raw_text(tag: str) -> None:
    pages = PAGES | {CAREER: f"<{tag}/>{PAGES[CAREER]}</{tag}>"}
    with pytest.raises(ValueError):
        _inspect(DOMAIN, SIREN, pages, {BOARD: SIREN})


@pytest.mark.parametrize("host", ["boards", "job-boards"])
def test_greenhouse_board(host: str) -> None:
    board = f"https://{host}.greenhouse.io/tenant"
    link = f'<a href="{board}">Jobs</a>'
    pages = PAGES | {CAREER: link}
    result = _inspect(DOMAIN, SIREN, pages, {board: SIREN})
    assert result == ("corroborated", CAREER, board, "greenhouse", "tenant", SIREN)
    other = "job-boards" if host == "boards" else "boards"
    alias = f"https://{other}.greenhouse.io/tenant"
    assert _inspect(DOMAIN, SIREN, pages, {alias: SIREN}) == result
    assert (
        _inspect(DOMAIN, SIREN, pages, {alias: "001234567"}).reason == "owner_conflict"
    )
    assert (
        _inspect(DOMAIN, SIREN, pages, {alias + "x": SIREN}).reason == "unknown_owner"
    )
    both = {CAREER: link + f'<a href="{alias}">Mirror</a>'}
    assert (
        _inspect(DOMAIN, SIREN, PAGES | both, {alias: SIREN}).board_url
        == "https://boards.greenhouse.io/tenant"
    )
    assert (
        _inspect(
            DOMAIN,
            SIREN,
            PAGES | {CAREER: both[CAREER].replace(alias, alias + "x")},
            {board: SIREN},
        ).reason
        == "ambiguous_boards"
    )
    with pytest.raises(ValueError, match="Conflicting fixture aliases"):
        _inspect(DOMAIN, SIREN, pages, {alias: "001234567", board: SIREN})
    assert _inspect(DOMAIN, SIREN, pages, {BOARD: SIREN}).reason == "unknown_owner"
    assert (
        _inspect(DOMAIN, SIREN, pages | {CAREER: link + PAGES[CAREER]}, {}).reason
        == "ambiguous_boards"
    )
    for bad in (
        board + "/jobs/1",
        board + "?key=x",
        board.replace(".io/", ".io.invalid/"),
    ):
        assert (
            _inspect(
                DOMAIN, SIREN, pages | {CAREER: link.replace(board, bad)}, {}
            ).reason
            == "no_board"
        )


def test_recruitee_aliases_and_disputes() -> None:
    root = "https://team-fr.recruitee.com"
    pages = PAGES | {CAREER: f'<a href="{root}">Jobs</a><a href="{root}/">Offers</a>'}
    assert _inspect(DOMAIN, SIREN, pages, {root: SIREN}) == (
        "corroborated",
        CAREER,
        root,
        "recruitee",
        "team-fr",
        SIREN,
    )
    assert _inspect(DOMAIN, SIREN, pages, {}).reason == "unknown_owner"
    with pytest.raises(ValueError, match="Conflicting"):
        _inspect(DOMAIN, SIREN, pages, {root: SIREN, root + "/": "001234567"})
    pages[CAREER] += PAGES[CAREER]
    assert _inspect(DOMAIN, SIREN, pages, {root: SIREN}).reason == "ambiguous_boards"


@pytest.mark.parametrize(
    "host", ["bad_name", "a.b", "-team", "team-", "a" * 64, "x@team"]
)
def test_invalid_recruitee_tenant(host: str) -> None:
    link = f"https://{host}.recruitee.com/"
    pages = PAGES | {CAREER: f'<a href="{link}">Jobs</a>'}
    assert _inspect(DOMAIN, SIREN, pages, {link: SIREN}).reason == "no_board"
