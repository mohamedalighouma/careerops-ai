# Architecture (proposed)

## Data flow
```mermaid
flowchart TD
  S[SIRENE bulk Parquet] --> D[DuckDB import]
  A[Authorized job APIs and ATS] --> I[Ingestion adapters]
  G[Gmail alerts] --> I
  W[Permitted career pages] --> I
  D --> P[(PostgreSQL)]
  I --> N[Normalize and validate]
  N --> X[Deduplicate and link employers]
  X --> P
  P --> F[FastAPI and UI]
  P --> M[Matching and analytics]
  M --> R[Reviewable digest and CRM]
  Q[Scheduler and bounded workers] --> I
```

## Initial deployment
Docker Compose: api, postgres, migration and scheduled collector. Use a single application repository with backend modules for adapters, domain, persistence, services and API. Add Redis queue, Scrapy workers, n8n notification orchestration, Metabase and optional frontend only once benchmarks justify them. VPS deployment after approval; Kubernetes/KEDA is a later option, not MVP.

## Data model
companies(id UUID, siren unique nullable, legal_name, normalized_name, naf_code, active, domain, employer_type, evidence, last_seen_at); establishments(siret unique, company_id, city, postal_code, coordinates); sources(id, kind, URL, policy, last_success_at, cursor, priority); jobs(id UUID, company_id nullable, title, description, contract, location, remote_type, salary_min/max/currency, posted_at nullable, first_seen_at, last_seen_at, status, match_score); job_sources(source_id, external_id, job_id, url, content_hash, observed_at, unique(source_id,external_id)); skills and job_skills(required/optional/unknown, evidence); hiring_signals(company_id, kind, evidence_url, observed_at, confidence); contacts, applications, interactions, cv_versions, campaigns, metrics and ingestion_runs. Preserve raw payload references only as licensing and privacy permit. Use nullable unknowns, never invented values.

## Collection and deduplication
Adapters return normalized records, source cursor and errors. Cursor commit occurs only after successful transaction. Stable external IDs and canonical URLs first; normalized title/company/location and text similarity generate candidate clusters, never blindly merge ambiguous jobs. Resolve legal entities by SIREN, verified domain, name/location and manual review. Preserve all source aliases. Close jobs only on explicit closure or repeated successful complete scans with configurable grace; failed scans never imply closure.

## Prioritization
P0 regional active hiring: 15–60 min if allowed. P1 high potential: 6 h. P2 lower priority: weekly. Remaining registry: monthly bulk refresh and signals, not individual daily crawls. Start with a handful of sources, per-provider concurrency/rate limits, conditional requests, exponential backoff, dead-letter handling and daily request/credit budgets. Do not use parallelism to bypass restrictions.

## API and scoring
GET /health, /companies, /jobs, /jobs/{id}, /metrics, /sources; paginated search/filter, authentication before exposure. Explainable matching: skills 40, experience 20, geography/work mode 15, freshness 15, salary/contract 10. Unknown data is flagged rather than invented; direct-employer preference is a separate filter and classification confidence is displayed. Scores are heuristic, not hiring probabilities.

## Observability and reliability
Structured redacted logs, request counts, source lag, errors, 429s, duplicates, queue depth, cost and last successful collection. Database backups with restore drill, schema migrations, least privilege and health checks. Benchmark at 10k/100k/500k synthetic companies and measure CPU, memory, ingest speed and query p95 before claiming capacity.
