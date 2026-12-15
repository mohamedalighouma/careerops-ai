"""One opt-in batch of registered synthetic boards. No daemon or live transport."""

from datetime import UTC, datetime
from uuid import UUID

import httpx2 as http
import sqlalchemy as sa

from backend.collection.lever import Lever
from backend.collection.planning import Cadence, interval
from backend.collection.reservations import MAX_ATTEMPTS, reserve
from backend.collection.service import collect
from backend.schema import scan_queue, sources


def run_batch(
    engine: sa.Engine,
    fixtures: dict[UUID, http.MockTransport],
    *,
    slots: int,
    enable_fixtures: bool = False,
) -> dict[UUID, str]:
    """Commit a bounded reservation, then process each lease independently."""
    if enable_fixtures is not True:
        raise PermissionError("Fixture worker disabled")
    if type(slots) is not int or not 1 <= slots <= 100 or not 1 <= len(fixtures) <= 100:
        raise ValueError("Invalid fixture batch")
    transports = dict(fixtures)
    if any(
        not isinstance(key, UUID) or not isinstance(value, http.MockTransport)
        for key, value in transports.items()
    ):
        raise TypeError("Only keyed HTTP fixtures are permitted")
    with engine.begin() as conn:
        leases = reserve(conn, "lever", slots=slots, source_ids=frozenset(transports))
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
    results = {}
    for lease in leases:
        source = targets[lease.source_id]
        tenant = source.url.rsplit("/", 1)[1]
        adapter = Lever(
            tenant,
            transports[source.id],
            requests=MAX_ATTEMPTS,
            retries=1,
            sleep=lambda _: None,
        )
        observed = datetime.now(UTC)
        cadence = tuple(Cadence)[source.tier]
        jitter = source.id.int % (6 * cadence + 1)
        results[source.id] = collect(
            engine,
            adapter,
            observed,
            lease=lease,
            next_due=observed + interval(cadence, jitter),
        )
    return results
