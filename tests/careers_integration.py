"""Exercise domain and career decisions together on disposable PostgreSQL."""

from datetime import UTC, datetime, timedelta

import httpx2 as http
import pytest
import sqlalchemy as sa
from test_careers import BOARD, CAREER, PAGES, ROOT, SIREN
from test_greenhouse import ROW as GREENHOUSE_ROW
from test_greenhouse import board as greenhouse_board
from test_lever import ROW

from backend.careers import current_board, inspect_careers
from backend.collection import checkpoint, service
from backend.collection.accounting import (
    capture_commits,
    hourly_count,
    reservation_usage,
)
from backend.collection.archive import fixture_batch
from backend.collection.lever import Lever
from backend.collection.reservations import registered_sources, reserve
from backend.collection.service import collect
from backend.collection.worker import (
    Pressure,
    dispatch_fixtures,
    measure_pressure,
    run_batch,
)
from backend.database import database_url
from backend.discovery import discover
from backend.discovery_coverage import Coverage, discovery_coverage
from backend.registration import (
    RevalidationKey,
    due_for_revalidation,
    register_fixture,
    revalidation_page,
)
from backend.schema import (
    career_checks,
    companies,
    fixture_checkpoints,
    fixture_observations,
    ingestion_runs,
    job_sources,
    jobs,
    scan_queue,
    scan_quotas,
    scan_reservations,
    source_registrations,
    sources,
)
from backend.signals import HiringSignal, fixture_signal


def test_career_history() -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    day = timedelta(days=1)
    directory = {SIREN: [{"siren": SIREN, "legal_name": "Demo", "url": ROOT + "legal"}]}
    owners = {BOARD: SIREN}

    def baseline(conn: sa.Connection) -> tuple:
        return tuple(
            conn.execute(sa.select(table).order_by(table.c.id)).all()
            for table in (sources, jobs)
        )

    with engine.begin() as conn:
        conn.execute(
            companies.insert().values(
                siren=SIREN, legal_name="Demo", active=True, last_seen_at=stamp
            )
        )
        before = baseline(conn)
    with pytest.raises(ValueError, match="domain"):
        inspect_careers(engine, SIREN, PAGES, owners, stamp)
    discover(engine, directory, stamp, budget=1)
    assert (
        inspect_careers(engine, SIREN, PAGES, owners, stamp + day).reason
        == "corroborated"
    )
    assert inspect_careers(engine, SIREN, PAGES, owners, stamp + day) is None
    assert inspect_careers(engine, SIREN, PAGES, {}, stamp) is None
    with pytest.raises(ValueError, match="Conflicting"):
        inspect_careers(engine, SIREN, PAGES, {}, stamp + day)
    with pytest.raises(ValueError, match="Missing"):
        inspect_careers(engine, SIREN, {ROOT: PAGES[ROOT]}, owners, stamp + 2 * day)
    with engine.connect() as conn:
        assert current_board(conn, SIREN) == BOARD
        row = conn.execute(sa.select(career_checks)).one()
        assert row.domain_at == stamp and row.career_url == CAREER
    inspect_careers(engine, SIREN, PAGES, {}, stamp + 2 * day)
    with engine.connect() as conn:
        assert current_board(conn, SIREN) is None
    inspect_careers(engine, SIREN, PAGES, owners, stamp + 3 * day)
    discover(engine, directory, stamp + 4 * day, budget=1)
    with engine.connect() as conn:
        assert current_board(conn, SIREN) is None
    with pytest.raises(ValueError, match="domain"):
        inspect_careers(engine, SIREN, PAGES, owners, stamp + 3 * day)
    inspect_careers(engine, SIREN, PAGES, owners, stamp + 5 * day)
    with engine.connect() as conn:
        assert current_board(conn, SIREN) == BOARD
    discover(engine, {SIREN: []}, stamp + 6 * day, budget=1)
    with engine.connect() as conn:
        assert current_board(conn, SIREN) is None
        assert baseline(conn) == before
        assert conn.scalar(sa.select(sa.func.count()).select_from(career_checks)) == 4
    engine.dispose()


def test_registration_history() -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    day = timedelta(days=1)
    first, second = "005555556", "005555557"

    def verify(siren: str, board: str, at: datetime) -> None:
        directory = {
            siren: [{"siren": siren, "legal_name": "Demo", "url": ROOT + "legal"}]
        }
        discover(engine, directory, at, budget=1)
        inspect_careers(
            engine,
            siren,
            {k: v.replace(BOARD, board) for k, v in PAGES.items()},
            {board: siren},
            at + day,
        )

    def due(days: int, budget: int = 10) -> list[str]:
        with engine.connect() as conn:
            return due_for_revalidation(conn, stamp + days * day, budget=budget)

    with engine.begin() as conn:
        for siren in (first, second):
            conn.execute(
                companies.insert().values(
                    siren=siren, legal_name="Demo", active=True, last_seen_at=stamp
                )
            )
    verify(first, BOARD, stamp)
    with pytest.raises(ValueError, match="Fresh"):
        register_fixture(engine, first, stamp)
    source = register_fixture(engine, first, stamp + day)
    with engine.begin() as conn:
        conn.execute(
            sources.update()
            .where(sources.c.id == source)
            .values(cursor="saved", policy="blocked")
        )
    with pytest.raises(ValueError, match="policy"):
        register_fixture(engine, first, stamp + day)
    assert due(30) == []
    with engine.begin() as conn:
        conn.execute(
            sources.update()
            .where(sources.c.id == source)
            .values(policy="fixtures only")
        )
    assert register_fixture(engine, first, stamp + day) == source
    assert due(29) == [] and due(30) == [first]
    with pytest.raises(ValueError, match="Fresh"):
        register_fixture(engine, first, stamp + 30 * day)
    verify(second, BOARD, stamp + day)
    with pytest.raises(ValueError, match="owner"):
        register_fixture(engine, second, stamp + 2 * day)
    verify(second, BOARD + "2", stamp + 2 * day)
    register_fixture(engine, second, stamp + 3 * day)
    assert due(32, 1) == [first] and due(32) == [first, second]
    inspect_careers(engine, first, PAGES, {}, stamp + 33 * day)
    assert due(33) == [second]
    discover(engine, {second: []}, stamp + 34 * day, budget=1)
    assert due(34) == []
    with pytest.raises(ValueError, match="Fresh"):
        register_fixture(engine, second, stamp + 34 * day)
    with engine.connect() as conn:
        assert (
            conn.scalar(sa.select(sources.c.cursor).where(sources.c.id == source))
            == "saved"
        )
        assert (
            conn.scalar(sa.select(sa.func.count()).select_from(source_registrations))
            == 2
        )
    engine.dispose()


