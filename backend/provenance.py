"""Record the latest observation of an already resolved job."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Connection
from sqlalchemy.dialects.postgresql import insert

from backend.schema import job_sources


def record_observation(
    connection: Connection,
    *,
    source_id: UUID,
    external_id: str,
    job_id: UUID,
    url: str,
    content_hash: str,
    observed_at: datetime,
) -> None:
    """Replay safely in the caller's transaction without reassigning an alias."""
    if observed_at.utcoffset() is None:
        raise ValueError("observed_at requires a timezone")
    statement = insert(job_sources).values(
        source_id=source_id,
        external_id=external_id,
        job_id=job_id,
        url=url,
        content_hash=content_hash,
        observed_at=observed_at,
    )
    incoming = statement.excluded
    current = job_sources.c
    connection.execute(
        statement.on_conflict_do_update(
            index_elements=[current.source_id, current.external_id],
            set_={
                "url": incoming.url,
                "content_hash": incoming.content_hash,
                "observed_at": incoming.observed_at,
            },
            where=(current.job_id == incoming.job_id)
            & (current.observed_at < incoming.observed_at),
        )
    )
