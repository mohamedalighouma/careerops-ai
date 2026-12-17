"""Run last on a fresh disposable migrated PostgreSQL instance."""

from datetime import date
from pathlib import Path

import pytest
import sqlalchemy as sa
from test_sirene import SIREN, SITE, SITES, UNIT, UNITS, sample, stock

from backend.database import database_url
from backend.import_sirene import Counts, import_snapshot
from backend.registry import registry_current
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
        current_owner = sa.select(companies.c.id).where(
            companies.c.siren == SIREN, registry_current()
        )
        assert conn.scalar(current_owner) == company.id
        assert all(r.commune == "34172" and r.registry_run_id for r in rows)
        for mutation in (
            sources.update().values(policy="withdrawn"),
            sources.update().values(cursor="2026-03-01"),
            establishments.update().values(registry_run_id=None),
            ingestion_runs.update().values(status="failed"),
        ):
            with conn.begin_nested() as trial:
                conn.execute(mutation)
                assert conn.scalar(current_owner) is None
                trial.rollback()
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


def test_competing_department_imports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from backend import import_sirene

    engine = sa.create_engine(database_url())
    siren = "001777777"
    units = stock(tmp_path / "company.parquet", UNITS, [(siren, *UNIT[1:])])
    sites = {
        dep: stock(
            tmp_path / f"{dep}.parquet",
            SITES,
            [(siren, siren + "00001", "A", "O", dep + "001", "Demo", None)],
        )
        for dep in ("31", "32")
    }
    gate = Barrier(2, timeout=15)
    read = import_sirene.read_sites

    def staged(*args):
        yield from read(*args)
        gate.wait()

    monkeypatch.setattr(import_sirene, "read_sites", staged)

    def attempt(dep: str) -> str:
        try:
            import_snapshot(engine, units, sites[dep], date(2026, 1, 1), dep)
        except ValueError as exc:
            assert str(exc) == "Conflicting department snapshot"
            return "rejected"
        return dep

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, sites))
    assert results.count("rejected") == 1
    winner = next(dep for dep in results if dep != "rejected")
    with engine.connect() as conn:
        row = conn.execute(
            sa.select(establishments.c.commune, sources.c.url)
            .select_from(establishments.join(ingestion_runs).join(sources))
            .where(establishments.c.siret == siren + "00001")
        ).one()
        assert row.commune == winner + "001"
        assert row.url.endswith("#department=" + winner)
        assert not conn.scalar(
            sa.select(sources.c.id).where(
                sources.c.url.endswith(
                    "#department=" + next(dep for dep in sites if dep != winner)
                )
            )
        )
    engine.dispose()
