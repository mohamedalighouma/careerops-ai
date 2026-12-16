# Offline acquisition capacity

### Inspect fixture charges

Run `python -m backend.coverage_report --fixtures` for discovery totals. For scheduled Lever charges use `python -m backend.coverage_report --fixtures --reservations 2026-12-15T23:00:00Z 2026-12-16T00:00:00Z` with the desired timezone-aware timestamps. The read-only query selects at most 24 hours by reservation time, including the start and excluding the end. Outcomes reflect current lease state. An empty outcomes object means no reservations matched. Measured attempts sum only known values. Check unmeasured_reservations before comparing against reserved_requests. No refunds or retries occur. Exit codes 0, 1 and 2 mean success, database unavailable and invalid arguments respectively.

The dispatch regression withdraws two registry owners while retaining export grants. Pressure follows the oldest uncovered receipt among currently registered sources. Withdrawal does not delete observations or relax archive checks. A mixed partition containing a denied source can still require operator intervention before publishing eligible peers.

## Competing dispatchers

Use the dispatch drill below with FIXTURE_WINDOW=contention and then contention_requests, each in a fresh disposable project. On 2026-12-16 two dispatchers with two slots each held three distinct leases. Both runs consumed 18 mock requests, recorded 750 observations and left 17 boards due with no leases. Remaining requests and credits were (6, 0) in 2.06 s and (0, 6) in 2.10 s. These tests inject zero pressure to isolate quota enforcement.

Run `pwsh -NoProfile -File tests/legacy_checkpoint.ps1` to exercise populated downgrade and upgrade. It checks fingerprints before and after indexing, rejects corrupted payloads and verifies repeated publication. `pwsh -NoProfile -File tests/fixture_restore.ps1` separately checks restore quarantine. Both use disposable synthetic projects.

## Repeat fault drills on 6064e42 plus test changes

On 2026-12-16 the worker crash test passed in 2.58 s. The separate degraded collection test passed in 32.24 s. Baseline, degraded and recovery batches took 10.661, 9.381 and 10.750 s, consumed 120, 108 and 120 mock requests and committed 5,000, 4,000 and 5,000 observations respectively. Four boards failed only during the degraded batch. These short runs do not establish hourly capacity.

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

## Historical load

### Window modes

Add `-e FIXTURE_WINDOW=diagnostic` before `checks python` in the short command to exercise the window audit without a clock gate. This accelerates eligibility and does not qualify as hourly evidence. For sustained measurement add both `-e FIXTURE_HISTORY=5000000 -e FIXTURE_WINDOW=sustained` instead. Use one disposable project. Verify no existing capacity worker before launch. Allow up to an hour for boundary alignment after setup, then three hours of continuous uptime. Never combine partial runs.

The worker warms 20 boards and schedules their first due times 15 seconds apart starting one minute into the next UTC hour. Subsequent reservations use the normal local cadence and source jitter. The synthetic transport adds 5 ms per page. Each hour rotates one ID per board and serves two complete scans per board. Each scan has five pages and an empty terminal page. The audit compares the source and ID multiset and job identities with expected fixtures, checks PostgreSQL commit buckets, allows 240 requests per hour and requires zero overdue work at each boundary. A delay of 60 seconds or more fails the run. The reported p95 covers one reservation, collection and commit capture. The measured windows exclude warm-up. Test closure, outages and restart separately.

Run the command above in fresh disposable projects, first adding `-e FIXTURE_HISTORY=1000000` and then `-e FIXTURE_HISTORY=5000000` immediately before `checks python`. Leave the option unset for the short test. These are separate runs with the same deterministic workload. Do not sum measurements across runs.

The loader uses the migrated tables. Twenty boards follow discovery through registration. SQL adds 9,980 synthetic registration histories and fills the company population to 500,000. The collector's eligibility query must return 10,000 verified boards. Each company receives two or ten closed job rows with IDs derived from the synthetic SIREN and sequence number. Historical jobs have no alias or receipt history. Only the original twenty boards enter the queue. The audit checks total jobs and compares active IDs without loading millions of rows into Python.

Database size is measured with pg_database_size after seeding, before collection. It excludes WAL and is not peak disk consumption. The run exercises collection against history, not simultaneous traffic from all registered boards.

