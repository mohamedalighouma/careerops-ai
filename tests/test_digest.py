import pytest

from backend.collection import IncompleteScan
from backend.collection.digest import LABEL, fixture_digest

PUBLISHERS = frozenset({"ats", "feed"})
SCOPED = frozenset({LABEL, "INBOX"})


def parse(html):
    return fixture_digest(SCOPED, lambda: html, PUBLISHERS, enable_fixtures=True)


def test_scope_before_body_even_in_mixed_thread():
    def forbidden():
        pytest.fail("unscoped body read")

    with pytest.raises(PermissionError):
        fixture_digest(SCOPED, forbidden, PUBLISHERS)
    for labels in [frozenset({"INBOX"}), frozenset({LABEL + "-other"})]:
        assert fixture_digest(labels, forbidden, PUBLISHERS, enable_fixtures=True) == ()


def test_multi_job_digest_tracking_and_replay():
    html = """
    <img src="https://tracking.invalid/pixel">
    <a href="https://feed.invalid/jobs/1?utm_source=news&amp;utm_medium=email">private text</a>
    <a href="https://feed.invalid/jobs/1">repeat</a>
    <a href="https://ats.invalid/jobs/1">existing</a>
    <a href="https://feed.invalid/jobs/2">second</a>
    """
    links = parse(html)
    assert [(x.publisher, x.external_id) for x in links] == [
        ("feed", "1"),
        ("ats", "1"),
        ("feed", "2"),
    ]
    assert all(x.channel == "gmail" and "?" not in x.url for x in links)
    assert "private" not in repr(links)
    known = {"https://ats.invalid/jobs/1"}
    for expected in [2, 0]:
        urls = {x.url for x in parse(html)}
        assert len(urls - known) == expected
        known.update(urls)


@pytest.mark.parametrize(
    "href",
    [
        "https://other.invalid/jobs/1",
        "https://feed.invalid/jobs/1?token=private",
        "https://feed.invalid@evil.invalid/jobs/1",
        "https://feed.invalid/jobs/1#private",
        "https://feed.invalid/jobs/1/../2",
        "/jobs/1",
    ],
)
def test_disallowed_destination(href):
    assert not parse(f'<a href="{href}">ignored</a>')


@pytest.mark.parametrize(
    "html", ['<a href="https://feed.invalid/jobs/1"></a>' * 129, "é" * 65537]
)
def test_bounded_input(html):
    with pytest.raises(IncompleteScan):
        parse(html)
