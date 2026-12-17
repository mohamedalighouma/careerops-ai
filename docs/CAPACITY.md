# Offline capacity benchmark

2026-12-17 · gh12 registration check. python -m tests.capacity verified the company and career revision of every charge against source_registrations. On 500,000 synthetic companies and 10,000 due boards the concurrent reservations committed batches of 50 and 100 in 642.795 ms, distributed 60/45/30/15 by priority. This measures local reservation writes only.

The gh04 drill isolates scan_reservations alongside the synthetic queue in both temporary and shared benchmark schemas. It matches each token fingerprint to six reserved requests and credits, checks rollback clears charges, and verifies all 150 concurrent leases. The 2026-12-16 disposable run committed the two batches in 1,265.534 ms with no provider calls. A separate count verified zero public.scan_reservations rows.

[CO-010](https://github.com/mohamedalighouma/careerops-ai/issues/10) measures bounded scheduling decisions.
No provider credentials, external requests or current market data are used.
Run from the repository root with an unused Compose project and a disposable
database. The production database and live providers are out of scope.

```bash
(
  set -eu
  export COMPOSE_PROJECT_NAME="capacity$(date +%s)$$"
  export POSTGRES_PASSWORD="$(openssl rand -hex 32)"
  export POSTGRES_DB=careerops POSTGRES_USER=careerops
  trap 'docker compose down --volumes' EXIT
  docker compose build checks migrate
  docker compose up --wait postgres
  docker compose run --rm migrate
  docker compose run --rm --no-deps -e POSTGRES_PASSWORD -e POSTGRES_HOST=postgres \
    -e POSTGRES_DB -e POSTGRES_USER checks python -m tests.capacity
  docker compose exec -T postgres cat /sys/fs/cgroup/memory.peak
)
```

The last command requires Linux cgroup v2 with peak accounting. It measures
the whole database container since startup, including cache and migrations.
The JSON client peak is Linux process RSS in KiB. CI exercises only a
1,000-company fixture through tests/schema_integration.py.

## Method and local sample · 2026-12-15

PostgreSQL 17 temporary tables copy the migrated companies and jobs columns,
checks and indexes. Foreign keys, WAL, durable leases and actual collection
are outside this experiment. Two minimal historical closed jobs per company
omit descriptions. The indexed queue has a fixed due-time cutoff. Tables
drop on commit. Loading includes index creation and queue analysis.

| Measurement | Observed |
| --- | ---: |
| Synthetic companies / historical jobs | 500,000 / 1,000,000 |
| Queue entries / disabled | 500,000 / 100,000 |
| Due / selected / deferred | 189,812 / 150 / 189,662 |
| Load seconds | 16.255 |
| Ordered selection p50 / p95 milliseconds | 1.382 / 2.997 |
| Tables and indexes in bytes | 323,895,296 |
| Client peak KiB | 56,736 |
| PostgreSQL container peak bytes | 497,979,392 |
| Actual provider requests / fees | 0 / 0 |

Latency uses nearest ranks 10 and 19 from 20 client-side measurements
of the same batch. This measures a warm, single-client read. It does
not measure drain throughput, lock contention, API latency or live coverage.
The database container also ran migrations and the integration suite.

## Assumptions and limits

The simulation splits the queue equally into 30-minute, 2-hour, 6-hour,
daily and disabled weekly revalidation classes. Synthetic observation ages
span two periods with deterministic jitter up to 10%. The query reads at most one batch per enabled tier, oldest first.
A ten-slot cycle assigns four local, three regional, two national and one
standard slot, skipping empty queues. This run selected 60, 45, 30 and
15 respectively. Persist the returned cursor after successful dispatch
to preserve rotation across small batches. This benchmark repeats a single
decision starting at zero. It does not dispatch or persist the cursor.
The earlier strict priority sample on 90864f2 recorded 0.813 ms p95.
The updated measurement includes four candidate lists and allocation.
These two local samples are not a controlled performance comparison. One synthetic provider has 200 slots, 1,200 requests and
900 fictional credits remaining. At three pages with one retry each and
one credit per attempt, reserve six requests per source. The credit cap
limits the batch to 150 sources and 900 reserved attempts. No funds or
real quotas are consumed. These inputs are scenario assumptions, not prices.

A real worker still needs atomic leases, enforced provider limits, separate
discovery budgets, retry handling and evidence of fairness across priorities.
Repeat with representative row sizes and disk-backed concurrent workers
before using these figures for sizing. See [ATS engine](engineering/ATS_ENGINE.md).

## Concurrent reservation experiment

The separate PostgreSQL test `test_concurrent_queue_budget` uses 40 synthetic
items and two connections synchronized before reservation. A locked quota
row serializes allocation. Queue claims, cursor and debits commit together.
Each batch can take six items. The shared allowance of 66 requests and
60 credits supports ten items at six attempts each. The two batches must
be disjoint, spend exactly 60 credits and yield a 4/3/2/1 tier split.
An abandoned transaction must restore its entire batch and quota.

The test exercises backend.collection.reservations on migrated tables
with generated source IDs. Reservations require enabled rows, matching
provider and fixtures-only policy. Hold a transaction through reservation
and commit before work. Each source reserves six attempts and six
simulated credits. Expiration does not refund them. After five minutes
an eligible source may be reclaimed with a new token. Completion advances
the schedule only once with the current unexpired token. Discard failed
completion results and roll back associated writes.

For a scheduled fixture call collect with both lease and next_due. The
collector validates the source, fixture policy and current token before
scanning. The Lever mock is limited to six requests and one retry per
page. Listings, run history, cursor and completion share one transaction.
If completion fails, even after writing listings, the transaction rolls
back. Schedule rows also block unleased collection when disabled. A stale
observation leaves the lease for expiry. Unscheduled fixtures still use
the direct path. No worker launch, live access or quota replenishment. This small test does
not measure simultaneous throughput at 500k. Stop consumers and preserve
quota and schedule state before downgrade. Migration 0008 follows
source registration revision 0007. Downgrading to 0007 drops scan_queue
and scan_quotas. CI verifies the existing registration survives. Neither
registration nor a fixture schedule authorizes live provider access.
Scheduled Lever fixtures require a current registration at reservation,
scan start and completion. The check counts competing claims before
joining registrations, so even an unregistered rival can block the board.
A revoked registration prevents new reservations and does not refund
previously reserved attempts. Existing leases expire normally. The queue
benchmark excludes these ownership joins. See the separate sample below before
sizing a real deployment.

## Ownership read sample

The full command also reuses the 500,000 temporary companies with 10,000
verified synthetic board claims and one registered source. It checks that
both queries return that source. In three reads each on this machine,
the median full registration query took 574.309 ms. The single-source
query took 2.007 ms. These are local observations with sparse registrations,
not a throughput forecast. The full query always ran first. Cache state,
data distribution and concurrent activity can change the results.

Scan start and completion restrict the lookup to historical claimants
of the source's board URLs. Current decisions still include unregistered
rivals and exclude superseded claims. Reservation now evaluates claimants of due boards
in one statement across the four tiers. This includes rivals without
any schedule. Its cost is outside the queue selection timings.
The earlier memory figures cover the queue-only run. With this additional
sample the client peak was 65,456 KiB and database cgroup peak 615,948,288 bytes.

## Provider reservation sample

After the ownership reads, the benchmark creates a temporary quota and
one due Lever source. It times three calls to reserve with 200 available
slots, including locks, ownership checks, allocation and quota updates.
Each trial checks the returned ID and rolls back its savepoint outside
the timed section. Median client time was 1,623.135 ms with the earlier
four-query implementation and 14.575 ms with the shared due-source query.
Both runs used 500k companies, 10k board claims and one registration.
These separate local runs do not establish dense queue or concurrent
performance. No worker or provider call runs in the benchmark.

## Dense reservation sample

The same command then registers all 10,000 synthetic boards and queues
2,500 due sources per tier. Three calls to the application reservation
function each returned 150 leases. The median was 1,125.736 ms, versus
15.341 ms for one due source earlier in the same run. These figures
include ownership verification and lease writes. They exclude validation,
rollback, transaction commit and external I/O.

After every call the benchmark compares all returned source IDs and tokens
with stored leases, verifies the 60/45/30/15 split and checks the quota
row. It requires 300 requests and zero credits remaining, the rotation
cursor back at zero and a second reservation returning no work. Each trial
then restores the initial state with a savepoint. This measures a single
session with temporary tables. Provider quota locking may serialize other
consumers for the duration of a reservation. The separate two-session experiment below includes commit latency.

## Two-session reservation experiment

The full command also copies the synthetic registry, ownership, queue
and quota tables into a unique disposable PostgreSQL schema. It requires
schema creation inside the disposable database. Historical jobs are not
copied because reservation does not read them. Both sessions use this
schema with public excluded from their search paths. Cleanup drops only
the experiment tables and empty schema. Discard the disposable project
if interrupted.

Two connections synchronize before calling reserve with 100 slots each.
One local run on 10,000 due registrations took 1,606.565 ms from first
call through both commits. The shared provider lock serializes debits.
Batches of 100 and 50 produced 150 distinct source IDs. A subsequent
transaction verified every stored token, the 60/45/30/15 tier split,
300 remaining requests, zero credits and refusal of further claims.
This is one synchronized trial, not sustained throughput or a load SLA.
