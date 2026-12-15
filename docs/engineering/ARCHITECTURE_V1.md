# V1 architecture — modular monolith, extraction-ready

Status: target design; existing functionality is the foundation, normalized schema, synthetic SIRENE importer, fixture Lever collector and offline domain and career checks. No full UI, live collector or AI inference is implied.

## Context and runtime

```mermaid
flowchart TD
  S[SIRENE and permitted company signals] --> C[Company and discovery modules]
  C --> R[Verified source registry]
  A[Authorized ATS and job feeds] --> W[Background workers]
  R --> W
  G[Authorized Gmail alerts] --> W
  W --> J[Job intelligence]
  J --> P[(PostgreSQL)]
  C --> P
  P --> E[Durable tasks and outbox]
  E --> W
  W --> M[Market, matching and positioning]
  M --> P
  API[FastAPI] --> P
  UI[React or Next.js] --> API
  API --> B[Acquisition, conversion and analytics modules]
  B --> P
  W --> AI[Central AI provider interface]
  B --> AI
```

A single repository and backend image, with API and worker entry points; frontend, PostgreSQL and one-shot Alembic migration containers. Local Docker Compose first. PostgreSQL full-text search initially; DuckDB for bounded bulk transformation and analytical workloads. Python, FastAPI, SQLAlchemy, Alembic, Pydantic, HTTPX, pytest, Ruff. React or Next.js choice recorded in an ADR. OpenTelemetry-compatible instrumentation; no mandatory Redis, RabbitMQ, OpenSearch or Kubernetes until justified.

## Bounded contexts and ownership

| Context | Owns (proposed logical data) | Public operations / outcomes |
| --- | --- | --- |
| Companies | companies, establishments, company evidence | import, resolve legal identity, classify employer |
| Discovery | verified domains, career endpoints, hiring signals | verify source, detect ATS, revalidate association |
| Collection | source registry, ingestion runs, scan checkpoints, leases, source health | schedule, fetch pages, normalize source observations, complete scan |
| Jobs | canonical jobs, aliases, observations, lifecycle, job skills | upsert, deduplicate, close/reopen, search |
| Market | versioned aggregate observations | skill/title/geographic demand, salary/TJM distributions and coverage |
| Profile/positioning | verified experience, skills, CV variants, portfolio | evidence-backed positioning and drafts |
| Matching | explainable score versions, qualified opportunities | evaluate match, filters, score evidence |
| Prospecting/CRM | contacts, campaigns, applications, interactions, reminders | prepare approach, approve/record contact, track recruitment |
| Conversion | interviews, authorized notes, objections, negotiations, offers | preparation, feedback, offer comparison |
| Analytics | experiments, variant assignments, funnel events, projections | cohort comparisons, conversion rates, recommendations |
| Notifications | digest and delivery receipts | deduplicated internal notifications |
| Platform | outbox, inbox, settings, audit, AI usage | reliable event transport, authorization, budgets |

The current schema uses companies, establishments, sources, jobs, job_sources and ingestion_runs; see [SCHEMA](../SCHEMA.md). Evolve those tables with reviewed Alembic migrations; do not rename or split them gratuitously. A source is owned by collection, while discovery provides verification evidence. Jobs owns canonical identity and aliases. Use module services, not cross-module writes. Cross-module reads should use public queries or explicit projections. Existing cross-domain foreign keys may remain in V1 until migration plans remove coupling safely.

## Package layout

```text
backend/
  app.py
  api/
  modules/
    companies/ discovery/ collection/ jobs/ market/
    profile/ positioning/ matching/ prospecting/ crm/
    interviews/ negotiation/ analytics/ notifications/
  infrastructure/
    database/ events/ ai/ security/ observability/
  workers/
contracts/events/
frontend/
migrations/
tests/
compose.yaml
```

Within a module, separate domain logic, application use cases, ports and infrastructure adapters. The composition root wires implementations; dependencies point toward domain interfaces. Prefer small explicit data transfer objects. Contract tests catch changes before extraction. No circular imports or generic shared business logic. Migrate existing paths incrementally rather than breaking CO-001–003.

## Event persistence

Use a transactional outbox with immutable event_id, type and schema version, aggregate identity/version, occurred_at UTC, correlation_id, causation_id and minimal validated payload. Commit state and event in one transaction. Workers claim due events via short transactions and row locking (e.g. SKIP LOCKED), release locks before remote I/O, use bounded leases/fencing and record attempts. Inbox uniqueness on (consumer, event_id) plus an atomic business transaction prevents repeat side effects; external side effects need provider idempotency and reconciliation. Use at-least-once semantics, bounded backoff/jitter, dead-letter records, stale event handling and replay with audit. No global ordering assumption.

| Event | Producer → consumer |
| --- | --- |
| company.discovered.v1 / company.updated.v1 | companies → discovery |
| career_source.verified.v1 | discovery → collection |
| collection.requested.v1 / collection.completed.v1 / collection.failed.v1 | scheduler/collection → workers, health |
| job.discovered.v1 / job.updated.v1 / job.closed.v1 | jobs → matching, market |
| job.enriched.v1 / opportunity.matched.v1 | jobs/matching → dashboard, notifications |
| application.recorded.v1 / response.received.v1 | CRM → analytics |
| interview.scheduled.v1 / interview.completed.v1 / offer.received.v1 | conversion → analytics |
| experiment.evaluated.v1 | analytics → positioning |

Schema validation and compatibility tests required. Use references rather than CVs, transcripts, secrets or raw external content in events. RabbitMQ later replaces the delivery transport, not domain contracts.

## API and product behavior

Start with authenticated, paginated REST queries for companies, sources, jobs, matches and metrics; health is liveness, readiness reflects required dependencies. Proposed /api/v1 resources include companies, jobs, sources, profiles, opportunities, applications, interviews, experiments and metrics; version changes deliberately. Search filters geography, role, employer type, contract, freshness, remote arrangement and required skills. Heuristic match weights: skills 40, experience 20, geography/work mode 15, freshness 15, salary/contract 10. Unknown data is explicit; score explanations and score versions are persisted. Scores are not hiring probabilities. Direct employer is an evidence-backed classification with unknown option.

The dashboard starts with Job Radar, company/source health and regional digest. Add market observatory (sample/coverage/date), profile evidence and CV variants, CRM and reviewable prospecting, interview/negotiation support and funnel analytics. Experiments compare reasonably comparable cohorts and show denominators/uncertainty; do not infer causation from small biased samples. Salary/TJM unknowns remain unknown.

## AI provider boundary

A shared Python port for structured inference, provider/model/prompt version, input minimization, schema validation, timeout, cancellation, bounded retry, budget reservations, usage receipts and redacted audit. Use deterministic rules for collection, identity, scheduling, calculations and persistence. Model output is untrusted until validated. No invented experience, credentials or market evidence; no unapproved calls, private data or automatic outbound messages. Use mock providers in CI; extract gateway only after V1 proves value.

## Deployment and quality

Compose starts database then migration then API/worker; keep DB private, run unprivileged services, use environment-based secrets, readiness and graceful shutdown. CI uses disposable data. One PostgreSQL instance initially, with ownership enforced by module ports and reviewed schema access; V2 can use separate logical databases/roles. Document indexes and retention; benchmark actual resource usage. See [quality](QUALITY_AND_CI.md), [operations](OPERATIONS.md), [migration](MIGRATION_V2.md).
