# Bug fixing and incident management

## Triage

| Severity | Examples | Response |
| --- | --- | --- |
| P0 | Secret exposure, corruption, data loss, critical failure | Stop affected operation, prioritize containment and safe fix |
| P1 | Major collection, matching or application workflow broken | Prioritize over ordinary features |
| P2 | Degraded behavior, incorrect edge case | Schedule by impact and dependency |
| P3 | Minor defect/usability | Backlog with reproduction |

Record affected commit/version, environment, expected/actual behavior, reproducible steps, sanitized evidence, scope, impact and owner. Security issues use an appropriate restricted channel; never post secrets. Distinguish severity from scheduling priority.

## Regression-first correction

Reproduce → identify root cause → add failing regression → implement smallest safe correction → prove original scenario passes → run related/full checks → independent review → verify main/release → document prevention. A test must assert the business invariant, not merely implementation details. Do not hide failures, relax validation, skip assertions or mark findings resolved before proof.

| Location | Branch strategy |
| --- | --- |
| Unmerged feature PR | Fix on existing feature branch, fresh head and CI |
| Main | Separate fix/CO-XXX branch from verified main; coordinate active work |
| Supported release | hotfix from affected release/tag, review, forward-port |
| Severe regression after merge | Reviewed revert or safe forward fix; no history rewrite |
| Data migration failure | Stop affected writers, assess data, restore only with authorization or tested forward recovery |

Do not assume rolling back code reverses a database write. No destructive downgrade on populated systems. For severe incidents document timeline, impact, detection, root cause, contributing factors, containment, recovery, regression test, preventive actions and owners in docs/incidents/.

## Case study: CO-003 / PR #17

The independent review found a department-scoped SIRENE cursor allowed an older snapshot for the same SIRET to overwrite newer address data in another department. The correction introduced per-establishment snapshot freshness and an atomic guarded update; regression exercises February department 34, older January department 75 and newer March department 75 while preserving the establishment ID. Fresh CI and independent review were recorded before merge. See [SIRENE](../SIRENE.md), [schema](../SCHEMA.md), and [PR #17](https://github.com/mohamedalighouma/careerops-ai/pull/17).

Apply the same invariant-driven approach to ATS closure (incomplete scans never close jobs), deduplication (stable identity), outbox (idempotency) and V2 migration (one authoritative writer).

## Incident template

- Issue/incident ID, severity, version and timestamps (UTC)
- Impact and affected data/services
- Detection and reproduction
- Containment and recovery evidence
- Root cause and contributing conditions
- Failing/passing regression and actual CI evidence
- Prevention, action owners, follow-up issues and verification criteria
