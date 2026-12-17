"""Run last against disposable PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa
from test_feeds import ad

from backend.collection import IncompleteScan, feed_store
from backend.collection.feeds import Feed
from backend.database import database_url
from backend.schema import (
    feed_windows,
    ingestion_runs,
    job_sources,
    jobs,
    scan_quotas,
    sources,
)


def test_search_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 1, 3, 12, tzinfo=UTC)

    def scan(scope: str, hour: int, rows: list, count: int | None = None) -> str:
        return feed_store.ingest(
            engine,
            Feed.ADZUNA,
            scope,
            {1: {"count": len(rows) if count is None else count, "results": rows}},
            stamp + timedelta(hours=hour),
            page_budget=1,
            record_budget=10,
            enable_fixtures=True,
        )

    with engine.begin() as conn:
        conn.execute(
            scan_quotas.insert().values(provider="adzuna", requests=7, credits=5)
        )
    item = ad("feed-a")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: scan("regional", 0, [item]), range(2)))
    assert sorted(results) == ["ignored", "succeeded"]
    assert scan("regional", 2, [item | {"title": "Updated"}]) == "succeeded"
    assert scan("national", 1, [item]) == "succeeded"
    assert scan("regional", 1, [item]) == "ignored"
    for hour in (3, 4):
        assert scan("regional", hour, []) == "succeeded"
    with pytest.raises(IncompleteScan):
        scan("regional", 5, [item], 2)
    with monkeypatch.context() as patch:
        apply = feed_store._apply

        def fail(*args, **kwargs) -> None:
            apply(*args, **kwargs)
            raise RuntimeError("interrupted")

        patch.setattr(feed_store, "_apply", fail)
        with pytest.raises(RuntimeError, match="interrupted"):
            scan("regional", 5, [ad("rollback")])
    with engine.connect() as conn:
        source = conn.execute(
            sa.select(sources).where(sources.c.kind == "adzuna")
        ).one()
        assert conn.execute(
            sa.select(
                job_sources.c.source_created_at, job_sources.c.source_discovered_at
            ).where(job_sources.c.source_id == source.id)
        ).one() == (datetime(2026, 1, 3, tzinfo=UTC), None)
        assert source.last_success_at == stamp + timedelta(hours=4)
        assert conn.execute(
            sa.select(
                jobs.c.title, job_sources.c.missing_scans, job_sources.c.closed_at
            )
            .join(job_sources)
            .where(job_sources.c.source_id == source.id)
        ).one() == ("Updated", 0, None)
        assert (
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(feed_windows)
                .where(feed_windows.c.source_id == source.id)
            )
            == 5
        )
        assert (
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(ingestion_runs)
                .where(ingestion_runs.c.source_id == source.id)
            )
            == 5
        )
    end = stamp + timedelta(hours=5)

    def retry(total: int) -> str:
        return feed_store.ingest(
            engine,
            Feed.ADZUNA,
            "regional",
            {
                1: {"count": total, "results": [item]},
                2: {"count": 2, "results": [ad("late-page")]},
            },
            end,
            page_budget=2,
            record_budget=2,
            enable_fixtures=True,
        )

    balance = sa.select(scan_quotas.c.requests, scan_quotas.c.credits).where(
        scan_quotas.c.provider == "adzuna"
    )
    with pytest.raises(IncompleteScan, match="invalid_feed_page"):
        retry(1)
    with engine.connect() as conn:
        assert conn.execute(balance).one() == (2, 2)
        assert conn.scalar(
            sa.select(sa.func.max(feed_windows.c.through)).where(
                feed_windows.c.source_id == source.id
            )
        ) == stamp + timedelta(hours=4)
    engine.dispose()
    assert retry(2) == "succeeded"
    engine.dispose()
    assert retry(2) == "ignored"
    with engine.connect() as conn:
        assert conn.execute(balance).one() == (0, 0)
        assert conn.execute(
            sa.select(feed_windows.c.pages, feed_windows.c.records).where(
                feed_windows.c.source_id == source.id, feed_windows.c.through == end
            )
        ).one() == (2, 2)
        assert set(
            conn.scalars(
                sa.select(job_sources.c.external_id).where(
                    job_sources.c.source_id == source.id
                )
            )
        ) == {"feed-a", "late-page"}
    with engine.begin() as conn:
        conn.execute(
            scan_quotas.update()
            .where(scan_quotas.c.provider == "adzuna")
            .values(requests=1, credits=2)
        )
    # A new ID sorts before the conflicting one. Neither may be committed.
    for change in (
        {"title": "Disputed"},
        {"redirect_url": "https://jobs.invalid/disputed"},
    ):
        with pytest.raises(IncompleteScan, match="conflicting_feed_observation"):
            scan("countrywide", 5, [ad("additional"), item | change])
        with engine.connect() as conn:
            assert conn.execute(balance).one() == (1, 2)
            assert (
                conn.scalar(
                    sa.select(sa.func.count())
                    .select_from(job_sources)
                    .where(job_sources.c.source_id == source.id)
                )
                == 2
            )
    assert scan("countrywide", 5, [ad("additional"), item]) == "succeeded"
    with engine.connect() as conn:
        assert conn.execute(balance).one() == (0, 0)
        assert set(
            conn.scalars(
                sa.select(job_sources.c.external_id).where(
                    job_sources.c.source_id == source.id
                )
            )
        ) == {"feed-a", "late-page", "additional"}
    engine.dispose()


def test_shared_feed_quota() -> None:
    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 1, 3, 12, tzinfo=UTC)
    row = {
        "id": 123,
        "job_title": "Developer",
        "url": "https://jobs.invalid/123",
        "discovered_at": "2026-01-03T11:15:00+02:00",
    }

    def ingest(
        scope: str, empty: bool = False, *, observation: dict | None = None
    ) -> str:
        rows = [] if empty else [observation if observation is not None else row]
        return feed_store.ingest(
            engine,
            Feed.THEIRSTACK,
            scope,
            {0: {"metadata": {"total_results": len(rows)}, "data": rows}},
            stamp,
            page_budget=1,
            record_budget=10,
            enable_fixtures=True,
        )

    with pytest.raises(IncompleteScan, match="missing_feed_quota"):
        ingest("first")
    with engine.begin() as conn:
        conn.execute(
            scan_quotas.insert().values(provider="theirstack", requests=2, credits=1)
        )

    def attempt(scope: str) -> str:
        try:
            return ingest(scope)
        except IncompleteScan as error:
            return str(error)

    scopes = ["regional", "national"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, scopes))
    assert sorted(outcomes) == ["feed_quota_exhausted", "succeeded"]
    assert ingest(scopes[outcomes.index("succeeded")]) == "ignored"
    assert ingest("empty", True) == "succeeded"
    with pytest.raises(IncompleteScan, match="feed_quota_exhausted"):
        ingest("empty2", True)
    with engine.connect() as conn:
        evidence = (
            conn.execute(
                sa.select(job_sources, jobs.c.posted_at)
                .join_from(job_sources, jobs)
                .join_from(job_sources, sources)
                .where(sources.c.kind == "theirstack")
            )
            .mappings()
            .one()
        )
        assert evidence["source_discovered_at"] == stamp - timedelta(
            hours=2, minutes=45
        )
        assert evidence["observed_at"] == stamp
        assert evidence["posted_at"] is None and evidence["source_created_at"] is None
        assert conn.execute(
            sa.select(scan_quotas.c.requests, scan_quotas.c.credits).where(
                scan_quotas.c.provider == "theirstack"
            )
        ).one() == (0, 0)
        assert (
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(feed_windows.join(sources))
                .where(sources.c.kind == "theirstack")
            )
            == 2
        )
    # Both scopes have sufficient budget. Only the time of discovery differs.
    quota = scan_quotas.c.provider == "theirstack"
    with engine.begin() as conn:
        conn.execute(scan_quotas.update().where(quota).values(requests=2, credits=2))
    claims = [
        row | {"id": 89123, "discovered_at": (stamp - timedelta(minutes=n)).isoformat()}
        for n in (10, 20)
    ]

    def compete(index: int) -> str:
        try:
            return ingest(f"overlap-{index}", observation=claims[index])
        except IncompleteScan as error:
            return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(compete, range(2)))
    assert sorted(results) == ["conflicting_feed_observation", "succeeded"]
    winner = results.index("succeeded")
    with engine.connect() as conn:
        assert conn.execute(
            sa.select(scan_quotas.c.requests, scan_quotas.c.credits).where(quota)
        ).one() == (1, 1)
        assert conn.execute(
            sa.select(job_sources.c.source_discovered_at)
            .join_from(job_sources, sources)
            .where(sources.c.kind == "theirstack", job_sources.c.external_id == "89123")
        ).scalar_one() == datetime.fromisoformat(claims[winner]["discovered_at"])
    assert compete(winner) == "ignored"
    assert ingest(f"overlap-{1 - winner}", observation=claims[winner]) == "succeeded"
    engine.dispose()


def test_digest_checkpoint_and_recovery(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.collection import digest_store as ds
    from backend.collection.digest import LABEL

    engine = sa.create_engine(database_url())
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    urls = [f"https://feed.invalid/jobs/{i}" for i in range(4)]
    html = "".join(f'<a href="{url}">ignored</a>' for url in urls[:3])
    board = "https://ats.invalid/jobs/existing"
    with engine.begin() as conn:
        source = conn.scalar(
            sources.insert()
            .values(
                kind="lever",
                url="https://ats.invalid/digest-test",
                policy="fixtures only",
            )
            .returning(sources.c.id)
        )
        ds._apply(
            conn,
            source,
            [ds.Posting("existing", "DevOps", board, None, None, None)],
            stamp,
            2,
            timedelta(days=2),
            incremental=True,
        )
    roles = {
        urls[0]: ds.Eligible("DevOps | Direct employer", "Montpellier"),
        urls[1]: ds.Eligible("SRE", "Paris"),
        urls[2]: ds.Eligible("DevOps", "Paris", board),
        urls[3]: ds.Eligible("DevOps", "Lyon"),
    }

    def forbidden(*args):
        pytest.fail("unexpected read")

    def window(n, body=html):
        return ds.Window(
            n,
            (
                ds.Message(frozenset({"INBOX"}), forbidden),
                ds.Message(frozenset({LABEL}), lambda: body),
            ),
        )

    def initial(label, limit):
        assert (label, limit) == (LABEL, 50)
        return window(11)

    def run(n, history=forbidden, reconcile=forbidden):
        return ds.sync(
            engine,
            stamp + timedelta(seconds=n),
            n,
            history,
            reconcile,
            frozenset({"feed"}),
            roles,
            enable_fixtures=True,
        )

    def state():
        with engine.connect() as conn:
            return conn.execute(
                sa.select(sources.c.cursor, sa.func.count(job_sources.c.job_id))
                .select_from(sources.join(job_sources))
                .where(sources.c.url == ds.SOURCE)
                .group_by(sources.c.cursor)
            ).one()

    assert run(10, reconcile=initial) == ds.Result(2, 1, 2, 1, 0)
    assert state() == ("11", 2)
    from backend.digest_review import alert_candidates, radar_alerts

    with engine.connect() as conn:

        def candidates(catalogue, since=stamp):
            return alert_candidates(
                conn,
                catalogue,
                frozenset({"feed"}),
                since,
                stamp + timedelta(seconds=13),
            )

        cards = candidates(roles)
        assert len(cards) == 2
        first = next(card for card in cards if card.url == urls[0])
        assert first.publisher == "feed" and first.channel == "gmail"
        assert first.vacancy.relationship.category == "direct"
        assert first.vacancy.relationship.confidence == "declared"
        assert not first.vacancy.posters
        assert first.vacancy.location == "Montpellier"

        def preview(km=0, query="devOPS", offset=13, **options):
            return radar_alerts(
                conn,
                roles,
                frozenset({"feed"}),
                {"Montpellier": km, "Paris": 600},
                query,
                now=stamp + timedelta(seconds=offset),
                **options,
            )

        assert not preview()
        assert not preview(offset=9, direct_only=False)
        assert not preview(max_age=timedelta(seconds=2), direct_only=False)
        assert not preview(query="SRE", direct_only=False)
        assert not preview(query="Docker", direct_only=False)
        for km in (None, True, float("nan"), -1, 30.01):
            assert not preview(km, direct_only=False)
        (card,) = preview(30, direct_only=False)
        assert card.candidate == first and card.montpellier_km == 30
        assert card.candidate.vacancy.reason == "unverified_poster"
        assert not candidates(roles, stamp + timedelta(seconds=11))
        assert not candidates({})
        assert not candidates({urls[0]: ds.Eligible("Changed", "Montpellier")})
        assert not candidates(
            {urls[0]: ds.Eligible(roles[urls[0]].title, "Montpellier", board)}
        )
        conn.execute(
            jobs.update()
            .where(jobs.c.id == first.vacancy.job_id)
            .values(status="CLOSED")
        )
        assert not preview(direct_only=False)
        assert [card.url for card in candidates(roles)] == [urls[1]]
        conn.execute(
            sources.update().where(sources.c.url == ds.SOURCE).values(policy="denied")
        )
        assert not candidates(roles)
    assert run(11) == ds.Result()

    def history(cursor, label, limit):
        assert (cursor, label, limit) == (11, LABEL, 50)
        return window(12)

    assert run(12, history) == ds.Result(0, 0, 2, 3, 0)

    def expired(cursor, label, limit):
        assert (cursor, label, limit) == (12, LABEL, 50)
        raise ds.ExpiredHistory

    def recover(label, limit):
        assert (label, limit) == (LABEL, 50)
        return window(13, f'<a href="{urls[3]}">new</a>')

    with pytest.raises(IncompleteScan):
        run(13, expired, lambda *_: ds.Window(13, (), False))
    with monkeypatch.context() as patch:
        apply = ds._apply

        def fail(*args, **kwargs):
            apply(*args, **kwargs)
            raise RuntimeError("interrupted")

        patch.setattr(ds, "_apply", fail)
        with pytest.raises(RuntimeError, match="interrupted"):
            run(13, expired, recover)
    assert state() == ("12", 2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: run(13, expired, recover), range(2)))
    assert set(results) == {ds.Result(), ds.Result(1, 0, 3)}
    assert state() == ("13", 3)
    engine.dispose()
