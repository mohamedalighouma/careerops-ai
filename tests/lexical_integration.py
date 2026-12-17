"""Use an isolated, empty Compose test database."""

from datetime import timedelta

import httpx2 as http
import pytest
import sqlalchemy as sa
from checkpoint_recovery import _seed
from test_careers import BOARD

from backend.collection.accounting import capture_commits
from backend.collection.worker import run_batch
from backend.database import database_url
from backend.lexical import candidates_for, search
from backend.schema import jobs, scan_queue, scan_quotas, sources


def test_authorized_lexical_results() -> None:
    engine = sa.create_engine(database_url())
    _seed(engine, timedelta(hours=1))
    with engine.begin() as conn:
        source = conn.scalar(sa.select(sources.c.id))
        conn.execute(scan_queue.update().values(due_at=sa.func.now()))
        conn.execute(scan_quotas.update().values(requests=6, credits=6))
    titles = [
        "Ingénieur K8s CI/CD",
        "Kubernetes CI-CD",
        "RKE2 CKS Istio",
        "RKE21 CKS2 IstioCloud",
        "SRE Argo CD",
    ]
    pages = iter(
        [
            [
                {"id": str(i), "text": title, "hostedUrl": BOARD + "/" + str(i)}
                for i, title in enumerate(titles)
            ],
            [],
        ]
    )
    transport = http.MockTransport(lambda _: http.Response(200, json=next(pages)))
    assert run_batch(engine, {source: transport}, slots=1, enable_fixtures=True) == {
        source: "succeeded"
    }
    assert capture_commits(engine) == len(titles)
    with engine.begin() as conn:
        conn.execute(
            sa.text("""
            INSERT INTO jobs (title,first_seen_at,last_seen_at,status)
            SELECT 'Synthetic role ' || i, now(), now(), 'ACTIVE'
            FROM generate_series(1,50000) i
        """)
        )
        conn.execute(
            sa.text("""
            INSERT INTO job_sources (source_id,external_id,job_id,url,content_hash,observed_at)
            SELECT :source,'fixture-' || id,id,'https://example.invalid/' || id,
                   'synthetic',now() FROM jobs WHERE title LIKE 'Synthetic role %'
        """),
            {"source": source},
        )
        conn.execute(sa.text("ANALYZE job_sources"))
        conn.execute(sa.text("ANALYZE sources"))
        conn.execute(sa.text("ANALYZE jobs"))
        statement = candidates_for("RKE2").compile(
            conn, compile_kwargs={"literal_binds": True}
        )
        plan = conn.exec_driver_sql(
            "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + str(statement)
        ).scalar_one()[0]
        print(
            "INDEX", plan["Execution Time"], "ms", plan["Plan"]["Actual Rows"], "rows"
        )
        assert "ix_jobs_title_lexical" in str(plan)
        assert plan["Plan"]["Actual Rows"] == 1

        def names(query: str) -> list[str]:
            return [hit.job.title for hit in search(conn, query)]

        assert set(names("kubernetes cicd")) == set(titles[:2])
        assert names("K8s ci cd") == names("Kubernetes CI/CD")
        assert names("Ingénieur") == titles[:1]
        for term in ("cks", "RKE2", "istio"):
            assert names(term) == titles[2:3]
        assert names("ArgoCD") == titles[4:]
        # Valid source, no committed worker evidence for these higher-ranked aliases.
        conn.execute(
            sa.text("""
            WITH extra AS (
                INSERT INTO jobs (title,first_seen_at,last_seen_at,status)
                SELECT 'ArgoCD ArgoCD ' || i, now(), now(), 'ACTIVE'
                FROM generate_series(1,501) i RETURNING id
            )
            INSERT INTO job_sources (source_id,external_id,job_id,url,content_hash,observed_at)
            SELECT :source, 'extra-' || id, id, 'https://example.invalid/' || id,
                   'synthetic',now() FROM extra
        """),
            {"source": source},
        )
        assert names("ArgoCD") == titles[4:]
        assert names("K8s | !Istio") == []
        assert len(search(conn, "cicd", limit=1)) == 1
        with pytest.raises(ValueError):
            search(conn, " ", limit=101)
        conn.execute(
            jobs.update().where(jobs.c.title == titles[0]).values(status="CLOSED")
        )
        assert names("k8s") == titles[1:2]
        conn.execute(sources.update().values(policy="denied"))
        assert not names("k8s")
        conn.execute(sources.update().values(policy="fixtures only"))
        assert not names("k8s")
    engine.dispose()
