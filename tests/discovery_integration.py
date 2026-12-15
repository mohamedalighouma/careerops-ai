"""Exercise offline discovery on disposable PostgreSQL."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from test_discovery import ROW, SIREN
from test_sirene import SIREN as IMPORTED
from test_sirene import sample

from backend.database import database_url
from backend.discovery import discover, verified_domain
from backend.import_sirene import import_snapshot
from backend.schema import companies, domain_checks, sources


def test_domain_evidence(tmp_path: Path) -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 4, 1, tzinfo=UTC)
    day = timedelta(days=1)
    units, sites = sample(tmp_path)
    import_snapshot(engine, units, sites, date(2026, 3, 10))
    with engine.begin() as conn:
        conn.execute(
            companies.insert().values(
                siren=SIREN,
                legal_name="Sample Lab",
                active=True,
                domain="original.invalid",
                last_seen_at=stamp - day,
            )
        )
        before = conn.execute(sa.select(sources).order_by(sources.c.id)).all()
    ref = ROW | {"siren": IMPORTED, "legal_name": "Synthetic"}
    batch = {IMPORTED: [ref], SIREN: [ROW]}
    outcome = discover(engine, batch, stamp, budget=2)
    assert outcome[SIREN] == ("conflict", "existing_domain", None)
    assert outcome[IMPORTED] == ("verified", "siren_and_name", "sample.invalid")
    assert discover(engine, batch, stamp, budget=2) == {}
    assert discover(engine, {IMPORTED: []}, stamp - day, budget=1) == {}
    with pytest.raises(ValueError, match="Conflicting"):
        discover(engine, {IMPORTED: []}, stamp, budget=1)
    with engine.begin() as conn:
        assert verified_domain(conn, IMPORTED) == "sample.invalid"
        assert verified_domain(conn, SIREN) is None
        checks = conn.execute(
            sa.select(domain_checks).where(domain_checks.c.siren == IMPORTED)
        ).one()
        assert checks.evidence == [ref] and checks.observed_at == stamp
        assert checks.provider == "fixture-directory-v1"
        assert (
            conn.scalar(sa.select(companies.c.domain).where(companies.c.siren == SIREN))
            == "original.invalid"
        )
        assert conn.execute(sa.select(sources).order_by(sources.c.id)).all() == before
    discover(engine, {IMPORTED: [ref | {"siren": SIREN}]}, stamp + day, budget=1)
    with engine.connect() as conn:
        assert verified_domain(conn, IMPORTED) is None
    discover(engine, {IMPORTED: [ref]}, stamp + 2 * day, budget=1)
    with engine.begin() as conn:
        assert verified_domain(conn, IMPORTED) == "sample.invalid"
        conn.execute(
            companies.update()
            .where(companies.c.siren == IMPORTED)
            .values(legal_name="Renamed")
        )
        assert verified_domain(conn, IMPORTED) is None
        conn.execute(
            companies.update().where(companies.c.siren == IMPORTED).values(active=False)
        )
    with pytest.raises(ValueError, match="inactive"):
        discover(engine, batch, stamp + 3 * day, budget=2)
    with engine.connect() as conn:
        assert conn.scalar(sa.select(sa.func.count()).select_from(domain_checks)) == 4
    engine.dispose()
