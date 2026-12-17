"""One synthetic label, a bounded history window and one atomic checkpoint."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.collection import IncompleteScan, Posting
from backend.collection.digest import LABEL, fixture_digest
from backend.collection.service import _apply
from backend.schema import ingestion_runs, job_sources, jobs, sources
from backend.source_yield import Sample, confirmed_links, measure

SOURCE = "https://gmail.invalid/labels/" + LABEL


@dataclass(frozen=True)
class Message:
    labels: frozenset[str]
    read_html: Callable[[], str]


@dataclass(frozen=True)
class Window:
    history_id: int
    messages: tuple[Message, ...]
    complete: bool = True


class ExpiredHistory(Exception):
    """The synthetic history no longer covers the checkpoint."""


@dataclass(frozen=True)
class Eligible:
    """Trusted active France fixtures, never metadata from message text."""

    title: str
    city: str
    # A verified mirror can only refer to an existing public posting.
    mirror_url: str | None = None


@dataclass(frozen=True)
class Result:
    additions: int = 0
    montpellier: int = 0
    attempts: int = 0
    repeats: int = 0
    unresolved: int = 0


def sync(
    engine: sa.Engine,
    observed: datetime,
    notification: int,
    history: Callable[[int, str, int], Window],
    reconcile: Callable[[str, int], Window],
    publishers: frozenset[str],
    eligible: Mapping[str, Eligible],
    *,
    enable_fixtures: bool = False,
) -> Result:
    if enable_fixtures is not True:
        raise PermissionError("Digest fixtures disabled")
    if (
        type(notification) is not int
        or not 0 < notification < 2**64
        or observed.utcoffset() is None
        or observed > datetime.now(UTC)
    ):
        raise ValueError("Invalid fixture notification")
    with engine.begin() as conn:
        conn.execute(
            insert(sources)
            .values(kind="gmail", url=SOURCE, policy="fixtures only")
            .on_conflict_do_nothing(index_elements=[sources.c.url])
        )
        source = conn.execute(
            sa.select(sources).where(sources.c.url == SOURCE).with_for_update()
        ).one()
        if source.kind != "gmail" or source.policy != "fixtures only":
            raise IncompleteScan("unexpected_source")
        cursor = int(source.cursor or "0")
        if notification <= cursor:
            return Result()
        if source.last_success_at and observed < source.last_success_at:
            raise IncompleteScan("stale_digest")
        started = datetime.now(UTC)
        attempts = 1
        if cursor:
            try:
                window = history(cursor, LABEL, 50)
            except ExpiredHistory:
                attempts += 1
                window = reconcile(LABEL, 50)
        else:
            window = reconcile(LABEL, 50)
        if (
            window.complete is not True
            or len(window.messages) > 50
            or type(window.history_id) is not int
            or not notification <= window.history_id < 2**64
        ):
            raise IncompleteScan("incomplete_history")
        links = {}
        for message in window.messages:
            if LABEL in message.labels:
                attempts += 1
            for link in fixture_digest(
                message.labels, message.read_html, publishers, enable_fixtures=True
            ):
                if link.url in eligible:
                    links[link.url] = link
        if len(links) > 500:
            raise IncompleteScan("digest_window_budget")
        # A digest must never reopen a closed public listing or keep a mirror alive.
        destinations = set(links) | {
            eligible[url].mirror_url for url in links if eligible[url].mirror_url
        }
        a = job_sources.c
        aliases = conn.execute(
            sa.select(a.url, a.job_id, a.closed_at, a.missing_since, jobs.c.status)
            .select_from(job_sources.join(jobs))
            .where(a.url.in_(destinations))
        ).all()
        known = {row.url for row in aliases}
        active = confirmed_links(
            (row.url, row.job_id)
            for row in aliases
            if row.closed_at is None
            and row.missing_since is None
            and row.status in {"DISCOVERED", "ACTIVE", "UPDATED", "REOPENED"}
        )
        observed_ids = []
        postings = []
        cities = {}
        for url, link in links.items():
            role = eligible[url]
            if role.mirror_url is not None or url in known:
                observed_ids.append(
                    active.get(role.mirror_url if role.mirror_url is not None else url)
                )
                continue
            key = link.publisher + ":" + link.external_id
            cities[key] = role.city
            postings.append(Posting(key, role.title, url, None, None, None))
        added = _apply(
            conn, source.id, postings, observed, 2, timedelta(days=2), incremental=True
        )
        for key, job in added:
            conn.execute(
                jobs.update().where(jobs.c.id == job).values(location=cities[key])
            )
        conn.execute(
            ingestion_runs.insert().values(
                source_id=source.id,
                started_at=started,
                finished_at=datetime.now(UTC),
                status="succeeded",
                records_seen=len(links),
                request_attempts=attempts,
                request_retries=0,
            )
        )
        conn.execute(
            sources.update()
            .where(sources.c.id == source.id)
            .values(last_success_at=observed, cursor=str(window.history_id))
        )
        observed_ids.extend(job for _, job in added)
        totals = measure(
            [Sample("gmail", attempts, None, tuple(observed_ids))], active.values()
        )["gmail"]
        return Result(
            totals.new,
            sum(cities[key] == "Montpellier" for key, _ in added),
            attempts,
            totals.repeats,
            totals.unresolved,
        )
