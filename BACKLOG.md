# Prioritized backlog

#35 · Review the offline aggregate checkpoint baseline. Retain France-wide navigation, persistent authorized ingestion, employer-held-out temporal evaluation and drift gates as outstanding work.

**V1 requires working Big Data and machine learning.** Follow the [V1 release checklist](https://github.com/mohamedalighouma/careerops-ai/issues/40). V1.5 and V2 may change infrastructure after V1 delivers the features. Preserve separate live access, model validation, spending and deployment gates.

GitHub Issues are the execution queue; keep this document aligned with them. The [execution plan](docs/engineering/EXECUTION_PLAN.md) proposes early discovery and V1 → V2 sequencing; reconcile priority/dependencies through reviewed issue changes before expanding scope. P0 = immediate, P1 = next, P2 = later.

| Key | Priority | Task | Dependencies | Acceptance |
|---|---|---|---|---|
| CO-001 | P0 | Bootstrap Python/FastAPI, Compose/Postgres, migrations, pytest and CI | None | Health endpoint and reproducible local tests |
| CO-002 | P0 | Define normalized data model and fixtures | CO-001 | Constraints, provenance, migrations and rollback tests |
| CO-003 | P0 | Build SIRENE bulk importer using DuckDB | CO-002 | Repeat imports are idempotent; schema/version checks; no full data committed |
| CO-004 | P0 | Build first public ATS connector | CO-002 | Fixture pagination, retry, dedup, timestamps and documented policy |
| [CO-005](https://github.com/mohamedalighouma/careerops-ai/issues/5) | P0 | Gmail alert ingestion | CO-002 | Label-scoped read-only ingestion, incremental history, digest parsing, recovery and replay tests |
| CO-006 | P0 | Job platforms and feeds including France Travail, TheirStack and Adzuna | CO-004 | Quota-aware disabled-by-default connectors, mocked API tests |
| CO-007 | P1 | Employer linking and direct-employer classification | CO-003,004 | Evidence, confidence, unknown class, evaluation sample |
| CO-008 | P1 | Skills extraction and match scoring | CO-004 | Explained scores, required vs optional skills, tests |
| CO-009 | P1 | Montpellier search and digest | CO-007,008 | Filters, freshness, original links and no duplicate notifications |
| CO-010 | P2 | Adaptive scheduling and scale benchmark | CO-003,004 | 500k synthetic test, queue/rate/cost metrics |
| [V1 #75](https://github.com/mohamedalighouma/careerops-ai/issues/75) | P0 | Smart web scraping engine for French employer career sites | CO-011, CO-010, CO-018 ingestion primitives | Reuse ATS routes, parse JobPosting JSON-LD and static HTML, verify deduplication and partial scans, measure additional unique vacancies per 100 requests and cost |
| CO-011 | P0 | Career URL discovery and hiring signals | CO-003 | Verified domains, permitted sources, budget caps |
| CO-012 | P2 | Recruitment CRM and CV experiments | CO-009 | Reviewable drafts, manual approval, funnel metrics |
| CO-013 | P2 | Interview, negotiation and portfolio | CO-012 | Consented input, sanitized case studies |
| CO-014 | P2 | Production deployment and security | M3 | Owner approval, backups, auth, observability and restore drill |
| CO-015 | Documentation | Engineering handbook and persistent development goal (#18) | None | Reviewed architecture, Git/bug workflow, CI, migration and recovery documents |
| CO-016 | Documentation | Presentation (#22) | CO-015 | Original binary verification pending after #23 |
| CO-017 | Governance | Routine integration and reporting (#25) | #24 | Independent adoption, guarded routine integration and verified dashboard events |
| [CO-018](https://github.com/mohamedalighouma/careerops-ai/issues/31) | P0 | [Job acquisition architecture](docs/engineering/JOB_ACQUISITION_ENGINE.md) and replayable history | CO-004, verified CO-011 sources, integrated CO-010 leases | 5,000 distinct committed observations in each of 3 hours, 500k companies, 10k boards, 5M historical vacancies, reconciled Parquet replay |
| [CO-019](https://github.com/mohamedalighouma/careerops-ai/issues/33) | P1 | [Salary and TJM intelligence](docs/engineering/MACHINE_LEARNING.md) | CO-004 fixtures, CO-007/008 evidence for ranking | Separate advertised and estimated amounts, validate FR/EN parsing, show comparable counts and abstain on sparse data |
| [CO-020](https://github.com/mohamedalighouma/careerops-ai/issues/35) | P1 | Competition per vacancy | CO-018 observations, CO-022 models | Distinguish clicks and submissions, age-matched bands, seven-day forecast and abstention |
| [CO-021](https://github.com/mohamedalighouma/careerops-ai/issues/36) | P1 | Map France and refresh IT projects even without vacancies | CO-011 registry, CO-018 ingestion | Source-linked company, project and technology layers, dated relationship evidence, corrections and stale-data tests |
| [CO-022](https://github.com/mohamedalighouma/careerops-ai/issues/38) | P1 | Local ML training, inference and evaluation | CO-004 fixtures, CO-018 events for integration | Reproducible fitted models, held-out metrics, asynchronous scoring, drift, deletion and rollback |
| [CO-023](https://github.com/mohamedalighouma/careerops-ai/issues/39) | P1 | Skills Radar, employer forecasts and Source Prioritization Engine | CO-008, CO-011, CO-018, CO-021 and CO-022 | Skill gaps, salary associations, 30/60/90/180-day posting forecasts and source yield evaluation |
| [CO-024](https://github.com/mohamedalighouma/careerops-ai/issues/40) | P1 | V1 release evidence | Linked implementation slices and CO-014 checks | Reproducible full-scale and ML demonstrations on reviewed main |

## V1 acquisition priorities

**P0 — maximize new, active DevOps vacancies from authorized internet sources at the lowest incremental cost.** Finish the current change, then reuse existing adapters. Take Gmail [#5](https://github.com/mohamedalighouma/careerops-ai/issues/5) next with a synthetic digest. Pair it with one verified Montpellier employer and deliver results through deduplication [#7](https://github.com/mohamedalighouma/careerops-ai/issues/7) to Job Radar [#9](https://github.com/mohamedalighouma/careerops-ai/issues/9). Expand across France according to measured yield. Keep V1 lake, ML and release requirements in [#40](https://github.com/mohamedalighouma/careerops-ai/issues/40).

| Queue | Candidates to evaluate | First action |
| --- | --- | --- |
| P0 · Employer discovery [#11](https://github.com/mohamedalighouma/careerops-ai/issues/11) | INSEE / SIRENE, official employer career pages, sitemaps and JobPosting JSON-LD | Verify the domain, employer and applicable reuse terms. |
| P0 · ATS [#11](https://github.com/mohamedalighouma/careerops-ai/issues/11) | Lever, Greenhouse, Ashby, Recruitee, SmartRecruiters, Workday, SAP SuccessFactors, Oracle Taleo | Reuse the five existing fixture integrations first. Confirm access separately for each employer. |
| P0 · Feeds [#6](https://github.com/mohamedalighouma/careerops-ai/issues/6) | France Travail, Adzuna, TheirStack | Check official routes, access, quotas and cost. Prefer zero additional spend. |
| P0 · Platform evaluation [#6](https://github.com/mohamedalighouma/careerops-ai/issues/6) | LinkedIn Jobs, Indeed, HelloWork, Apec, Free-Work, Welcome to the Jungle, LesJeudis, ChooseYourBoss, Malt | Check availability and permitted feeds. Use authorized alerts where appropriate. |
| P0 · Gmail [#5](https://github.com/mohamedalighouma/careerops-ai/issues/5) | Job alerts from the platforms above, France Travail, opted-in recruiters and ESNs | Parse synthetic digests first. Require separate mailbox authorization and enforce label filtering. |
| P0 · Syndicated feeds [#6](https://github.com/mohamedalighouma/careerops-ai/issues/6) | RSS/Atom, Personio XML, We Work Remotely DevOps RSS, Emploi Territorial RSS | Reuse parsers. Verify rights, attribution, freshness and France eligibility. |
| P0 · Remote and public jobs [#6](https://github.com/mohamedalighouma/careerops-ai/issues/6) | Remotive public API and Choisir le Service Public CSV | Account for delayed listings and dataset revisions. Separate historic inventory from new jobs. |
| P0 · Discovery [#11](https://github.com/mohamedalighouma/careerops-ai/issues/11) | Recherche d’Entreprises API and permitted search services | Verify employer careers URLs. Search hits alone add no vacancies. |
| P1 · Project intelligence [#36](https://github.com/mohamedalighouma/careerops-ai/issues/36) | INSEE / SIRENE, BOAMP, TED Europe, data.gouv.fr, public GitHub projects, engineering blogs, ESN websites and case studies, economic news | Discover employers. Count only evidenced vacancies. |

**Gmail P0 acceptance.** Parse multiple vacancies per digest with no per-message LLM. Process only the agreed label after separate consent. Use bounded initial sync, historyId checkpoints, safe resync and optional push if justified. Test that two new jobs plus an existing ATS mirror add two jobs and replay adds zero. Keep personal mail out of reports.

**V1 Source Prioritization Engine [#39](https://github.com/mohamedalighouma/careerops-ai/issues/39).** Reuse [#10](https://github.com/mohamedalighouma/careerops-ai/issues/10). Rank permitted sources locally using normalized 0–100 inputs. Start with 35% incremental unique vacancies, 20% freshness, 15% DevOps relevance, 15% cost efficiency, 10% reliability and 5% direct-employer share. Treat unknown costs separately from zero. Compare in shadow mode against fixed cadence at equal budgets. Report marginal jobs per 100 requests, spend, lag and missed openings. Protect new sources from starvation. Keep eligibility, cooldowns and quotas mandatory. Preserve the existing scheduler as fallback.

Track access route, terms, retention, cost, status and blockers on the linked issues. Candidates may be unavailable, restricted or paid. Keep those routes disabled and proceed with eligible sources. No new spend, private data access or deployment is authorized here.

For [#31](https://github.com/mohamedalighouma/careerops-ai/issues/31), present named pilot sources, request ceilings and stop conditions before activation. After approval, measure additional unique vacancies per hour, day and 100 requests in comparable windows. Split Montpellier from national totals, distinguish publication from discovery, and separate initial imports, duplicate copies, refreshes, reposts and unknown dates. Report actual costs where known. Keep synthetic capacity, live observations and new vacancies separate. One ad across a board, feed and email adds one vacancy. Replaying all three adds zero.

## Required V1 delivery sequence

Priority orders work within V1. It does not move P2 dependencies outside V1. Resume any active slice first. Use the existing worker and link implementation evidence to [#40](https://github.com/mohamedalighouma/careerops-ai/issues/40).

| Stage | Required implementation and acceptance |
| --- | --- |
| M2 ingestion | [#5](https://github.com/mohamedalighouma/careerops-ai/issues/5), [#6](https://github.com/mohamedalighouma/careerops-ai/issues/6), [#10](https://github.com/mohamedalighouma/careerops-ai/issues/10), [#11](https://github.com/mohamedalighouma/careerops-ai/issues/11), [#31](https://github.com/mohamedalighouma/careerops-ai/issues/31). Verify scoped adapters, revalidation, bounded concurrent workers, adaptive scheduling, backpressure, quota enforcement, idempotent committed counts and recovery. |
| M2–M4 Big Data | [#31](https://github.com/mohamedalighouma/careerops-ai/issues/31). Export policy-limited Bronze, typed Silver and aggregate Gold Parquet from PostgreSQL. Reconcile with DuckDB by watermark. Exercise versioned manifests, compaction, retention, deletion, crash recovery and replay with no duplicate events. |
| M2–M4 ML | [#38](https://github.com/mohamedalighouma/careerops-ai/issues/38) with [#33](https://github.com/mohamedalighouma/careerops-ai/issues/33) first. Train and reload separate CDI salary and freelance TJM models. Compare against cohorts, display uncertainty, private negotiation scenarios and turnover with client, supplier and portage distinctions. |
| M3 search | [#7](https://github.com/mohamedalighouma/careerops-ai/issues/7), [#8](https://github.com/mohamedalighouma/careerops-ai/issues/8), [#9](https://github.com/mohamedalighouma/careerops-ai/issues/9). Test duplicate and republication suggestions, employer classification, bilingual skill extraction, CV evidence, hybrid semantic search, reranking, explainable top ten and digest. |
| M3–M4 market | [#35](https://github.com/mohamedalighouma/careerops-ai/issues/35), [#36](https://github.com/mohamedalighouma/careerops-ai/issues/36), [#39](https://github.com/mohamedalighouma/careerops-ai/issues/39). Show competition, map, skills, hiring signals and source prioritization. Include procurement, funding and engineering evidence without requiring ads. Separate observed, predicted and unknown values. |
| M5–M7 feedback | [#12](https://github.com/mohamedalighouma/careerops-ai/issues/12), [#13](https://github.com/mohamedalighouma/careerops-ai/issues/13). Implement dated funnel experiments, response and interview outcome models, profile gaps and offer comparison. Test censoring and consent. Preserve communication gates. |
| M8 readiness | [#14](https://github.com/mohamedalighouma/careerops-ai/issues/14), [#40](https://github.com/mohamedalighouma/careerops-ai/issues/40). Attach PRs, CI, benchmark commands, model reports, rollback, restore and authorized pilot evidence. Report gaps as open. |

Run the [collection test](docs/engineering/JOB_ACQUISITION_ENGINE.md#acceptance-and-evidence) at 500,000 synthetic companies and 10,000 verified fixture boards. Use 1 million historical vacancies as a checkpoint, then 5 million distinct historical vacancies for V1 acceptance. Require 5,000 distinct committed source/posting pairs in **each** of three consecutive UTC hours. Keep first-ever vacancies separate. Test with ML on, off, slow and unavailable.

For each [ML use case](docs/engineering/MACHINE_LEARNING.md), deliver executable training or a versioned pretrained component as appropriate, held-out evaluation against a baseline, inference, user-visible or shadow integration and rollback. Record coverage, error, uncertainty and failure behavior. Synthetic tests validate operation only. Withhold unsupported predictions and keep outstanding real validation visible. Design documents or mock outputs alone cannot close implementation.

## M2 acquisition handoff

- [ ] CO-011 [#11](https://github.com/mohamedalighouma/careerops-ai/issues/11) — build on #29. Test expiry, disputed associations, revoked policies and the verified-to-enabled funnel.
- [ ] CO-010 [#10](https://github.com/mohamedalighouma/careerops-ai/issues/10) — use merged #30 and verify integrated leases, quotas and contention before dependent work. Report reservation rates separately.
- [ ] CO-018 #31 — connect approved fixture registrations to a bounded offline worker. Test cursor replay, fencing and lifecycle correctness before scaling out.
- [ ] CO-018 #31 — add historical export, replay and deletion tests, then run the sustained capacity gate. Publish reproducible results and separate first-seen vacancy counts.
- [ ] CO-006 [#6](https://github.com/mohamedalighouma/careerops-ai/issues/6) — validate additional disabled feed adapters against the collection contract. Record live pilot readiness separately.

## Machine learning handoff

- [ ] CO-019 #33 — first ML use case. Start with offline salary, supplier TJM and client-budget parsing, matching cohorts and a private comparison card. Keep unknown terms explicit.
- [ ] CO-007/008/009 — employer and skill evidence, bilingual search, explainable ranking, salary filters and a ten-result evaluation.
- [ ] CO-019 #33 — compare quantile estimates to cohort medians on later unseen records. Publish errors and interval coverage separately for CDI and TJM. Preserve CO-018 throughput with inference disabled or degraded.
- [ ] CO-012/013 — collect consented feedback and evaluate skill gaps and outcomes without automatic outreach.

Use [#26](https://github.com/mohamedalighouma/careerops-ai/issues/26) for current evidence. Keep one active implementation PR and one development worker. Check ownership before resuming. No live pilot, deployment or spending is enabled by this plan.

## Post-V1 delivery

**After V1 only.** Keep V1.5 and V2 blocked until all V1 requirements, including [#40](https://github.com/mohamedalighouma/careerops-ai/issues/40), the authorized regional pilot and recovery checks, have reviewed evidence on main. Record the entry decision in [#59](https://github.com/mohamedalighouma/careerops-ai/issues/59). A closed issue alone cannot unblock migration.

Follow the [V2 architecture](docs/engineering/ARCHITECTURE_V2.md) and [migration runbook](docs/engineering/MIGRATION_V2.md). Use one implementation owner, one active implementation PR and sequential, independently reviewed changes. Keep the current V1 worker on V1. Do not start a parallel V2 branch or deploy infrastructure from this plan.

| Key | Work | Prerequisite | Acceptance evidence |
| --- | --- | --- | --- |
| V2-00 [#59](https://github.com/mohamedalighouma/careerops-ai/issues/59) | Track migration and release | V1 evidence review | Record entry first. Close the tracker only after V2 verification. |
| V2-01 [#60](https://github.com/mohamedalighouma/careerops-ai/issues/60) | V1.5 H1 · Extract ATS and feed workers behind V1 contracts | Full V1 gate including [#40](https://github.com/mohamedalighouma/careerops-ai/issues/40) | Prove replay safety, cursor continuity, provider isolation and no duplicate scans on recorded inputs. Compare lag, costs and failure behavior with V1. Exercise a fenced rollback. |
| V2-02 [#61](https://github.com/mohamedalighouma/careerops-ai/issues/61) | V1.5 H2–H4 · Isolate discovery, AI gateway and scheduler | [#60](https://github.com/mohamedalighouma/careerops-ai/issues/60) | Demonstrate revocation, expired leases, cancellation, model outage, bounded retries and deterministic quota enforcement. Record a decision for each candidate and prove single ownership. |
| V2-03 [#62](https://github.com/mohamedalighouma/careerops-ai/issues/62) | V2.1 · Introduce RabbitMQ and migrate business services | [#61](https://github.com/mohamedalighouma/careerops-ai/issues/61) | Exercise publisher crash, redelivery, stale versions, consumer restart and poison messages. Prove no duplicate applications or alerts, no cross-domain writes and parity with V1 behavior. |
| V2-04 [#63](https://github.com/mohamedalighouma/careerops-ai/issues/63) | V2.2 · Migrate owned data, lake, search and project intelligence | [#62](https://github.com/mohamedalighouma/careerops-ai/issues/62) | Compare identities, counts, checksums and watermarks. Rebuild projections, propagate deletions, reverse a failed cutover and verify company/project geographies with zero job listings. |
| V2-05 [#64](https://github.com/mohamedalighouma/careerops-ai/issues/64) | V2.2 · Operationalize ML training, inference and rollback | [#63](https://github.com/mohamedalighouma/careerops-ai/issues/63) | Demonstrate inference failure isolation, budget exhaustion, reproducibility, rollback, private data withdrawal and safe abstention. Preserve each V1 use case and its measured baseline. |
| V2-06 [#65](https://github.com/mohamedalighouma/careerops-ai/issues/65) | V2.3 · Deliver RKE2, Helm and reviewed GitOps configuration | [#64](https://github.com/mohamedalighouma/careerops-ai/issues/64) | Render and validate charts offline. In an authorized disposable cluster prove installation, upgrade, identity isolation, least privilege and recovery. No secrets in manifests or automatic production promotion. |
| V2-07 [#66](https://github.com/mohamedalighouma/careerops-ai/issues/66) | V2.4 · Validate autoscaling, observability and resilience | [#65](https://github.com/mohamedalighouma/careerops-ai/issues/65) | Run queue saturation, broker restart, database recovery, exporter lag, model outage and rollback drills. Measure recovery, freshness, cost, backlog and missed work. No scaling past policy limits. |
| V2-08 [#67](https://github.com/mohamedalighouma/careerops-ai/issues/67) | V2.5 · Benchmark scale and certify migration parity | [#66](https://github.com/mohamedalighouma/careerops-ai/issues/66) | Publish per-hour deduplicated observations, new vacancies, active boards, failures, resource and cost evidence. Report shortfalls, verify all V1 journeys and document residual risks and recovery before release. |

For every split, record measured justification, contract versions, one writer, tests, cutover, rollback and operating cost. If an extraction adds no value, link the reviewed decision to retain that module. Keep proposed capacity targets separate from achieved results. Production, live sources and paid services remain separately gated.
