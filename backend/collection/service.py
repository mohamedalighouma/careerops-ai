"""Apply a bounded full scan under a per-source lock."""

import hashlib
import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.collection import Adapter, IncompleteScan, Posting, RequestCounts
from backend.collection.ashby import Ashby
from backend.collection.greenhouse import Greenhouse
from backend.collection.lever import Lever
from backend.collection.planning import Cadence, next_scan
from backend.collection.receipts import receipt_digest
from backend.collection.recruitee import Recruitee
from backend.collection.reservations import (
    RETRIES,
    Lease,
    attempt_limit,
    complete,
    defer_provider,
    leased_registration,
    open_charge,
    provider_ready,
)
from backend.collection.retry import DeferredScan, ProviderDelay
from backend.collection.smartrecruiters import SmartRecruiters
from backend.collection.snapshot import FixtureBoard
from backend.provenance import record_observation
from backend.schema import (
    fixture_observations,
    ingestion_runs,
    job_sources,
    jobs,
    republication_candidates,
    scan_queue,
    scan_reservations,
    sources,
)

SNAPSHOT_ADAPTERS = {
    cls.kind: cls for cls in (Greenhouse, Ashby, Recruitee, SmartRecruiters)
}
SCHEDULED_ADAPTERS = (Lever, *SNAPSHOT_ADAPTERS.values())


class ReservationRejected(ValueError):
    """The reserved source no longer meets the collection preconditions."""


class CompletionRejected(RuntimeError):
    """The reservation failed its final check and the scan rolled back."""


def _lock_source(
    conn: sa.Connection, adapter: Adapter, lease: Lease | None, observed: datetime
) -> tuple[sa.Row, sa.Row | None]:
    source = conn.execute(
        sa.select(sources).where(sources.c.url == adapter.url).with_for_update()
    ).one()
    if source.kind != adapter.kind:
        raise ReservationRejected("Source kind mismatch")
    schedule = conn.execute(
        sa.select(scan_queue)
        .where(scan_queue.c.source_id == source.id)
        .with_for_update()
    ).one_or_none()
    if source.policy != "fixtures only":
        raise ReservationRejected("Fixture policy required")
    if (schedule is not None or lease is not None) and (
        schedule is None
        or lease is None
        or not schedule.enabled
        or schedule.provider != source.kind
        or lease.source_id != source.id
        or schedule.token != lease.token
        or schedule.expires_at is None
        or schedule.expires_at <= conn.scalar(sa.select(sa.func.clock_timestamp()))
        or not conn.scalar(
            sa.select(
                sa.exists().where(
                    open_charge(lease),
                    scan_reservations.c.provider == source.kind,
                    scan_reservations.c.reserved_requests == attempt_limit(source.kind),
                )
            )
        )
    ):
        raise ReservationRejected("Current lease required")
    if lease is not None and not conn.scalar(
        sa.select(leased_registration(lease).exists())
    ):
        raise ReservationRejected("Current registration required")
    if (
        lease is not None
        and source.last_success_at
        and source.last_success_at >= observed
    ):
        raise ReservationRejected("Stale scheduled observation")
    return source, schedule


