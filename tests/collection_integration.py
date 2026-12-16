"""Run against the disposable migrated CI database."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from queue import Queue
from uuid import UUID

import httpx2 as http
import pytest
import sqlalchemy as sa
from test_greenhouse import ROW as GREENHOUSE_ROW
from test_greenhouse import board as greenhouse_board
from test_greenhouse import fixture as greenhouse_fixture
from test_lever import ROW, fixture

from backend.collection import Posting
from backend.collection.service import _apply, collect
from backend.database import database_url
from backend.schema import (
    fixture_observations,
    ingestion_runs,
    job_sources,
    jobs,
    republication_candidates,
    scan_reservations,
    sources,
)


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
    assert (
        scan(6, http.Response(200, json=[], headers={"Content-Length": "200"}))
        == "failed"
    )
    assert state() == before
    assert (
        scan(6, http.Response(200, json=[], headers={"X-Total-Count": "1"})) == "failed"
    )
    assert state() == before
    assert (
        scan(
            4,
            http.Response(
                200, json=[], headers={"Link": '<https://example.invalid>; rel="next"'}
            ),
        )
        == "failed"
    )
    assert state() == before
    assert (
        scan(
            4,
            [item],
            http.Response(200, json=[], headers={"Content-Range": "items 0-0/2"}),
        )
        == "failed"
    )
    assert state() == before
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
            == 6
        )
        assert (
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(ingestion_runs)
                .where(
                    ingestion_runs.c.status == "failed",
                    ingestion_runs.c.error_code == "invalid_total",
                )
            )
            == 1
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


@pytest.mark.parametrize("skew", [0, 10])
def test_concurrent_last_alias_closures(skew: int) -> None:
    """Hold the first closure open until the other finishes or waits on it."""
    engine = sa.create_engine(database_url())
    seen = datetime(2026, 1, 1, tzinfo=UTC)
    latest = seen + timedelta(days=skew)
    with engine.begin() as conn:
        job = conn.execute(
            jobs.insert()
            .values(
                title="Shared", status="ACTIVE", first_seen_at=seen, last_seen_at=latest
            )
            .returning(jobs.c.id)
        ).scalar_one()
        ids = []
        for board, stamp in (("first", latest), ("second", seen)):
            url = f"https://{board}-{skew}.invalid"
            source = conn.execute(
                sources.insert().values(kind="fixture", url=url).returning(sources.c.id)
            ).scalar_one()
            ids.append(source)
            conn.execute(
                job_sources.insert().values(
                    job_id=job,
                    source_id=source,
                    external_id="one",
                    url=url + "/one",
                    content_hash="synthetic",
                    observed_at=stamp,
                    missing_since=stamp + timedelta(days=1),
                    missing_scans=1,
                )
            )

    pids: Queue[int] = Queue()

    def close(conn: sa.Connection, source_id: UUID) -> None:
        stamp = latest if source_id == ids[0] else seen
        _apply(conn, source_id, [], stamp + timedelta(days=4), 2, timedelta(days=2))

    def second() -> None:
        with engine.begin() as conn:
            conn.exec_driver_sql("SET LOCAL lock_timeout = '10s'")
            pids.put(conn.exec_driver_sql("SELECT pg_backend_pid()").scalar_one())
            close(conn, ids[1])

    with ThreadPoolExecutor(max_workers=1) as pool:
        with engine.begin() as first:
            close(first, ids[0])
            future = pool.submit(second)
            pid = pids.get(timeout=5)
            deadline = time.monotonic() + 5
            while not future.done():
                if first.scalar(
                    sa.text("SELECT pg_backend_pid() = ANY(pg_blocking_pids(:pid))"),
                    {"pid": pid},
                ):
                    break
                assert time.monotonic() < deadline, "second reconciliation stalled"
                time.sleep(0.01)
        future.result(timeout=10)
    with engine.connect() as conn:
        stamps = conn.scalars(
            sa.select(job_sources.c.closed_at).where(job_sources.c.job_id == job)
        ).all()
        assert len(stamps) == 2 and all(stamps)
        state = sa.select(jobs.c.status, jobs.c.title, jobs.c.last_seen_at).where(
            jobs.c.id == job
        )
        assert conn.execute(state).one() == ("CLOSED", "Shared", latest)
        if skew:
            # A delayed reappearance is fresh for board two only.
            item = Posting(
                "one", "Older", f"https://second-{skew}.invalid/one", None, None, None
            )
            _apply(conn, ids[1], [item], seen + timedelta(days=5), 2, timedelta(days=2))
            assert conn.execute(state).one() == ("REOPENED", "Shared", latest)
    engine.dispose()


def test_republication_evidence() -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 1, 1, tzinfo=UTC)

    def scan(day: int, rows: dict[str, str], *, fail: bool = False) -> str:
        from backend.collection.lever import Lever

        page = [
            {
                "id": key,
                "text": title,
                "hostedUrl": "https://jobs.lever.co/republish/" + key,
            }
            for key, title in rows.items()
        ]
        pages = iter([page, {} if fail else []])
        adapter = Lever(
            "republish",
            http.MockTransport(lambda _: http.Response(200, json=next(pages))),
        )
        return collect(engine, adapter, stamp + timedelta(days=day))

    original = {
        "a": "Cloud Engineer",
        "b": "SRE",
        "c": "SRE",
        "d": "Platform",
        "e": "DevOps",
        "f": "Tester",
    }
    changed = {
        "g": " cloud  ENGINEER ",
        "h": "SRE",
        "d": "Platform",
        "i": "Platform",
        "j": "DevOps",
        "k": "DevOps",
        "l": "Other",
    }
    assert scan(0, original) == "succeeded"
    assert scan(1, changed, fail=True) == "failed"
    # A small nonempty fragment must not consume the next observation instant.
    assert scan(2, {"a": "Changed"}) == "failed"
    assert scan(2, changed) == "succeeded"
    assert scan(2, changed) == "ignored"
    assert scan(3, changed) == "succeeded"
    with engine.connect() as conn:
        hint = conn.execute(
            sa.select(republication_candidates)
            .join_from(republication_candidates, ingestion_runs)
            .join(sources)
            .where(sources.c.url.endswith("/republish"))
        ).one()
        assert (hint.previous_external_id, hint.new_external_id) == ("a", "g")
        assert hint.previous_job_id != hint.new_job_id
        aliases = dict(
            conn.execute(
                sa.select(job_sources.c.external_id, job_sources.c.job_id)
                .join(sources)
                .where(sources.c.url.endswith("/republish"))
            ).all()
        )
        assert len(set(aliases.values())) == len(original.keys() | changed.keys())
        assert (aliases["a"], aliases["g"]) == (hint.previous_job_id, hint.new_job_id)
    # Seven visible jobs dropping to two is below 75%. The next baseline
    # contains only those two, even though the old aliases still exist.
    assert scan(4, {"d": "Platform", "l": "Other"}) == "succeeded"
    assert scan(5, {"d": "Platform"}) == "succeeded"


def test_greenhouse_snapshot_lifecycle() -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 1, 4, tzinfo=UTC)

    def scan(day: int, payload: dict) -> str:
        return collect(engine, greenhouse_fixture(payload), stamp + timedelta(days=day))

    def state() -> sa.Row:
        with engine.connect() as conn:
            return conn.execute(
                sa.select(
                    jobs.c.id,
                    jobs.c.status,
                    jobs.c.posted_at,
                    job_sources.c.source_updated_at,
                    job_sources.c.observed_at,
                    job_sources.c.missing_scans,
                    sources.c.cursor,
                )
                .select_from(job_sources.join(jobs).join(sources))
                .where(sources.c.kind == "greenhouse")
            ).one()

    original = greenhouse_board([GREENHOUSE_ROW])
    assert scan(0, original) == "succeeded"
    initial = state()
    assert initial.posted_at is None and initial.observed_at == stamp
    assert initial.source_updated_at == datetime(2026, 1, 2, 1, 4, 5, tzinfo=UTC)
    assert scan(0, greenhouse_board([])) == "ignored"
    assert scan(1, greenhouse_board([]) | {"meta": {"total": 1}}) == "failed"
    assert state() == initial
    for day in (1, 4):
        partial = greenhouse_board([]) | {"meta": {"total": 0, "hasMore": True}}
        assert scan(day, partial) == "failed"
        assert state() == initial
    for revision in ("2026-01-01T00:00:00Z", "2027-01-01T00:00:00Z"):
        assert (
            scan(1, greenhouse_board([GREENHOUSE_ROW | {"updated_at": revision}]))
            == "failed"
        )
        assert state() == initial
    assert scan(2, greenhouse_board([])) == "succeeded"
    assert state().status == "MISSING"
    assert scan(5, greenhouse_board([])) == "succeeded"
    assert state().status == "CLOSED"
    assert scan(6, original) == "succeeded"
    final = state()
    assert final.status == "REOPENED" and final.id == initial.id
    change = GREENHOUSE_ROW | {"title": "New title"}
    assert scan(7, greenhouse_board([change])) == "failed"
    assert state() == final
    newer = change | {"updated_at": "2026-01-03T00:00:00Z"}
    assert scan(7, greenhouse_board([newer])) == "succeeded"
    assert state().status == "UPDATED"
    assert scan(8, greenhouse_board([newer])) == "succeeded"
    assert state().status == "ACTIVE"
    engine.dispose()


@pytest.mark.parametrize("kind", ["ashby", "recruitee", "smartrecruiters"])
def test_fixture_source_atomicity(kind: str) -> None:
    import test_ashby as ash
    import test_recruitee as rec
    import test_smartrecruiters as smart

    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 1, 5, tzinfo=UTC)
    revised = rec.OFFER | {"updated_at": "2026-01-04T00:00:00Z"}

    def adapter(incomplete: bool = False):
        if kind == "ashby":
            return ash.fixture(ash.BODY | ({"next": "more"} if incomplete else {}))
        if kind == "recruitee":
            return rec.fixture(rec.BODY if incomplete else {"offers": [revised]})
        pages = smart.payloads()
        if incomplete:
            # A change in the first detail must roll back if the last detail fails.
            pages[0]["content"][0]["name"] = pages[2]["name"] = "Changed"
            pages[-1]["id"] = "12"
        return smart.fixture(pages, requests=4)

    def state():
        with engine.connect() as conn:
            return conn.execute(
                sa.select(
                    job_sources,
                    jobs.c.title,
                    jobs.c.posted_at,
                    jobs.c.status,
                    sources.c.cursor,
                    sources.c.last_success_at,
                )
                .select_from(job_sources.join(jobs).join(sources))
                .where(sources.c.url == adapter().url)
                .order_by(job_sources.c.external_id)
            ).all()

    assert collect(engine, adapter(), stamp) == "succeeded"
    initial = state()
    with engine.connect() as conn:
        r = ingestion_runs.c
        assert conn.execute(
            sa.select(r.request_attempts, r.request_retries, r.reserved_requests).where(
                r.source_id == initial[0].source_id
            )
        ).one() == (4 if kind == "smartrecruiters" else 1, 0, None)
    assert [row.external_id for row in initial] == {
        "ashby": ["role-123"],
        "recruitee": ["19"],
        "smartrecruiters": ["10", "11"],
    }[kind]
    assert all(row.posted_at == datetime(2026, 1, 2, 23, tzinfo=UTC) for row in initial)
    assert collect(engine, adapter(), stamp) == "ignored"
    for day in (1, 4):
        assert collect(engine, adapter(True), stamp + timedelta(days=day)) == "failed"
        assert state() == initial
    assert collect(engine, adapter(), stamp + timedelta(days=5)) == "succeeded"
    recovered = state()
    assert [row.job_id for row in recovered] == [row.job_id for row in initial]
    assert all(row.status == "ACTIVE" and row.missing_scans == 0 for row in recovered)
    if kind == "smartrecruiters":
        from backend.source_yield import Sample, measure, snapshot_links

        source_id = recovered[0].source_id
        eligible = {row.job_id for row in recovered}
        current = stamp + timedelta(days=5)
        with engine.connect() as conn:
            assert not snapshot_links(conn, source_id, stamp, eligible)
            first, second = recovered
            links = snapshot_links(conn, source_id, current, eligible)
            assert links == {row.url: row.job_id for row in recovered}
            assert snapshot_links(conn, source_id, current, {first.job_id}) == {
                first.url: first.job_id
            }
            rows = measure(
                [
                    Sample("ATS", 4, None, tuple(links.values())),
                    Sample("feed", 1, None, (links.get(first.url),)),
                    Sample("alert", 0, None, (links.get(second.url),)),
                ]
            )
            assert [r.new for r in rows.values()] == [2, 0, 0]
            # Transaction rolls back before the recovery scan.
            conn.execute(
                job_sources.update()
                .where(job_sources.c.job_id == second.job_id)
                .values(url=first.url)
            )
            assert not snapshot_links(conn, source_id, current, {first.job_id})
            conn.execute(
                jobs.update().where(jobs.c.id == first.job_id).values(status="CLOSED")
            )
            assert not snapshot_links(conn, source_id, current, {first.job_id})
        empty = {"limit": 1, "offset": 0, "totalFound": 0, "content": []}
        assert (
            collect(engine, smart.fixture([empty]), stamp + timedelta(days=6))
            == "failed"
        )
        assert state() == recovered
        assert collect(engine, adapter(), stamp + timedelta(days=7)) == "succeeded"
        assert [row.job_id for row in state()] == [row.job_id for row in initial]
    engine.dispose()


@pytest.mark.parametrize("kind", ["ashby", "recruitee"])
def test_partial_lists_never_imply_absence(kind: str) -> None:
    from backend.collection.ashby import Ashby
    from backend.collection.recruitee import Recruitee

    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 2, 1, tzinfo=UTC)

    def scan(day: int, titles: dict[str, str]) -> None:
        rows = []
        for key, title in titles.items():
            if kind == "ashby":
                url = f"https://jobs.ashbyhq.com/partial/{key}"
                rows.append(
                    {
                        "jobUrl": url,
                        "applyUrl": url + "/application",
                        "title": title,
                        "publishedAt": "2026-01-01T00:00:00Z",
                        "isListed": True,
                    }
                )
            else:
                url = f"https://partial.recruitee.com/o/role-{key}"
                rows.append(
                    {
                        "id": int(key),
                        "slug": "role-" + key,
                        "title": title,
                        "kind": "job",
                        "status": "published",
                        "careers_url": url,
                        "careers_apply_url": url + "/c/new",
                        "published_at": "2026-01-01T00:00:00Z",
                    }
                )
        body = (
            {"apiVersion": "1", "jobs": rows} if kind == "ashby" else {"offers": rows}
        )
        statuses = iter([503, 200] if day in (6, 11) else [200])
        transport = http.MockTransport(
            lambda _: http.Response(next(statuses), json=body)
        )
        adapter = (Ashby if kind == "ashby" else Recruitee)(
            "partial", transport, enable_fixtures=True, sleep=lambda _: None
        )
        assert collect(engine, adapter, stamp + timedelta(days=day)) == "succeeded"
        assert next(statuses, None) is None

    def state():
        with engine.connect() as conn:
            return {
                row.external_id: row
                for row in conn.execute(
                    sa.select(
                        job_sources, jobs.c.title, jobs.c.last_seen_at, jobs.c.status
                    )
                    .select_from(job_sources.join(jobs).join(sources))
                    .where(sources.c.kind == kind, sources.c.url.contains("partial"))
                )
            }

    # An 80% drop would reject an authoritative full-board scan.
    omitted = {"101": "Platform", "103": "Ops", "104": "Cloud", "105": "Linux"}
    for day in (0, 1):
        scan(day, {**omitted, "102": "SRE"})
    before = state()
    assert before["101"].status == "ACTIVE"
    for day in (2, 6):
        scan(day, {"102": f"SRE {day}"})
        current = state()
        for key in omitted:
            assert current[key] == before[key]
        assert current["102"].job_id == before["102"].job_id
        assert current["102"].title == f"SRE {day}"
        assert current["102"].last_seen_at == stamp + timedelta(days=day)
    for day in (7, 11):
        scan(day, {})
        assert state() == current
    with engine.connect() as conn:
        r = ingestion_runs.c
        measurements = conn.execute(
            sa.select(
                r.records_seen,
                r.request_attempts,
                r.request_retries,
                r.reserved_requests,
            ).where(r.source_id == before["101"].source_id)
        ).all()
        assert sorted(measurements) == [
            (0, 1, 0, None),
            (0, 2, 1, None),
            (1, 1, 0, None),
            (1, 2, 1, None),
            (5, 1, 0, None),
            (5, 1, 0, None),
        ]
        # These direct adapter scans consumed requests without scheduled leases.
        source_id = before["101"].source_id
        assert not conn.scalar(
            sa.select(sa.exists().where(scan_reservations.c.source_id == source_id))
        )
        runs = sa.select(r.id).where(r.source_id == source_id)
        assert not conn.scalar(
            sa.select(sa.exists().where(fixture_observations.c.run_id.in_(runs)))
        )
    engine.dispose()
