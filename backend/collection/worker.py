"""One opt-in batch of registered synthetic boards. No daemon or live transport."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import ceil
from time import perf_counter
from uuid import UUID

import httpx2 as http
import sqlalchemy as sa

from backend.collection.greenhouse import Greenhouse
from backend.collection.lever import Lever
from backend.collection.planning import Cadence, interval
from backend.collection.reservations import (
    PAGE_LIMITS,
    RETRIES,
    Lease,
    attempt_limit,
    registered_sources,
    reserve,
)
from backend.collection.service import collect
from backend.schema import (
    fixture_checkpoint_runs,
    fixture_export_blocks,
    fixture_observations,
    ingestion_runs,
    scan_queue,
    sources,
)


def run_batch(
    engine: sa.Engine,
    fixtures: dict[UUID, http.MockTransport],
    *,
    slots: int,
    provider: str = "lever",
    enable_fixtures: bool = False,
) -> dict[UUID, str]:
    """Commit a bounded reservation, then process each lease independently."""
    return _batch(engine, fixtures, slots, enable_fixtures, False, provider)


def _batch(
    engine: sa.Engine,
    fixtures: dict[UUID, http.MockTransport],
    slots: int,
    enable_fixtures: bool,
    parallel: bool,
    provider: str = "lever",
) -> dict[UUID, str]:
    if enable_fixtures is not True:
        raise PermissionError("Fixture worker disabled")
    if provider not in PAGE_LIMITS:
        raise ValueError("Unsupported fixture provider")
    if type(slots) is not int or not 1 <= slots <= 100 or not 1 <= len(fixtures) <= 100:
        raise ValueError("Invalid fixture batch")
    transports = dict(fixtures)
    if any(
        not isinstance(key, UUID) or not isinstance(value, http.MockTransport)
        for key, value in transports.items()
    ):
        raise TypeError("Only keyed HTTP fixtures are permitted")
    with engine.begin() as conn:
        leases = reserve(conn, provider, slots=slots, source_ids=frozenset(transports))
        if not leases:
            return {}
        targets = {
            row.id: row
            for row in conn.execute(
                sa.select(sources.c.id, sources.c.url, scan_queue.c.tier)
                .join(scan_queue)
                .where(sources.c.id.in_([item.source_id for item in leases]))
            )
        }

    def process(lease: Lease) -> tuple[UUID, str]:
        source = targets[lease.source_id]
        tenant = source.url.rsplit("/", 1)[1]
        if provider == "greenhouse":
            adapter = Greenhouse(
                source.url.rsplit("/", 2)[-2],
                transports[source.id],
                requests=attempt_limit(provider),
                retries=RETRIES,
                enable_fixtures=True,
                sleep=lambda _: None,
            )
        else:
            adapter = Lever(
                tenant,
                transports[source.id],
                requests=attempt_limit(provider),
                retries=RETRIES,
                sleep=lambda _: None,
            )
        observed = datetime.now(UTC)
        cadence = tuple(Cadence)[source.tier]
        jitter = source.id.int % (6 * cadence + 1)
        return source.id, collect(
            engine,
            adapter,
            observed,
            lease=lease,
            next_due=observed + interval(cadence, jitter),
        )

    if not parallel or len(leases) == 1:
        return dict(map(process, leases))
    with ThreadPoolExecutor(max_workers=len(leases)) as pool:
        return dict(pool.map(process, leases))


@dataclass(frozen=True)
class Pressure:
    database_ms: int
    export_lag_seconds: int
    recent_errors: int

    def __post_init__(self) -> None:
        if any(type(n) is not int or n < 0 for n in vars(self).values()):
            raise ValueError("Invalid pressure reading")

    def exceeds(self, limits: "Pressure") -> bool:
        return any(value > getattr(limits, key) for key, value in vars(self).items())


@dataclass(frozen=True)
class DispatchReport:
    outcomes: dict[UUID, str]
    waves: int
    stopped: str


def dispatch_fixtures(
    engine: sa.Engine,
    fixtures: dict[UUID, http.MockTransport],
    *,
    concurrency: int,
    provider: str = "lever",
    limits: Pressure,
    measure: Callable[[], Pressure] | None = None,
    enable_fixtures: bool = False,
) -> DispatchReport:
    """Drain a bounded snapshot in waves. Never queue work beyond free slots."""
    if enable_fixtures is not True:
        raise PermissionError("Fixture dispatch disabled")
    if provider not in PAGE_LIMITS:
        raise ValueError("Unsupported fixture provider")
    if (
        type(concurrency) is not int
        or not 1 <= concurrency <= 8
        or not 1 <= len(fixtures) <= 100
    ):
        raise ValueError("Invalid fixture dispatch bounds")
    if not isinstance(limits, Pressure):
        raise TypeError("Pressure limits required")
    remaining = dict(fixtures)
    if len({id(t) for t in remaining.values()}) != len(remaining):
        raise ValueError("Use a separate mock transport per board")
    outcomes: dict[UUID, str] = {}
    waves = 0
    while remaining:
        reading = (
            measure_pressure(engine, provider=provider)
            if measure is None
            else measure()
        )
        if not isinstance(reading, Pressure):
            raise TypeError("Pressure reading required")
        if reading.exceeds(limits):
            return DispatchReport(outcomes, waves, "pressure")
        wave = _batch(engine, remaining, concurrency, True, True, provider)
        if not wave:
            return DispatchReport(outcomes, waves, "no_reservation")
        waves += 1
        outcomes.update(wave)
        for source in wave:
            del remaining[source]
        if any(status != "succeeded" for status in wave.values()):
            return DispatchReport(outcomes, waves, "scan_failure")
    return DispatchReport(outcomes, waves, "drained")


def measure_pressure(engine: sa.Engine, *, provider: str = "lever") -> Pressure:
    """One snapshot for provider errors and, only for Lever, export age."""
    if provider not in PAGE_LIMITS:
        raise ValueError("Unsupported fixture provider")
    start = perf_counter()
    runs = ingestion_runs.c
    now = sa.func.statement_timestamp()
    eligible = sa.and_(sources.c.kind == provider, sources.c.policy == "fixtures only")
    uncovered = (
        sa.select(
            runs.source_id,
            sa.func.min(
                sa.func.coalesce(
                    fixture_observations.c.committed_at,
                    runs.finished_at,
                    runs.started_at,
                )
            ).label("oldest"),
        )
        .select_from(fixture_observations.join(ingestion_runs).join(sources))
        .where(
            eligible,
            runs.status == "succeeded",
            sources.c.fixture_export_until > now,
            sa.func.isfinite(sources.c.fixture_export_until),
            ~sa.exists().where(fixture_export_blocks.c.run_id == runs.id),
            ~sa.exists().where(fixture_checkpoint_runs.c.run_id == runs.id),
        )
        .group_by(runs.source_id)
        .cte("uncovered")
        .prefix_with("MATERIALIZED")
    )
    targets = sa.select(uncovered.c.source_id).correlate(None)
    pending = (
        sa.select(sa.func.min(uncovered.c.oldest))
        .where(uncovered.c.source_id.in_(registered_sources(targets)))
        .scalar_subquery()
    )
    if provider != "lever":
        pending = sa.null()
    errors = (
        sa.select(sa.func.count())
        .select_from(ingestion_runs.join(sources))
        .where(
            eligible,
            runs.status == "failed",
            runs.finished_at >= now - timedelta(minutes=5),
            runs.finished_at <= now,
        )
        .scalar_subquery()
    )
    with engine.connect() as conn:
        stamp, oldest, failed = conn.execute(sa.select(now, pending, errors)).one()
    age = max(0, ceil((stamp - oldest).total_seconds())) if oldest else 0
    return Pressure(ceil(1000 * (perf_counter() - start)), age, failed)
