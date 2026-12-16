# Job acquisition engine

## Changed external identifiers · #31

On a successful complete inventory, compare disappearing, previously present single-source jobs with genuinely new identifiers on that board. Match only a unique outgoing title and a single current title after case folding and whitespace normalization. Reject ambiguous replacements, shared outgoing jobs, partial scans and incremental feeds. Record both identifiers, distinct job keys, the ingestion run and a title digest in the same transaction. The digest is evidence for review only. Equal titles can describe different positions. Never merge jobs or count hints as observations. Existing missing and closure rules still apply. Migration 0011 adds a table and downgrade removes its evidence.

M2 design for [CO-018](https://github.com/mohamedalighouma/careerops-ai/issues/31) · 2026-12-15

**Target: 5,000 successful job observations per hour.** This is a capacity requirement. Market supply determines the number of new vacancies. Prioritize direct employers within 30 km of Montpellier, then DevOps roles across France.

At baseline f96b991, company discovery and source registration use synthetic evidence. The [Lever adapter](../LEVER.md) runs offline. [PR #30](https://github.com/mohamedalighouma/careerops-ai/pull/30) added [offline scheduler reservations](../CAPACITY.md) on main at 169d837. A reservation proves a worker can claim work. The end-to-end gate below requires persisted observations. No production throughput is established.

See [Machine learning, salary and TJM](MACHINE_LEARNING.md) for downstream analysis. Collection remains independent of inference.

## Measurement contract

Use UTC half-open clock hours and database commit time. Count distinct (source ID, external posting ID) pairs in each hour from validated, successful, complete scans whose observations and checkpoint committed. Count an unchanged listing once per hour even if polled four times. Exclude retries, duplicate pages, failed or partial scans, cached responses without listing evidence, stale writes and synthetic seed imports. Keep fixture and live runs in separate reports.

Report separately the total raw rows, completed observations, distinct canonical vacancies seen, first-ever canonical discoveries, updates, unchanged records, closures, reopenings, likely republications and relevant direct-employer matches. If two boards list one opening, that can produce two source observations and one canonical vacancy. Report publication date separately from first sighting. Leave unknown dates null.

| Planning dimension | Target | Verification |
| --- | ---: | --- |
| Company registry | 500,000 | Distinct company IDs after repeat import |
| Source registry | 10,000 | Verified employer–board associations with provenance, count enabled separately |
| Historical vacancies | 5 million | Distinct canonical vacancies, excluding versions and aliases |
| Sustained collection | 5,000/hour | Each of three consecutive measured hours passes independently |

## System boundaries

```mermaid
flowchart TD
    A["SIRENE and permitted domain evidence"] --> D["Source discovery"]
    D --> R[("Source registry and policies")]
    R --> S["Scheduler and shared budgets"]
    S --> Q[("PostgreSQL task queue")]
    Q --> W["Collection workers"]
    W --> P["Authorized feeds and boards"]
    P --> V["Page validation and scan staging"]
    V --> L["Job lifecycle tracking"]
    L --> J[("PostgreSQL jobs, observations and outbox")]
    J --> E["Export worker"]
    E --> H[("Parquet history")]
    H --> K["DuckDB reconciliation and analytics"]
    J --> M["Search and matching"]
    V --> F["Source health and backoff"]
    F --> S
```

Follow [V1 boundaries](ARCHITECTURE_V1.md), [ATS contracts](ATS_ENGINE.md) and [source policy](../DATA_SOURCES.md). One backend image provides API and worker entry points. Jobs owns lifecycle writes. Collection owns scan state. Analytics cannot change operational state.

## 1. Source Discovery Engine

1. Incrementally import permitted SIRENE snapshots with DuckDB. Retain the snapshot version, SIREN, establishment SIRET, location and industry where permitted. A company record alone gives no recruitment URL.
2. Resolve a candidate domain from permitted directories or curated evidence. Verify legal identity and follow approved career links to a provider, region and board ID. Store evidence reference, confidence, checked time, expiry and reason. Quarantine ambiguous, disputed or shared boards pending revalidation.
3. Keep verification and collection permission separate. Record allowed hosts, routes, methods, fields, credentials reference, rate and credit limits, retention, review date and owner approval. Unknown or expired policy disables scheduling. Check again at dispatch and before publishing results.
4. Revalidate changed domains and redirects. Restrict outbound destinations to approved public endpoints, deny private and metadata addresses and validate every redirect. Bound response size and time. Treat content as untrusted. Never execute instructions embedded in postings.
5. Measure the funnel from companies to verified domains, verified boards, enabled sources and recently successful scans. Report failed verifications and yield by tier. A revoked mapping stops new work and suppresses unsupported hiring signals.

## 2. Distributed Job Acquisition Engine

Start with bounded Python workers and PostgreSQL tasks. Reuse integrated reservation code from [CO-010](https://github.com/mohamedalighouma/careerops-ai/issues/10). Keep the fixture transport isolated. Add independently disabled HTTPX adapters for permitted listing APIs, starting with Lever and then a second provider such as Greenhouse. Reuse [CO-006](https://github.com/mohamedalighouma/careerops-ai/issues/6) for contracted feeds. Only use permitted site-specific HTML extraction when no feed suffices.

- Schedule due boards with weighted fairness and aging. Start from the [tier intervals](ATS_ENGINE.md#scheduling-and-costs). Shorten intervals after meaningful changes within policy. Lengthen after repeated unchanged scans. Add jitter and reserve separate discovery capacity.
- Claim a source atomically with a stable run ID, expiring lease and increasing fencing token. Reserve shared provider, host and daily request/credit budgets before dispatch, including retries. Reject competing or stale writers. Never hold a database transaction across live network calls.
- Fetch bounded pages with cursor or offset checkpoints, timeouts and conditional requests where supported. Honor Retry-After. Retry transient errors with capped exponential backoff and jitter. Suspend on denied access, repeated schema errors or exhausted budgets. Quarantine failed runs with sanitized reason codes.
- Stage by run and page. Validate identities, cursor progress, duplicates and authoritative completion. Distinguish incremental deltas from full snapshots. Only a complete authoritative snapshot supplies missing evidence. Reconcile deltas with periodic full scans.
- In one short transaction verify lease and policy, apply validated changes, store observation keys, finalize the cursor, mark the run successful and append outbox events. Acknowledge after commit. Replaying a committed run returns its prior outcome. Discard abandoned staging after its retention window.

### Capacity model and horizontal scaling

For each tier estimate eligible observations/hour as boards due per hour × mean distinct listings per board × successful scan fraction, then remove repeated keys. Model HTTP requests separately using measured pages including terminal pages, detail fetches, retries and discovery.

| Illustrative tier | Boards | Interval | Listings per scan | Expected observations/hour before losses |
| --- | ---: | ---: | ---: | ---: |
| Priority | 500 | 1 h | 5 | 2,500 |
| Active | 1,500 | 6 h | 8 | 2,000 |
| Regional | 4,000 | 24 h | 6 | 1,000 |
| Long tail | 4,000 | 168 h | 3 | 71.4 |

This example assumes all boards are enabled and evenly staggered. About 940.5 scans/hour yield 5,571.4 observations/hour on average. At 90% effective yield that falls to 5,014.3. At 85% it falls to 4,735.7. For 20% headroom target 6,000 effective observations/hour by adding productive authorized sources. Polling the same listings faster cannot fill the gap.

Measure service time and queue age by provider. Estimate required concurrency as ceiling(due scans/second × mean scan seconds / 0.7), then cap by per-host limits, connections, memory and credit budget. Scale out only for sustained eligible backlog. Drain gracefully when idle. Stop claiming when database latency, exporter lag or errors exceed configured limits. Never add workers to compensate for provider throttling.

## 3. Job Lifecycle Tracking Engine

Resolve (source, external ID) to an alias first. Store source URL, application URL, employer evidence, title, location, contract, remote policy, permitted salary and skills, source timestamp, first/last seen, content hash and parser version. Normalize text and units before hashing. Preserve the original value where allowed. Exclude fetch timestamps from the content hash.

| Evidence | Action |
| --- | --- |
| First reliable presence | Discover a canonical job or attach a verified alias |
| Same content | Refresh last seen and record observation without a new content version |
| Material change | Append a version and emit one update for the change |
| Absent from a complete authoritative scan | Mark the alias missing and retain the first miss time |
| At least two distinct complete misses and 48 hours since first miss | Close that alias under the default policy. Keep the job open if another authoritative alias remains open |
| Timeout, partial scan, stale snapshot or access loss | Record source health. Never infer closure |
| Reliable later presence with the same ID | Reopen the alias and preserve prior closure history |
| New ID resembling a previous vacancy | Record a possible republication with evidence. Require a stable requisition match or reviewed confirmation before linking |

Use deterministic lock order for shared jobs. Preserve newer content when delayed scans arrive. Test simultaneous alias closures, same-title jobs at different locations, distinct requisitions and replay after a worker crash. Keep uncertain matches separate and make incorrect links reversible.

## Big Data storage and recovery

PostgreSQL is authoritative for current jobs, aliases, run outcomes, recent observations, versions, checkpoints and outbox events. Index due time, source alias identity and observation time. Benchmark monthly observation partitions and batched writes before introducing them. At the target, 120,000 observations/day gives 43.8 million/year over 365 days. Size storage from measured compressed bytes per observation plus versions, indexes, backups and replication.

| Parquet layer | Contents | Consumer |
| --- | --- | --- |
| Bronze | Allowed source evidence, run ID, retrieval time, checksum and parser version. Default to metadata only when raw storage is disallowed | Audited replay where permitted |
| Silver | Typed observations, alias mappings, deduplicated versions and lifecycle events | DuckDB reconciliation and backfills |
| Gold | Daily vacancy counts, source coverage, skill trends and hiring activity by region | Market analysis and status summaries |

Partition by UTC date and provider. Avoid one file per employer. Compact small files and publish immutable batches through a versioned manifest containing schema, source watermark, row counts and checksums. Advance the export checkpoint only after validation. Retry with the same batch key. Readers consume published manifests only. Reconcile distinct IDs and event totals in DuckDB against the same PostgreSQL watermark before pruning.

Enforce field-level policy, restricted access, encryption, per-source expiry and deletion through every layer. Exclude private CVs, messages, credentials and unnecessary contact data. Redact logs. On revocation quarantine affected data, apply deletion rules, regenerate derivatives and prevent restoration of deleted records. Replay into isolated tables with notifications disabled. Compare hashes and totals before switching readers. Roll back to the last valid permitted manifest on failure.

## Delivery sequence and operations

1. **V1 local.** Reuse PostgreSQL, Docker Compose, DuckDB and local Parquet. Integrate the verified fixture registry and scheduler with one worker, then test multiple processes against the same limits. No live endpoints or paid resources by default.
2. **V1.5.** If controlled tests identify queue contention after tuning, extract collection behind the existing outbox contracts. Shadow RabbitMQ delivery with writes disabled, compare IDs and lag, then transfer one source partition at a time with a single writer. Stop consumers and return ownership to PostgreSQL on divergence.
3. **V2.** Consider separate discovery, collection and analytics deployments only for measured scaling or isolation needs. Kubernetes/KEDA may scale on eligible queue depth and oldest due age with min/max replicas, cooldown and global provider caps. Preserve lifecycle ownership and idempotent event consumers. Require separate deployment approval.

Expose eligible queue depth, oldest due age, p50/p95 collection lag, errors, 429s, exhausted budgets, lease expirations, quarantine volume, deduplication rate, export lag and bytes retained. Report cost per 1,000 successful observations and per new relevant vacancy, using unavailable for zero denominators. Stop paid requests at the approved cap, default zero. Pause affected providers on policy drift. Drain workers and preserve committed cursors before rollback.

## Acceptance and evidence

Run sequential slices under [CO-018](https://github.com/mohamedalighouma/careerops-ai/issues/31). Follow the [backlog](../../BACKLOG.md) and [operating contract](../../AGENTS.md).

1. Build a deterministic offline workload with fixed seed, simulated latency, paginated listings, duplicates, closures, unchanged records and failures. Reuse 500,000 companies and 10,000 verified fixture boards. Run at 1 million and then 5 million historical vacancies. Keep the short CI smoke run separate from the full benchmark.
2. After warm-up, run three consecutive full UTC hours in real elapsed time at the larger scale. Require at least 5,000 qualifying observations in **each** hour. Compare database counts with fixture ground truth. Require zero duplicate committed keys per run, false closures, quota overruns and lost acknowledged writes. End with no increase in overdue work relative to the start.
3. Separately inject 429s, interrupted pagination, lease expiry, worker crashes before and after commit, database restart and failed export publication. Verify safe retries, bounded queues, recovery and replay equivalence. Report degraded throughput honestly.
4. Save the command, commit, seed, host resources, concurrency, dataset sizes, UTC windows, hourly counts, queue age, p95 latency, CPU, peak memory, storage, request totals and costs. Link the report from the issue and [dashboard](https://github.com/mohamedalighouma/careerops-ai/issues/26). Keep raw datasets out of Git.
5. For a live pilot, obtain separate approval for named sources, terms, retention, access, request limits and spend. Start with a small Montpellier cohort and a tested stop switch. Expand only with measured yield and healthy sources. State live capacity only after repeating the hourly gate on permitted live data.