def collect(
    engine: sa.Engine,
    adapter: Adapter,
    observed: datetime,
    *,
    lease: Lease | None = None,
    next_due: datetime | None = None,
    misses: int = 2,
    grace: timedelta = timedelta(days=2),
) -> str:
    """A scan instant is also the idempotency key for this source."""
    if observed.utcoffset() is None or misses < 2 or grace < timedelta(0):
        raise ValueError("Invalid collection policy or observation time")
    if (lease is None) != (next_due is None):
        raise ValueError("Lease and next due time required together")
    if lease is not None and (
        not isinstance(adapter, SCHEDULED_ADAPTERS)
        or adapter.requests > attempt_limit(adapter.kind)
        or adapter.retries > RETRIES
    ):
        raise ValueError("Invalid reserved adapter budget")
    observed = observed.astimezone(UTC)
    with engine.connect() as conn:
        conn.execute(
            insert(sources)
            .values(kind=adapter.kind, url=adapter.url, policy="fixtures only")
            .on_conflict_do_nothing(index_elements=[sources.c.url])
        )
        source, schedule = _lock_source(conn, adapter, lease, observed)
        if source.last_success_at and source.last_success_at >= observed:
            return "ignored"
        started = conn.scalar(sa.select(sa.func.clock_timestamp()))
        candidates: list[dict[str, object]] = []
        error = None
        retry_seconds = 0
        counts = RequestCounts() if isinstance(adapter, (Lever, FixtureBoard)) else None
        try:
            if lease is not None and isinstance(adapter, SCHEDULED_ADAPTERS):

                def check_request() -> None:
                    if not provider_ready(conn, source.kind):
                        raise IncompleteScan("provider_paused")
                    if schedule.expires_at <= conn.scalar(
                        sa.select(sa.func.clock_timestamp())
                    ) or not conn.scalar(
                        sa.select(leased_registration(lease).exists())
                    ):
                        raise IncompleteScan("registration_expired")

                check_request()
                listings = adapter.scan(
                    scheduled=True, before_followup=check_request, counts=counts
                )
            elif isinstance(adapter, (Lever, FixtureBoard)):
                listings = adapter.scan(counts=counts)
            else:
                listings = adapter.scan()
            partial = source.kind in {"ashby", "recruitee"}
            if not partial and source.last_success_at is not None:
                # Reject a drop of at least 75% in visible listings. Count only
                # the last successful snapshot, not historical or missing aliases.
                # Two prior listings suffice for the special case of an empty scan.
                threshold = 4 * len(listings) if listings else 2
                aliases = job_sources.c
                unexpected_drop = (
                    sa.select(aliases.external_id)
                    .where(
                        aliases.source_id == source.id,
                        aliases.closed_at.is_(None),
                        aliases.missing_since.is_(None),
                        aliases.observed_at == source.last_success_at,
                    )
                    .offset(threshold - 1)
                    .limit(1)
                )
                if conn.scalar(unexpected_drop) is not None:
                    raise IncompleteScan(
                        "unexpected_shrink" if listings else "unexpected_empty"
                    )
            if listings and (
                isinstance(adapter, Recruitee)
                or any(item.updated_at is not None for item in listings)
            ):
                by_id = {item.external_id: item for item in listings}
                if any(
                    item.updated_at is not None and item.updated_at > observed
                    for item in listings
                ):
                    raise IncompleteScan("invalid_revision")
                aliases = job_sources.c
                previous = conn.execute(
                    sa.select(
                        aliases.external_id,
                        aliases.source_updated_at,
                        aliases.content_hash,
                    ).where(
                        aliases.source_id == source.id,
                        aliases.external_id.in_(by_id.keys()),
                        aliases.source_updated_at.is_not(None),
                    )
                )
                for key, prior, digest in previous:
                    item = by_id[key]
                    # Optional timestamps may be absent until first supplied.
                    # Never erase a known revision or accept two versions of it.
                    if item.updated_at is None or item.updated_at < prior:
                        raise IncompleteScan("invalid_revision")
                    if item.updated_at == prior and posting_digest(item) != digest:
                        raise IncompleteScan("conflicting_revision")
        except IncompleteScan as exc:
            error = str(exc)
            if isinstance(exc, DeferredScan):
                retry_seconds = exc.seconds
            if lease is not None and isinstance(exc, ProviderDelay):
                # Retain provider throttling even if this lease expires before completion.
                defer_provider(conn, source.kind, exc.seconds)
                conn.commit()
                source, schedule = _lock_source(conn, adapter, lease, observed)
            listings = []
        else:
            applied = _apply(
                conn,
                source.id,
                listings,
                observed,
                misses,
                grace,
                # Neither fixture proves that the board enumerated every job.
                # Reuse feed upserts so omissions cannot age or replace aliases.
                incremental=partial,
                candidates=candidates,
            )
            conn.execute(
                sources.update()
                .where(sources.c.id == source.id)
                .values(last_success_at=observed, cursor=observed.isoformat())
            )
        status = "failed" if error is not None else "succeeded"
        suspend = False
        if lease is not None and next_due is not None:
            prior = []
            if error or not listings:
                prior = conn.execute(
                    sa.select(
                        ingestion_runs.c.error_code, ingestion_runs.c.records_seen
                    )
                    .where(ingestion_runs.c.source_id == source.id)
                    .order_by(
                        ingestion_runs.c.started_at.desc(), ingestion_runs.c.id.desc()
                    )
                    .limit(2)
                ).all()
            next_due, suspend = next_scan(
                tuple(Cadence)[schedule.tier],
                source.id.int,
                conn.scalar(sa.select(sa.func.clock_timestamp())),
                next_due,
                error,
                len(listings),
                prior,
                retry_seconds,
            )
        run_id = uuid4()
        conn.execute(
            ingestion_runs.insert().values(
                source_id=source.id,
                started_at=started,
                id=run_id,
                receipt_digest=receipt_digest(source.id, run_id, applied)
                if lease and status == "succeeded"
                else None,
                scheduled_observed_at=observed if lease else None,
                finished_at=sa.func.clock_timestamp(),
                status=status,
                error_code=error,
                records_seen=len(listings),
                request_attempts=counts.attempts if counts else None,
                request_retries=counts.retries if counts else None,
                reserved_requests=attempt_limit(source.kind) if lease else None,
            )
        )
        if (
            lease is not None
            and next_due is not None
            and not complete(conn, lease, next_due, run_id=run_id)
        ):
            raise CompletionRejected("Lease completion rejected")
        if suspend:
            conn.execute(
                scan_queue.update()
                .where(scan_queue.c.source_id == source.id)
                .values(enabled=False)
            )
        if candidates:
            conn.execute(
                republication_candidates.insert(),
                [dict(row, run_id=run_id) for row in candidates],
            )
        if lease is not None and status == "succeeded" and applied:
            conn.execute(
                fixture_observations.insert(),
                [
                    {"run_id": run_id, "external_id": key, "job_id": job}
                    for key, job in applied
                ],
            )
        conn.commit()
        return status


