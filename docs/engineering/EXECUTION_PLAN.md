# Execution plan — dependency-aware delivery

GitHub Issues are authoritative. This is the owner-selected sequence proposed for reviewed backlog reconciliation. Do not create duplicates, relabel or close existing issues merely because a planning document changes. All statuses require current repository evidence.

## Verified baseline (2026-12-15)

CO-001 #1 → PR #15 merged: foundation and CI.
CO-002 #2 → PR #16 merged: normalized data model and provenance.
CO-003 #3 → PR #17 merged: SIRENE local importer, synthetic verification and freshness correction.
Main checked at 203fa696cbcd4832e4a84a943846b8e767d3148a. CO-004 #4 open. The next implementation should preserve its approved Lever fixture scope. CO-015 #18 tracks this documentation proposal, not product completion.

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
| M8 V1 readiness | CO-010 benchmark, CO-014 production/security | 500k synthetic company / 1M job benchmark, restore, security and operational evidence; production owner gate |
| H1–H4 V1.5 | Approved extraction issues after V1 value established | Collection, discovery, AI, scheduler extraction as justified; contract and ownership gates |
| V2 | Approved migration issues per domain | Independently deployable services, tested migration and distributed reliability, authorized cluster validation |

## Near-term sequencing

1. Reconcile #18 documentation PR and existing active work; do not self-merge. Review architecture and policy compatibility.
2. Continue #4 (Lever). No expansion into live data or unrelated integrations in the same PR.
3. Prepare narrowly scoped issues for early verified career-domain/ATS discovery (existing #11), source registry and additional provider adapters. Confirm actual dependencies and owner-approved scope.
4. Add durable collection scheduling, lifecycle and domain-event foundations as small reviewed slices. Capture funnel events early even before analytics UI.
5. Complete first usable regional Job Radar before national expansion and advanced infrastructure.

## Work item acceptance template

Issue / owner / dependencies / explicit scope / excluded operations / acceptance tests / data and migration impact / security and cost / review and rollback / evidence links. State planned, implementation-complete, integrated, deployed, live-verified or blocked distinctly. Choose the highest-priority unblocked authorized item; no parallel overlapping implementation. A blocked approval or active remote claim is not permission to start a second worker.

See [master goal](MASTER_GOAL.md), [Git workflow](GIT_WORKFLOW.md), [quality gates](QUALITY_AND_CI.md) and [migration](MIGRATION_V2.md).
