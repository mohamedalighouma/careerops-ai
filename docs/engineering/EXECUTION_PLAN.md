# Execution plan — dependency-aware delivery

**V1 requires working Big Data and machine learning.** Follow the [V1 release checklist](https://github.com/mohamedalighouma/careerops-ai/issues/40). V1.5 and V2 may change infrastructure after V1 delivers the features. Preserve separate live access, model validation, spending and deployment gates.

Use the [V1 implementation sequence](../../BACKLOG.md#required-v1-delivery-sequence) alongside the milestones below. CO-018–024 extend M2 through M8.

GitHub Issues are authoritative. This is the owner-selected sequence proposed for reviewed backlog reconciliation. Do not create duplicates, relabel or close existing issues merely because a planning document changes. All statuses require current repository evidence.

## Verified baseline (2026-12-15)

CO-001 #1 → PR #15 merged: foundation and CI.
CO-002 #2 → PR #16 merged: normalized data model and provenance.
CO-003 #3 → PR #17 merged: SIRENE local importer, synthetic verification and freshness correction.
Verified main 44381cff6858c7345773a761ee6d8577f0b8b146 includes #19, #20, #21, #23 and #24. Main CI 26 passed. CO-011 remains open. See [current evidence](../STATUS.md).

| Milestone | Work and existing issue mapping | Exit criteria |
| --- | --- | --- |
| M0 Foundation | CO-001–003 | Verified existing functionality, migrations, CI; do not repeat |
| M1 Boundaries | CO-015 documentation; follow-up implementation issues to be reviewed | Module ports, contract tests, outbox/task design; avoid delaying first ATS slice |
| M2 Acquisition | CO-004 first adapter; CO-011 discovery move earlier; CO-005 Gmail, CO-006 additional feeds; split new provider/scheduler issues only after reconciliation | Verified source registry, pagination/retries/lifecycle, complete-scan semantics, bounded scheduling, one authorized regional pilot when approved |
| M3 Job Radar | CO-007 employer linking, CO-008 skills/matching, CO-009 regional search/digest | End-to-end fixture pipeline, searchable company/job records, source links, explainable match, no duplicate notifications |
| M4 Market/positioning | CO-008, CO-012 related; new market/profile issues as needed | Coverage-aware market/skills analytics, evidence-backed positioning and versioned CVs |
| M5 Acquisition workflows | CO-012 | CRM, contact/approach drafts, reminders, authorized communication gate |
| M6 Performance | CO-012 related; dedicated issues after reconciliation | Funnel events, cohort experiments, denominators, measured source effectiveness |
| M7 Conversion | CO-013 | Consented interview inputs, simulations, negotiation and comparison |
| M8 V1 readiness | CO-010 benchmark, CO-014 production/security | CO-024 [#40](https://github.com/mohamedalighouma/careerops-ai/issues/40), Big Data and ML verified, 500k companies / 10k boards / 5M historical vacancies after 1M checkpoint, restore, security and owner approval |
| H1–H4 V1.5 | Approved extraction issues after V1 value established | Collection, discovery, AI, scheduler extraction as justified; contract and ownership gates |
| V2 | Approved migration issues per domain | Independently deployable services, tested migration and distributed reliability, authorized cluster validation |

## Post-V1 entry

**After V1 only.** Keep V1.5 and V2 blocked until all V1 requirements, including [#40](https://github.com/mohamedalighouma/careerops-ai/issues/40), the authorized regional pilot and recovery checks, have reviewed evidence on main. Record the entry decision in [#59](https://github.com/mohamedalighouma/careerops-ai/issues/59). A closed issue alone cannot unblock migration. Follow the [architecture](ARCHITECTURE_V2.md) and [ordered tickets](../../BACKLOG.md#post-v1-delivery) from V1.5 extraction through V2.5 validation. Keep all V1 product work in V1.

## Near-term sequencing

1. #27 merged and main CI 28 passed. Verify adoption because the independent review receipt followed the merge.
2. #28 merged. [Dashboard delivery verified](https://github.com/mohamedalighouma/careerops-ai/issues/25#issuecomment-7748555781). An eligible independent maintainer must integrate implementation PRs.
3. Verify #11 source registration, policy and revalidation. Keep collection disabled until separately authorized.
4. Add durable collection scheduling, lifecycle and domain-event foundations as small reviewed slices. Capture funnel events early even before analytics UI.
5. Complete first usable regional Job Radar before national expansion and advanced infrastructure.

## Work item acceptance template

Issue / owner / dependencies / explicit scope / excluded operations / acceptance tests / data and migration impact / security and cost / review and rollback / evidence links. State planned, implementation-complete, integrated, deployed, live-verified or blocked distinctly. Choose the highest-priority unblocked authorized item; no parallel overlapping implementation. A blocked approval or active remote claim is not permission to start a second worker.

See [master goal](MASTER_GOAL.md), [Git workflow](GIT_WORKFLOW.md), [quality gates](QUALITY_AND_CI.md) and [migration](MIGRATION_V2.md).
