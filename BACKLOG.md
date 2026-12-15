# Prioritized backlog

GitHub Issues are the execution queue; keep this document aligned with them. The [execution plan](docs/engineering/EXECUTION_PLAN.md) proposes early discovery and V1 → V2 sequencing; reconcile priority/dependencies through reviewed issue changes before expanding scope. P0 = immediate, P1 = next, P2 = later.

| Key | Priority | Task | Dependencies | Acceptance |
|---|---|---|---|---|
| CO-001 | P0 | Bootstrap Python/FastAPI, Compose/Postgres, migrations, pytest and CI | None | Health endpoint and reproducible local tests |
| CO-002 | P0 | Define normalized data model and fixtures | CO-001 | Constraints, provenance, migrations and rollback tests |
| CO-003 | P0 | Build SIRENE bulk importer using DuckDB | CO-002 | Repeat imports are idempotent; schema/version checks; no full data committed |
| CO-004 | P0 | Build first public ATS connector | CO-002 | Fixture pagination, retry, dedup, timestamps and documented policy |
| CO-005 | P1 | Gmail alert ingestion | CO-002 | Label filtering, minimal scopes, synthetic email tests, checkpointing |
| CO-006 | P1 | TheirStack/Adzuna adapters | CO-004 | Quota-aware disabled-by-default connectors, mocked API tests |
| CO-007 | P1 | Employer linking and direct-employer classification | CO-003,004 | Evidence, confidence, unknown class, evaluation sample |
| CO-008 | P1 | Skills extraction and match scoring | CO-004 | Explained scores, required vs optional skills, tests |
| CO-009 | P1 | Montpellier search and digest | CO-007,008 | Filters, freshness, original links and no duplicate notifications |
| CO-010 | P2 | Adaptive scheduling and scale benchmark | CO-003,004 | 500k synthetic test, queue/rate/cost metrics |
| CO-011 | P2 | Career URL discovery and hiring signals | CO-003 | Verified domains, permitted sources, budget caps |
| CO-012 | P2 | Recruitment CRM and CV experiments | CO-009 | Reviewable drafts, manual approval, funnel metrics |
| CO-013 | P2 | Interview, negotiation and portfolio | CO-012 | Consented input, sanitized case studies |
| CO-014 | P2 | Production deployment and security | M3 | Owner approval, backups, auth, observability and restore drill |
| CO-015 | Documentation | Engineering handbook and persistent development goal (#18) | None | Reviewed architecture, Git/bug workflow, CI, migration and recovery documents |
| CO-016 | Documentation | Presentation (#22) | CO-015 | Original binary verification pending after #23 |
| CO-017 | Governance | Routine integration and reporting (#25) | #24 | Independent adoption, guarded routine integration and verified dashboard events |
| [CO-018](https://github.com/mohamedalighouma/careerops-ai/issues/31) | P1 | [Job acquisition architecture](docs/engineering/JOB_ACQUISITION_ENGINE.md) and replayable history | CO-004, verified CO-011 sources, integrated CO-010 leases | 5,000 distinct committed observations in each of 3 hours, 500k companies, 10k boards, 5M historical vacancies, reconciled Parquet replay |
| [CO-019](https://github.com/mohamedalighouma/careerops-ai/issues/33) | P1 | [Salary and TJM intelligence](docs/engineering/MACHINE_LEARNING.md) | CO-004 fixtures, CO-007/008 evidence for ranking | Separate advertised and estimated amounts, validate FR/EN parsing, show comparable counts and abstain on sparse data |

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