def test_fixture_signal() -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 2, 1, tzinfo=UTC)
    hour = timedelta(hours=1)
    siren = "005555558"
    board = BOARD + "3"
    pages = {k: v.replace(BOARD, board) for k, v in PAGES.items()}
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
    inspect_careers(engine, siren, pages, {board: siren}, stamp)
    source = register_fixture(engine, siren, stamp)

    def signal(hours: int) -> HiringSignal | None:
        with engine.connect() as conn:
            return fixture_signal(conn, siren, stamp + hours * hour)

    def scan(hours: int, ids: str) -> None:
        pages = iter(
            [
                [
                    {"id": i, "text": "Engineer", "hostedUrl": board + "/" + i}
                    for i in ids
                ],
                [],
            ]
        )
        adapter = Lever(
            board.rsplit("/", 1)[1],
            http.MockTransport(lambda _: http.Response(200, json=next(pages))),
        )
        assert collect(engine, adapter, stamp + hours * hour) == "succeeded"

    assert signal(0) is None
    scan(1, "ab")
    assert signal(0) is None
    assert signal(1) == HiringSignal(source, board, stamp + hour, 2)
    # A different verified domain claims this tenant before it is registered.
    rival = "005555559"
    other = "https://rival.invalid/"
    with engine.begin() as conn:
        conn.execute(
            companies.insert().values(
                siren=rival, legal_name="Rival", active=True, last_seen_at=stamp
            )
        )
    discover(
        engine,
        {rival: [{"siren": rival, "legal_name": "Rival", "url": other + "legal"}]},
        stamp + 2 * hour,
        budget=1,
    )
    rival_pages = {url.replace(ROOT, other): html for url, html in pages.items()}
    decision = inspect_careers(
        engine, rival, rival_pages, {board: rival}, stamp + 2 * hour
    )
    assert decision.reason == "corroborated"
    assert signal(2) is None
    with pytest.raises(ValueError, match="owner"):
        register_fixture(engine, siren, stamp + 2 * hour)
    inspect_careers(engine, rival, rival_pages, {}, stamp + 3 * hour)
    assert signal(3) == HiringSignal(source, board, stamp + hour, 2)
    assert signal(25) is None
    scan(26, "b")
    assert signal(26).visible_postings == 1
    scan(27, "")
    assert signal(27) is None
    scan(28, "b")
    assert signal(28).visible_postings == 1
    inspect_careers(engine, siren, pages, {}, stamp + 29 * hour)
    assert signal(29) is None
    # Revocation does not transfer historical source ownership.
    inspect_careers(engine, rival, rival_pages, {board: rival}, stamp + 30 * hour)
    with pytest.raises(ValueError, match="owner"):
        register_fixture(engine, rival, stamp + 30 * hour)
    engine.dispose()


def test_revalidation_paging_and_renewal() -> None:
    engine = sa.create_engine(database_url())
    first, second, third = "005555560", "005555561", "005555562"
    start = datetime(2026, 3, 1, tzinfo=UTC)
    now = start + timedelta(days=31)
    with engine.begin() as conn:
        for siren in (third, second, first):
            conn.execute(
                companies.insert().values(
                    siren=siren, legal_name="Demo", active=True, last_seen_at=start
                )
            )

    def renew(siren: str, at: datetime) -> None:
        board = BOARD + siren
        discover(
            engine,
            {siren: [{"siren": siren, "legal_name": "Demo", "url": ROOT + "legal"}]},
            at,
            budget=1,
        )
        inspect_careers(
            engine,
            siren,
            {k: v.replace(BOARD, board) for k, v in PAGES.items()},
            {board: siren},
            at,
        )
        register_fixture(engine, siren, at)

    def page(after: RevalidationKey | None = None) -> list[RevalidationKey]:
        with engine.connect() as conn:
            return revalidation_page(conn, now, budget=1, after=after)

    renew(second, start)
    renew(first, start)
    later = start + timedelta(days=1)
    renew(third, later)
    head = page()
    assert head == [RevalidationKey(start, first)]
    assert page() == head
    # Skip a temporarily unavailable company without changing its evidence.
    middle = page(head[0])
    assert middle == [RevalidationKey(start, second)]
    renew(second, now)
    renew(second, now)
    # Both the previous page and its cursor can disappear during processing.
    renew(first, now)
    tail = page(middle[0])
    assert tail == [RevalidationKey(later, third)]
    assert page(tail[0]) == []
    renew(third, now)
    assert page() == []
    engine.dispose()


