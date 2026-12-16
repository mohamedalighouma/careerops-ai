# Offline acquisition capacity

Use a fresh shell in this checkout and a unique disposable Compose project. The explicit test writes synthetic data and refuses populated company, source, job, receipt, queue or quota tables. Never target a shared database.

```powershell
$env:COMPOSE_PROJECT_NAME = 'capacity' + [guid]::NewGuid().ToString('N')
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
$env:POSTGRES_DB = 'careerops'
$env:POSTGRES_USER = 'careerops'
try {
    docker compose --profile test build checks migrate
    if ($LASTEXITCODE) { throw 'Build failed' }
    docker compose run --rm migrate
    if ($LASTEXITCODE) { throw 'Migration failed' }
    docker compose run --rm --no-deps -e POSTGRES_PASSWORD -e POSTGRES_HOST=postgres -e POSTGRES_DB -e POSTGRES_USER -e FIXTURE_CAPACITY=1 checks python -m pytest -s -q -p no:cacheprovider tests/capacity_integration.py
    if ($LASTEXITCODE) { throw 'Capacity test failed' }
} finally {
    docker compose down --volumes
}
```

The test seeds 20 distinct companies, verifies synthetic directory and career evidence and registers one Lever board per company. Each board reuses IDs 0–249 and returns five pages plus an empty terminal page. Distinct source and listing pairs must reconcile with committed receipts across actual UTC buckets. The empty database makes the final job count a count of inserted rows. It cannot prove semantic vacancy uniqueness across republications.

## Replay and rotation

After rotation the test opens a temporary Parquet batch for each observed UTC date. Only successful fixture receipts with a current verified Lever registration are eligible. The fixed projection contains source, run and job UUIDs, a hashed listing identifier and UTC commit microseconds. Hashing does not anonymize identifiers. No descriptions, URLs or contact fields are exported.

The opt-in context rejects empty partitions, unresolved commits and more than 50,000 rows. DuckDB validates all ordered rows before the manifest is published by rename. The manifest contains the schema version, provider, UTC date, maximum commit time, counts and file checksum. Each replay checks the in-memory manifest reference, checksum and current PostgreSQL partition in an isolated DuckDB table. A policy change, corruption or changed evidence invalidates the batch on replay. The temporary directory is removed on normal or exceptional context exit.

Migration 0012 excludes every pre-existing receipt run because earlier policy history is unknown. A PostgreSQL trigger records affected Lever run IDs when policy, kind or URL changes. Restoring the previous value does not remove exclusions. Rebuilding the partition omits those runs and retains unaffected boards. The benchmark changes one source policy to null and back, then repeats the audit. No source jobs or observations are deleted. Registration expiry independently prevents access while the source is ineligible.

Stop exports before downgrading to 0011. Downgrade drops the trigger and exclusion table. Keep older exporters disabled. Upgrading again quarantines all existing receipt runs, including those previously allowed. To exercise this on a disposable database, run the scheduled collection integration test, downgrade to 0011, upgrade to head and verify that both receipt runs appear in fixture_export_blocks.

This single-process exercise does not provide encrypted archival, immediate physical deletion, crash cleanup, backup restoration controls or per-source retention. A reader rechecks access at replay time. Keep it disabled for live data. The 50,000-row cap cannot cover a full day at the target rate.

The current command runs three phases in one database. It advances only queue eligibility and replenishes a fixed allowance of 120 synthetic requests per phase after checking that an exhausted quota blocks reservations. PostgreSQL commit timestamps remain real. The replay repeats every listing. The final phase replaces ID 0 with ID 250 on each board, using distinct titles and URLs. This represents new openings, not changed-ID republications.

The audit compares each phase with the expected source and posting keys, checks job IDs across scans, and computes the expected distinct union separately for every UTC bucket. Only the 20 omitted jobs should become missing. None should close. Do not equate 15,000 receipts with 15,000 vacancies.

At 21:37 UTC on 2026-12-15 all 60 scans succeeded. Each phase consumed 120 mock requests and finished with zero overdue boards. Setup took 0.710 seconds.

| Phase | Batch and audit seconds | New job rows | Cumulative distinct pairs in 21:00 UTC |
| --- | ---: | ---: | ---: |
| Initial | 12.335 | 5,000 | 5,000 |
| Replay | 12.967 | 0 | 5,000 |
| Rotation | 13.517 | 20 | 5,020 |

## 2026-12-15 initial single-phase run

Docker reported 16 logical CPUs and 16,596,713,472 bytes of memory. PostgreSQL 17 tracked commit timestamps. All 20 scans succeeded with 120 simulated requests, no remaining credits or requests, and zero due boards. The 21:00 UTC bucket contained 5,000 pairs and the database contained 5,000 jobs. Setup took 0.711 seconds and collection including audit took 12.421 seconds. This is a burst on an empty database. Do not extrapolate hourly rates, sustained latency or production capacity. No live calls or billed services.

Rollback consists of disposing of the unique test project and removing the opt-in test. No production schema changes.

A second fresh run at 21:35:19 UTC using the command above reproduced all counts. Setup took 0.548 seconds and collection including audit took 10.805 seconds. Both runs used the same fixture identities in the same UTC hour. Do not sum them.

## Repeat on main 34c0811

At 22:50 UTC on December 15 setup took 0.707 s. Initial, replay and rotation took 12.954, 13.462 and 13.808 s including audits. Each completed 20 scans with 120 synthetic requests and zero overdue boards. Insertions were 5,000, zero and 20. The 22:00 UTC bucket ended at 5,020 distinct pairs. The disposable volume was removed. This short run is independent of the sustained experiment.

## Archive rehearsal on main 5f7cd44 plus migration 0012

On 2026-12-16 the short command completed in 38.05 seconds. Initial, replay and rotation audits took 11.630, 12.524 and 11.717 seconds. The Parquet read reconciled 15,000 receipts, 5,020 distinct source and listing pairs and 5,020 jobs. Excluding one board removed its 750 receipts from rebuilt exports and left 14,250. This short run is independent of the sustained experiment.