The original one-million-job run was stopped when an export eligibility statement exceeded 60 seconds. The revised query materializes the bounded receipt partition and checks its distinct sources once, including all rival board claimants. A left join keeps denied rows visible to the policy check. Both operations share one PostgreSQL statement snapshot.

### Observed short runs, 2026-12-15 UTC

| Closed history | Database bytes | Setup seconds | Initial seconds | Replay seconds | Rotation seconds | Total pytest seconds |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000,000 | 283,555,507 | 32.501 | 10.266 | 11.972 | 11.748 | 68.11 |
| 5,000,000 | 919,025,331 | 153.209 | 10.898 | 11.486 | 11.456 | 188.71 |

Both runs used one worker with 16 Docker CPUs and 16,596,713,472 bytes available. Sampled PostgreSQL usage during the larger load reached 103.03% CPU and 862.1 MiB memory across separate samples. These are spot checks. Neither peak memory nor p95 scan latency was measured. Each run recorded 60 successful scans, 360 simulated requests, zero due boards, 5,020 distinct source-listing pairs in the 21:00 UTC bucket and 15,000 receipts. After excluding one source, 14,250 receipts remained. No paid resources. The two bursts do not establish three-hour throughput.

## Replay and rotation

After rotation the test opens a temporary Parquet batch for each observed UTC commit date. Only successful fixture receipts with a current verified Lever registration are eligible. Hashing does not anonymize identifiers. No descriptions, URLs or contact fields are exported.

| Version 2 file | Contents | Validation |
| --- | --- | --- |
| Bronze | Source and run identifiers, SHA-256 of listing ID, run start and commit in UTC epoch microseconds | Compare projected metadata with every eligible PostgreSQL receipt |
| Silver | Typed UUIDs including job identity, listing hash and timezone-aware timestamps | Round-trip identifiers and integer microseconds for every row |
| Gold | UTC commit date, receipt count, distinct source-listing pairs, jobs, sources and commit watermark | Aggregate Silver in DuckDB and compare with independent sets from PostgreSQL |

Two boards may share a job. A scan started before midnight belongs to the day of commit. These counts describe the fixture receipt population only. Bronze cannot reconstruct original response bodies. Version history, skill trends and regional market reporting require additional evidence.

The opt-in context rejects empty partitions, unresolved commits and more than 50,000 rows. DuckDB validates all three files before manifest publication by rename. The manifest contains the schema version, provider, UTC date, maximum commit time, counts and a checksum for each file. Replay checks the in-memory manifest reference, all checksums and current PostgreSQL evidence. A failed check invalidates the entire batch. Normal and exceptional context exit remove the temporary directory.

Migration 0012 excludes every pre-existing receipt run because earlier policy history is unknown. A PostgreSQL trigger records affected Lever run IDs when policy, kind or URL changes. Restoring the previous value does not remove exclusions. Rebuilding the partition omits those runs and retains unaffected boards. The benchmark changes one source policy to null and back, then repeats the audit. No source jobs or observations are deleted. Registration expiry independently prevents access while the source is ineligible.

Stop exports before downgrading to 0011. Downgrade drops the trigger and exclusion table. Keep older exporters disabled. Upgrading again quarantines all existing receipt runs, including those previously allowed. To exercise this on a disposable database, run the scheduled collection integration test, downgrade to 0011, upgrade to head and verify that both receipt runs appear in fixture_export_blocks.

The fixture prototype does not provide encrypted archival, immediate physical deletion, crash cleanup of temporary directories or a production retention service. Keep it disabled for live data. The 50,000-row cap cannot cover a full day at the target rate.

### Fixture export deadlines

Migration 0014 requires a finite future `sources.fixture_export_until` at each PostgreSQL eligibility query. A missing or elapsed grant fails the batch before reading it into DuckDB. Collection and operational receipt counting remain separate. Only the synthetic tests set example deadlines. No live retention period has been selected.

Changing a deadline retires all prior receipt runs from that source and deletes affected checkpoints through the exclusion ledger. The opt-in `expire_fixture_exports(engine, enabled=True)` sweep clears elapsed grants. Readers deny expired data even before the sweep, but stored bytes may remain until it runs. The sweep has no scheduler. Rebuild mixed partitions from the remaining permitted sources after cleanup. Neither extending a deadline nor reissuing a grant restores earlier runs.

