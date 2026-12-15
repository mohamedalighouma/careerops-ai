# Quality, CI/CD and verification

## Test pyramid and evidence

| Layer | Required coverage |
| --- | --- |
| Unit | Domain rules, provider transformations, validation, lifecycle, matching, policy |
| Contract | Provider fixtures, module ports, event schema versions, API compatibility |
| Integration | Disposable PostgreSQL, Alembic, transactions, scan checkpoint, outbox/inbox, concurrency |
| End-to-end | Company import → discovery → collection → jobs → matching → dashboard; CRM and analytics as added |
| Security | Auth/authz, SSRF, unsafe URL, SQL injection defenses, prompt injection, redaction, isolation |
| Reliability | 429/5xx, partial scans, duplicate/out-of-order events, worker crash, lease expiry, database failure, restore |
| Performance | Actual 10k/100k/500k synthetic companies, 1M historical jobs, throughput, memory, CPU, storage, p95 and lag |

Default CI is offline/fixture-backed except approved dependency acquisition; no real user data, live job calls, credentials or paid inference. Use deterministic fixtures and isolate disposable databases. Record exact commit, commands, results, environment and known gaps. Coverage targets should follow critical invariants, not encourage shallow tests.

## Existing verification commands

From [README](../../README.md), for the current Compose stack:

```sh
docker compose build checks
docker compose run --rm checks ruff check backend migrations tests
docker compose run --rm checks ruff format --check backend migrations tests
docker compose run --rm checks
docker compose run --rm migrate alembic current --check-heads
```

Use [SCHEMA](../SCHEMA.md) and [SIRENE](../SIRENE.md) for existing explicit integration commands. Verify current CI workflow before relying on its test inventory. Future commands for new frontend/events/workers must be documented when implemented, not claimed executable now.

## Proposed CI gates

PR: lint/format, type checking where adopted, unit and contract checks, disposable database and migration checks, build and startup, API readiness, security/dependency checks, relevant end-to-end/frontend tests. Main: full integration and smoke validation after merge, reproducible artifacts, exact SHA. Release: immutable tags/images, changelog, SBOM and checksums when appropriate. Maintain a trusted required-check inventory and inspect actual latest jobs, workflow identity and tested base; a combined green icon is insufficient. New commit or stale base invalidates old review/CI evidence as required.

Use minimal read permissions for untrusted PR workflows, pinned action SHAs, no privileged secrets or execution of untrusted artifacts with write credentials, bounded job timeouts and safe dependency pinning. Optimize duplicate work and affected-module tests only when complete required-check coverage remains clear. Do not activate new workflows with privileges without approval.

## Database migrations

Prefer expand → compatible app → resumable bounded backfill → validate → switch → contract after compatibility window. Additive migrations first; use tested Alembic upgrade and disposable downgrade where safe. Document locking, compatibility, data preservation, forward repair and backup requirements. Database downgrade is not production data restore. Stop writers and obtain verified backup and approval before any destructive recovery.

## Release evidence checklist

- Linked issue and immutable head/base/release SHA.
- Exact applicable check runs and results.
- Independent technical/security evidence, eligible approval and no unresolved findings.
- Migration and recovery rehearsal, benchmark deltas where relevant.
- Operational readiness, no unresolved P0/P1 release blockers.
- Cost/usage and authorization status; no unexpected external effects.

Separate implementation-complete, integrated, deployed and live-verified. A mock E2E is necessary but not a live pilot.
