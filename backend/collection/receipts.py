"""PostgreSQL verification of scheduled fixture receipt identities."""

import hashlib
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import aggregate_order_by

from backend.schema import (
    fixture_observations,
    ingestion_runs,
    sources,
)


def receipt_digest(source: UUID, run: UUID, applied: list[tuple[str, UUID]]) -> bytes:
    """Hash fixed-width listing identities in UTF-8 byte order."""
    digest = hashlib.sha256(source.bytes + run.bytes)
    for key, job in sorted(applied):
        digest.update(hashlib.sha256(key.encode("utf-8")).digest())
        digest.update(job.bytes)
    return digest.digest()


def expected_digest(*, grouped: bool = False) -> sa.ColumnElement:
    """Match receipt_digest, including the empty scan prefix."""
    r, runs = fixture_observations.c, ingestion_runs.c
    key = sa.func.convert_to(r.external_id, "UTF8")
    pair = sa.func.sha256(key).op("||")(sa.func.uuid_send(r.job_id))
    empty = sa.literal(b"")
    if grouped:
        identities = sa.func.string_agg(pair, aggregate_order_by(empty, key))
    else:
        identities = sa.func.string_agg(pair, empty).over(
            partition_by=runs.id, order_by=key, rows=(None, None)
        )
    return sa.func.sha256(
        sa.func.uuid_send(runs.source_id)
        .op("||")(sa.func.uuid_send(runs.id))
        .op("||")(sa.func.coalesce(identities, empty))
    )


def verified_snapshots(targets: sa.Select | None = None) -> sa.Select:
    """Check all sibling receipts once per latest Lever run, before job filtering."""
    r, runs = fixture_observations.c, ingestion_runs.c
    query = (
        sa.select(runs.id)
        .select_from(
            ingestion_runs.join(sources, sources.c.id == runs.source_id).outerjoin(
                fixture_observations, r.run_id == runs.id
            )
        )
        .where(
            sources.c.kind == "lever",
            runs.scheduled_observed_at == sources.c.last_success_at,
        )
        .group_by(runs.id)
        .having(
            sa.func.count(r.run_id) == runs.records_seen,
            sa.func.count(r.run_id).filter(r.committed_at == runs.receipt_committed_at)
            == runs.records_seen,
            runs.receipt_digest == expected_digest(grouped=True),
        )
        .correlate(None)
    )
    if targets is not None:
        query = query.where(runs.source_id.in_(targets))
    return query