Run the short command above twice in fresh projects. Replace `-e FIXTURE_CAPACITY=1` with `-e CHECKPOINT_STEP=expiry` and the test path with `tests/checkpoint_recovery.py::test_expiry`. Repeat with `CHECKPOINT_STEP=missing` and `tests/checkpoint_recovery.py::test_missing`. The first test waits for PostgreSQL time to reach an eight-second fixture deadline. It checks denial, cleanup, repeated cleanup and renewal.

Both migration directions exclude all existing receipt runs. Stop exporters before downgrade to 0013. Older code cannot check a deadline for newly collected runs. Keep it disabled until the guard is restored. Historical job records remain intact.

### Restart recovery for small fixture partitions

Migration 0013 adds an opt-in PostgreSQL checkpoint. The content key hashes the schema version, provider, UTC day and sorted canonical receipt rows. Publication locks source rows in ID order, rechecks eligibility and commits the manifest and three Parquet byte arrays together after replay verification. The API never overwrites an existing key. A repeat publish checks the existing bytes. Readers require the current eligible partition to match exactly. A later receipt makes an old key stale. Republish the current day to obtain a new key.

An insertion into the exclusion ledger deletes whole mixed-source checkpoints containing the affected source. Rebuild permitted derivatives from current receipts. This logical deletion cannot erase backup copies. Before downgrading to 0012 stop checkpoint users. Downgrade drops stored batches and the purge trigger while retaining the run exclusions. Rebuild eligible checkpoints after upgrade.

