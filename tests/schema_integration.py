"""Explicitly run against an isolated, migrated PostgreSQL instance."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa

from backend.database import database_url
from backend.provenance import record_observation
from backend.schema import (
    companies,
    establishments,
    ingestion_runs,
    job_sources,
    jobs,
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
