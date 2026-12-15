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

Use [#26](https://github.com/mohamedalighouma/careerops-ai/issues/26) for current evidence. CO-001–004 and CO-015 are integrated. #11 has fixture domain and board verification. Governance #27 merged. Confirm its review timing and verify automatic delivery on #25, then resume source policies and revalidation on #11. Keep one active implementation PR and one worker. Independent local preparation follows AGENTS.md.