Run this in a fresh shell. It creates a unique disposable project and restarts only its PostgreSQL container. The second test uses a new process and verifies the server start time is later than the receipt commit.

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
    docker compose run --rm --no-deps -e POSTGRES_PASSWORD -e POSTGRES_HOST=postgres -e POSTGRES_DB -e POSTGRES_USER -e CHECKPOINT_STEP=publish checks python -m pytest -s -q -p no:cacheprovider tests/checkpoint_recovery.py::test_publish
    if ($LASTEXITCODE) { throw 'Publish failed' }
    docker compose restart postgres
    if ($LASTEXITCODE) { throw 'Restart failed' }
    docker compose up --wait postgres
    if ($LASTEXITCODE) { throw 'Database unavailable' }
    docker compose run --rm --no-deps -e POSTGRES_PASSWORD -e POSTGRES_HOST=postgres -e POSTGRES_DB -e POSTGRES_USER -e CHECKPOINT_STEP=recover checks python -m pytest -s -q -p no:cacheprovider tests/checkpoint_recovery.py::test_recover
    if ($LASTEXITCODE) { throw 'Recovery failed' }
} finally {
    docker compose down --volumes
}
```

The current command runs three phases in one database. It advances only queue eligibility and replenishes a fixed allowance of 120 synthetic requests per phase after checking that an exhausted quota blocks reservations. PostgreSQL commit timestamps remain real. The replay repeats every listing. The final phase replaces ID 0 with ID 250 on each board, using distinct titles and URLs. This represents new openings, not changed-ID republications.

The audit compares each phase with the expected source and posting keys, checks job IDs across scans, and computes the expected distinct union separately for every UTC bucket. Only the 20 omitted jobs should become missing. None should close. Do not equate 15,000 receipts with 15,000 vacancies.

At 21:37 UTC on 2026-12-15 all 60 scans succeeded. Each phase consumed 120 mock requests and finished with zero overdue boards. Setup took 0.710 seconds.

| Phase | Batch and audit seconds | New job rows | Cumulative distinct pairs in 21:00 UTC |
| --- | ---: | ---: | ---: |
| Initial | 12.335 | 5,000 | 5,000 |
| Replay | 12.967 | 0 | 5,000 |
| Rotation | 13.517 | 20 | 5,020 |

### Adaptive fixture timing

Use the short disposable command above with `-e CHECKPOINT_STEP=cadence` instead of `-e FIXTURE_CAPACITY=1` and `tests/checkpoint_recovery.py::test_cadence` as the test path. The drill advances only the test queue between scans. It verifies a four-hour numeric deferral and a six-hour HTTP-date deferral, two empty scans, a nonempty recovery, repeated invalid pages and suspension without further quota consumption.

The scheduler takes the later of the requested next time and the tier interval with deterministic source jitter measured from completion. Consecutive failures multiply the interval by two, four and then eight. Two consecutive empty successes double it. A nonempty success resets the multiplier. An explicit longer deferral takes precedence. The mock adapter accepts numeric seconds and canonical GMT HTTP dates (IMF-fixdate) through seven days. It rounds up fractional delays and uses the earlier of local time and the response Date to avoid shortening the requested wait. Delays up to 30 seconds use simulated in-scan waits. Invalid dates, unsupported formats and excessive delays suspend scheduling for review. Access denial also suspends immediately. Two consecutive invalid-response, duplicate or page-budget failures suspend the board. No automatic reactivation is implemented.

The current policy is deterministic and independent of the proposed #39 model. Suspensions, quota and registration checks remain mandatory. The fixture policy does not authorize live provider requests.

### Bounded dispatch and backpressure

Add `-e FIXTURE_WINDOW=dispatch` before `checks python` in the short command. Use the same empty database prerequisite. Two mock transports must reach a barrier together, proving overlap. A zero-second lag threshold stops dispatch after the first wave. Capture alone leaves pending work. Publishing the partition releases pressure. The test exhausts remaining credits, simulates two HTTP 503 failures and ages those error timestamps by six minutes before draining five eligible boards. Revoking a source purges the mixed checkpoint and restores pending status for previously covered peers until republication. Verify the queue has no outstanding leases after every step. Remaining work outside the selected subset stays due.

`dispatch_fixtures` requires explicit opt-in, separate mock transports, a concurrency bound from one through eight and caller-supplied pressure thresholds. By default it samples PostgreSQL. Tests may supply a reading callback. It reserves no more than one wave of available slots. It waits for the entire wave before sampling again. Database latency, exporter lag or recent errors above their limits prevent new claims. A failed scan stops dispatch after the current wave. A report lists outcomes, waves and the stop reason. A missing reservation can indicate insufficient quota or no eligible work.

The concurrency limit is per invocation. PostgreSQL owns shared reservation budgets. No live transport, host-wide worker pool or adaptive model is enabled. The original serial batch path remains available.

Migration 0015 records run membership after each successful checkpoint verification. A legacy checkpoint needs verified republication before it counts as coverage. Deleting a checkpoint removes its membership automatically. Downgrade to 0014 drops the index of covered runs and retains checkpoint bytes. Stop the new dispatcher before downgrade.

Each measurement times a database round trip including connection acquisition. The same SQL statement counts failed Lever fixture scans in the last five minutes and measures the oldest unblocked receipt with a finite active export grant and no checkpoint coverage. Before commit capture it uses run completion time, falling back to start time. Fractional seconds round up. The measure tracks publication coverage, not integrity or continued replay eligibility. A measurement error propagates before a new claim.

### Degraded collection

Add `-e FIXTURE_WINDOW=degraded` before `checks python` in the short command. Run the three batches sequentially on an empty disposable database. Each reserves six attempts on each of twenty boards. Each response adds 5 ms of synthetic latency. The worker simulates retries without real backoff sleeps. The test advances queue eligibility between batches. Rates cover batch execution including database writes and exclude setup and subsequent receipt auditing.

| Board | Injected fault | Expected outcome |
| --- | --- | --- |
| capacity0 | HTTP 503 on first request | Retry succeeds but uses the request needed for the final empty page. Reject the incomplete scan. |
| capacity1 | HTTP 429 with 60-second Retry-After | Run last to isolate other faults. Pause the provider without immediate retry. Simulate expiry before recovery. |
| capacity2 | Repeated timeout on second page | Stop after one retry. |
| capacity3 | Second page repeats the first | Reject duplicate IDs. |

Failed boards must not publish the modified titles, advance observation times or cursors, mark jobs missing or leave receipts. Unused reserved attempts remain charged. The final clean pass must recover every listing under its original job ID.

The 2026-12-15 22:28 UTC drill passed in 34.77 s with no overdue boards. Recovery restored full coverage. Its measured rate was lower than the baseline, so these short samples do not demonstrate sustained throughput.

| Phase | Successful boards | Requests | Committed receipts | Batch seconds | Receipts/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 20 | 120 | 5,000 | 10.749 | 465.17 |
| Faults | 16 | 108 | 4,000 | 9.861 | 405.63 |
| Recovery | 20 | 120 | 5,000 | 12.616 | 396.33 |

### Worker crash drill

The third subprocess exits during the failure record insert after a scheduled 429 commits its cooldown. The cooldown survives. After expiry the ledger must show two completed and two abandoned charges, each group totalling 12 requests and 12 credits. Only the completed group has measured attempts (four).

Use the short disposable command at the top of this page. Replace `-e FIXTURE_CAPACITY=1` with `-e CHECKPOINT_STEP=crash` and the test path with `tests/worker_crash.py::test_worker_death`. Only the three sequential Python test subprocesses exit abruptly. No other worker is signalled.

The first exit occurs after PostgreSQL executes the receipt insert but before the collection transaction commits. The original job remains unchanged, the new listing is absent and the reservation remains charged. An immediate restart cannot acquire the lease. The harness advances only the test lease expiry. The second process exits after successful collection commit and before timestamp capture. The old token cannot complete again. Both new receipts must have the same PostgreSQL transaction commit time. Hourly counting refuses unresolved timestamps, recovery copies that original time once and replay respects the next due time even with replenished quota.

### Pre-revocation backup drill

Run `pwsh -NoProfile -File tests/fixture_restore.ps1` from the repository root. This drill creates a unique disposable Compose project, publishes one synthetic checkpoint, dumps the database inside its PostgreSQL container and then revokes the source. It accepts no external backup or database target.

The first restore injects a SQL failure after loading the dump. No public tables may survive rollback. The second runs the trusted dump and `tests/quarantine_restore.sql` in one transaction on the empty fixture_restore database. The script resets the schema search path cleared by pg_dump, verifies the database name and revision 0015, disables collection, clears leases and quotas, resets source policies, blocks every restored receipt run and removes derived checkpoints. A separate process verifies that the job survives and the old checkpoint cannot be read or regenerated even after restoring the fixture policy. The project and its volume are removed on exit.

This conservative procedure sacrifices export eligibility for all historical receipts because a stale backup cannot prove present permission. It does not erase source history, sanitize backup bytes or authorize production restore. Never expose a raw restore to readers or workers. Backup encryption, expiry and reconciliation with independent current deletion evidence remain separate release requirements.

## 2026-12-15 initial single-phase run

Docker reported 16 logical CPUs and 16,596,713,472 bytes of memory. PostgreSQL 17 tracked commit timestamps. All 20 scans succeeded with 120 simulated requests, no remaining credits or requests, and zero due boards. The 21:00 UTC bucket contained 5,000 pairs and the database contained 5,000 jobs. Setup took 0.711 seconds and collection including audit took 12.421 seconds. This is a burst on an empty database. Do not extrapolate hourly rates, sustained latency or production capacity. No live calls or billed services.

Rollback consists of disposing of the unique test project and removing the opt-in test. No production schema changes.

A second fresh run at 21:35:19 UTC using the command above reproduced all counts. Setup took 0.548 seconds and collection including audit took 10.805 seconds. Both runs used the same fixture identities in the same UTC hour. Do not sum them.

## Repeat on main 34c0811

At 22:50 UTC on December 15 setup took 0.707 s. Initial, replay and rotation took 12.954, 13.462 and 13.808 s including audits. Each completed 20 scans with 120 synthetic requests and zero overdue boards. Insertions were 5,000, zero and 20. The 22:00 UTC bucket ended at 5,020 distinct pairs. The disposable volume was removed. This short run is independent of the sustained experiment.

## Archive rehearsal on main 5f7cd44 plus migration 0012

On 2026-12-16 the short command completed in 38.05 seconds. Initial, replay and rotation audits took 11.630, 12.524 and 11.717 seconds. The Parquet read reconciled 15,000 receipts, 5,020 distinct source and listing pairs and 5,020 jobs. Excluding one board removed its 750 receipts from rebuilt exports and left 14,250. This short run is independent of the sustained experiment.