def test_scheduled_collection(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime.now(UTC) - timedelta(hours=1)
    due = datetime.now(UTC) + timedelta(days=1)

    def adapter() -> Lever:
        pages = iter([[ROW | {"hostedUrl": "https://jobs.lever.co/scheduled/a"}], []])
        return Lever(
            "scheduled",
            http.MockTransport(lambda _: http.Response(200, json=next(pages))),
            requests=6,
            retries=1,
        )

    siren = "005555563"
    board = "https://jobs.lever.co/scheduled"
    pages = {k: v.replace(BOARD, board) for k, v in PAGES.items()}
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
    inspect_careers(engine, siren, pages, {board: siren}, stamp)
    source = register_fixture(engine, siren, stamp)
    with engine.begin() as conn:
        conn.execute(
            sources.update()
            .where(sources.c.id == source)
            .values(
                fixture_export_until=sa.func.statement_timestamp()
                + sa.text("interval '1 day'")
            )
        )
        conn.execute(
            scan_quotas.insert().values(provider="lever", requests=6, credits=6)
        )
        conn.execute(
            scan_queue.insert().values(
                source_id=source, provider="lever", tier=0, due_at=stamp, enabled=True
            )
        )
        (lease,) = reserve(conn, "lever", slots=1)
    from backend.collection.reservations import complete, leased_registration

    charge = scan_reservations.c
    with engine.connect() as conn:
        assert conn.scalar(leased_registration(lease)) == source
        conn.execute(
            scan_reservations.update()
            .where(charge.source_id == source)
            .values(company_id=None, career_at=None)
        )
        assert not conn.scalar(leased_registration(lease))
        assert not complete(conn, lease, due)

    def refresh(conn: sa.Connection) -> None:
        # Simulate the same board owner renewing before completion. The
        # connection rolls back after each check to preserve the original lease.
        previous = (
            conn.execute(
                sa.select(career_checks).where(career_checks.c.board_url == board)
            )
            .mappings()
            .one()
        )
        refreshed = stamp + timedelta(minutes=1)
        conn.execute(
            career_checks.insert().values(
                **(dict(previous) | {"observed_at": refreshed})
            )
        )
        conn.execute(
            source_registrations.insert().values(
                source_id=source, company_id=previous["company_id"], career_at=refreshed
            )
        )

    with engine.connect() as conn:
        refresh(conn)
        assert conn.scalar(registered_sources(source)) == source
        assert conn.scalar(leased_registration(lease)) is None
        assert not complete(conn, lease, due)
        with pytest.raises(service.ReservationRejected, match="registration"):
            service._lock_source(conn, adapter(), lease, stamp)
        assert (
            conn.scalar(sa.select(charge.career_at).where(charge.source_id == source))
            == stamp
        )
    with pytest.raises(ValueError, match="lease"):
        collect(engine, adapter(), stamp)
    oversized = adapter()
    oversized.requests = 7
    with pytest.raises(ValueError, match="budget"):
        collect(engine, oversized, stamp, lease=lease, next_due=due)
    with monkeypatch.context() as patch:
        finish = service.complete

        def expire(conn: sa.Connection, *args: object, **kwargs: object) -> bool:
            conn.execute(
                scan_queue.update()
                .where(scan_queue.c.source_id == source)
                .values(expires_at=stamp)
            )
            return finish(conn, lease, due, **kwargs)

        patch.setattr(service, "complete", expire)
        with pytest.raises(RuntimeError, match="completion"):
            collect(engine, adapter(), stamp, lease=lease, next_due=due)
    with engine.connect() as conn:
        assert (
            conn.scalar(sa.select(sources.c.cursor).where(sources.c.id == source))
            is None
        )
        for table in (job_sources, ingestion_runs):
            assert not conn.scalar(
                sa.select(sa.exists().where(table.c.source_id == source))
            )
    assert collect(engine, adapter(), stamp, lease=lease, next_due=due) == "succeeded"
    with pytest.raises(ValueError, match="lease"):
        collect(engine, adapter(), stamp, lease=lease, next_due=due)
    with engine.connect() as conn:
        assert conn.execute(
            sa.select(scan_queue.c.token, scan_queue.c.due_at).where(
                scan_queue.c.source_id == source
            )
        ).one() == (None, due)
        assert (
            conn.scalar(
                sa.select(job_sources.c.external_id).where(
                    job_sources.c.source_id == source
                )
            )
            == "a"
        )

    with engine.connect() as conn:
        refresh(conn)
        reg = source_registrations.c
        assert conn.execute(
            sa.select(reg.career_at, companies.c.siren)
            .select_from(scan_reservations)
            .join(ingestion_runs, ingestion_runs.c.id == charge.run_id)
            .join(
                source_registrations,
                sa.and_(
                    reg.source_id == charge.source_id,
                    reg.company_id == charge.company_id,
                    reg.career_at == charge.career_at,
                ),
            )
            .join(companies, companies.c.id == reg.company_id)
            .where(charge.source_id == source, ingestion_runs.c.status == "succeeded")
        ).one() == (stamp, siren)

    # Fund the worker and simulate the next due interval.
    def make_due() -> None:
        with engine.begin() as conn:
            conn.execute(
                scan_queue.update()
                .where(scan_queue.c.source_id == source)
                .values(due_at=stamp, expires_at=None, token=None)
            )

    make_due()
    with engine.begin() as conn:
        conn.execute(
            scan_quotas.update()
            .where(scan_quotas.c.provider == "lever")
            .values(requests=18, credits=18)
        )
    with engine.connect() as conn:
        assert reserve(conn, "lever", slots=1, source_ids=frozenset()) == []
    failed = http.MockTransport(lambda _: http.Response(503))
    assert run_batch(engine, {source: failed}, slots=1, enable_fixtures=True) == {
        source: "failed"
    }
    with engine.connect() as conn:
        assert (
            conn.scalar(
                sa.select(sources.c.last_success_at).where(sources.c.id == source)
            )
            == stamp
        )
    make_due()
    responses = iter(
        [
            http.Response(503),
            http.Response(
                200, json=[ROW | {"hostedUrl": "https://jobs.lever.co/scheduled/a"}]
            ),
            http.Response(200, json=[]),
        ]
    )
    transport = http.MockTransport(lambda _: next(responses))
    assert run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) == {
        source: "succeeded"
    }
    assert run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) == {}
    with engine.connect() as conn:
        r = ingestion_runs.c
        assert conn.execute(
            sa.select(r.request_attempts, r.request_retries, r.reserved_requests)
            .where(r.source_id == source)
            .order_by(r.started_at)
        ).all() == [(2, 0, 6), (2, 1, 6), (3, 1, 6)]
        assert (
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(ingestion_runs)
                .where(ingestion_runs.c.source_id == source)
            )
            == 3
        )
        assert (
            conn.scalar(
                sa.select(scan_quotas.c.credits).where(
                    scan_quotas.c.provider == "lever"
                )
            )
            == 6
        )
    make_due()
    with engine.begin() as conn:
        conn.execute(
            scan_quotas.update()
            .where(scan_quotas.c.provider == "lever")
            .values(requests=12, credits=12)
        )
        (second,) = reserve(conn, "lever", slots=1)
    with engine.connect() as conn, pytest.raises(RuntimeError, match="Unresolved"):
        hourly_count(conn, stamp.replace(minute=0, second=0, microsecond=0))
    assert capture_commits(engine) == 2
    assert capture_commits(engine) == 0
    with engine.connect() as conn:
        receipts = conn.execute(sa.select(fixture_observations)).all()
        assert len(receipts) == 2 and len({row.job_id for row in receipts}) == 1
        for row in receipts:
            assert row.committed_at > stamp
            hour = row.committed_at.replace(minute=0, second=0, microsecond=0)
            assert hourly_count(conn, hour) == 1
            assert hourly_count(conn, hour - timedelta(hours=2)) == 0
        from backend.collection.archive import _snapshot

        target = receipts[0]
        commit = target.committed_at.astimezone(UTC)
        bucket = commit.replace(minute=0, second=0, microsecond=0)
        receipt = fixture_observations.c
        for change, message in (
            (
                fixture_observations.delete().where(receipt.run_id == target.run_id),
                "receipt count",
            ),
            (
                fixture_observations.update()
                .where(receipt.run_id == target.run_id)
                .values(external_id="swapped"),
                "receipt identity",
            ),
            (
                fixture_observations.update()
                .where(receipt.run_id == target.run_id)
                .values(committed_at=commit - timedelta(days=1)),
                "commit evidence",
            ),
            (
                ingestion_runs.update()
                .where(ingestion_runs.c.id == target.run_id)
                .values(receipt_digest=None),
                "receipt identity",
            ),
        ):
            trial = conn.begin_nested()
            conn.execute(change)
            for window in (
                [bucket, bucket - timedelta(days=1)]
                if message == "commit evidence"
                else [bucket]
            ):
                with pytest.raises(RuntimeError, match=message):
                    hourly_count(conn, window)
                with pytest.raises(ValueError, match=message):
                    _snapshot(conn, window.date())
            trial.rollback()
        assert hourly_count(conn, bucket) == 1
    days = [row.committed_at.astimezone(UTC).date() for row in receipts]
    day = days[0]
    with pytest.raises(PermissionError), fixture_batch(engine, day):
        pytest.fail("Archive must be opt-in")
    with fixture_batch(engine, day, enabled=True) as batch:
        stats = batch.replay()
        assert stats["rows"] == days.count(day)
        assert stats["listings"] == stats["jobs"] == 1
        assert batch.replay() == stats
    assert (
        not any(path.exists() for path in batch._files.values())
        and not batch._manifest.exists()
    )
    with pytest.raises(PermissionError):
        checkpoint.publish_checkpoint(engine, day)
    with monkeypatch.context() as patch:

        def abort(*args: object) -> None:
            raise RuntimeError("interrupted publication")

        patch.setattr(checkpoint, "_verify", abort)
        with pytest.raises(RuntimeError, match="interrupted publication"):
            checkpoint.publish_checkpoint(engine, day, enabled=True)
    with engine.connect() as conn:
        assert not conn.scalar(sa.select(sa.exists().select_from(fixture_checkpoints)))
    key = checkpoint.publish_checkpoint(engine, day, enabled=True)
    assert checkpoint.publish_checkpoint(engine, day, enabled=True) == key
    fresh = sa.create_engine(database_url())
    try:
        assert checkpoint.replay_checkpoint(fresh, key, enabled=True) == stats
        with pytest.raises(PermissionError):
            checkpoint.replay_checkpoint(fresh, key)
    finally:
        fresh.dispose()
    with engine.connect() as conn:
        conn.execute(fixture_checkpoints.update().values(silver=b"corrupt"))
        with pytest.raises(ValueError, match="integrity"):
            checkpoint._verify(conn, key)
        conn.rollback()
    for layer in ("bronze", "silver", "gold"):
        with fixture_batch(engine, day, enabled=True) as batch:
            batch._files[layer].write_bytes(b"corrupt")
            with pytest.raises(ValueError, match="integrity"):
                batch.replay()
            assert (
                not any(path.exists() for path in batch._files.values())
                and not batch._manifest.exists()
            )
    rival = "005555564"
    with engine.begin() as conn:
        conn.execute(
            companies.insert().values(
                siren=rival, legal_name="Rival", active=True, last_seen_at=stamp
            )
        )
    discover(
        engine,
        {rival: [{"siren": rival, "legal_name": "Rival", "url": ROOT + "legal"}]},
        stamp,
        budget=1,
    )
    inspect_careers(engine, rival, pages, {board: rival}, stamp)

    def check_claim(expected: bool) -> None:
        with engine.connect() as conn:
            assert (
                conn.scalar(sa.select(registered_sources(source).exists())) is expected
            )
            assert (source in conn.scalars(registered_sources()).all()) is expected

    check_claim(False)
    with pytest.raises(PermissionError):
        checkpoint.replay_checkpoint(engine, key, enabled=True)
    # The rival has no receipts in this partition. It still invalidates ownership.
    with (
        pytest.raises(PermissionError, match="registration"),
        fixture_batch(engine, day, enabled=True),
    ):
        pytest.fail("Ambiguous ownership allowed")
    # Even though the rival has no queue row, the due-source filter must
    # retain its ownership evidence. Roll back the simulated expiry.
    with engine.connect() as conn:
        conn.execute(
            scan_queue.update()
            .where(scan_queue.c.source_id == source)
            .values(expires_at=stamp)
        )
        assert reserve(conn, "lever", slots=1) == []
        conn.rollback()
    inspect_careers(engine, rival, pages, {}, stamp + timedelta(minutes=1))
    check_claim(True)
    with (
        fixture_batch(engine, day, enabled=True) as stale,
        fixture_batch(engine, day, enabled=True) as batch,
    ):
        with engine.begin() as conn:
            conn.execute(
                sources.update().where(sources.c.id == source).values(policy="revoked")
            )
        with pytest.raises(PermissionError):
            batch.replay()
        assert (
            not any(path.exists() for path in batch._files.values())
            and not batch._manifest.exists()
        )
        with pytest.raises(PermissionError), fixture_batch(engine, day, enabled=True):
            pytest.fail("Revoked data republished")
        with engine.begin() as conn:
            conn.execute(
                sources.update()
                .where(sources.c.id == source)
                .values(policy="fixtures only")
            )
        with pytest.raises(LookupError):
            checkpoint.replay_checkpoint(engine, key, enabled=True)
        with pytest.raises(PermissionError):
            stale.replay()
        assert (
            not any(path.exists() for path in stale._files.values())
            and not stale._manifest.exists()
        )
    with pytest.raises(PermissionError), fixture_batch(engine, day, enabled=True):
        pytest.fail("Restoring policy must not restore old receipts")
    later = stamp + timedelta(minutes=5)
    inspect_careers(engine, siren, pages, {}, later)
    with pytest.raises(ValueError, match="registration"):
        collect(engine, adapter(), later, lease=second, next_due=due)
    with engine.begin() as conn:
        conn.execute(
            scan_queue.update()
            .where(scan_queue.c.source_id == source)
            .values(expires_at=stamp)
        )
        assert reserve(conn, "lever", slots=1) == []
        assert (
            conn.scalar(
                sa.select(scan_quotas.c.credits).where(
                    scan_quotas.c.provider == "lever"
                )
            )
            == 6
        )
    engine.dispose()


