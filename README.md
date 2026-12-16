# CareerOps AI

[Project dashboard #26](https://github.com/mohamedalighouma/careerops-ai/issues/26) · [Reporting procedure](docs/STATUS.md) · [Resume checkpoint](docs/engineering/RESUME_STATE.md)

A personal, AI-assisted career acquisition and recruitment intelligence platform for the French DevOps market.

The [reporter](docs/STATUS.md#event-reporting) separates GitHub evidence from maintainer notes. Confirm live delivery using a linked Actions receipt in #26. Development recovery and reporting are separate.

## Mission
Find high-quality direct-employer CDI opportunities in Montpellier and the surrounding 30 km first, then France-wide. Discover jobs and companies, identify hiring signals, support tailored applications, and measure conversion to interviews and offers. Target DevOps, Kubernetes, SRE, Platform Engineering, Cloud, CI/CD and DevSecOps roles. Prefer client final over ESN; distinguish recruiters hiring directly for clients from staffing intermediaries and unknown employers.

## Status
Verified baseline (2026-12-15): CO-001–004 and the first two CO-011 discovery increments merged. The Lever adapter and [domain evidence workflow](docs/DISCOVERY.md) use synthetic fixtures. No authorized live collector or production deployment is evidenced. Automation status is dynamic; native Goal and dispatch/resume must be verified before relying on them.

## Start here
- [Project presentation](docs/presentations/README.md): English 28-slide overview, technical architecture and dated delivery snapshot.
- [V2 target architecture](docs/engineering/ARCHITECTURE_V2.md) and [post-V1 backlog](BACKLOG.md#post-v1-delivery). Implementation waits for verified V1 completion.
- [Engineering handbook](docs/engineering/README.md): persistent Codex goal, V1 architecture, ATS design, Git/PR workflow, bug fixing, CI, V2 migration and recovery.
- [AGENTS.md](AGENTS.md): mandatory agent operating instructions.
- [VISION.md](VISION.md): product requirements and success metrics.
- [ARCHITECTURE.md](ARCHITECTURE.md): proposed technical and data design.
- [ROADMAP.md](ROADMAP.md): milestones and exit criteria.
- [BACKLOG.md](BACKLOG.md): ordered implementation tasks.
- [PROGRESS.md](PROGRESS.md): durable handoff and status.
- [DECISIONS.md](DECISIONS.md): architecture decisions.
- [docs/AGENT_OPERATIONS.md](docs/AGENT_OPERATIONS.md): daily Codex / reviewer workflow and setup.
- [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md): sources and access policies.
- [docs/SECURITY.md](docs/SECURITY.md): privacy and approval boundaries.

## Initial stack
Python, FastAPI, PostgreSQL, DuckDB, Docker Compose, pytest, GitHub Actions. Use PostgreSQL-backed durable tasks/events in V1; introduce RabbitMQ, Redis and other infrastructure when justified by the progressive V2 migration. Use an API-first collection strategy. Prefer free sources; proposed initial hosting budget EUR 10–20/month, subject to owner approval.

## Development
Read [AGENTS.md](AGENTS.md) on trusted main. One worker may prepare independent local commits in isolated worktrees during review. Keep one implementation PR. Routine integration requires independent review, required approvals, passing checks and a guarded merge. Codex cannot approve its own work or integrate its delegation. Use synthetic fixtures and keep private data and secrets outside Git.

The 500,000+ company registry is a scale target, not a count of DevOps employers or live jobs. Coverage is measured rather than guaranteed.


## Local startup

Use Docker Compose v2 with Linux containers. Copy `.env.example` to `.env` and set
`POSTGRES_PASSWORD` to a new random local value (for example 32 random hex bytes).
Keep the same credentials when reusing the database volume. Shell variables override .env.

```sh
docker compose up --build --wait api
curl -fsS http://127.0.0.1:8000/health
```

Expect HTTP 200 and `{"status":"ok"}`. PostgreSQL stays on the Compose network.
The migration container exits successfully before the API starts. Health reports
process liveness only. Stop with `docker compose down` to retain local data.

## Verification

```sh
docker compose build checks
docker compose run --rm checks ruff check backend migrations tests
docker compose run --rm checks ruff format --check backend migrations tests
docker compose run --rm checks
docker compose run --rm migrate alembic current --check-heads
```

See [backend](backend/README.md) for native development and [infrastructure](infrastructure/README.md) for rollback.

See [PostgreSQL schema and rollback](docs/SCHEMA.md) for revision 0003 and its integration suite.

See [SIRENE importer](docs/SIRENE.md) for the local Parquet command and synthetic tests.
The [merge-triggered development proposal](docs/MERGE_TRIGGER.md) is inactive.
