"""Run against the disposable migrated CI database."""

from datetime import UTC, datetime, timedelta

import httpx2 as http
import pytest
import sqlalchemy as sa
from test_lever import ROW, fixture

from backend.collection.service import collect
from backend.database import database_url
from backend.schema import ingestion_runs, job_sources, jobs, sources


def test_scan_lifecycle(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = sa.create_engine(database_url())
    start = datetime(2026, 1, 1, tzinfo=UTC)

    def scan(day: int, *pages: object) -> str:
        return collect(engine, fixture(*pages), start + timedelta(days=day))

    def state() -> sa.Row:
        with engine.connect() as conn:
            return conn.execute(
                sa.select(
                    jobs.c.id,
                    jobs.c.title,
                    jobs.c.status,
                    jobs.c.posted_at,
                    jobs.c.company_id,
                    job_sources.c.missing_scans,
                    job_sources.c.url,
                    job_sources.c.apply_url,
                    job_sources.c.observed_at,
                    sources.c.cursor,
                )
                .select_from(job_sources.join(jobs).join(sources))
                .where(sources.c.kind == "lever")
            ).one()

    item = ROW | {"applyUrl": ROW["hostedUrl"] + "/apply"}
    assert scan(0, [item], []) == "succeeded"
    initial = state()
    assert (
        initial.status == "DISCOVERED"
        and initial.posted_at is initial.company_id is None
    )
    assert initial.url == item["hostedUrl"] and initial.apply_url == item["applyUrl"]
    assert initial.observed_at == start
    assert scan(0, []) == "ignored"
    assert scan(1, [item], []) == "succeeded"
    assert state().status == "ACTIVE"
    assert scan(2, [item | {"text": "Updated"}], []) == "succeeded"
    assert state().status == "UPDATED" and state().title == "Updated"
    assert scan(3, []) == "succeeded"
    before = state()
    assert before.status == "MISSING" and before.missing_scans == 1
    assert scan(6, [item], http.Response(403)) == "failed"
    assert scan(6, [item], [item]) == "failed"
    with pytest.raises(InterruptedError):
        scan(6, [item], InterruptedError())
    assert state() == before
    assert scan(4, []) == "succeeded"
    assert state().status == "MISSING"
    assert scan(5, []) == "succeeded"
    assert state().status == "CLOSED"
    assert scan(6, [item], []) == "succeeded"
    final = state()
    assert (
        final.id == initial.id
        and final.status == "REOPENED"
        and final.missing_scans == 0
    )
    assert scan(1, []) == "ignored" and state() == final
    with engine.connect() as conn:
        assert conn.scalar(sa.select(sa.func.count()).select_from(jobs)) == 1
        assert (
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(ingestion_runs)
                .where(ingestion_runs.c.status == "failed")
            )
            == 2
        )
    # A persistence failure after creating a job must roll back that job too.
    another = {
        "id": "b",
        "text": "Other",
        "hostedUrl": "https://jobs.lever.co/sample/b",
    }

    def interrupt(*args: object, **kwargs: object) -> None:
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr("backend.collection.service.record_observation", interrupt)
        with pytest.raises(InterruptedError):
            scan(7, [another], [])
    assert state() == final
    with engine.begin() as conn:
        assert conn.scalar(sa.select(sa.func.count()).select_from(jobs)) == 1
        other = conn.execute(
            sources.insert()
            .values(kind="fixture", url="https://other.invalid")
            .returning(sources.c.id)
        ).scalar_one()
        conn.execute(
            job_sources.insert().values(
                source_id=other,
                external_id="a",
                job_id=final.id,
                url="https://other.invalid/a",
                content_hash="synthetic",
                observed_at=final.observed_at,
            )
        )
    assert scan(7, []) == "succeeded"
    assert scan(10, []) == "succeeded"
    assert state().status == "REOPENED"
    engine.dispose()