def test_discovery_coverage() -> None:
    engine = sa.create_engine(database_url())

    def report() -> Coverage:
        with engine.connect() as conn:
            return discovery_coverage(conn)

    base = report()
    stamp = base.observed_at - timedelta(days=31)
    now = base.observed_at - timedelta(minutes=2)
    owner, rival = "005554801", "005554802"
    board = BOARD + "coverage"
    pages = {k: v.replace(BOARD, board) for k, v in PAGES.items()}
    with engine.begin() as conn:
        for siren in (owner, rival):
            conn.execute(
                companies.insert().values(
                    siren=siren, legal_name="Demo", active=True, last_seen_at=stamp
                )
            )

    def verify(siren: str, at: datetime) -> None:
        discover(
            engine,
            {siren: [{"siren": siren, "legal_name": "Demo", "url": ROOT + "legal"}]},
            at,
            budget=1,
        )
        inspect_careers(engine, siren, pages, {board: siren}, at)

    verify(owner, stamp)
    source = register_fixture(engine, owner, stamp)
    old = report()
    assert old.active == base.active + 2 and old.verified == base.verified + 1
    assert old.expired == base.expired + 1 and old.eligible == base.eligible
    verify(owner, now)
    assert report().registered == base.registered
    assert register_fixture(engine, owner, now) == source
    renewed = report()
    assert renewed.registered == base.registered + 1 and renewed.expired == base.expired
    assert renewed.eligible == base.eligible + 1 and renewed.enabled == base.enabled
    # Keep queue and quota fixtures local to this transaction, even if run first.
    with engine.connect() as conn:
        if not conn.scalar(
            sa.select(sa.exists().where(scan_quotas.c.provider == "lever"))
        ):
            conn.execute(
                scan_quotas.insert().values(provider="lever", requests=0, credits=0)
            )
        conn.execute(
            scan_queue.insert().values(
                source_id=source, provider="lever", tier=0, due_at=now, enabled=True
            )
        )
        assert discovery_coverage(conn).enabled == base.enabled + 1
        verify(rival, now)
        conflict = discovery_coverage(conn)
        assert conflict.corroborated == base.corroborated + 2
        assert conflict.disputed == base.disputed + 2
        assert conflict.eligible == base.eligible and conflict.enabled == base.enabled
        inspect_careers(engine, rival, pages, {}, now + timedelta(minutes=1))
        assert discovery_coverage(conn).enabled == base.enabled + 1
        conn.execute(sources.update().where(sources.c.id == source).values(policy=None))
        revoked = discovery_coverage(conn)
        assert revoked.registered == base.registered + 1
        assert revoked.eligible == base.eligible and revoked.enabled == base.enabled
    engine.dispose()