def posting_digest(item: Posting) -> str:
    payload = asdict(item)
    if item.updated_at is None:
        payload.pop("updated_at")
    # Keep hashes stable for existing adapters without discovery metadata.
    if item.discovered_at is None:
        payload.pop("discovered_at")
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()


def _apply(
    conn: sa.Connection,
    source_id: UUID,
    listings: list[Posting],
    observed: datetime,
    misses: int,
    grace: timedelta,
    *,
    incremental: bool = False,
    candidates: list[dict[str, object]] | None = None,
) -> list[tuple[str, UUID]]:
    applied = []
    aliases = job_sources.c
    scope = aliases.source_id == source_id
    if incremental:
        scope = sa.and_(
            scope, aliases.external_id.in_([item.external_id for item in listings])
        )
    existing = {
        row.external_id: row
        for row in conn.execute(sa.select(job_sources).where(scope).with_for_update())
    }
    # Other sources can point at the same jobs. Lock in UUID order before any
    # updates to avoid opposite scan orders deadlocking. At READ COMMITTED the
    # subsequent liveness queries then see the preceding writer's committed aliases.
    conn.execute(
        sa.select(jobs.c.id)
        .where(jobs.c.id.in_(sa.select(aliases.job_id).where(scope)))
        .order_by(jobs.c.id)
        .with_for_update(key_share=True)
    ).all()
    hints = (
        _replacement_hints(conn, existing, listings, observed)
        if candidates is not None and not incremental
        else {}
    )
    for item in listings:
        old = existing.pop(item.external_id, None)
        if old and old.observed_at > observed:
            continue
        digest = posting_digest(item)
        if old and old.observed_at == observed:
            # Overlapping feed scopes may repeat an observation, but cannot
            # checkpoint conflicting evidence for the same provider ID and time.
            if incremental and old.content_hash != digest:
                raise IncompleteScan("conflicting_feed_observation")
            continue
        fields = {"title": item.title, "last_seen_at": observed}
        if item.posted_at is not None:
            fields["posted_at"] = item.posted_at
        if old is None:
            job_id = conn.execute(
                jobs.insert()
                .values(**fields, first_seen_at=observed, status="DISCOVERED")
                .returning(jobs.c.id)
            ).scalar_one()
        else:
            job_id = old.job_id
            status = "ACTIVE"
            if old.closed_at:
                status = "REOPENED"
            elif old.content_hash != digest:
                status = "UPDATED"
            # A delayed board can restore visibility without replacing newer content.
            fresh = jobs.c.last_seen_at <= observed
            conn.execute(
                jobs.update()
                .where(
                    jobs.c.id == job_id,
                    fresh | jobs.c.status.in_(["CLOSED", "MISSING"]),
                )
                .values(
                    **{
                        key: sa.case((fresh, value), else_=jobs.c[key])
                        for key, value in fields.items()
                    },
                    status=status,
                )
            )
        if candidates is not None and item.external_id in hints:
            candidates.append(
                dict(
                    hints[item.external_id],
                    new_job_id=job_id,
                    new_external_id=item.external_id,
                )
            )
        applied.append((item.external_id, job_id))
        record_observation(
            conn,
            source_id=source_id,
            external_id=item.external_id,
            job_id=job_id,
            url=item.url,
            content_hash=digest,
            observed_at=observed,
        )
        conn.execute(
            job_sources.update()
            .where(scope, aliases.external_id == item.external_id)
            .values(
                apply_url=item.apply_url,
                source_created_at=item.created_at,
                source_updated_at=item.updated_at,
                source_discovered_at=item.discovered_at,
                missing_since=None,
                missing_scans=0,
                closed_at=None,
            )
        )

    if incremental:
        return applied

    for old in existing.values():
        if old.closed_at or old.observed_at >= observed:
            continue
        since = old.missing_since or observed
        count = old.missing_scans + 1
        close = count >= misses and observed - since >= grace
        conn.execute(
            job_sources.update()
            .where(scope, aliases.external_id == old.external_id)
            .values(
                missing_since=since,
                missing_scans=count,
                closed_at=observed if close else None,
            )
        )
        # The locked aliases determine visibility across boards. last_seen_at
        # only orders positive observations and may belong to a closed alias.
        other_live = sa.exists().where(
            aliases.job_id == old.job_id,
            aliases.closed_at.is_(None),
            sa.or_(
                aliases.source_id != source_id, aliases.external_id != old.external_id
            ),
        )
        conn.execute(
            jobs.update()
            .where(jobs.c.id == old.job_id, ~other_live)
            .values(status="CLOSED" if close else "MISSING")
        )
    return applied


