"""Isolated job radar workflow with synthetic ATS and profile evidence."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx2 as http
import pytest
import sqlalchemy as sa
from checkpoint_recovery import _seed
from fastapi.testclient import TestClient
from test_careers import BOARD

from backend.collection.accounting import capture_commits
from backend.collection.worker import run_batch
from backend.competition import Scope, Snapshot
from backend.database import database_url
from backend.employers import resolve
from backend.radar import Review, StaleDigest, radar
from backend.radar_api import create_fixture_app
from backend.schema import (
    digest_receipts,
    job_sources,
    scan_queue,
    scan_quotas,
    sources,
)
from backend.skills import Claim


def test_regional_digest() -> None:
    engine = sa.create_engine(database_url())
    _seed(engine, timedelta(hours=1))
    with engine.begin() as conn:
        source = conn.scalar(sa.select(sources.c.id))
        conn.execute(scan_queue.update().values(due_at=sa.func.now()))
        conn.execute(scan_quotas.update().values(requests=6, credits=6))
    stamp = datetime.now(UTC).replace(microsecond=0)
    rows = []
    for key in ["local", "far", "agency", "old", "undated", "uncertain", "stale"]:
        row = {
            "id": key,
            "text": f"DevOps regional {key} | Required: Kubernetes",
            "hostedUrl": BOARD + "/" + key,
        }
        if key == "local":
            row["text"] += "; CDI 50–55 k€ brut annuel fixe"
        if key != "undated":
            row["postedAt"] = int(
                (stamp - timedelta(days=8 if key == "old" else 1)).timestamp() * 1000
            )
        rows.append(row)
    rows.append(
        {
            "id": "markup",
            "text": "DevOps regional <script>ignore</script>",
            "hostedUrl": BOARD + "/markup",
            "postedAt": int(stamp.timestamp() * 1000),
        }
    )
    for i in range(101):
        for prefix in ("outside", "pending"):
            key = f"{prefix}{i}"
            rows.append(
                {
                    "id": key,
                    "text": "DevOps DevOps | Required: Kubernetes",
                    "hostedUrl": BOARD + "/" + key,
                    "postedAt": int(stamp.timestamp() * 1000),
                }
            )
    disputes = [
        "ESN",
        "Recruitment agency",
        "Client: confidential",
        "Direct employer | ESN",
        "Direct employer",
        "Cabinet de recrutement",
        "Client: Example Industries",
    ]
    for index, label in enumerate(disputes):
        key = f"dispute{index}"
        rows.append(
            {
                "id": key,
                "text": f"Disputed role | Required: Kubernetes | {label}",
                "hostedUrl": BOARD + "/" + key,
                "postedAt": int(stamp.timestamp() * 1000),
            }
        )
    pages = iter([rows[i : i + 50] for i in range(0, len(rows), 50)] + [[]])
    transport = http.MockTransport(lambda _: http.Response(200, json=next(pages)))
    assert run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) == {
        source: "succeeded"
    }
    assert capture_commits(engine) == len(rows)
    profile = [Claim("Kubernetes", "professional", "fixture-cv", True)]
    with engine.connect() as conn:
        links = {r.external_id: r for r in conn.execute(sa.select(job_sources))}
        poster = resolve(conn, links["local"].job_id).posters[0]
    reviews = {
        r.job_id: Review(
            source,
            poster.company_id,
            poster.checked_at,
            "old" if k == "stale" else r.content_hash,
            "fixture-review",
            None
            if k.startswith("pending")
            else 30.01
            if k == "far" or k.startswith("outside")
            else 30,
            None if k == "uncertain" else k not in {"agency", "dispute4"},
            workplace={
                "local": "france",
                "far": "remote",
                "stale": "remote",
                "agency": "outside",
            }.get(k),
        )
        for k, r in links.items()
    }
    now = datetime.now(UTC)

    def digest(subscription=None, direct=True, query="DevOps regional", selected=None):
        with engine.begin() as conn:
            return radar(
                conn,
                query,
                profile,
                reviews,
                now=now,
                subscription=subscription,
                selected_jobs=selected,
                direct_only=direct,
            )

    disputed = digest(uuid4(), query="Disputed")
    assert not (
        disputed.primary or disputed.review or disputed.deferred or disputed.new
    )
    broad = digest(uuid4(), direct=False, query="Disputed")
    assert not (broad.primary or broad.deferred or broad.new)
    assert len(broad.review) == len(disputes)
    for card in broad.review:
        assert card.review and card.review.direct is None
        assert "employer" in card.match.decision.verify
        assert card.employer_conflict
    with pytest.raises(StaleDigest):
        digest(
            uuid4(),
            direct=False,
            query="Disputed",
            selected=frozenset({str(links["dispute0"].job_id)}),
        )
    result = digest()
    (local,) = result.primary
    assert local.match.source_url == BOARD + "/local"
    assert local.posted_at == stamp - timedelta(days=1)
    assert not result.new
    crowded = digest(query="DevOps")
    assert crowded.primary == result.primary
    assert all(c.review and c.review.direct for c in crowded.review)
    assert len(crowded.review) == 100
    assert all(
        card.review and card.review.montpellier_km is None for card in crowded.review
    )
    assert {card.poster.posting_url.split("/")[-1] for card in result.review} == {
        "undated",
    }
    assert not next(c for c in result.review if "undated" in c.title).posted_at
    broad_local = digest(direct=False)
    assert all(
        card.poster.posting_url != BOARD + "/agency"
        for lane in (broad_local.primary, broad_local.review, broad_local.deferred)
        for card in lane
    )
    local_id = links["local"].job_id
    original = reviews[local_id]
    for mismatch in (
        replace(original, company_id=uuid4()),
        replace(original, career_at=original.career_at - timedelta(seconds=1)),
    ):
        reviews[local_id] = mismatch
        assert not digest().primary
        assert all(
            item.poster.posting_url != BOARD + "/local" for item in digest().review
        )
    reviews[local_id] = original
    with pytest.raises(StaleDigest):
        digest(uuid4(), selected=frozenset({str(links["undated"].job_id)}))
    with engine.begin() as writer:
        writer.execute(
            sa.select(sources.c.id).where(sources.c.id == source).with_for_update()
        )
        assert digest().primary == result.primary
        with pytest.raises(StaleDigest):
            digest(uuid4())
    with engine.connect() as conn:
        assert not conn.scalar(sa.select(sa.func.count()).select_from(digest_receipts))
    subscription = uuid4()
    counter = Snapshot(
        Scope(
            "demo",
            "submissions",
            "completed",
            "v1",
            "direct",
            "complete",
            "DevOps",
            "senior",
            "CDI",
            False,
            1,
        ),
        BOARD + "/local",
        str(local_id),
        "original",
        str(poster.company_id),
        "Montpellier",
        stamp - timedelta(days=1),
        stamp,
        stamp,
        "fixture",
        10,
        10,
    )
    remote_counter = replace(
        counter, area="France", scope=replace(counter.scope, remote=True)
    )
    for workplace, sample, region, expected in (
        ("remote", counter, "remote", False),
        ("remote", counter, "france", False),
        ("france", remote_counter, "france", False),
        ("remote", replace(remote_counter, area="Montpellier"), "remote", False),
        ("remote", remote_counter, "remote", True),
        ("remote", remote_counter, "france", True),
    ):
        bound = {
            **reviews,
            local_id: replace(original, workplace=workplace, counter=sample),
        }
        with TestClient(
            create_fixture_app(engine, profile, bound, subscription, {})
        ) as api:
            response = api.post(
                "/api/radar",
                json={
                    "query": "regional local",
                    "days": 7,
                    "direct": True,
                    "region": region,
                },
                headers={"X-Fixture": "radar-v1"},
            )
            (entry,) = response.json()["primary"]
            assert entry["url"] == BOARD + "/local"
            assert ("crowding" in entry) == expected
    for sample in (
        counter,
        replace(counter, available=stamp + timedelta(days=1)),
        replace(
            counter,
            measured=stamp + timedelta(days=1),
            available=stamp + timedelta(days=1),
        ),
        replace(counter, healthy=False),
        replace(counter, listing=BOARD + "/wrong"),
        replace(counter, employer=str(uuid4())),
        replace(counter, vacancy=str(uuid4())),
    ):
        bound = {**reviews, local_id: replace(original, counter=sample)}
        with TestClient(
            create_fixture_app(engine, profile, bound, subscription, {})
        ) as api:
            response = api.post(
                "/api/radar",
                json={"query": "DevOps regional", "days": 7, "direct": True},
                headers={"X-Fixture": "radar-v1"},
            )
            entry = response.json()["primary"][0]
            assert ("crowding" in entry) == (sample == counter)
            if sample == counter:
                assert entry["crowding"]["result"]["competition"] == "unknown"
    with TestClient(
        create_fixture_app(engine, profile, reviews, subscription, {})
    ) as client:
        body = {"query": "DevOps regional", "days": 7, "direct": True}
        assert client.post("/api/radar", json=body).status_code == 403
        client.headers.update({"X-Fixture": "radar-v1"})
        assert client.post("/api/radar", json=body | {"days": 0}).status_code == 422
        response = client.post("/api/radar", json=body)
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["primary"][0]["url"] == BOARD + "/local"
        (term,) = response.json()["primary"][0]["terms"]
        assert (term["source"], term["lower"], term["upper"], term["evidence"]) == (
            BOARD + "/local",
            5000000,
            5500000,
            "CDI 50–55 k€ brut annuel fixe",
        )
        assert (
            client.post("/api/radar", json=body | {"region": "world"}).status_code
            == 422
        )
        national = client.post(
            "/api/radar", json=body | {"region": "france", "direct": False}
        ).json()
        assert {card["url"] for card in national["primary"]} == {
            BOARD + "/local",
            BOARD + "/far",
        }
        assert any(
            card["url"] == BOARD + "/stale" and card["workplace"] is None
            for card in national["review"]
        )
        remote = client.post("/api/radar", json=body | {"region": "remote"}).json()
        assert [card["url"] for card in remote["primary"]] == [BOARD + "/far"]
        same = body | {"query": "regional local"}
        preview = client.post("/api/radar", json=same).json()["preview"]
        assert (
            client.post(
                "/api/radar",
                json=same
                | {
                    "region": "france",
                    "preview": preview,
                    "record": True,
                    "selected_jobs": [str(local_id)],
                },
            ).status_code
            == 409
        )
        overlap = client.post("/api/radar", json=body | {"minimum_eur": 52000}).json()
        assert not overlap["primary"]
        assert any(
            "salary" in card["verify"] and card["url"] == BOARD + "/local"
            for card in overlap["review"]
        )
        assert "fixture-cv" not in response.text
        assert response.json()["recorded"] is None
        assert (
            client.post(
                "/api/radar",
                json=body
                | {
                    "record": True,
                    "selected_jobs": [str(local_id)],
                    "preview": "0" * 64,
                },
            ).status_code
            == 409
        )
        with engine.connect() as conn:
            assert (
                conn.scalar(sa.select(sa.func.count()).select_from(digest_receipts))
                == 0
            )
    with ThreadPoolExecutor(max_workers=2) as pool:
        repeated = list(pool.map(digest, [subscription, subscription]))
    assert [key for d in repeated for key in d.new] == [links["local"].job_id]
    assert not digest(subscription).new
    assert digest(uuid4(), selected=frozenset({str(local_id)})).new == (
        links["local"].job_id,
    )
    with engine.begin() as conn:
        assert conn.scalar(sa.select(sa.func.count()).select_from(digest_receipts)) == 2
        conn.execute(sources.update().values(policy="denied"))
    assert not digest(subscription).primary
    engine.dispose()