def _scheduled_board(engine: sa.Engine, stamp: datetime, size: int):
    siren = f"00555557{size}"
    board = f"https://jobs.lever.co/empty-check-{size}"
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
        {k: v.replace(BOARD, board) for k, v in PAGES.items()},
        {board: siren},
        stamp,
    )
    source = register_fixture(engine, siren, stamp)
    with engine.begin() as conn:
        from sqlalchemy.dialects.postgresql import insert

        budget = {"requests": 24, "credits": 24}
        conn.execute(
            insert(scan_quotas)
            .values(provider="lever", **budget)
            .on_conflict_do_update(index_elements=["provider"], set_=budget)
        )
        conn.execute(
            scan_queue.insert().values(
                source_id=source, provider="lever", tier=0, due_at=stamp, enabled=True
            )
        )

    return source


@pytest.mark.parametrize(
    "size,remaining,error", [(2, 0, "unexpected_empty"), (4, 1, "unexpected_shrink")]
)
def test_scheduled_board_disappearance(size: int, remaining: int, error: str) -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime.now(UTC) - timedelta(hours=1)
    source = _scheduled_board(engine, stamp, size)
    board = f"https://jobs.lever.co/empty-check-{size}"

    def run(rows):
        with engine.begin() as conn:
            conn.execute(
                scan_queue.update()
                .where(scan_queue.c.source_id == source)
                .values(due_at=stamp)
            )
        pages = iter([rows, []])
        transport = http.MockTransport(lambda _: http.Response(200, json=next(pages)))
        return run_batch(engine, {source: transport}, slots=1, enable_fixtures=True)

    def state():
        with engine.connect() as conn:
            return conn.execute(
                sa.select(job_sources, sources.c.cursor, sources.c.last_success_at)
                .join(sources)
                .where(sources.c.id == source)
                .order_by(job_sources.c.external_id)
            ).all()

    rows = [
        ROW | {"id": key, "hostedUrl": board + "/" + key}
        for key in map(str, range(size))
    ]
    assert run(rows) == {source: "succeeded"}
    before = state()
    assert len(before) == size
    for enabled in (True, False):
        assert run(rows[:remaining]) == {source: "failed"}
        assert state() == before
        with engine.connect() as conn:
            assert (
                conn.scalar(
                    sa.select(scan_queue.c.enabled).where(
                        scan_queue.c.source_id == source
                    )
                )
                is enabled
            )
    assert run(rows) == {}
    with engine.connect() as conn:
        assert (
            conn.scalar(
                sa.select(scan_quotas.c.credits).where(
                    scan_quotas.c.provider == "lever"
                )
            )
            == 6
        )
        assert (
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(ingestion_runs)
                .where(
                    ingestion_runs.c.source_id == source,
                    ingestion_runs.c.error_code == error,
                )
            )
            == 2
        )
        assert (
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(fixture_observations.join(ingestion_runs))
                .where(ingestion_runs.c.source_id == source)
            )
            == size
        )
    engine.dispose()


