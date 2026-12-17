"""Run against an empty disposable database only."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import httpx2 as http
import sqlalchemy as sa
from checkpoint_recovery import _seed
from test_careers import BOARD, PAGES, ROOT, SIREN

from backend.careers import inspect_careers
from backend.collection.accounting import capture_commits
from backend.collection.reservations import reserve
from backend.collection.worker import run_batch
from backend.database import database_url
from backend.discovery import discover
from backend.employers import (
    duplicate_suggestions,
    resolve,
    resolve_batch,
    review_duplicates,
)
from backend.registration import register_fixture
from backend.schema import (
    companies,
    establishments,
    job_sources,
    jobs,
    scan_queue,
    scan_quotas,
    sources,
)


def _schedulable(conn: sa.Connection, source: UUID) -> bool:
    with conn.begin_nested() as trial:
        conn.execute(
            scan_quotas.update()
            .where(scan_quotas.c.provider == "lever")
            .values(requests=6, credits=6)
        )
        conn.execute(
            scan_queue.update()
            .where(scan_queue.c.source_id == source)
            .values(due_at=sa.func.now())
        )
        leases = reserve(conn, "lever", slots=1, source_ids=frozenset({source}))
        trial.rollback()
    return bool(leases)


def test_reversible_poster() -> None:
    engine = sa.create_engine(database_url())
    _seed(engine, timedelta(hours=1))
    with engine.begin() as conn:
        job = conn.scalar(sa.select(jobs.c.id))
        result = resolve(conn, job)
        assert [p.siren for p in result.posters] == [SIREN]
        assert result.posters[0].board_url == BOARD
        assert result.relationship.category == "unknown"
        assert conn.scalar(sa.select(jobs.c.company_id)) is None
        for changes in ({"status": "CLOSED"}, {"status": "MISSING"}):
            with conn.begin_nested() as tx:
                conn.execute(jobs.update().values(**changes))
                assert not resolve(conn, job).posters
                tx.rollback()
        with conn.begin_nested() as tx:
            conn.execute(sources.update().values(policy="denied"))
            assert not resolve(conn, job).posters
            conn.execute(sources.update().values(policy="fixtures only"))
            assert not resolve(conn, job).posters
            tx.rollback()
        with conn.begin_nested() as tx:
            conn.execute(sources.update().values(fixture_export_until=None))
            assert not resolve(conn, job).posters
            tx.rollback()
        with conn.begin_nested() as tx:
            conn.execute(companies.update().values(active=False))
            assert not resolve(conn, job).posters
            tx.rollback()
        assert resolve(conn, job) == result
        from backend.schema import (
            fixture_observations,
            ingestion_runs,
        )

        for fault in ("future_commit", "newer_snapshot", "missing_snapshot"):
            with conn.begin_nested() as tx:
                if fault == "future_commit":
                    future = datetime.now(UTC) + timedelta(days=1)
                    conn.execute(
                        ingestion_runs.update().values(receipt_committed_at=future)
                    )
                    conn.execute(
                        fixture_observations.update().values(committed_at=future)
                    )
                else:
                    latest = sources.c.last_success_at + timedelta(microseconds=1)
                    conn.execute(
                        sources.update().values(
                            last_success_at=latest
                            if fault == "newer_snapshot"
                            else None
                        )
                    )
                assert resolve(conn, job).reason == "unverified_owner", fault
                assert not resolve_batch(conn, (job,))[job].posters
                assert (
                    review_duplicates(conn, result.posters[0].company_id).reason
                    == "incomplete_evidence"
                )
                tx.rollback()
            assert resolve(conn, job) == result

        for observation in (
            None,
            ingestion_runs.c.scheduled_observed_at + timedelta(microseconds=1),
        ):
            with conn.begin_nested() as tx:
                conn.execute(
                    ingestion_runs.update().values(scheduled_observed_at=observation)
                )
                assert resolve(conn, job).reason == "unverified_owner"
                assert (
                    review_duplicates(conn, result.posters[0].company_id).reason
                    == "incomplete_evidence"
                )
                tx.rollback()
        with conn.begin_nested() as tx:
            conn.execute(ingestion_runs.update().values(receipt_committed_at=None))
            assert resolve(conn, job).reason == "unverified_owner"
            assert (
                review_duplicates(conn, result.posters[0].company_id).reason
                == "incomplete_evidence"
            )
            tx.rollback()
        source = result.posters[0].source_id
        assert _schedulable(conn, source)
        for snapshot in (None, datetime.now(UTC).date()):
            with conn.begin_nested() as tx:
                conn.execute(
                    establishments.insert().values(
                        company_id=result.posters[0].company_id,
                        siret=SIREN + "00001",
                        sirene_snapshot=snapshot,
                        registry_run_id=None,
                    )
                )
                assert resolve(conn, job).reason == "unverified_owner"
                assert not _schedulable(conn, source)
                tx.rollback()
        assert resolve(conn, job) == result
        stamp = datetime.now(UTC)
        rival = "005555564"
        other = conn.scalar(
            companies.insert()
            .values(siren=rival, legal_name="Rival", active=True, last_seen_at=stamp)
            .returning(companies.c.id)
        )
        with conn.begin_nested() as tx:
            conn.execute(jobs.update().values(company_id=other))
            assert resolve(conn, job).reason == "conflicting_owner"
            tx.rollback()
    # A late-arriving check predates the observation but was not the
    # registration used to schedule it. Only a fresh scan can bind the two.
    poster = result.posters[0]
    source = poster.source_id
    renewal = poster.checked_at + timedelta(microseconds=1)
    assert renewal < poster.observed_at
    inspect_careers(engine, SIREN, PAGES, {BOARD: SIREN}, renewal)
    assert register_fixture(engine, SIREN, renewal) == source
    with engine.connect() as conn:
        assert resolve(conn, job).reason == "unverified_owner"
        assert (
            review_duplicates(conn, poster.company_id).reason == "incomplete_evidence"
        )
    with engine.begin() as conn:
        conn.execute(scan_queue.update().values(due_at=sa.func.now()))
        conn.execute(scan_quotas.update().values(requests=6, credits=6))
    listings = [
        {"id": key, "text": title, "hostedUrl": BOARD + "/" + key}
        for key, title in [
            ("a", "Fixture"),
            ("b", "SRE | Référence: A-123"),
            ("c", "SRE | Requisition: A-123"),
            (
                "d",
                f"SRE | Requisition: A-456 | ESN | Client final: Rival (SIREN {rival})",
            ),
        ]
    ]
    listings[1].update(createdAt=1700000000123, postedAt=1700000000456)
    pages = iter([listings, []])
    transport = http.MockTransport(lambda _: http.Response(200, json=next(pages)))
    assert run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) == {
        source: "succeeded"
    }
    assert capture_commits(engine) == 4
    with engine.begin() as conn:
        ids = tuple(conn.scalars(sa.select(jobs.c.id)))
        assert len(ids) == 4
        page = resolve_batch(conn, ids)
        assert page[job].posters[0].checked_at == renewal
        # A different listing changed, but the count and requested alias still match.
        with conn.begin_nested() as tx:
            assert (
                conn.execute(
                    fixture_observations.update()
                    .where(fixture_observations.c.external_id == "d")
                    .values(external_id="substituted")
                ).rowcount
                == 1
            )
            assert resolve(conn, job).reason == "unverified_owner"
            assert not duplicate_suggestions(resolve_batch(conn, ids))
            tx.rollback()
        assert resolve(conn, job) == page[job]
        (disclosed,) = [item for item in page.values() if item.relationship.client]
        assert disclosed.relationship.category == "esn"
        assert disclosed.relationship.client.directory_id == other
        assert disclosed.posters[0].siren == SIREN
        with conn.begin_nested() as tx:
            conn.execute(
                establishments.insert().values(
                    company_id=other,
                    siret=rival + "00001",
                    sirene_snapshot=stamp.date(),
                )
            )
            claim = resolve(conn, disclosed.job_id).relationship.client
            assert claim and claim.directory_id is None
            tx.rollback()
        for changes in ({"active": False}, {"legal_name": "Different"}):
            with conn.begin_nested() as tx:
                conn.execute(
                    companies.update().where(companies.c.id == other).values(**changes)
                )
                claim = resolve(conn, disclosed.job_id).relationship.client
                assert claim and claim.directory_id is None
                tx.rollback()
        (suggestion,) = duplicate_suggestions(page)
        owner = result.posters[0].company_id
        dated = conn.scalar(
            sa.select(job_sources.c.job_id).where(job_sources.c.external_id == "b")
        )
        with conn.begin_nested() as tx:
            conn.execute(sa.text("SET LOCAL TIME ZONE 'Europe/Paris'"))
            assert resolve(conn, dated).posted_at == datetime(
                2023, 11, 14, 22, 13, 20, 456000, UTC
            )
            tx.rollback()
        for mutation in (
            jobs.update()
            .where(jobs.c.id == dated)
            .values(title="SRE | Direct employer"),
            job_sources.update()
            .where(job_sources.c.job_id == dated)
            .values(url=BOARD + "/wrong"),
            job_sources.update()
            .where(job_sources.c.job_id == dated)
            .values(apply_url=BOARD + "/wrong/apply"),
        ):
            with conn.begin_nested() as tx:
                conn.execute(mutation)
                assert resolve(conn, dated).reason == "unverified_content"
                assert review_duplicates(conn, owner).reason == "incomplete_evidence"
                tx.rollback()
        assert resolve(conn, dated) == page[dated]
        review = review_duplicates(conn, owner, max_aliases=4)
        assert review.reason == "complete" and review.suggestions == (suggestion,)
        assert review_duplicates(conn, owner, max_aliases=3).reason == "budget_exceeded"
        assert review_duplicates(conn, other).reason == "no_eligible_postings"
        assert suggestion.requisition == "A-123"
        assert {
            suggestion.first.posters[0].posting_url,
            suggestion.second.posters[0].posting_url,
        } == {BOARD + "/b", BOARD + "/c"}
        assert set(conn.scalars(sa.select(jobs.c.id))) == set(ids)
        with conn.begin_nested() as tx:
            conn.execute(sources.update().values(policy="denied"))
            assert resolve(conn, disclosed.job_id).relationship.client is None
            assert review_duplicates(conn, owner).reason == "no_eligible_postings"
            assert not duplicate_suggestions(resolve_batch(conn, ids))
            tx.rollback()
    # A third matching posting is outside the two-row UI page.
    del listings[1]["postedAt"]
    with engine.begin() as conn:
        conn.execute(scan_queue.update().values(due_at=sa.func.now()))
        conn.execute(scan_quotas.update().values(requests=6, credits=6))
    pages = iter(
        [
            listings
            + [
                {
                    "id": "e",
                    "text": "SRE | Requisition: A-123",
                    "hostedUrl": BOARD + "/e",
                }
            ],
            [],
        ]
    )
    assert run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) == {
        source: "succeeded"
    }
    assert capture_commits(engine) == 5
    with engine.connect() as conn:
        subset = resolve_batch(
            conn, (suggestion.first.job_id, suggestion.second.job_id)
        )
        assert len(duplicate_suggestions(subset)) == 1
        assert (
            conn.scalar(sa.select(jobs.c.posted_at).where(jobs.c.id == dated))
            is not None
        )
        assert subset[dated].posted_at is None
        review = review_duplicates(conn, owner)
        assert review.reason == "complete" and not review.suggestions
    discover(
        engine,
        {rival: [{"siren": rival, "legal_name": "Rival", "url": ROOT + "legal"}]},
        stamp,
        budget=1,
    )
    inspect_careers(engine, rival, PAGES, {BOARD: rival}, stamp)
    with engine.connect() as conn:
        assert resolve(conn, job).reason == "unverified_owner"
        assert review_duplicates(conn, owner).reason == "no_eligible_postings"
        assert not duplicate_suggestions(resolve_batch(conn, ids))
        assert conn.scalar(sa.select(jobs.c.company_id)) is None
    engine.dispose()


def test_imported_employer_withdrawal(tmp_path: Path) -> None:
    from sqlalchemy.dialects.postgresql import insert
    from test_sirene import SIREN as imported
    from test_sirene import SITES, sample, stock

    from backend.import_sirene import import_snapshot

    engine = sa.create_engine(database_url())
    units, sites = sample(tmp_path)
    stamp = datetime.now(UTC)
    import_snapshot(engine, units, sites, stamp.date())
    root = "https://synthetic.invalid/"
    board = "https://jobs.lever.co/registry-fixture"
    discover(
        engine,
        {
            imported: [
                {"siren": imported, "legal_name": "Synthetic", "url": root + "legal"}
            ]
        },
        stamp,
        budget=1,
    )
    pages = {
        key.replace(ROOT, root): value.replace(BOARD, board)
        for key, value in PAGES.items()
    }
    inspect_careers(engine, imported, pages, {board: imported}, stamp)
    source = register_fixture(engine, imported, stamp)
    with engine.begin() as conn:
        conn.execute(
            sources.update()
            .where(sources.c.id == source)
            .values(fixture_export_until=stamp + timedelta(hours=1))
        )
        conn.execute(
            insert(scan_quotas)
            .values(provider="lever", requests=6, credits=6)
            .on_conflict_do_update(
                index_elements=["provider"], set_={"requests": 6, "credits": 6}
            )
        )
        conn.execute(
            scan_queue.insert().values(
                source_id=source, provider="lever", tier=0, due_at=stamp, enabled=True
            )
        )
    replies = iter(
        [
            [
                {
                    "id": "devops",
                    "text": "DevOps | Employeur direct",
                    "hostedUrl": board + "/devops",
                }
            ],
            [],
        ]
    )
    transport = http.MockTransport(lambda _: http.Response(200, json=next(replies)))
    assert run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) == {
        source: "succeeded"
    }
    assert capture_commits(engine) == 1
    with engine.connect() as conn:
        job = conn.execute(
            sa.select(job_sources.c.job_id).where(job_sources.c.source_id == source)
        ).scalar_one()
        result = resolve(conn, job)
        assert [p.siren for p in result.posters] == [imported]
        assert result.relationship.confidence == "declared"
    # Reproduce the legacy migration state with only undated sites.
    with engine.begin() as conn:
        conn.execute(
            establishments.update()
            .where(establishments.c.company_id == result.posters[0].company_id)
            .values(sirene_snapshot=None, registry_run_id=None, commune=None)
        )
        assert not _schedulable(conn, source)
        assert not resolve(conn, job).posters
    import_snapshot(engine, units, sites, stamp.date())
    with engine.connect() as conn:
        assert _schedulable(conn, source)
        assert resolve(conn, job) == result
    # Same snapshot date, but the replacement run no longer includes this site.
    empty = stock(
        tmp_path / "empty.parquet",
        SITES,
        [(imported, imported + "00001", "F", "O", "34172", "Sample", "34000")],
    )
    import_snapshot(engine, units, empty, stamp.date())
    with engine.connect() as conn:
        assert resolve(conn, job).reason == "unverified_owner"
        assert conn.scalar(sa.select(jobs.c.company_id).where(jobs.c.id == job)) is None
    engine.dispose()