def _replacement_hints(
    conn: sa.Connection,
    existing: dict[str, sa.Row],
    listings: list[Posting],
    observed: datetime,
) -> dict[str, dict[str, object]]:
    """One outgoing and one incoming title, never an identity decision."""
    current = {item.external_id for item in listings}
    outgoing = {
        row.job_id: row
        for key, row in existing.items()
        if key not in current
        and row.missing_since is None
        and row.closed_at is None
        and row.observed_at < observed
    }
    if not outgoing or not current.difference(existing):
        return {}

    def normalize(title: str) -> str:
        return " ".join(title.casefold().split())

    # Shared jobs can carry a title from a different board. Require sole provenance.
    aliases = job_sources.c
    sole = (
        sa.select(aliases.job_id)
        .where(aliases.job_id.in_(outgoing))
        .group_by(aliases.job_id)
        .having(sa.func.count() == 1)
    )
    old: dict[str, list[sa.Row]] = {}
    for job, title in conn.execute(
        sa.select(jobs.c.id, jobs.c.title).where(jobs.c.id.in_(sole))
    ):
        old.setdefault(normalize(title), []).append(outgoing[job])
    incoming: dict[str, list[str]] = {}
    for item in listings:
        incoming.setdefault(normalize(item.title), []).append(item.external_id)
    hints = {}
    for title, rows in old.items():
        ids = incoming.get(title, [])
        if title and len(rows) == len(ids) == 1 and ids[0] not in existing:
            hints[ids[0]] = {
                "previous_external_id": rows[0].external_id,
                "previous_job_id": rows[0].job_id,
                "title_sha256": hashlib.sha256(title.encode()).hexdigest(),
            }
    return hints
