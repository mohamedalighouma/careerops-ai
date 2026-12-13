"""Run last on a fresh disposable migrated PostgreSQL instance."""

from datetime import date
from pathlib import Path

import pytest
import sqlalchemy as sa
from test_sirene import SIREN, SITE, SITES, UNIT, UNITS, sample, stock

from backend.database import database_url
from backend.import_sirene import Counts, import_snapshot
from backend.schema import companies, establishments, ingestion_runs, sources


def test_import_and_rollback(tmp_path: Path) -> None:
    engine = sa.create_engine(database_url())
    units, sites = sample(tmp_path)
    snapshot = date(2026, 1, 1)
    for _ in range(2):
        assert import_snapshot(engine, units, sites, snapshot) == Counts(1, 2)
    with pytest.raises(ValueError, match="older"):
        import_snapshot(engine, units, sites, date(2025, 12, 1))
    invalid = stock(tmp_path / "invalid.parquet", UNITS, [(*UNIT[:-1], "NAF2025")])
    with pytest.raises(ValueError, match="NAFRev2"):
        import_snapshot(engine, invalid, sites, date(2026, 2, 1))
    with engine.connect() as conn:
        company = conn.execute(sa.select(companies)).one()
        assert (
            company.siren,
            company.legal_name,
            company.naf_code,
            company.active,
        ) == (SIREN, "Synthetic", "62.01Z", True)
        rows = conn.execute(
            sa.select(establishments).order_by(establishments.c.siret)
        ).all()
        assert [r.siret for r in rows] == [SIREN + "00001", SIREN + "00002"]
        assert all(r.company_id == company.id for r in rows)
        assert rows[0].city == "Sample" and rows[1].postal_code is None
        source = conn.execute(sa.select(sources)).one()
        assert source.cursor == snapshot.isoformat()
        assert source.url.endswith("#department=34")
        runs = conn.execute(sa.select(ingestion_runs)).all()
        assert len(runs) == 2
        assert all(run.source_id == source.id and run.records_seen == 2 for run in runs)
    changed = stock(
        tmp_path / "changed.parquet", UNITS, [(*UNIT[:3], "Updated", *UNIT[4:])]
    )
    assert import_snapshot(engine, changed, sites, date(2026, 2, 1)) == Counts(1, 2)
    with engine.connect() as conn:
        updated = conn.execute(sa.select(companies)).one()
        assert updated.id == company.id and updated.legal_name == "Updated"
        assert conn.scalar(sa.select(sources.c.cursor)) == "2026-02-01"

    # Department 75 has no cursor, but this SIRET was seen in 34 in February.
    paris = stock(
        tmp_path / "paris.parquet", SITES, [(*SITE[:4], "75056", "Paris", "75001")]
    )
    site = sa.select(establishments).where(establishments.c.siret == SITE[1])
    assert import_snapshot(engine, units, paris, snapshot, "75") == Counts(1, 1)
    with engine.connect() as conn:
        current = conn.execute(site).one()
        assert current.sirene_snapshot == date(2026, 2, 1)
        assert (current.id, current.city, current.postal_code) == (
            rows[0].id,
            "Sample",
            "34000",
        )

    assert import_snapshot(engine, units, paris, date(2026, 3, 1), "75") == Counts(1, 1)
    with engine.connect() as conn:
        moved = conn.execute(site).one()
        assert moved.sirene_snapshot == date(2026, 3, 1)
        assert (moved.id, moved.city, moved.postal_code) == (
            rows[0].id,
            "Paris",
            "75001",
        )
    engine.dispose()
