"""Isolated job radar workflow with synthetic ATS and profile evidence."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx2 as http
import pytest
import sqlalchemy as sa
from checkpoint_recovery import _seed
from test_careers import BOARD

from backend.collection.accounting import capture_commits
from backend.collection.worker import run_batch
from backend.database import database_url
from backend.employers import resolve
from backend.radar import Review, StaleDigest, radar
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
    assert len(digest(direct=False).primary) == 2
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