def test_shared_provider_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.collection.reservations import defer_provider

    engine = sa.create_engine(database_url())
    stamp = datetime.now(UTC) - timedelta(hours=1)
    first, second = (_scheduled_board(engine, stamp, n) for n in (6, 8))
    with engine.begin() as conn:
        leases = {
            lease.source_id: lease
            for lease in reserve(
                conn, "lever", slots=2, source_ids=frozenset((first, second))
            )
        }
    calls = []

    def throttle(request):
        calls.append(request.url.path)
        return http.Response(429)

    def attempt(source, n):
        adapter = Lever(
            f"empty-check-{n}", http.MockTransport(throttle), requests=6, retries=1
        )
        return collect(
            engine,
            adapter,
            datetime.now(UTC),
            lease=leases[source],
            next_due=datetime.now(UTC) + timedelta(hours=1),
        )

    with monkeypatch.context() as patch:
        patch.setattr(service, "complete", lambda *args, **kwargs: False)
        with pytest.raises(RuntimeError, match="completion rejected"):
            attempt(first, 6)
    assert attempt(second, 8) == "failed"
    assert len(calls) == 1
    with engine.begin() as conn:
        quota = scan_quotas.c
        lever = quota.provider == "lever"
        deadline = conn.scalar(sa.select(quota.retry_until).where(lever))
        assert deadline > datetime.now(UTC) + timedelta(seconds=45)
        defer_provider(conn, "lever", 1)
        assert conn.scalar(sa.select(quota.retry_until).where(lever)) == deadline
        conn.execute(
            scan_queue.update()
            .where(scan_queue.c.source_id == second)
            .values(due_at=stamp)
        )
        assert reserve(conn, "lever", slots=1, source_ids=frozenset([second])) == []
        assert conn.scalar(sa.select(quota.credits).where(lever)) == 12
        assert (
            conn.scalar(
                sa.select(ingestion_runs.c.error_code).where(
                    ingestion_runs.c.source_id == second
                )
            )
            == "provider_paused"
        )
        conn.execute(scan_quotas.update().where(lever).values(retry_until=stamp))
        (lease,) = reserve(conn, "lever", slots=1, source_ids=frozenset([second]))

    def pause_after_page(request):
        calls.append(request.url.path)
        with engine.begin() as writer:
            defer_provider(writer, "lever", None)
        item = ROW | {"hostedUrl": "https://jobs.lever.co/empty-check-8/a"}
        return http.Response(200, json=[item])

    adapter = Lever(
        "empty-check-8", http.MockTransport(pause_after_page), requests=6, retries=1
    )
    now = datetime.now(UTC)
    assert (
        collect(engine, adapter, now, lease=lease, next_due=now + timedelta(hours=1))
        == "failed"
    )
    assert len(calls) == 2
    with engine.connect() as conn:
        r = ingestion_runs.c
        assert conn.execute(
            sa.select(r.request_attempts, r.request_retries, r.reserved_requests)
            .where(r.source_id == second)
            .order_by(r.request_attempts)
        ).all() == [(0, 0, 6), (1, 0, 6)]
        assert conn.scalar(sa.select(quota.suspended).where(lever))
        assert (
            conn.scalar(
                sa.select(sources.c.last_success_at).where(sources.c.id == second)
            )
            is None
        )
        assert not conn.scalar(
            sa.select(sa.exists().where(job_sources.c.source_id == second))
        )
    engine.dispose()


