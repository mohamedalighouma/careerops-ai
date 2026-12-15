"""Persist a complete fixture search without inferring closures."""

import hashlib
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.collection import IncompleteScan, Posting
from backend.collection.feeds import Checkpoint, Feed, discover
from backend.collection.service import _apply
from backend.schema import feed_windows, ingestion_runs, scan_quotas, sources


def ingest(
    engine: sa.Engine,
    provider: Feed,
    scope: str,
    pages: dict[int, dict],
    through: datetime,
    *,
    page_budget: int,
    record_budget: int,
    enable_fixtures: bool = False,
) -> str:
    """Scope is a stable non-secret identifier for one immutable query."""
    if enable_fixtures is not True:
        raise PermissionError("Feed fixtures disabled")
    if (
        not isinstance(scope, str)
        or not scope.strip()
        or len(scope) > 256
        or through.utcoffset() is None
        or through > datetime.now(UTC)
    ):
        raise ValueError("Invalid search scope or time")
    key = hashlib.sha256(scope.encode()).hexdigest()
    through = through.astimezone(UTC)
    kind = provider.name.lower()
    url = f"https://{kind}.invalid/fixture-search"
    w = feed_windows.c
    with engine.begin() as conn:
        # Lock quota before source, matching scheduler lock order.
        quota = conn.execute(
            sa.select(scan_quotas)
            .where(scan_quotas.c.provider == kind)
            .with_for_update()
        ).one_or_none()
        if quota is None:
            raise IncompleteScan("missing_feed_quota")
        conn.execute(
            insert(sources)
            .values(kind=kind, url=url, policy="fixtures only")
            .on_conflict_do_nothing(index_elements=[sources.c.url])
        )
        source = conn.execute(
            sa.select(sources).where(sources.c.url == url).with_for_update()
        ).one()
        if source.kind != kind or source.policy != "fixtures only":
            raise ValueError("Incompatible fixture source")
        latest = conn.scalar(
            sa.select(w.through)
            .where(w.source_id == source.id, w.scope == key)
            .order_by(w.through.desc())
            .limit(1)
        )
        if latest and latest >= through:
            return "ignored"
        started = datetime.now(UTC)
        result = discover(
            provider,
            pages,
            through,
            page_budget=page_budget,
            record_budget=record_budget,
            previous=Checkpoint(provider, latest) if latest else None,
            enable_fixtures=True,
        )
        # Fixture accounting only. Charge every page and every parsed row,
        # including records outside the overlap. No provider pricing implied.
        if result.pages > quota.requests or result.records > quota.credits:
            raise IncompleteScan("feed_quota_exhausted")
        conn.execute(
            scan_quotas.update()
            .where(scan_quotas.c.provider == kind)
            .values(
                requests=quota.requests - result.pages,
                credits=quota.credits - result.records,
            )
        )
        postings = [
            Posting(
                lead.external_id,
                lead.title,
                lead.url,
                None,
                created_at=lead.event_time if provider is Feed.ADZUNA else None,
                posted_at=None,
                discovered_at=lead.event_time if provider is Feed.THEIRSTACK else None,
            )
            for lead in result.leads
        ]
        _apply(
            conn, source.id, postings, through, 2, timedelta(days=2), incremental=True
        )
        run = conn.scalar(
            ingestion_runs.insert()
            .values(
                source_id=source.id,
                started_at=started,
                finished_at=datetime.now(UTC),
                status="succeeded",
                records_seen=result.records,
            )
            .returning(ingestion_runs.c.id)
        )
        conn.execute(
            feed_windows.insert().values(
                source_id=source.id,
                scope=key,
                through=through,
                run_id=run,
                pages=result.pages,
                records=result.records,
            )
        )
        if not source.last_success_at or source.last_success_at < through:
            conn.execute(
                sources.update()
                .where(sources.c.id == source.id)
                .values(last_success_at=through)
            )
        return "succeeded"
