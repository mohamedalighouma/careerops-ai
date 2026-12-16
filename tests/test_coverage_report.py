import pytest

from backend import coverage_report as cli


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--reservations"],
        ["--fixtures", "private-marker"],
        ["--fixtures", "--reservations", "2026-01-01", "2026-01-02"],
        ["--fixtures", "--reservations", "2026-01-01T00:00Z", "2026-01-02T00:01Z"],
        ["--fixtures", "--reservations", "2026-01-01T00:00Z", "2026-01-01T01:00+01:00"],
        ["--fixtures", "--reservations", "2026-01-01T01:00Z", "2026-01-01T00:00Z"],
    ],
)
def test_bad_arguments_never_connect(args, monkeypatch, capsys):
    monkeypatch.setattr(
        cli, "database_url", lambda: pytest.fail("unexpected database access")
    )
    assert cli.main(args) == 2
    output = capsys.readouterr()
    assert (
        not output.out and "Usage" in output.err and "private-marker" not in output.err
    )


def test_database_failure_is_redacted(monkeypatch, capsys):
    def fail():
        raise cli.sa.exc.SQLAlchemyError("private-marker")

    monkeypatch.setattr(cli, "database_url", fail)
    assert cli.main(["--fixtures"]) == 1
    output = capsys.readouterr()
    assert (
        not output.out
        and "unavailable" in output.err
        and "private-marker" not in output.err
    )
