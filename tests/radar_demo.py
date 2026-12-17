"""Disposable synthetic demo only. Never load a populated database."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx2 as http
import sqlalchemy as sa
from checkpoint_recovery import _seed
from fastapi import FastAPI
from test_careers import BOARD

from backend.collection import digest_store as ds
from backend.collection.accounting import capture_commits
from backend.collection.digest import LABEL
from backend.collection.worker import run_batch
from backend.database import database_url
from backend.employers import resolve
from backend.radar import Review
from backend.radar_api import create_fixture_app
from backend.schema import job_sources, scan_queue, scan_quotas, sources
from backend.skills import Claim


def demo() -> FastAPI:
    engine = sa.create_engine(database_url())
    _seed(engine, timedelta(hours=1))
    with engine.begin() as conn:
        source = conn.scalar(sa.select(sources.c.id))
        conn.execute(scan_queue.update().values(due_at=sa.func.now()))
        conn.execute(scan_quotas.update().values(requests=6, credits=6))
    now = datetime.now(UTC)
    examples = [
        ("DevOps Engineer · Montpellier | Required: Kubernetes, Linux", 4, True, 1),
        ("DevOps Platform · Lattes | Required: K8s; Optional: Helm", 9, True, 3),
        ("DevOps Consultant | Required: Linux", 6, False, 1),
        ("DevOps SRE | Required: Terraform", 12, True, 2),
        ("DevOps Cloud | Required: Linux", None, None, None),
        ("DevOps Systems | Required: Linux", 45, True, 1),
    ]
    rows = []
    for i, (title, _, _, days) in enumerate(examples):
        row = {"id": str(i), "text": title, "hostedUrl": BOARD + "/" + str(i)}
        if days:
            row["postedAt"] = int((now - timedelta(days=days)).timestamp() * 1000)
        rows.append(row)
    pages = iter([rows, []])
    transport = http.MockTransport(lambda _: http.Response(200, json=next(pages)))
    if run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) != {
        source: "succeeded"
    } or capture_commits(engine) != len(rows):
        raise RuntimeError("Demo acquisition failed")
    with engine.connect() as conn:
        owner = resolve(
            conn,
            conn.scalar(
                sa.select(job_sources.c.job_id).where(job_sources.c.external_id == "0")
            ),
        ).posters[0]
        reviews = {
            row.job_id: Review(
                source,
                owner.company_id,
                owner.checked_at,
                row.content_hash,
                "demo",
                *examples[int(row.external_id)][1:3],
            )
            for row in conn.execute(
                sa.select(job_sources).where(job_sources.c.external_id != "a")
            )
        }
    profile = [
        Claim(skill, "professional", "synthetic-example", True)
        for skill in ("Kubernetes", "Linux")
    ]
    url = "https://feed.invalid/jobs/10"
    catalogue = {url: ds.Eligible("DevOps Observability", "Montpellier")}

    def initial(label: str, limit: int) -> ds.Window:
        return ds.Window(
            1, (ds.Message(frozenset({LABEL}), lambda: f'<a href="{url}">fixture</a>'),)
        )

    def history(cursor: int, label: str, limit: int) -> ds.Window:
        raise RuntimeError("Demo requires an empty database")

    ds.sync(
        engine,
        now,
        1,
        history,
        initial,
        frozenset({"feed"}),
        catalogue,
        enable_fixtures=True,
    )
    return create_fixture_app(engine, profile, reviews, UUID(int=1), catalogue)
