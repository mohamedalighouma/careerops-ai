# CareerOps AI — Project & Engineering Documentation

> Historical presentation. Its governance statements describe the original snapshot. Consult [AGENTS.md](../../AGENTS.md) on trusted main for the current integration policy.

**English presentation · 28 slides · historical snapshot: 15 December 2026**

This is a GitHub-readable adaptation of the original PowerPoint, retaining the slide sequence, content, status and planning caveats. Layouts and diagrams have been adapted to Markdown; this is not the original binary PowerPoint. Current implementation evidence remains in GitHub Issues, PRs and CI, not this dated snapshot.

---

## 01 · CareerOps AI

**Data-driven career intelligence and acquisition platform**

V1 modular monolith → V1.5 hybrid → V2 microservices.

| Discover | Position | Convert |
| --- | --- | --- |
| Verified employers & jobs | Evidence-backed career strategy | Recruitment funnel optimization |

Mohamed Ali Ghouma · Project owner · 15 December 2026.

---

## 02 · A career acquisition system, not another job board

The objective is a suitable employment contract, supported by verifiable data and measurable improvement.

| Problem | Solution | Outcome |
| --- | --- | --- |
| Fragmented job sources, duplicate listings, hidden employers and time-consuming manual search | Unified company and vacancy registry, explainable matching, personalized positioning and recruitment workflow | More qualified opportunities, faster discovery and feedback from applications to interviews and offers |

Initial focus: direct-employer DevOps/Kubernetes CDI in Montpellier + 30 km; then Occitanie and France. External messages and applications require authorized approval.

Reference: [Vision](../../VISION.md), [Master goal](../engineering/MASTER_GOAL.md).

---

## 03 · Five connected intelligence domains

| Domain | Capabilities |
| --- | --- |
| Market | Company Radar, ATS, Skills Radar, market trends |
| Positioning | Verified profile, CV variants, portfolio, LinkedIn |
| Acquisition | Matching, targeting, prospecting drafts, CRM |
| Conversion | Interview preparation, objections, negotiation, offers |
| Performance | Funnel metrics, experiments, recommendations |

One business lifecycle inside a single backend initially. Collect → understand → position → approach → convert → measure → improve.

Reference: [V1 architecture](../engineering/ARCHITECTURE_V1.md), [Vision](../../VISION.md).

---

## 04 · Product value is measurable

| KPI | Definition / evidence | Why it matters |
| --- | --- | --- |
| Relevant unique jobs | Deduplicated verified opportunities per week | Coverage and relevance |
| Discovery lag | Median/p95 from known posting time to ingestion | Speed of visibility |
| Source health | Complete successful scans / attempted scans | Reliability |
| Direct-employer precision | Correct labels / reviewed labeled sample | Trust in targeting |
| Recruitment funnel | Replies, interviews and offers / eligible approaches | Conversion performance |
| Cost per qualified opportunity | Measured spend / unique qualified opportunities | Sustainability |

No live outcome data in the presentation snapshot: these are measurement definitions, not demonstrated results.

Reference: [Vision](../../VISION.md), [Operations](../engineering/OPERATIONS.md).

---

## 05 · V1 system context

A modular monolith with durable background processing and a clear separation between runtime and development control.

```mermaid
flowchart TD
  A[SIRENE registry snapshots] --> M
  B[Employer ATS verified endpoints] --> M
  C[Authorized Gmail and job API feeds] --> M
  D[Permitted career site discovery] --> M
  M[FastAPI and domain modules / workers] --> P[(PostgreSQL: owned tables, task queue and outbox)]
  P --> API[Authenticated API]
  API --> UI[React or Next.js dashboard]
```

Company/discovery, collection/jobs, market/matching and profile/CRM/analytics are modules in one backend codebase; API and workers use separate entry points. AgentOps Bridge is not a runtime dependency.

Reference: [V1 architecture](../engineering/ARCHITECTURE_V1.md).

---

## 06 · V1 deployment and technology stack

