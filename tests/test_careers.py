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
