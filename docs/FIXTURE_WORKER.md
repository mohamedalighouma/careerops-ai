# Offline Lever batch

[CO-018](https://github.com/mohamedalighouma/careerops-ai/issues/31) uses the integrated [scheduler](CAPACITY.md).
Call backend.collection.worker.run_batch with an engine, a mapping from
source UUIDs to synthetic httpx2.MockTransport instances, slots and
enable_fixtures=True. Both slots and supplied sources must be between
one and 100. No daemon, production transport or automatic polling exists.

The worker reserves only supplied sources. The scheduler requires enabled
due entries, verified current registration and sufficient simulated quota.
Reservation commits before collection. Each lease then runs sequentially
in a separate transaction. The mock adapter accepts at most six attempts,
one retry per page and no actual sleeping. The tier sets the next interval
with deterministic jitter. Incomplete scans record failure without moving
the successful observation cursor. Normal completion clears the token.
Immediate reruns skip rescheduled work.

An unexpected exception aborts the remaining batch. Earlier commits stand.
Unfinished reservations expire after five minutes. Reclaiming consumes
new quota. Choose small batches so leases remain valid. This worker does
not renew leases or replenish quotas. It returns per-source outcomes,
never a count of hourly committed observations. Use the receipt API below for counts. The three-hour benchmark remains open.

Run tests/careers_integration.py inside the disposable migrated checks
container alongside the existing PostgreSQL suite. tests/test_worker.py
covers disabled access, transport rejection and input bounds. Stop callers
and allow outstanding leases to expire before reverting this code. Migration 0010 adds fixture_observations.
Preserve required fixture evidence before downgrade to 0009. Downgrade
drops the receipts and retains job links and run history.

## Receipt accounting

Successful leased scans insert one row per applied external listing ID
in the same transaction as the ingestion run, cursor and lease completion.
Direct imports, failed runs, feeds, duplicate responses and stale writes
do not contribute. Each receipt links to the observed job and original run.
No raw response is stored.

Local Compose starts PostgreSQL with track_commit_timestamp enabled. This
adds bookkeeping overhead. No hosted database settings are changed.
After a batch commits call backend.collection.accounting.capture_commits(engine)
in a separate transaction. Repeat on restart. It copies PostgreSQL's commit
time for the original row version into each pending receipt. Do this promptly,
before transaction metadata ages out. Missing evidence blocks the report.
Never substitute the scan start, window end or current time.

Call hourly_count(conn, start) with an aware UTC hour boundary after capture.
The half-open hour counts distinct source and external ID pairs. Repeat
reads are safe. A current hour is provisional. Use only finished hours for
capacity evidence. This slice does not yet measure sustained throughput,
new canonical vacancies or live collection.