| Layer | Proposed technology |
| --- | --- |
| Application | FastAPI, Python, SQLAlchemy, Alembic, Pydantic, HTTPX |
| Data and search | PostgreSQL, DuckDB, PostgreSQL full-text search |
| User experience | React or Next.js, authenticated API, regional dashboard |
| Delivery and observability | Docker Compose, pytest, Ruff, GitHub Actions, OpenTelemetry |

Compose topology: frontend, API, worker, PostgreSQL and one-shot migrations. Defer RabbitMQ, OpenSearch, Redis, Kubernetes and service mesh until justified.

Reference: [V1 architecture](../engineering/ARCHITECTURE_V1.md), [Operations](../engineering/OPERATIONS.md).

---

## 07 · Domain ownership prevents a costly rewrite

| Context | Owns | Interface / outcome |
| --- | --- | --- |
| Companies & discovery | Company identity, domains, evidence | Verify legal entity and career source |
| Collection | Sources, runs, checkpoints, leases | Fetch permitted pages; complete scan |
| Jobs & matching | Canonical jobs, aliases, skills, scores | Normalize, reconcile, rank |
| Profile & positioning | Verified experience, CV variants | Evidence-backed positioning |
| Acquisition & conversion | Contacts, applications, interviews, offers | Manage recruitment lifecycle |
| Analytics & platform | Funnel events, experiments, outbox, audit | Reliable events and performance views |

Module ports, owned tables and versioned contracts make extraction predictable. No direct cross-module writes; cross-domain references use explicit interfaces or projections.

Reference: [V1 architecture](../engineering/ARCHITECTURE_V1.md).

---

## 08 · Company Discovery: the missing link

The company registry is not an ATS directory. Discovery must prove identity before collection.

```mermaid
flowchart LR
  A[Import SIRENE entities and sites] --> B[Verify official domains and identity]
  B --> C[Find permitted career page]
  C --> D[Detect ATS provider and board]
  D --> E[Register policy, quota and endpoint]
```

Trust model: evidence URL, observed time, confidence and conflict handling; ambiguous sources remain unverified. A verified domain alone does not authorize collection; validate provider policy, endpoint ownership and quota.

At the presentation snapshot: synthetic company-domain evidence in PR #21. Career-page and ATS discovery still pending.

