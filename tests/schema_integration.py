"""Explicitly run against an isolated, migrated PostgreSQL instance."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from capacity import measure

from backend.collection import reservations
from backend.collection.planning import ScanBudget
from backend.collection.reservations import Lease, complete, reserve
from backend.database import database_url
from backend.provenance import record_observation
from backend.schema import (
    companies,
    establishments,
    ingestion_runs,
    job_sources,
    jobs,
    scan_queue,
    scan_quotas,
    sources,
)

NOW = datetime(2026, 1, 2, 12, tzinfo=UTC)
COMPANY = {"legal_name": "Synthetic", "last_seen_at": NOW, "siren": "001234567"}
JOB = {"title": "Synthetic job", "first_seen_at": NOW, "last_seen_at": NOW}


@pytest.fixture
def db() -> Iterator[sa.Connection]:
    engine = sa.create_engine(database_url())
    with engine.connect() as conn, conn.begin() as tx:
        conn.execute(sa.text("SET LOCAL TIME ZONE 'UTC'"))
        yield conn
        tx.rollback()
    engine.dispose()


def add(db: sa.Connection, table: sa.Table, **values: Any) -> UUID:
    return db.execute(
        table.insert().values(**values).returning(table.c.id)
    ).scalar_one()


def rejected(db: sa.Connection, statement: sa.Executable, code: str) -> None:
    with pytest.raises(sa.exc.IntegrityError) as error, db.begin_nested():
        db.execute(statement)
    assert error.value.orig.sqlstate == code


@pytest.fixture
def alias(db: sa.Connection) -> dict[str, Any]:
    source = add(db, sources, kind="fixture", url="https://a.invalid")
    job = add(db, jobs, **JOB)
    return {
        "source_id": source,
        "external_id": "001",
        "job_id": job,
        "url": "https://a.invalid/001",
        "content_hash": "abc",
        "observed_at": NOW,
    }


def test_identifiers(db: sa.Connection) -> None:
    company = add(db, companies, **COMPANY)
    site = {"company_id": company, "siret": "00123456700001"}
    add(db, establishments, **site)
    rejected(db, companies.insert().values(**COMPANY), "23505")
    rejected(db, establishments.insert().values(**site), "23505")
    rejected(db, companies.insert().values(COMPANY | {"siren": "invalid"}), "23514")
    rejected(db, establishments.insert().values(site | {"siret": "invalid"}), "23514")
    for _ in range(2):
        add(db, companies, **(COMPANY | {"siren": None}))
    assert db.scalar(sa.select(establishments.c.siret)) == site["siret"]


def test_foreign_keys(db: sa.Connection, alias: dict[str, Any]) -> None:
    missing = uuid4()
    for stmt in (
        establishments.insert().values(company_id=missing, siret="00123456700001"),
        jobs.insert().values(company_id=missing, **JOB),
        ingestion_runs.insert().values(
            source_id=missing, started_at=NOW, status="started"
        ),
        job_sources.insert().values(alias | {"job_id": missing}),
        job_sources.insert().values(alias | {"source_id": missing}),
    ):
        rejected(db, stmt, "23503")


def test_unknowns_and_time(db: sa.Connection, alias: dict[str, Any]) -> None:
    job = db.execute(sa.select(jobs)).one()
    assert job.company_id is job.salary_min is job.posted_at is None
    local = NOW.astimezone(timezone(timedelta(hours=2)))
    add(
        db,
        ingestion_runs,
        source_id=alias["source_id"],
        started_at=local,
        status="started",
    )
    run = db.execute(sa.select(ingestion_runs)).one()
    assert run.started_at == NOW and run.started_at.utcoffset() == timedelta(0)
    assert run.finished_at is None and run.records_seen == 0
    assert run.request_attempts is run.request_retries is run.reserved_requests is None
    for attempts, retries, reserved in [
        (1, None, 6),
        (None, 0, None),
        (0, 0, 6),
        (1, 1, 6),
        (2, -1, None),
        (7, 0, 6),
        (None, None, 6),
    ]:
        rejected(
            db,
            ingestion_runs.update().values(
                request_attempts=attempts,
                request_retries=retries,
                reserved_requests=reserved,
            ),
            "23514",
        )
    rejected(
        db,
        jobs.insert().values(JOB | {"last_seen_at": NOW - timedelta(seconds=1)}),
        "23514",
    )
    with pytest.raises(ValueError, match="timezone"):
        record_observation(db, **(alias | {"observed_at": NOW.replace(tzinfo=None)}))


def test_source_scope(db: sa.Connection, alias: dict[str, Any]) -> None:
    record_observation(db, **alias)
    rejected(db, job_sources.insert().values(**alias), "23505")
    other = add(db, sources, kind="fixture", url="https://b.invalid")
    record_observation(
        db, **(alias | {"source_id": other, "url": "https://b.invalid/001"})
    )
    assert set(db.scalars(sa.select(job_sources.c.url))) == {
        alias["url"],
        "https://b.invalid/001",
    }
    assert set(db.scalars(sa.select(job_sources.c.job_id))) == {alias["job_id"]}


def test_replay_and_provenance(db: sa.Connection, alias: dict[str, Any]) -> None:
    newer = alias | {
        "observed_at": NOW + timedelta(days=1),
        "url": "https://a.invalid/new",
        "content_hash": "def",
    }
    for observation in (alias, alias, newer, alias, newer):
        record_observation(db, **observation)
    other = add(db, jobs, **JOB)
    record_observation(
        db, **(alias | {"job_id": other, "observed_at": NOW + timedelta(days=2)})
    )
    assert (
        db.execute(sa.select(*(job_sources.c[key] for key in newer))).mappings().one()
        == newer
    )


def test_capacity_smoke(db: sa.Connection) -> None:
    result = measure(db, 1000, ScanBudget(30, 18, 8, 3, 1, 1))
    assert result["companies"] == 1000 and result["jobs"] == 2000
    assert result["queued"] == 1000 and result["disabled"] == 200
    assert 3 < result["due"] <= 800
    assert result["selected"] == 3 and result["deferred"] == result["due"] - 3
    assert result["reserved_requests"] == result["reserved_credits"] == 18
    assert result["provider_calls"] == 0 and result["storage_bytes"] > 0
    assert result["by_priority"] == (2, 1, 0, 0)


def test_concurrent_queue_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = sa.create_engine(database_url())
    provider = "fixture-" + uuid4().hex
    ids = [uuid4() for _ in range(40)]
    stamp = datetime(2025, 1, 1, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            scan_quotas.insert().values(provider=provider, requests=66, credits=60)
        )
        conn.execute(
            sources.insert(),
            [
                {
                    "id": i,
                    "kind": provider,
                    "url": f"https://{i}.invalid",
                    "policy": "fixtures only",
                }
                for i in ids
            ],
        )
        conn.execute(
            scan_queue.insert(),
            [
                {
                    "source_id": i,
                    "tier": n % 4,
                    "provider": provider,
                    "due_at": stamp,
                    "enabled": True,
                }
                for n, i in enumerate(ids)
            ],
        )
    # A queue entry and quota alone must never authorize a provider.
    with engine.begin() as conn:
        assert reserve(conn, provider, slots=6) == []
        assert (
            conn.scalar(
                sa.select(scan_quotas.c.credits).where(
                    scan_quotas.c.provider == provider
                )
            )
            == 60
        )

    # Supply synthetic registrations only for the concurrent allocation drill.
    def synthetic_sources(_: UUID | sa.Select, *, provider: str | None) -> sa.Select:
        return sa.select(
            sources.c.id.label("source_id"),
            sources.c.id.label("company_id"),
            sa.literal(stamp).label("career_at"),
        ).where(sources.c.id.in_(ids))

    monkeypatch.setattr(reservations, "registration_revisions", synthetic_sources)
    monkeypatch.setitem(reservations.PAGE_LIMITS, provider, 3)
    ready = Barrier(2)

    def consumer() -> list[Lease]:
        with engine.begin() as conn:
            ready.wait(timeout=10)
            return reserve(conn, provider, slots=6)

    with engine.connect() as conn:
        abandoned = reserve(conn, provider, slots=6)
        conn.rollback()
    with ThreadPoolExecutor(max_workers=2) as pool:
        batches = [pool.submit(consumer) for _ in range(2)]
        first, second = [future.result(timeout=20) for future in batches]
    assert sorted([len(first), len(second)]) == [4, 6]
    assert len({item.source_id for item in first + second}) == 10
    assert {item.source_id for item in abandoned} <= {
        item.source_id for item in first + second
    }
    with engine.begin() as conn:
        q = scan_queue.c
        quota = scan_quotas.c
        assert reserve(conn, provider, slots=6) == []
        assert tuple(
            conn.execute(
                sa.select(quota.requests, quota.credits, quota.cursor).where(
                    quota.provider == provider
                )
            ).one()
        ) == (6, 0, 0)
        assert conn.execute(
            sa.select(q.tier, sa.func.count())
            .where(q.provider == provider, q.token.is_not(None))
            .group_by(q.tier)
            .order_by(q.tier)
        ).all() == [(0, 4), (1, 3), (2, 2), (3, 1)]
        old = first[0]
        conn.execute(
            scan_queue.update()
            .where(q.provider == provider)
            .values(enabled=q.source_id == old.source_id)
        )
        conn.execute(
            scan_quotas.update().where(quota.provider == provider).values(credits=6)
        )
        assert reserve(conn, provider, slots=1) == []
        conn.execute(
            scan_queue.update()
            .where(q.source_id == old.source_id)
            .values(expires_at=stamp)
        )
        future = datetime.now(UTC) + timedelta(days=1)
        assert not complete(conn, old, future)
        (replacement,) = reserve(conn, provider, slots=1)
        assert replacement.source_id == old.source_id and replacement.token != old.token
        assert not complete(conn, old, future)
        monkeypatch.undo()
        assert not complete(conn, replacement, future)
        monkeypatch.setattr(reservations, "registration_revisions", synthetic_sources)
        assert complete(conn, replacement, future)
        assert not complete(conn, replacement, future)
        # Later integration cases share this disposable database.
        conn.execute(scan_queue.delete().where(q.provider == provider))
        conn.execute(scan_quotas.delete().where(quota.provider == provider))
        conn.execute(sources.delete().where(sources.c.id.in_(ids)))
    engine.dispose()
