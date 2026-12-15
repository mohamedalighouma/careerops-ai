"""Exercise domain and career decisions together on disposable PostgreSQL."""

from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa
from test_careers import BOARD, CAREER, PAGES, ROOT, SIREN

from backend.careers import current_board, inspect_careers
from backend.database import database_url
from backend.discovery import discover
from backend.schema import career_checks, companies, jobs, sources


def test_career_history() -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    day = timedelta(days=1)
    directory = {SIREN: [{"siren": SIREN, "legal_name": "Demo", "url": ROOT + "legal"}]}
    owners = {BOARD: SIREN}

    def baseline(conn: sa.Connection) -> tuple:
        return tuple(
            conn.execute(sa.select(table).order_by(table.c.id)).all()
            for table in (sources, jobs)
        )

    with engine.begin() as conn:
        conn.execute(
            companies.insert().values(
                siren=SIREN, legal_name="Demo", active=True, last_seen_at=stamp
            )
        )
        before = baseline(conn)
    with pytest.raises(ValueError, match="domain"):
        inspect_careers(engine, SIREN, PAGES, owners, stamp)
    discover(engine, directory, stamp, budget=1)
    assert (
        inspect_careers(engine, SIREN, PAGES, owners, stamp + day).reason
        == "corroborated"
    )
    assert inspect_careers(engine, SIREN, PAGES, owners, stamp + day) is None
    assert inspect_careers(engine, SIREN, PAGES, {}, stamp) is None
    with pytest.raises(ValueError, match="Conflicting"):
        inspect_careers(engine, SIREN, PAGES, {}, stamp + day)
    with pytest.raises(ValueError, match="Missing"):
        inspect_careers(engine, SIREN, {ROOT: PAGES[ROOT]}, owners, stamp + 2 * day)
    with engine.connect() as conn:
        assert current_board(conn, SIREN) == BOARD
        row = conn.execute(sa.select(career_checks)).one()
        assert row.domain_at == stamp and row.career_url == CAREER
    inspect_careers(engine, SIREN, PAGES, {}, stamp + 2 * day)
    with engine.connect() as conn:
        assert current_board(conn, SIREN) is None
    inspect_careers(engine, SIREN, PAGES, owners, stamp + 3 * day)
    discover(engine, directory, stamp + 4 * day, budget=1)
    with engine.connect() as conn:
        assert current_board(conn, SIREN) is None
    with pytest.raises(ValueError, match="domain"):
        inspect_careers(engine, SIREN, PAGES, owners, stamp + 3 * day)
    inspect_careers(engine, SIREN, PAGES, owners, stamp + 5 * day)
    with engine.connect() as conn:
        assert current_board(conn, SIREN) == BOARD
    discover(engine, {SIREN: []}, stamp + 6 * day, budget=1)
    with engine.connect() as conn:
        assert current_board(conn, SIREN) is None
        assert baseline(conn) == before
        assert conn.scalar(sa.select(sa.func.count()).select_from(career_checks)) == 4
    engine.dispose()
