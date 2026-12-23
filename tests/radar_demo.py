"""Disposable synthetic demo only. Never load a populated database."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx2 as http
import sqlalchemy as sa
from checkpoint_recovery import _seed
from fastapi import FastAPI
from test_careers import BOARD

from backend.cohorts import Listing, Market
from backend.collection import digest_store as ds
from backend.collection.accounting import capture_commits
from backend.collection.digest import LABEL
from backend.collection.worker import run_batch
from backend.competition import Scope, Snapshot
from backend.database import database_url
from backend.employers import resolve
from backend.pay import extract_euros
from backend.radar import Review
from backend.radar_api import create_fixture_app
from backend.schema import job_sources, scan_queue, scan_quotas, sources
from backend.skills import Claim

CDI = Market("DevOps", "senior", "IC", "CDI", False)
SUPPLIER = Market("DevOps", "senior", "IC", "supplier", False)


def sample(now: datetime) -> tuple[Listing, ...]:
    rows = []
    for i in range(25):
        market = CDI if i < 22 else SUPPLIER
        age = 120 if i % 2 else 45
        observed = now - timedelta(days=age)
        clause = (
            f"{48 + i % 5}–{54 + i % 5} k€ brut annuel fixe"
            if market == CDI
            else "Supplier rate 500 € HT/day"
        )
        term = extract_euros(clause, "fixture-v1", f"fixture:{i}", observed)[0]
        rows.append(
            Listing(
                str(i),
                f"Demo {i % 5}",
                market,
                observed,
                True,
                10 if i < 16 else 50,
                None if i == 21 else term,
            )
        )
    return (*rows, rows[0])


def demo() -> FastAPI:
    engine = sa.create_engine(database_url())
    _seed(engine, timedelta(hours=1))
    with engine.begin() as conn:
        source = conn.scalar(sa.select(sources.c.id))
        conn.execute(scan_queue.update().values(due_at=sa.func.now()))
        conn.execute(scan_quotas.update().values(requests=6, credits=6))
    now = datetime.now(UTC)
    now = now.replace(microsecond=now.microsecond // 1000 * 1000)

    def counter(index: int, hours: int, metric: str, remote: bool = False) -> Snapshot:
        measured = now - timedelta(days=index)
        value = 10 if index == 0 or 7 <= index <= 10 else 5 if index <= 6 else 20
        return Snapshot(
            Scope(
                "Démo",
                metric,
                "cumulative",
                "v1",
                "direct",
                "complete",
                "DevOps",
                "senior",
                "CDI",
                remote,
                1,
            ),
            str(index),
            str(index),
            "original",
            str(index % 5),
            "France" if remote else "Montpellier",
            measured - timedelta(hours=hours),
            measured,
            measured,
            "fixture",
            value,
            value,
        )

    metrics = {
        "0": (24, "submissions"),
        "1": (72, "clicks"),
        "5": (24, "submissions", True),
    }
    history = tuple(
        counter(i, *args) for args in metrics.values() for i in range(1, 41)
    )
    examples = [
        (
            "DevOps Engineer · Montpellier | Required: Kubernetes, Linux; CDI 50–55 k€ brut annuel fixe + jusqu’à 10% variable",
            4,
            True,
            1,
        ),
        (
            "DevOps Platform · Lattes | Required: K8s; Optional: Helm; Salary 60 k€ gross per year fixed",
            9,
            True,
            3,
        ),
        (
            "DevOps Consultant | Required: Linux; Supplier rate 500 € HT/day; Client budget 550 € HT/day",
            6,
            False,
            1,
        ),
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
                workplace={"4": None, "5": "remote"}.get(row.external_id, "france"),
                counter=replace(
                    counter(0, *metrics[row.external_id]),
                    listing=row.url,
                    vacancy=str(row.job_id),
                    employer=str(owner.company_id),
                )
                if row.external_id in metrics
                else None,
                market={"0": CDI, "1": CDI, "2": SUPPLIER}.get(row.external_id),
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

    def digest_history(cursor: int, label: str, limit: int) -> ds.Window:
        raise RuntimeError("Demo requires an empty database")

    ds.sync(
        engine,
        now,
        1,
        digest_history,
        initial,
        frozenset({"feed"}),
        catalogue,
        enable_fixtures=True,
    )
    return create_fixture_app(
        engine, profile, reviews, UUID(int=1), catalogue, sample(now), history
    )