def test_provider_registration_and_greenhouse_dispatch() -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime.now(UTC) - timedelta(days=2)
    fixtures = [
        (
            "greenhouse",
            "https://boards.greenhouse.io/dispatchtest",
            "https://boards-api.greenhouse.io/v1/boards/dispatchtest/jobs",
        ),
        (
            "ashby",
            "https://jobs.ashbyhq.com/dispatchtest",
            "https://api.ashbyhq.com/posting-api/job-board/dispatchtest",
        ),
        (
            "recruitee",
            "https://dispatchtest.recruitee.com/",
            "https://dispatchtest.recruitee.com/api/offers/",
        ),
        (
            "smartrecruiters",
            "https://careers.smartrecruiters.com/dispatchtest/",
            "https://api.smartrecruiters.com/v1/companies/dispatchtest/postings",
        ),
    ]

    def claim(siren: str, url: str) -> None:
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
        pages = {k: v.replace(BOARD, url) for k, v in PAGES.items()}
        inspect_careers(engine, siren, pages, {url: siren}, stamp + timedelta(hours=1))

    now = stamp + timedelta(days=1)
    for i, (provider, url, endpoint) in enumerate(fixtures):
        siren = f"00777100{i}"
        claim(siren, url)
        source = register_fixture(engine, siren, now)
        assert register_fixture(engine, siren, now) == source
        with engine.connect() as conn:
            assert conn.execute(
                sa.select(sources.c.kind, sources.c.url, sources.c.policy).where(
                    sources.c.id == source
                )
            ).one() == (provider, endpoint, "fixtures only")
            assert not conn.scalar(registered_sources(source))
            assert conn.scalar(registered_sources(source, provider=provider)) == source
            if provider == "greenhouse":
                greenhouse = source
            assert not conn.scalar(
                sa.select(sa.exists().where(scan_queue.c.source_id == source))
            )
    with engine.begin() as conn:
        conn.execute(
            scan_quotas.insert().values(provider="greenhouse", requests=6, credits=6)
        )
        conn.execute(
            scan_queue.insert().values(
                provider="greenhouse",
                source_id=greenhouse,
                tier=0,
                enabled=True,
                due_at=stamp,
            )
        )
    calls = []

    def fetch(request: http.Request) -> http.Response:
        calls.append(str(request.url))
        if len(calls) == 1:
            return http.Response(503)
        if len(calls) == 2:
            return http.Response(
                200,
                json=greenhouse_board(
                    [
                        GREENHOUSE_ROW
                        | {
                            "absolute_url": "https://boards.greenhouse.io/dispatchtest/jobs/123"
                        }
                    ]
                ),
            )
        return http.Response(429, headers={"Retry-After": "60"})

    def batch() -> dict:
        return run_batch(
            engine,
            {greenhouse: http.MockTransport(fetch)},
            slots=1,
            provider="greenhouse",
            enable_fixtures=True,
        )

    initial_errors = measure_pressure(engine, provider="greenhouse").recent_errors

    def dispatch():
        return dispatch_fixtures(
            engine,
            {greenhouse: http.MockTransport(fetch)},
            concurrency=1,
            provider="greenhouse",
            limits=Pressure(30000, 0, initial_errors),
            enable_fixtures=True,
        )

    report = dispatch()
    assert report.stopped == "drained" and report.waves == 1
    outcome = report.outcomes
    with engine.connect() as conn:
        assert outcome == {greenhouse: "succeeded"}, conn.execute(
            sa.select(ingestion_runs.c.error_code).where(
                ingestion_runs.c.source_id == greenhouse
            )
        ).all()
    target = scan_queue.c.source_id == greenhouse
    quota = scan_quotas.c.provider == "greenhouse"
    with engine.begin() as conn:
        conn.execute(scan_queue.update().where(target).values(due_at=stamp))
    assert batch() == {greenhouse: "failed"}
    with engine.begin() as conn:
        assert conn.scalar(
            sa.select(scan_quotas.c.retry_until > sa.func.now()).where(quota)
        )
        runs = ingestion_runs.c
        assert conn.execute(
            sa.select(
                runs.request_attempts, runs.request_retries, runs.reserved_requests
            )
            .where(runs.source_id == greenhouse)
            .order_by(runs.started_at)
        ).all() == [(2, 1, 2), (1, 0, 2)]
        end = conn.scalar(sa.select(sa.func.clock_timestamp()))
        assert reservation_usage(conn, "greenhouse", end - timedelta(hours=1), end) == [
            ("completed", 2, 4, 4, 3, 0)
        ]
        conn.execute(scan_queue.update().where(target).values(due_at=stamp))
    assert batch() == {}
    with engine.begin() as conn:
        conn.execute(scan_quotas.update().where(quota).values(retry_until=None))
        before = discovery_coverage(conn)
    pressure = measure_pressure(engine, provider="greenhouse")
    assert (
        pressure.recent_errors == initial_errors + 1
        and pressure.export_lag_seconds == 0
    )
    assert dispatch().stopped == "pressure"
    claim("007771009", "https://job-boards.greenhouse.io/dispatchtest")
    with engine.connect() as conn:
        after = discovery_coverage(conn)
        assert after.disputed == before.disputed + 2
        assert after.eligible == before.eligible - 1
        assert after.enabled == before.enabled - 1
    assert batch() == {}
    assert calls == [fixtures[0][2]] * 3
    with engine.connect() as conn:
        assert conn.execute(
            sa.select(scan_quotas.c.requests, scan_quotas.c.credits).where(quota)
        ).one() == (2, 2)
    for siren in ("007771000", "007771009"):
        with pytest.raises(ValueError, match="Conflicting"):
            register_fixture(engine, siren, now)
    engine.dispose()


@pytest.mark.parametrize("provider", ["ashby", "recruitee"])
def test_scheduled_snapshot(provider: str) -> None:
    from test_ashby import ROW as ashby_row
    from test_recruitee import OFFER

    engine = sa.create_engine(database_url())
    stamp = datetime.now(UTC) - timedelta(days=1)
    if provider == "ashby":
        siren = "007772001"
        board = "https://jobs.ashbyhq.com/wave"
        endpoint = "https://api.ashbyhq.com/posting-api/job-board/wave"
        key = "role-123"
        url = board + "/" + key
        visible = ashby_row | {"jobUrl": url, "applyUrl": url + "/application"}
        body = {
            "apiVersion": "1",
            "jobs": [visible, {"jobUrl": board + "/hidden", "isListed": False}],
        }
        invalid = body | {"jobs": [], "next": "more"}
    else:
        siren = "007772002"
        board = "https://wave.recruitee.com"
        endpoint = board + "/api/offers/"
        key = "19"
        url = board + "/o/devops"
        offer = OFFER | {"careers_url": url, "careers_apply_url": url + "/c/new"}
        body = {"offers": [offer | {"updated_at": "2026-01-04T00:00:00Z"}]}
        invalid = {"offers": [offer | {"title": "Missing revision"}]}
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
    pages = {k: v.replace(BOARD, board) for k, v in PAGES.items()}
    inspect_careers(engine, siren, pages, {board: siren}, stamp)
    source = register_fixture(engine, siren, stamp)
    with engine.begin() as conn:
        conn.execute(
            scan_quotas.insert().values(provider=provider, requests=11, credits=11)
        )
        conn.execute(
            scan_queue.insert().values(
                provider=provider, source_id=source, tier=0, enabled=True, due_at=stamp
            )
        )
    empty = {"apiVersion": "1", "jobs": []} if provider == "ashby" else {"offers": []}
    replies = iter([body, body, empty, empty, invalid])

    def respond(request: http.Request) -> http.Response:
        assert request.method == "GET" and str(request.url) == endpoint
        return http.Response(200, json=next(replies))

    def run() -> dict:
        with engine.begin() as conn:
            conn.execute(
                scan_queue.update()
                .where(scan_queue.c.source_id == source)
                .values(due_at=stamp)
            )
        return run_batch(
            engine,
            {source: http.MockTransport(respond)},
            provider=provider,
            slots=1,
            enable_fixtures=True,
        )

    def state() -> sa.Row:
        with engine.connect() as conn:
            return conn.execute(
                sa.select(
                    job_sources.c.job_id,
                    job_sources.c.external_id,
                    job_sources.c.missing_scans,
                    job_sources.c.url,
                    job_sources.c.observed_at,
                    job_sources.c.missing_since,
                    job_sources.c.closed_at,
                    jobs.c.status,
                    jobs.c.last_seen_at,
                    sources.c.cursor,
                )
                .select_from(
                    job_sources.join(sources).join(
                        jobs, jobs.c.id == job_sources.c.job_id
                    )
                )
                .where(sources.c.id == source)
            ).one()

    assert run() == {source: "succeeded"}
    first = state()
    assert first.external_id == key and first.url == url
    assert run() == {source: "succeeded"}
    replay = state()
    assert first.job_id == replay.job_id and replay.missing_scans == 0
    assert replay.status == "ACTIVE"
    latest = replay
    for _ in range(2):
        assert run() == {source: "succeeded"}
        after = state()
        # A successful scan advances the cursor, never the omitted alias.
        assert after.cursor != latest.cursor
        assert after[:-1] == replay[:-1]
        latest = after
    assert run() == {source: "failed"} and state() == latest
    assert run() == {}
    quota = scan_quotas.c.provider == provider
    with engine.begin() as conn:
        assert conn.execute(
            sa.select(scan_quotas.c.requests, scan_quotas.c.credits).where(quota)
        ).one() == (1, 1)
        conn.execute(scan_quotas.update().where(quota).values(requests=2, credits=2))
        assert conn.scalar(registered_sources(source, provider=provider)) == source
    inspect_careers(engine, siren, pages, {}, stamp + timedelta(hours=1))
    assert run() == {} and state() == latest
    with engine.connect() as conn:
        assert conn.scalar(registered_sources(source, provider=provider)) is None
        assert conn.execute(
            sa.select(scan_quotas.c.requests, scan_quotas.c.credits).where(quota)
        ).one() == (2, 2)
        assert reservation_usage(
            conn, provider, stamp, datetime.now(UTC) + timedelta(minutes=1)
        ) == [("completed", 5, 10, 10, 5, 0)]
    engine.dispose()


