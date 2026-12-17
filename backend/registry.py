"""Public registry evidence for discovery and scheduled collection."""

import sqlalchemy as sa

from backend.schema import companies, establishments, ingestion_runs, sources

DATASET = "https://www.data.gouv.fr/datasets/base-sirene-des-entreprises-et-de-leurs-etablissements-siren-siret"


POLICY = "NAFRev2, active, diffusion O only"


def current_site() -> sa.ColumnElement:
    e, r, s = establishments.c, ingestion_runs.c, sources.c
    department = sa.case(
        (e.commune.startswith("97"), sa.func.left(e.commune, 3)),
        else_=sa.func.left(e.commune, 2),
    )
    return sa.and_(
        e.commune.is_not(None),
        r.status == "succeeded",
        r.finished_at == s.last_success_at,
        s.kind == "sirene",
        s.policy == POLICY,
        s.cursor == sa.func.to_char(e.sirene_snapshot, "YYYY-MM-DD"),
        s.url == sa.literal(f"{DATASET}#department=") + department,
    )


def registry_current() -> sa.ColumnElement:
    """Standalone fixtures have no registry history. Imported sites need current proof."""
    e = establishments.c
    tracked = (
        sa.select(e.id)
        .where(e.company_id == companies.c.id, e.sirene_snapshot.is_not(None))
        .correlate(companies)
        .exists()
    )
    current = (
        sa.select(e.id)
        .select_from(establishments)
        .join(ingestion_runs, ingestion_runs.c.id == e.registry_run_id)
        .join(sources, sources.c.id == ingestion_runs.c.source_id)
        .where(
            e.company_id == companies.c.id,
            current_site(),
            e.sirene_snapshot
            == sa.cast(sa.func.timezone("UTC", companies.c.last_seen_at), sa.Date),
        )
        .correlate(companies)
        .exists()
    )
    return sa.or_(~tracked, current)
