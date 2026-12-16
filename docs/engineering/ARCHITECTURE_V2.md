# CareerOps AI V2 architecture

Target design · 16 December 2026 · [Migration tracker](https://github.com/mohamedalighouma/careerops-ai/issues/59) · [Codex backlog](../../BACKLOG.md#post-v1-delivery) · [Cutover runbook](MIGRATION_V2.md)

**Start V1.5 and V2 implementation only after V1 is complete.** Verify reviewed main against the [master goal](MASTER_GOAL.md), [V1 checklist](https://github.com/mohamedalighouma/careerops-ai/issues/40), authorized regional pilot, restore tests and release evidence. Record the decision on the tracker. Leave unresolved V1 requirements in V1. Issue closure, synthetic throughput or a design PR alone cannot satisfy this gate.

The design preserves [V1 behavior](ARCHITECTURE_V1.md), [job acquisition](JOB_ACQUISITION_ENGINE.md) and [machine learning](MACHINE_LEARNING.md). V1 already owns functional delivery of the lake, ML, map and user workflows. V2 changes how they scale, deploy and recover. No cluster, external data collection, paid model or production deployment is activated by this plan.

| Concern | V1 | V2 target |
| --- | --- | --- |
| Runtime | Modular backend, workers and Compose | Independently deployable services on RKE2 |
| Delivery | PostgreSQL tasks and outbox | RabbitMQ behind the same versioned contracts |
| Persistence | Module ownership in PostgreSQL | Private schemas or databases and roles per owner |
| Analytics | Local Parquet and DuckDB | Partitioned object storage, parallel processing and rebuildable views |
| ML | In-process or local asynchronous inference | Isolated gateway, versioned training and serving |
| Operations | Configured concurrency and CI | Helm, Argo CD, autoscaling and distributed tracing |

## Runtime and trust boundaries

```mermaid
flowchart TD
    UI["Web and mobile clients"] --> G["APISIX"]
    G --> K["Keycloak identity"]
    G --> API["Search, profile and career APIs"]
    API --> V[("Read models")]
    API --> C["Domain owners"]
    C --> DB[("Owner-specific PostgreSQL")]
    C <-->|"Versioned events"| MQ["RabbitMQ"]
    MQ --> W["Collection and discovery workers"]
    W --> S["Authorized providers"]
    W -->|"Validated scan results"| MQ
    MQ --> P["Projection and export workers"]
    P --> V
    P --> L[("Parquet lake")]
    L --> T["Training jobs"]
    T --> R["Reviewed model registry"]
    R --> A["AI gateway and serving"]
    MQ <--> A
```

Authenticate interactive users with Keycloak via OIDC. APISIX checks tokens, routes and rate limits. Each service also verifies authorization, audience and data scope. Use authenticated internal calls for immediate decisions and durable events for downstream work. Keep CVs, messages and profile data out of shared market events, telemetry and public indexes. The development control plane stays separate from the product.

## Service ownership

These 15 boundaries are candidates. Keep related modules together until isolation, scaling, ownership or deployment needs justify a split. Record that decision per domain.

| ID | Owner | Authoritative responsibility |
| --- | --- | --- |
| MS01 | Company Radar | SIREN, SIRET, entity links, employer type, evidence and disputes |
| MS02 | Company Discovery | Domains, career endpoints, source permissions, verification and revocation |
| MS03 | ATS Collector | Lever, Greenhouse, Ashby and other permitted boards, pagination and scan records |
| MS04 | External Feed Collector | Authorized job feeds, government datasets, public project evidence and cursors |
| MS05 | Job Intelligence | Canonical vacancies, source aliases, versions, deduplication, closures and reopenings |
| MS06 | Market Analytics | Project relationships, market and skills trends, salary, TJM and competition estimates |
| MS07 | Profile and Positioning | Private verified experience, skills, credentials, preferences and CV versions |
| MS08 | Matching | Bilingual retrieval, reranking, explanations, missing evidence and user corrections |
| MS09 | Acquisition and Prospecting | Target employers, discovery lists and reviewable application drafts |
| MS10 | Recruitment CRM | Application state, follow-ups, interviewer references and outcomes |
| MS11 | Interview and Conversion | Consented interview evidence, practice, offer comparisons and negotiation |
| MS12 | Performance Intelligence | Funnel cohorts, response experiments, outcome windows and uncertainty |
| MS13 | Notification | Preferences, digest delivery, idempotency keys and delivery receipts |
| MS14 | Scheduler | Due times, lease fencing, fairness, provider budgets, cooldowns and backpressure |
| MS15 | AI Gateway | Structured inference, model routing, usage receipts, timeouts and cost limits |

Only the owner writes its data. A single physical PostgreSQL instance may initially host isolated schemas and roles. Use APIs and minimal events for references. Each consumer maintains its own rebuildable view. MS05 owns the final lifecycle decision even when multiple collectors report the same vacancy. External actions require the existing consent and approval controls.

## Collection and event delivery

```mermaid
flowchart TD
    R["Verified sources and policies"] --> S["Scheduler and budget reservations"]
    S --> Q["RabbitMQ work queues"]
    Q --> A["ATS workers"]
    Q --> F["External feed workers"]
    Q --> D["Discovery and permitted website workers"]
    A --> V["Validate and stage by source and run"]
    F --> V
    D --> E["Company and project evidence"]
    V --> J["Job Intelligence transaction"]
    V --> X["Incomplete scan or quarantine"]
    J --> O["Transactional outbox"]
    O --> P["Search, enrichment and market consumers"]
    X --> S
```

Start with Python and asynchronous HTTPX for provider APIs. Evaluate Scrapy for permitted HTML and Playwright only where approved rendering is necessary. Separate queue classes by workload and provider risk. Use weighted scheduling with aging, bounded per-host concurrency, explicit credit reservations, retry budgets and Retry-After. Recheck policy and lease tokens before collection and commit. Reject stale or incomplete scans as evidence of absence. Incremental feeds cannot prove closure.

Write state and an outbox record together. Publish to durable RabbitMQ queues with publisher confirms. Use at-least-once delivery, manual acknowledgements after local commit, a unique inbox key per consumer and event, aggregate versions and stale-event handling. Apply bounded exponential backoff with jitter, then dead-letter with a sanitized reason. Replay only after verification and reconciliation. External effects require provider idempotency or a receipt check before retry. Never rely on global ordering.

Each envelope carries event ID, event type, schema version, aggregate ID and version, UTC timestamp, correlation and causation IDs, and a minimal validated payload. Test backward compatibility before rollout. The v1 suffix denotes the event schema version.

| Event family | Producer → consumers |
| --- | --- |
| company.discovered.v1, company.updated.v1 | Radar → discovery |
| career_source.verified.v1 | Discovery → scheduler |
| collection.requested.v1 | Scheduler → authorized collector |
| collection.completed.v1, collection.failed.v1 | Collectors → scheduler and health monitoring |
| job.discovered.v1, job.updated.v1, job.closed.v1 | Job Intelligence → search, matching and market |
| job.enriched.v1, opportunity.matched.v1 | Job Intelligence → matching → authorized digest |
| project.discovered.v1, hiring.forecasted.v1 | Market → map and targeting |
| salary.predicted.v1, competition.estimated.v1 | Market → ranking and analytics |
| application.created.v1, interview.scheduled.v1 | CRM → private workflow consumers |
| model.drift.detected.v1 | Model monitoring → evaluation queue |

The final four rows are proposed additions. Publish opaque references for sensitive results. A matching event cannot authorize sending an application.

## Big Data, search and the France map

```mermaid
flowchart TD
    C["Committed permitted evidence"] --> B[("Bronze metadata and references")]
    B --> V["Validate, normalize and resolve identities"]
    V --> S[("Silver typed records and versions")]
    S --> A["Aggregate by cohort, time and region"]
    A --> G[("Gold market indicators")]
    S --> M["Map and search projections"]
    G --> M
    G --> T["Versioned training datasets"]
```

Use S3-compatible storage such as MinIO for permitted Parquet batches. Partition by date and provider. Use DuckDB and Polars for bounded processing. Publish checksummed immutable manifests, advance durable watermarks only after reconciliation and compact small files. Propagate deletions and revocations to projections, caches, descendants and restored batches. Quarantine recovered data until permissions and deadlines are rechecked.

| Candidate | Adoption test |
| --- | --- |
| PostgreSQL full-text and PostGIS | Start with indexed active vacancies, municipality centroids and distance filters |
| pgvector | Compare filtered recall and latency against exact vector retrieval |
| OpenSearch | Introduce only for measured search bottlenecks and prove rebuildability |
| Redis | Cache only reconstructible data with bounded TTL and explicit invalidation |
| ClickHouse | Compare aggregate query speed, maintenance and cost with DuckDB |
| Neo4j | Compare evidence traversal with relational joins before adopting |

Discover IT projects even with zero job listings. Link permitted SIRENE and BODACC signals to BOAMP, TED, DECP, funding records, engineering publications and named partner studies. Preserve buyer, supplier, project, lot, technology and contract as separate entities. Store source link, time, confidence, geography type, validity and correction history per assertion. Reconcile syndicated records and amendments. Separate headquarters, advertised location, project site and remote eligibility. Keep unknown sites unpinned and map overseas areas explicitly.

Support company, sector, technology, geography, work arrangement and date filters. Show project phase, skills demand, stated and estimated pay, competition and forecasts with sample sizes and freshness. A tender does not establish a deployment. Never infer a confidential client or claim hiring from a contract alone.

## ML and MLOps

```mermaid
flowchart TD
    D["Versioned permitted datasets"] --> F["Quality and feature checks"]
    F --> T["Reproducible training jobs"]
    T --> E["Temporal and unseen-employer evaluation"]
    E --> R["Registry and reviewed promotion"]
    R --> I["Inference behind AI gateway"]
    I --> U["Rankings, insights and explanations"]
    I --> M["Latency, cost, quality and drift"]
    M -->|"Trigger evaluation only"| E
```

| Use case | Candidate technique | Required evidence |
| --- | --- | --- |
| CDI salary and supplier TJM | Separate quantile models, LightGBM or CatBoost | Held-out errors in EUR/year and EUR/day, bias, interval coverage and disclosure |
| Competition | Ordinal classification by age-matched cohort | Calibration and false-low rate using completed submissions, clicks separate |
| Skill extraction and employer type | Multilingual NLP, aliases and logistic regression | Requirement span F1, per-class precision and abstention |
| CV matching and recommendations | Sentence Transformers, text search and learning to rank | Recall@50, nDCG@10, regional relevance and explanations |
| Reposts and anomalies | Embedding similarity, deterministic IDs and Isolation Forest | False merges, reversible review and anomaly precision |
| Hiring and response forecasts | Time-aware classifiers or survival analysis | 30/60/90/180-day posting horizons, censored outcomes and baseline comparison |

Migrate validated V1 components first. Pin data and model revisions, group duplicate families and exclude future information from training. Separate private outcomes from market training. Prefer Kubernetes Jobs, FastAPI serving and versioned manifests initially. Evaluate Argo Workflows, MLflow tracking and registry, KServe, Evidently and SHAP when operationally justified. Measure multilingual quality and cost against V1.

Use asynchronous enrichment. Recompute changed inputs only. Validate structured responses, cap budgets, isolate credentials, set deadlines and fall back to deterministic results or abstention. Compare shadow results before promotion and retain a tested rollback. Drift can request evaluation. Promotion requires review. Verify source withdrawal and model retirement procedures.

## Kubernetes and security

Proposed RKE2 layout. Namespaces separate workload policies. They do not establish trust by themselves.

| Namespace | Workloads | Operational boundary |
| --- | --- | --- |
| careerops-edge | APISIX, Keycloak, frontend | TLS ingress and authenticated routing |
| careerops-core | Business APIs, CRM, matching | Private APIs and owner-specific service accounts |
| careerops-collection | Scheduler, collectors and discovery | Approved egress, concurrency and quota limits |
| careerops-data | PostgreSQL, RabbitMQ, optional cache and storage | Persistent volumes, restricted clients and backups |
| careerops-analytics | Batch transforms, search and map views | Bounded jobs, read-only authorized datasets |
| careerops-ml | Gateway, training and serving | Private model endpoints and separate compute budgets |
| observability | Prometheus, Grafana, Loki, Tempo, OpenTelemetry and Alertmanager | Redacted metrics, logs, traces and alerts |
| platform | Argo CD, External Secrets Operator, cert-manager and KEDA | Restricted controller identities and audited changes |

Start with default-deny NetworkPolicies and explicit DNS, service and provider routes. Use least-privilege RBAC, TLS, per-service secrets, rotation, unprivileged containers and separate database roles. Keep raw credentials out of Git, logs and images. Test denial paths. Consider Kyverno and optional Istio only for demonstrated policy or mTLS requirements.

### CI and GitOps

```mermaid
flowchart TD
    P["Reviewed application change"] --> C["GitHub Actions"]
    C --> T["Unit, integration and contract tests"]
    C --> S["Dependency, image and code scans"]
    T --> B["Approved image build and verification"]
    S --> B
    B --> G["GHCR immutable digest"]
    G --> R["Reviewed GitOps change"]
    R --> A["Argo CD and Helm"]
    A --> K["Authorized RKE2 environment"]
    K --> V["Smoke, telemetry and rollback checks"]
```

Build once and promote the same digest. Scan build candidates before promotion. Evaluate Trivy, CodeQL and Renovate. Keep environment values and secret references in a reviewed GitOps location. Use Terraform and Ansible where repeatable provisioning warrants them. Validate chart rendering, schema compatibility and disposable cluster recovery. Use expand/contract migrations. Consider Argo Rollouts for progressive release. Separate development CI from deployment permissions. An application merge cannot authorize production.

### Scaling and operating signals

Use requests, limits, startup/readiness/liveness probes, graceful consumer draining and termination budgets. Route stateless APIs through HPA. Use KEDA for eligible queue depth and oldest pending age on worker deployments. Give each workload a single autoscaling owner. Cap replicas by provider capacity, connection pools, memory and cost. Pause new claims under database pressure, stale exports or failures. Test cooldown, lease expiry and recovery after node loss.

Monitor request latency, errors, retries, provider throttling, dead letters, queue age, database saturation, storage, exporter checkpoints, CPU, memory, model latency and inference failures. Trace by correlation ID without personal data. Track first-seen jobs, distinct observations, duplicate rate, coverage, relevant opportunities, time to discover changes, model performance and cost per 1,000 observations. Define alerts and rollback thresholds against measured V1 baselines before enabling traffic.

## Capacity and cost plan

These V2 numbers are proposed benchmark objectives. They do not imply authorized source availability, live coverage or hardware guarantees.

| Metric | V1 acceptance or test reference | V2 experiment |
| --- | ---: | ---: |
| Distinct successful source/listing pairs per hour | 5,000 | 100,000 |
| Company identities | 500,000 | 2 million |
| Registered sources | 10,000 | 50,000 |
| Historical canonical vacancies | 5 million | 50 million |
| Worker concurrency | 1–8 per fixture dispatch | 2–100 replicas subject to measured caps |

At 100,000 observations/hour the mean rate is 27.8 per second. With 20 usable distinct listings per complete scan, budget at least 5,000 successful scans/hour before overlap and failures. Model requests separately from scans using measured pages, detail calls, retries and discovery. If permitted yield is insufficient, report the gap. Do not inflate counts by polling unchanged IDs repeatedly in the same hour.

Repeat the V1 test first. Increase load in stages, maintain each target over three consecutive full UTC hours and publish every hour separately. Report active versus registered boards, workload distribution, new versus repeated jobs, percentiles, overdue work, credit consumption, compute, peak disk and recovery. Inject outages, replay and model failure. Separate synthetic, shadow and authorized live evidence. Document measured limits and owner decisions for unmet targets.

Estimate monthly cost from node hours, storage, backup retention, transfer, API credits, model usage and monitoring. Measure bytes per listing and historical version, index and replica overhead, export staging and backup headroom. Local deployments also incur hardware and electricity costs. Record prices, date, assumptions and a hard budget before paid activation. Disable paid integrations by default.

### Optional three-VM home lab

| Role | Reduced profile | Larger profile |
| --- | --- | --- |
| RKE2 server and platform | 2 vCPU / 4 GB | 4 vCPU / 8 GB |
| Applications and collection | 4 vCPU / 8 GB | 6 vCPU / 16 GB |
| Data and CPU-based ML | 4 vCPU / 12 GB | 8 vCPU / 24 GB |
| Guest totals | 10 vCPU / 24 GB | 18 vCPU / 48 GB |
| Illustrative physical host | 6–8 cores, 32 GB, 1 TB NVMe | 8–12 cores, 64 GB, 2 TB NVMe |

Reserve host memory and measure vCPU contention. Reduce telemetry, optional indexes and training concurrency on smaller machines. Three guests sharing one host have one physical failure domain. Validate hardware separately before purchase. Neither profile is a production sizing claim.

## Delivery and recovery

Follow the [ordered tickets](../../BACKLOG.md#post-v1-delivery) and [per-domain runbook](MIGRATION_V2.md#per-domain-runbook). Use short-lived branches from main. First capture parity tests and recovery objectives. Move one domain behind a stable port, backfill from a snapshot, catch up using watermarks, shadow without external effects and reconcile identity, content and freshness. Fence the original writer, drain pending work, verify the last watermark and switch routing to one authoritative writer.

Before new writes, revert routing only after reconciling outstanding work. After ownership moves, freeze and reconcile back or use tested forward recovery. Do not drop legacy data until the compatibility window and required approvals are complete. Each release needs reproducible tests, an architecture decision, the data owner, security and cost evidence, migration receipts and a tested recovery path. Preserve the existing repository review and approval rules.