def test_scheduled_smartrecruiters_details() -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime.now(UTC) - timedelta(days=1)
    provider = "smartrecruiters"
    siren = "007772003"
    board = "https://careers.smartrecruiters.com/TeamFR"
    endpoint = "https://api.smartrecruiters.com/v1/companies/TeamFR/postings"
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
    pages = {k: v.replace(BOARD, board + "/") for k, v in PAGES.items()}
    inspect_careers(engine, siren, pages, {board: siren}, stamp)
    source = register_fixture(engine, siren, stamp)
    with engine.begin() as conn:
        conn.execute(
            scan_quotas.insert().values(provider=provider, requests=399, credits=400)
        )
        conn.execute(
            scan_queue.insert().values(
                provider=provider, source_id=source, tier=0, enabled=True, due_at=stamp
            )
        )

    def listing(key: str) -> dict:
        return {
            "id": key,
            "name": "Engineer",
            "releasedDate": "2026-01-03T01:00:00+02:00",
            "company": {"identifier": "TeamFR"},
            "destination": "PUBLIC",
            "ref": endpoint + "/" + key,
        }

    def detail(row: dict) -> dict:
        url = "https://jobs.smartrecruiters.com/TeamFR/" + row["id"] + "-engineer"
        return row | {"postingUrl": url, "applyUrl": url + "?oga=true"}

    first, second = listing("10"), listing("11")
    page = {"offset": 0, "limit": 50, "totalFound": 2, "content": [first, second]}
    changed = first | {"name": "Changed"}
    replies = iter(
        [
            page,
            detail(first),
            detail(second),
            page | {"content": [changed, second]},
            detail(changed),
            detail(second) | {"destination": "INTERNAL"},
            page | {"totalFound": 99, "content": [listing(str(i)) for i in range(50)]},
        ]
    )
    calls = []

    def respond(request: http.Request) -> http.Response:
        assert request.method == "GET"
        if request.url.path.endswith("/postings"):
            assert dict(request.url.params) == {
                "offset": "0",
                "limit": "50",
                "destination": "PUBLIC",
            }
        calls.append(str(request.url).split("?")[0])
        return http.Response(200, json=next(replies))

    def run() -> dict:
        with engine.begin() as conn:
            conn.execute(
                scan_queue.update()
                .where(scan_queue.c.source_id == source)
                .values(due_at=stamp)
            )
        return run_batch(
            engine,
            {source: http.MockTransport(respond)},
            provider=provider,
            slots=1,
            enable_fixtures=True,
        )

    def state() -> list:
        with engine.connect() as conn:
            return conn.execute(
                sa.select(
                    job_sources.c.external_id,
                    jobs.c.title,
                    job_sources.c.observed_at,
                    job_sources.c.missing_scans,
                    sources.c.cursor,
                )
                .select_from(job_sources.join(jobs).join(sources))
                .where(sources.c.id == source)
                .order_by(job_sources.c.external_id)
            ).all()

    assert run() == {source: "succeeded"}
    saved = state()
    assert [(r.external_id, r.title) for r in saved] == [
        ("10", "Engineer"),
        ("11", "Engineer"),
    ]
    assert run() == {source: "failed"} and state() == saved
    assert run() == {source: "failed"} and state() == saved
    assert run() == {}
    assert calls == [endpoint, endpoint + "/10", endpoint + "/11"] * 2 + [endpoint]
    with engine.connect() as conn:
        assert conn.execute(
            sa.select(scan_quotas.c.requests, scan_quotas.c.credits).where(
                scan_quotas.c.provider == provider
            )
        ).one() == (99, 100)
        assert reservation_usage(
            conn, provider, stamp, datetime.now(UTC) + timedelta(minutes=1)
        ) == [("completed", 3, 300, 300, 7, 0)]
        runs = ingestion_runs.c
        assert conn.execute(
            sa.select(runs.error_code, runs.request_attempts)
            .where(runs.source_id == source)
            .order_by(runs.started_at)
        ).all() == [(None, 3), ("invalid_listing", 3), ("request_budget", 1)]
    engine.dispose()