Reference: [ATS engine](../engineering/ATS_ENGINE.md), [PR #21](https://github.com/mohamedalighouma/careerops-ai/pull/21).

---

## 09 · Universal ATS collection engine

| Provider | Snapshot status |
| --- | --- |
| Lever | Merged, fixture only |
| Greenhouse | Candidate |
| Ashby | Candidate |
| SmartRecruiters | Candidate |
| Recruitee | Candidate |
| Other providers | Policy review required |

Provider-specific adapters implement a common collection contract: pagination, retries, validation and source health. Normalized observations → source aliases → canonical job records → lifecycle events. No live calls enabled by the existing Lever implementation; each provider requires access-policy validation.

Reference: [ATS engine](../engineering/ATS_ENGINE.md), [Lever](../LEVER.md).

---

## 10 · Reliable vacancy lifecycle and deduplication

Claim (run ID and source lease) → Collect (bounded validated pages) → Stage (stable IDs and observations) → Reconcile (commit complete scan) → Publish (checkpoint and outbox).

Successful complete scan: track new, updated, missing, closed and reopened aliases. Apply a grace period or explicit closure evidence.

Failed or partial scan: record failure. Never advance the complete checkpoint, mark unseen jobs missing or infer closure.

Canonical identity: stable job UUID; unique source + external ID; preserve every source reference. Correctness matters more than raw ingestion volume.

Reference: [ATS engine](../engineering/ATS_ENGINE.md), [PR #20](https://github.com/mohamedalighouma/careerops-ai/pull/20).

---

## 11 · Adaptive scheduling and scale targets

| Collection tier | Indicative interval | Condition |
| --- | --- | --- |
| Montpellier priority | 15–60 minutes | Only when provider limits permit |
| Active regional sources | 1–3 hours | Relevant, verified, active hiring |
| High-potential France | 6 hours | Demand and source reliability |
| Other verified employers | Daily / weekly | Lower priority |
| Dormant / unverified | Weekly / monthly | Revalidation, not constant crawling |

**500k company records**, **1M historical job records**: benchmark targets. **200 regional targets**: initial review goal. Registry size is not the number of sources we should scan every day.

Reference: [ATS engine](../engineering/ATS_ENGINE.md), [Vision](../../VISION.md).

---

## 12 · Market observatory and explainable matching

Market observatory: skill and job-title demand, hiring activity and source coverage, geography and work arrangements, salary/freelance rate distributions, observed trends with sample size and date.

| Initial heuristic | Weight |
| --- | ---: |
| Technical skills | 40% |
| Experience | 20% |
| Geography / work mode | 15% |
| Freshness | 15% |
| Salary / contract | 10% |

Proposed defaults, not hiring probabilities. Unknown data remains explicit.

Reference: [V1 architecture](../engineering/ARCHITECTURE_V1.md), [Vision](../../VISION.md).

---

## 13 · Recruitment workflow and AI assistance

Target qualified employer → Prepare tailored CV and approach → Owner-controlled approval → Track replies and follow-ups → Convert through interviews and offers.

Positioning: use verified experience; compare DevOps, Platform, SRE and CI/CD positioning. Conversion: job-specific technical preparation, objection handling and offer comparison. Performance: comparable-cohort CV experiments and funnel metrics; no invented conclusions.

Combine deterministic processing with selective, evidence-backed AI inference. Validate AI outputs, track budgets, and treat external content as untrusted.

Reference: [Master goal](../engineering/MASTER_GOAL.md), [V1 architecture](../engineering/ARCHITECTURE_V1.md).

---

## 14 · How effectiveness will be demonstrated

Illustrative campaign (synthetic):

| Stage | Example count |
| --- | ---: |
| Qualified approaches | 100 |
| Responses | 25 |
| Interviews | 10 |
| Offers | 2 |

Every rate must have a denominator. Compare relevant cohorts; report dates, coverage and denominators; separate time savings from hiring outcomes; avoid causal claims from small samples. Synthetic numbers demonstrate the metric, not actual performance or a forecast.

Reference: [Vision](../../VISION.md), proposed evaluation model.

---

## 15 · Event-driven foundations before microservices

```mermaid
flowchart LR
  A[Atomic job and outbox write] --> B[Durable claim and fencing]
  B --> C[At-least-once delivery]
  C --> D[Inbox and idempotent consumption]
  D --> E[Retry or dead-letter recovery]
```

Versioned contracts: event ID, type/version, aggregate, occurred_at, correlation and causation IDs, minimal validated payload. RabbitMQ later replaces the delivery transport, not domain meaning. No global ordering or exactly-once assumption. Proposed foundations: implement and test in reviewable increments after current collection scope.

Reference: [V1 architecture](../engineering/ARCHITECTURE_V1.md), [V2 migration](../engineering/MIGRATION_V2.md).

---

## 16 · Git workflow and regression-first delivery

Issue (scope and acceptance) → short-lived feat/fix/migration branch → small commits and tests → PR with CI and independent review → guarded merge and main CI.

Bug in an open PR: reproduce → failing regression → fix same branch → fresh CI and exact-head review. Bug on main or release: dedicated fix/hotfix branch; reviewed correction or safe revert; forward-port releases when needed.

No permanent develop or V2 fork. Codex must never approve or merge its own work; eligible maintainer verifies head/base and all gates.

Reference: [Git workflow](../engineering/GIT_WORKFLOW.md), [Bug management](../engineering/BUG_MANAGEMENT.md).

---

## 17 · Quality, security and operational gates

| Area | Controls |
| --- | --- |
| Verification | Unit, contract and PostgreSQL integration tests; synthetic E2E; build, startup and migration round trip |
| Security | Least privilege, source allowlists, SSRF defense, untrusted-content isolation, redaction and privacy |
| Operations | Bounded retries, budget caps, source health, telemetry, restore drills and emergency stop |

Release gate: exact-head CI, independent review, resolved findings, tested rollback/recovery and authorization. Production, paid services, new credentials and outbound recruitment require separate owner approval.

Reference: [Quality and CI](../engineering/QUALITY_AND_CI.md), [Operations](../engineering/OPERATIONS.md).

---

## 18 · Persistent Codex goal and session recovery

Reconcile issue/SHA/PR/claim → implement authorized small slices → checkpoint Git and RESUME_STATE → pause at limit or genuine blocker → resume via verified supported route.

Durable checkpoint: current issue, branch, head/base, PR, tests, findings, actual execution receipt and next safe action. No parallel worker, no usage-limit bypass, no paid fallback; reconcile unknown prior execution.

Native Goal activation and automatic quota-reset resume were not independently verified at the snapshot.

Reference: [Master goal](../engineering/MASTER_GOAL.md), [Goal recovery](../engineering/GOAL_RECOVERY.md).

---

## 19 · AgentOps Bridge: separate development control plane

```mermaid
flowchart LR
  A[ChatGPT / Habibi: plan and review] --> B[AgentOps: events, claims and state]
  B --> C[Codex: implementation worker]
  C --> D[GitHub and CI: PR, checks and review]
  D --> A
```

Bridge PR #2: **46 tests reported passed**, **one real supervised ChatGPT-authenticated CLI probe**, **draft integration state**, no unattended worker. Still needed: live webhook relay, verified unattended dispatch, eligible approval and quota-reset recovery.

CareerOps must operate normally even if its development orchestrator is unavailable.

Reference: [AgentOps Bridge PR #2](https://github.com/mohamedalighouma/agentops-bridge/pull/2), [CLI receipt](https://github.com/mohamedalighouma/agentops-bridge/blob/9db88b0082935f5593a63c74f05fbc13f0e5d455/docs/cli-receipt.json).

---

## 20 · V1 → V1.5 → V2: controlled architectural evolution

| Phase | Architecture |
| --- | --- |
| V1 modular monolith | One backend, PostgreSQL, domain ports, event outbox, Compose; usable regional pipeline first |
| V1.5 hybrid | Extract collection workers, discovery, AI gateway and scheduler when justified; add durable RabbitMQ messaging |
| V2 microservices | Independent bounded contexts and service-owned databases; Kubernetes, Helm, Argo CD and observability |

No big-bang rewrite, long-lived V2 fork or uncontrolled dual writes. Target technologies are proposals; deployment depends on measured needs, costs and owner approval.

Reference: [V2 migration](../engineering/MIGRATION_V2.md).

---

## 21 · Safe service extraction and data cutover

1. **Baseline & contract:** measure behavior and establish versioned interface.
2. **Extract behind port:** independent image, owned data and recovery.
3. **Migrate & reconcile:** snapshot, incremental catch-up, watermarks and invariants.
4. **Shadow validate:** compare results without duplicate effects.
5. **Fence & switch:** drain old writer; activate one authoritative writer.
6. **Observe & retire:** monitor; reconcile rollback or forward recovery; remove legacy after validation.

Apply the Strangler Fig pattern one bounded context at a time. Never roll back traffic alone after ownership moves; reconcile data or use tested forward recovery.

Reference: [V2 migration](../engineering/MIGRATION_V2.md).

---

## 22 · V2 target deployment architecture

Frontend → APISIX gateway + Keycloak identity.

| Service family | Bounded contexts |
| --- | --- |
| Acquisition | Company, discovery, ATS |
| Intelligence | Jobs, market, matching |
| Career workflows | Profile, CRM, conversion |
| Platform | Scheduler, notifications, AI |

RabbitMQ events, transactional outbox/inbox, service-owned PostgreSQL databases. Kubernetes/RKE2, Helm, Argo CD, HPA/KEDA, observability and NetworkPolicies. Redis, OpenSearch, pgvector, object storage and Istio remain optional until justified.

Reference: [V2 migration](../engineering/MIGRATION_V2.md).

---

## 23 · Verified implementation status (historical snapshot)

At deck creation on 15 December 2026: **5/15 closed issues** (including documentation), **5 merged PRs**, main **fd46bf6**, **passing main CI run 49607826016**.

| Milestone | Evidence | Snapshot status |
| --- | --- | --- |
| CO-001–003 | Foundation, schema, SIRENE importer | Merged |
| CO-015 | Handbook, PR #19 | Merged |
| CO-004 | Lever adapter and lifecycle, PR #20 | Merged, fixtures |
| CO-011 | Domain evidence, PR #21 | Open, CI passed |

Issue count is not total product completion. No authorized live ATS collection or production deployment evidenced. This is intentionally a dated snapshot, not current main.

Reference: [Main CI](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49607826016), [Current progress](../../PROGRESS.md).

---

## 24 · Current development at snapshot: company-domain verification

PR #21, head **244ae38**: **35 unit tests** and **10 PostgreSQL tests** reported; [exact-head CI 49609953646](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49609953646) passed.

Implemented: synthetic evidence, SIREN/name matching, canonical domain checks, conflict/stale evidence handling, migration 0005. Still missing at snapshot: eligible integration approval, career-page discovery, ATS detection, policy registration, source revalidation and live pilot. Independent Codex code review reported no major findings; PR remained open at deck creation.

Reference: [PR #21](https://github.com/mohamedalighouma/careerops-ai/pull/21). Consult the actual PR for its current state.

---

## 25 · Delivery forecast and critical dependencies

Conditional planning ranges from 15 December 2026, not contractual dates.

| Deliverable | Planning window | Exit criterion |
| --- | --- | --- |
| Usable Job Radar MVP | 29 Dec 2026 – 12 Jan 2027 | Authorized source pilot, search and matching |
| Complete V1 | 26 Jan – 9 Mar 2027 | All business domains, security and tests |
| V1.5 hybrid | Feb – Apr 2027 | First independently deployable services |
| V2 microservices | Mar – Jun 2027 | Owned data, tested extraction and cluster readiness |

Critical path: verified sources → live pilot → Job Radar → business domains → extraction. Assumes regular Codex availability, prompt review/approval and authorized source access. Re-estimate after live pilot.

---

## 26 · Immediate execution priorities (at snapshot)

1. Integrate current PR: verify eligible approval and exact-head gates.
2. Complete discovery: career page, ATS detection and source policy registry.
3. Expand collection: additional permitted adapters, adaptive scheduler and lifecycle.
4. Run authorized pilot: measure coverage, completeness, lag and cost.
5. Release regional Job Radar: search, explainable matching, direct links and digest.

In parallel: verify AgentOps dispatch and resume capabilities without creating duplicate developers. Deliver practical job-search value before adding infrastructure complexity.

Reference: [Execution plan](../engineering/EXECUTION_PLAN.md), [PR #21](https://github.com/mohamedalighouma/careerops-ai/pull/21).

---

## 27 · Engineering handbook and evidence

Canonical documentation lives in GitHub; this deck is a dated presentation snapshot.

| Reference | Contents |
| --- | --- |
| [Engineering handbook](../engineering/README.md) | Master goal, architecture, ATS, Git, bugs, CI, migration and recovery |
| [CareerOps repository](https://github.com/mohamedalighouma/careerops-ai) | Source code, issues, roadmap and progress |
| [Merged ATS engine — PR #20](https://github.com/mohamedalighouma/careerops-ai/pull/20) | Fixture-only implementation and regression evidence |
| [Discovery — PR #21](https://github.com/mohamedalighouma/careerops-ai/pull/21) | Domain verification, acceptance and integration |
| [Main CI run](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49607826016) | Passing foundation checks on fd46bf6 |
| [AgentOps Bridge — PR #2](https://github.com/mohamedalighouma/agentops-bridge/pull/2) | Supervised Codex probe; draft implementation |

Private repositories, access required. Snapshot 15 Dec 2026 · main fd46bf6 · active PR head 244ae38.

---

## 28 · Strategic direction

**Deliver value early. Evolve architecture safely.**

A reliable employment intelligence pipeline first. A complete career acquisition platform next. A scalable microservices ecosystem when justified.

Immediate milestone: a real, authorized regional Job Radar pilot.

Mohamed Ali Ghouma · Project owner.
