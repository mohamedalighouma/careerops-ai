"""One opt-in batch of registered synthetic boards. No daemon or live transport."""

from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import ceil
from time import perf_counter
from uuid import UUID

import httpx2 as http
import sqlalchemy as sa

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
from backend.collection.service import (
    SNAPSHOT_ADAPTERS,
    CompletionRejected,
    ReservationRejected,
    collect,
)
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
        if provider != "lever":
            snapshot = SNAPSHOT_ADAPTERS[provider]
            prefix, suffix = snapshot.endpoint.split("{board}")
            tenant = source.url.removeprefix(prefix).removesuffix(suffix)
            adapter = snapshot(
                tenant,
                transports[source.id],
                requests=attempt_limit(provider),
                retries=RETRIES,
                enable_fixtures=True,
                sleep=lambda _: None,
            )
        else:
            adapter = Lever(
                source.url.rsplit("/", 1)[1],
                transports[source.id],
                requests=attempt_limit(provider),
                retries=RETRIES,
                sleep=lambda _: None,
            )
        observed = datetime.now(UTC)
        cadence = tuple(Cadence)[source.tier]
        jitter = source.id.int % (6 * cadence + 1)
        try:
            return source.id, collect(
                engine,
                adapter,
                observed,
                lease=lease,
                next_due=observed + interval(cadence, jitter),
            )
        except (ReservationRejected, CompletionRejected):
            # Leave the prepaid lease fenced until expiry.
            return source.id, "rejected"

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
        if "rejected" in wave.values():
            return DispatchReport(outcomes, waves, "reservation_rejected")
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


class FleetInterrupted(RuntimeError):
    """Completed outcomes only. Unknown commits require ledger reconciliation."""

    def __init__(self, reports: dict[str, DispatchReport]) -> None:
        super().__init__(
            "Fixture dispatch interrupted. Reconcile reservations before retry."
        )
        self.reports = reports


def dispatch_fleet(
    engine: sa.Engine,
    fixtures: dict[str, dict[UUID, http.MockTransport]],
    *,
    concurrency: int,
    limits: Pressure,
    enable_fixtures: bool = False,
) -> dict[str, DispatchReport]:
    """Rotate one board per provider per wave within a shared worker limit."""
    if enable_fixtures is not True:
        raise PermissionError("Fixture fleet disabled")
    if (
        type(concurrency) is not int
        or not 1 <= concurrency <= len(PAGE_LIMITS)
        or not isinstance(limits, Pressure)
    ):
        raise ValueError("Invalid fleet limits")
    if (
        not fixtures
        or not fixtures.keys() <= set(PAGE_LIMITS)
        or sum(map(len, fixtures.values())) > 100
    ):
        raise ValueError("Invalid fleet")
    remaining = {kind: dict(boards) for kind, boards in fixtures.items()}
    keys = set()
    transports = set()
    for boards in remaining.values():
        if not boards:
            raise ValueError("Empty provider")
        for key, transport in boards.items():
            if not isinstance(key, UUID) or not isinstance(
                transport, http.MockTransport
            ):
                raise TypeError("Only keyed HTTP fixtures are permitted")
            if key in keys or id(transport) in transports:
                raise ValueError("Duplicate board or transport")
            keys.add(key)
            transports.add(id(transport))

    waiting = deque(remaining)
    outcomes: dict[str, dict[UUID, str]] = {kind: {} for kind in remaining}
    reports = {}

    def stop(kind: str, reason: str) -> None:
        reports[kind] = DispatchReport(outcomes[kind], len(outcomes[kind]), reason)

    def interrupted() -> FleetInterrupted:
        for provider in remaining:
            if provider not in reports:
                stop(provider, "interrupted")
        return FleetInterrupted(reports)

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        while waiting:
            ready = []
            while waiting and len(ready) < concurrency:
                kind = waiting.popleft()
                try:
                    reading = measure_pressure(engine, provider=kind)
                except sa.exc.SQLAlchemyError:
                    stop(kind, "pressure_unavailable")
                    raise interrupted() from None
                if reading.database_ms > limits.database_ms:
                    for pending in [kind, *ready, *waiting]:
                        stop(pending, "pressure")
                    return reports
                if reading.exceeds(limits):
                    stop(kind, "pressure")
                else:
                    ready.append(kind)
            wave = {
                kind: pool.submit(
                    run_batch,
                    engine,
                    remaining[kind],
                    slots=1,
                    provider=kind,
                    enable_fixtures=True,
                )
                for kind in ready
            }
            failed = False
            for kind, future in wave.items():
                if isinstance(future.exception(), Exception):
                    # Other futures can already have committed. Collect every
                    # known result before surfacing a sanitized failure.
                    stop(kind, "outcome_unknown")
                    failed = True
                    continue
                result = future.result()
                if not result:
                    stop(kind, "no_reservation")
                    continue
                outcomes[kind].update(result)
                key, status = next(iter(result.items()))
                del remaining[kind][key]
                if status != "succeeded":
                    stop(
                        kind,
                        "reservation_rejected"
                        if status == "rejected"
                        else "scan_failure",
                    )
                elif remaining[kind]:
                    waiting.append(kind)
                else:
                    stop(kind, "drained")
            if failed:
                raise interrupted()
    return reports
