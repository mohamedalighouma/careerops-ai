"""Atomic, local-only SIRENE snapshot import."""

import argparse
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import NamedTuple

import duckdb
import psycopg
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.database import database_url
from backend.schema import ingestion_runs, sources
from backend.sirene import read_sites

DATASET = "https://www.data.gouv.fr/datasets/base-sirene-des-entreprises-et-de-leurs-etablissements-siren-siret"


class Counts(NamedTuple):
    companies: int
    establishments: int


def import_snapshot(
    engine: sa.Engine, units: Path, sites: Path, snapshot: date, department: str = "34"
) -> Counts:
    """Commit a complete validated selection, or roll back including its cursor."""
    started = datetime.now(UTC)
    if snapshot > started.date():
        raise ValueError("Future snapshot")
    cursor = snapshot.isoformat()
    url = f"{DATASET}#department={department}"
    with engine.begin() as conn:
        conn.execute(
            insert(sources)
            .values(kind="sirene", url=url, policy="NAFRev2, active, diffusion O only")
            .on_conflict_do_nothing(index_elements=[sources.c.url])
        )
        source = conn.execute(
            sa.select(sources).where(sources.c.url == url).with_for_update()
        ).one()
        if source.kind != "sirene" or (source.cursor and source.cursor > cursor):
            raise ValueError("Unexpected source or older snapshot")

        conn.exec_driver_sql("""
            CREATE TEMP TABLE sirene_stage (
                siren text NOT NULL, legal_name text NOT NULL, naf_code text,
                siret text PRIMARY KEY, city text, postal_code text
            ) ON COMMIT DROP
        """)
        with (
            conn.connection.driver_connection.cursor() as pg,
            pg.copy("COPY sirene_stage FROM STDIN") as copy,
        ):
            for batch in read_sites(units, sites, department):
                for row in batch:
                    copy.write_row(row)

        counts = Counts(
            *conn.exec_driver_sql(
                "SELECT count(DISTINCT siren), count(*) FROM sirene_stage"
            ).one()
        )
        if conn.exec_driver_sql("""
            SELECT 1 FROM sirene_stage GROUP BY siren
            HAVING count(DISTINCT (legal_name, naf_code)) > 1 LIMIT 1
        """).first():
            raise ValueError("Conflicting company records")
        if conn.exec_driver_sql("""
            SELECT 1 FROM sirene_stage s JOIN establishments e USING (siret)
            JOIN companies c ON e.company_id = c.id
            WHERE c.siren IS DISTINCT FROM s.siren LIMIT 1
        """).first():
            raise ValueError("Site already belongs to a different company")

        conn.execute(
            sa.text("""
            INSERT INTO companies (siren, legal_name, naf_code, active, last_seen_at)
            SELECT DISTINCT siren, legal_name, naf_code, true, :observed
            FROM sirene_stage ORDER BY siren
            ON CONFLICT (siren) DO UPDATE SET
                legal_name = excluded.legal_name, naf_code = excluded.naf_code,
                active = true, last_seen_at = excluded.last_seen_at
            WHERE companies.last_seen_at <= excluded.last_seen_at
        """),
            {"observed": datetime.combine(snapshot, datetime.min.time(), tzinfo=UTC)},
        )
        conn.execute(
            sa.text("""
            INSERT INTO establishments (siret, company_id, city, postal_code, sirene_snapshot)
            SELECT s.siret, c.id, s.city, s.postal_code, :snapshot
            FROM sirene_stage s JOIN companies c USING (siren) ORDER BY s.siret
            ON CONFLICT (siret) DO UPDATE SET
                city = excluded.city, postal_code = excluded.postal_code,
                sirene_snapshot = excluded.sirene_snapshot
            WHERE establishments.sirene_snapshot IS NULL
               OR establishments.sirene_snapshot <= excluded.sirene_snapshot
        """),
            {"snapshot": snapshot},
        )
        finished = datetime.now(UTC)
        conn.execute(
            ingestion_runs.insert().values(
                source_id=source.id,
                started_at=started,
                finished_at=finished,
                records_seen=counts.establishments,
                status="succeeded",
            )
        )
        conn.execute(
            sources.update()
            .where(sources.c.id == source.id)
            .values(
                last_success_at=finished,
                cursor=cursor,
            )
        )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("units", type=Path)
    parser.add_argument("sites", type=Path)
    parser.add_argument("--snapshot", type=date.fromisoformat, required=True)
    parser.add_argument("--department", default="34")
    args = parser.parse_args()
    engine = sa.create_engine(database_url(), hide_parameters=True)
    try:
        counts = import_snapshot(engine, **vars(args))
    except (OSError, ValueError, duckdb.Error, psycopg.Error, sa.exc.SQLAlchemyError):
        # Database and Parquet errors may contain source values or local paths.
        parser.exit(1, "Import failed. Check input schema, snapshot and database.\n")
    finally:
        engine.dispose()
    print(json.dumps(counts._asdict()))


if __name__ == "__main__":
    main()
