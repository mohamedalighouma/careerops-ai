"""Five-provider fault drill for a fresh disposable PostgreSQL database."""

import os
from datetime import UTC, datetime, timedelta
from threading import Barrier, Lock

import httpx2 as http
import pytest
import sqlalchemy as sa
from test_careers import BOARD, PAGES, ROOT

from backend.careers import inspect_careers
from backend.collection import service
from backend.collection.reservations import Lease
from backend.collection.worker import Pressure, dispatch_fleet
from backend.database import database_url
from backend.discovery import discover
from backend.registration import register_fixture
from backend.schema import (
    companies,
    fixture_observations,
    ingestion_runs,
    job_sources,
    jobs,
    scan_queue,
    scan_quotas,
    scan_reservations,
)


@pytest.mark.skipif(
    os.getenv("FIXTURE_FLEET") != "1", reason="Fresh disposable database required"
)
def test_shared_workers(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime.now(UTC) - timedelta(days=1)
    posting = "https://jobs.ashbyhq.com/fleet/recovery"
    ashby = {
        "apiVersion": "1",
        "jobs": [
            {
                "jobUrl": posting,
                "applyUrl": posting + "/application",
                "title": "SRE",
                "publishedAt": "2026-01-01T00:00:00Z",
                "isListed": True,
            }
        ],
    }
    boards = {
        "lever": ("https://jobs.lever.co/fleet", 6, []),
        "greenhouse": ("https://boards.greenhouse.io/fleet", 2, None),
        "ashby": ("https://jobs.ashbyhq.com/fleet", 2, ashby),
        "recruitee": ("https://fleet.recruitee.com", 2, {"offers": []}),
        "smartrecruiters": (
            "https://careers.smartrecruiters.com/fleet",
            100,
            {"offset": 0, "limit": 50, "totalFound": 0, "content": []},
        ),
    }
    sources = {}
    fixtures = {}
    gate = Barrier(3, timeout=15)
    lock = Lock()
    calls = []

    def handler(provider: str):
        def respond(request: http.Request) -> http.Response:
            with lock:
                calls.append(provider)
                first = len(calls) <= 3
            if first:
                gate.wait()
            if provider == "greenhouse":
                return http.Response(429, headers={"Retry-After": "600"})
            return http.Response(200, json=boards[provider][2])

        return respond

    for index, (kind, (url, cost, _)) in enumerate(boards.items()):
        siren = f"00888800{index}"
        with engine.begin() as conn:
            conn.execute(
                companies.insert().values(
                    siren=siren, legal_name="Demo", active=True, last_seen_at=stamp
                )
            )
        discover(
            engine,
            {siren: [{"siren": siren, "legal_name": "Demo", "url": ROOT + "legal"}]},
            stamp,
            budget=1,
        )
        inspect_careers(
            engine,
            siren,
            {k: v.replace(BOARD, url) for k, v in PAGES.items()},
            {url: siren},
            stamp,
        )
        source = register_fixture(engine, siren, stamp)
        sources[kind] = source
        fixtures[kind] = {source: http.MockTransport(handler(kind))}
        with engine.begin() as conn:
            conn.execute(
                scan_quotas.insert().values(provider=kind, requests=cost, credits=cost)
            )
            conn.execute(
                scan_queue.insert().values(
                    provider=kind, source_id=source, tier=0, enabled=True, due_at=stamp
                )
            )

    complete = service.complete

    def reject_one(conn: sa.Connection, lease: Lease, *args, **kwargs) -> bool:
        if lease.source_id == sources["ashby"]:
            return False
        return complete(conn, lease, *args, **kwargs)

    monkeypatch.setattr(service, "complete", reject_one)
    reports = dispatch_fleet(
        engine,
        fixtures,
        concurrency=3,
        limits=Pressure(30000, 0, 0),
        enable_fixtures=True,
    )
    assert set(calls[:3]) == {"lever", "greenhouse", "ashby"}
    assert sorted(calls) == sorted(boards)
    for kind, report in reports.items():
        assert report.waves == 1
        assert report.stopped == {
            "greenhouse": "scan_failure",
            "ashby": "reservation_rejected",
        }.get(kind, "drained")
        assert report.outcomes == {
            sources[kind]: {"greenhouse": "failed", "ashby": "rejected"}.get(
                kind, "succeeded"
            )
        }
    assert reports.keys() == boards.keys()
    with engine.connect() as conn:
        quotas = conn.execute(sa.select(scan_quotas)).all()
        assert len(quotas) == 5 and all(q.requests == q.credits == 0 for q in quotas)
        assert [q.provider for q in quotas if q.retry_until] == ["greenhouse"]
        charges = conn.execute(sa.select(scan_reservations)).all()
        assert len(charges) == 5
        for row in charges:
            assert (
                row.reserved_credits == row.reserved_requests == boards[row.provider][1]
            )
            assert (row.run_id is None) == (row.provider == "ashby")
        assert conn.scalar(sa.select(sa.func.count()).select_from(ingestion_runs)) == 4
        assert (
            conn.execute(
                sa.select(scan_queue.c.provider).where(scan_queue.c.token.is_not(None))
            ).scalar_one()
            == "ashby"
        )
    # A rejected completion must roll back the nonempty listing, but never
    # refund its charge. Only a new lease can commit the retry.
    monkeypatch.setattr(service, "complete", complete)
    source = sources["ashby"]
    with engine.begin() as conn:
        for table in (jobs, job_sources, fixture_observations):
            assert not conn.scalar(sa.select(sa.exists().select_from(table)))
        conn.execute(
            scan_quotas.update()
            .where(scan_quotas.c.provider == "ashby")
            .values(requests=2, credits=2)
        )

    def retry():
        return dispatch_fleet(
            engine,
            {"ashby": fixtures["ashby"]},
            concurrency=1,
            limits=Pressure(30000, 0, 0),
            enable_fixtures=True,
        )["ashby"]

    assert retry().outcomes == {}
    assert calls.count("ashby") == 1
    with engine.begin() as conn:
        conn.execute(
            scan_queue.update()
            .where(scan_queue.c.source_id == source)
            .values(expires_at=stamp)
        )
    assert retry().outcomes == {source: "succeeded"}
    assert calls.count("ashby") == 2
    with engine.connect() as conn:
        charges = conn.execute(
            sa.select(scan_reservations).where(scan_reservations.c.source_id == source)
        ).all()
        assert len(charges) == 2
        assert sum(row.reserved_credits for row in charges) == 4
        assert sum(row.run_id is None for row in charges) == 1
        (run_id,) = [row.run_id for row in charges if row.run_id is not None]
        alias = conn.execute(sa.select(job_sources)).one()
        assert alias.source_id == source and alias.url == posting
        assert conn.execute(sa.select(jobs.c.id)).scalar_one() == alias.job_id
        assert conn.execute(
            sa.select(fixture_observations.c.run_id, fixture_observations.c.job_id)
        ).one() == (run_id, alias.job_id)
    engine.dispose()
