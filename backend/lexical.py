"""PostgreSQL lexical retrieval for authorized synthetic ATS titles."""

from dataclasses import dataclass
from uuid import UUID

import sqlalchemy as sa

from backend.employers import Resolution, resolve_batch
from backend.schema import job_sources, jobs, sources, title_vector


@dataclass(frozen=True)
class LexicalHit:
    job: Resolution
    score: float


def candidates_for(query: str) -> sa.Select:
    vector = title_vector
    terms = sa.func.plainto_tsquery(
        sa.literal_column("'pg_catalog.simple'::regconfig"),
        sa.func.public.normalize_title_v1(sa.literal(query)),
    )
    score = sa.func.ts_rank_cd(vector, terms).label("score")
    visible_alias = sa.exists(
        sa.select(1)
        .select_from(job_sources.join(sources))
        .where(
            job_sources.c.job_id == jobs.c.id,
            job_sources.c.closed_at.is_(None),
            job_sources.c.missing_scans == 0,
            job_sources.c.missing_since.is_(None),
            sources.c.kind == "lever",
            sources.c.policy == "fixtures only",
            sources.c.fixture_export_until > sa.func.statement_timestamp(),
            sa.func.isfinite(sources.c.fixture_export_until),
        )
    )
    return (
        sa.select(jobs.c.id, jobs.c.last_seen_at, jobs.c.title, score)
        .where(
            jobs.c.status.in_(("DISCOVERED", "ACTIVE", "UPDATED", "REOPENED")),
            visible_alias,
            vector.bool_op("@@")(terms),
        )
        .order_by(score.desc(), jobs.c.last_seen_at.desc(), jobs.c.id)
    )


def search(conn: sa.Connection, query: str, *, limit: int = 100) -> list[LexicalHit]:
    """Read bounded batches until enough eligible hits survive current evidence checks."""
    if (
        type(limit) is not int
        or not 1 <= limit <= 100
        or not 1 <= len(query.strip()) <= 256
        or len(query) > 256
        or "\x00" in query
    ):
        raise ValueError("Invalid fixture query or limit")
    hits = []
    statement = candidates_for(query).execution_options(yield_per=100)
    with conn.execute(statement) as candidates:
        for page in candidates.partitions(100):
            ids: tuple[UUID, ...] = tuple(row.id for row in page)
            current = resolve_batch(conn, ids)
            for row in page:
                job = current[row.id]
                if (
                    not job.posters
                    or job.title != row.title
                    or max(p.observed_at for p in job.posters) != row.last_seen_at
                ):
                    continue
                hits.append(LexicalHit(job, row.score))
                if len(hits) == limit:
                    return hits
    return hits
