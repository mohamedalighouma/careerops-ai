# ATS and company discovery — P0 design

## Scheduled receipt verification

gh13 stores the scheduled observation time. gh14 stores the expected
listing digest on successful scheduled runs and resolves the original
transaction commit time separately. The digest covers source and run UUIDs
followed by SHA-256 of each UTF-8 external ID and the associated job UUID,
ordered by the external ID bytes. This detects inconsistent database rows.
It does not authenticate a publisher or protect against changes to both
the reference digest and its inputs.

Capture commits before counting. Hourly counts and Lever archive reads
reject incomplete, mismatched or unverified receipts before deduplication.
Moving a receipt to another time window invalidates both windows. The
archive still filters to Lever before limiting rows. Receipt integrity
alone grants no export rights and does not establish a legal employer.

Drain workers and back up the fixture database before migrating. Existing
receipts cannot be backfilled from mutable rows. Windows containing them
may be unavailable for counting or replay. Retain the prior database for
historical inspection and establish new evidence through fresh scheduled
scans. Downgrading to gh12 removes the new evidence. Restore with the guard
matching the schema revision and keep restored receipts quarantined.

## Employer registration on scheduled scans

Drain workers before upgrading gh04 to gh12. New reservations capture the
company UUID and career observation time from the same statement that locks
the selected queue rows. Every transport attempt and completion must still
match that registration. Renewal, a rival claim or revoked evidence can
invalidate a lease. Wait for expiry and reserve again without refunding
prepaid usage. Historical records keep their original identity. Legacy
charges have neither field and cannot authorize work. Do not infer them
from the latest registration.

For rollback stop workers and retain a backup. Downgrading to gh04 removes
the two provenance columns and cannot reconstruct them on re-upgrade.
Use the matching quarantine restore script for each schema revision.

## Shared fixture workers

Call dispatch_fleet with enable_fixtures=True, distinct source UUIDs and mock transports, at most 100 boards and one to five worker slots. Use one dispatcher. The limit applies within that invocation. Each wave runs at most one board per provider and rotates pending providers. High database latency stops all pending work. Local errors, cooldown or quota exhaustion stop only that provider. A rejected completion leaves its lease fenced. FleetInterrupted carries known outcomes. Reconcile unknown commits against reservations before retrying. CI runs tests/fleet_integration.py with FIXTURE_FLEET=1 on a separate fresh database.

Only Lever receipts enter the fixture archive. Select the provider before applying the partition limit or testing unresolved timestamps. Keep all Lever authorization and withdrawal checks. Other providers retain operational observations independently.

### Reservation history

Migration gh04 adds scan_reservations. Drain any active leases first because legacy tokens have no matching ledger row. Each new reservation stores a SHA-256 token fingerprint, provider, source, UTC timestamp and prepaid request and credit amounts. Completion links the run in the same transaction as the queue advance. Use reservation_usage with a provider and timezone-aware start inclusive and end exclusive. Outcomes reflect the current lease state. Completed includes failed scans that completed their lease. Pending and abandoned charges are never refunded automatically. Unmeasured attempts remain unknown. Downgrading to gh03 drops the ledger.

### Request accounting

Migration gh03 records request_attempts including timeouts and retries on committed ATS scans. request_retries is a subset. Scheduled Lever runs also store reserved_requests, the prepaid upper bound. An interruption before the first request due to a provider pause or expired registration records zero attempts and retains the charge. Legacy and unmeasured records have null counters. A crash before commit can leave a reservation without a run, so summing runs alone cannot establish total spend. Downgrading to gh02 drops these measurements.

Apply sudden drop checks only to full-board snapshots. A smaller Ashby or Recruitee response remains valid for positive updates.

### Sudden drops in board listings

When at least two open aliases were visible at the last successful observation and a full scan returns no listings, record unexpected_empty. For a nonempty snapshot, record unexpected_shrink when the listing count is at most one quarter of the last visible count. This provisional fixture threshold uses counts so a republication with new IDs can succeed. Preserve the cursor, receipt history and missing counters in both cases. Scheduled scans use normal failure backoff and disable that board after two consecutive drop outcomes, including a mixture of empty and reduced snapshots. Confirm ownership, permission and provider evidence before re-enabling a suspended board. A genuine shutdown requires review. A real mass reduction can trigger review. Smaller omissions and replacements that mask a drop can still escape detection. Single-job boards retain the existing repeated absence and grace-period rules.

Ashby and Recruitee only upsert returned listings. Empty or shortened lists cannot increment absence counters, close jobs or generate replacement hints. A successful response records the scan time without proving complete coverage. Listings can remain stale until independent evidence is available.

### Offline board adapters

Use explicit enable_fixtures=True and httpx2.MockTransport. Ashby accepts listed posts only. Recruitee checks published job offers and tenant-specific links. Neither fixture has a mandatory total, so a structurally valid but silently shortened list cannot prove completeness. A known Recruitee revision cannot disappear on refresh. SmartRecruiters checks PUBLIC list offsets and totals, derives detail paths locally, and requires each detail to match its list identity. Budget for every page, detail and retry. A caller may pass RequestCounts to inspect attempts and retries in memory and before_followup to stop before additional requests. All five adapters support opt-in scheduled mock batches. SmartRecruiters reserves 100 credits per scan. Two list pages plus 98 detail responses exhaust the budget. A retry consumes one of those attempts, so an incomplete scan cannot publish any of its changes. No credentials or live authorization are included.

The source registry is the central contract between company discovery and collection. SIRENE identifies legal entities and establishments, not recruiters or ATS endpoints. Registry size, verified source count, active vacancies and relevant opportunities are distinct measurements.

## Discovery

1. Select relevant active registry entities with authorized diffusion; start with 200 validated regional targets as a planning goal.
2. Discover official domains from authorized search or business evidence. Match SIREN, legal name/location and official references; keep ambiguous associations unverified. Record evidence URL, retrieval time and confidence.
3. Inspect permitted career pages and linked ATS boards/structured JobPosting data. Identify provider, tenant/board/site and regional host, using documented APIs or approved feeds. Validate against the company; never assume a guessed slug is verified.
4. Register the source with its policy/terms review, collection allowed flag, geography, quota, priority, last success, failure status, next due time and checkpoint. Default disabled; revalidate periodically. No credentials in URLs.
5. Distinguish published jobs from hiring signals (company growth, repeated recruitment, BODACC evidence). Signals are not vacancies.

## Provider contract

Initial scope: CO-004 (#4) fixture-backed Lever. Its handoff requires skip/limit pagination, bounded retries, original URLs, supplied timestamps, idempotency and complete-scan closure rules. Preserve that scope rather than expanding the first PR.

```python
class JobProvider(Protocol):
    async def fetch_page(
        self, source: CareerSource, cursor: str | None
    ) -> JobPage: ...
```

The proposed JobPage includes observations, next cursor, explicit end-of-scan evidence, sanitized errors and request accounting. Adapters validate provider-specific records; collection owns the scan lifecycle; jobs owns canonical writes. Job fields include provider/external ID, source/tenant, title, description (where licensed), employer reference, location, remote/contract, salary/currency, published_at if supplied, observed_at, canonical/application URL, content hash and provenance. Nullable unknowns; no invented dates or salary. External IDs are scoped to a verified source. UTC for storage, Europe/Paris presentation.

Provider candidates: Lever, Greenhouse, Ashby, SmartRecruiters, Recruitee, French-market ATS and other permitted feeds; Workday or custom sites only where authorized. Verify each endpoint, policy, limits and regional deployment before live use. References for validation: [Lever](https://github.com/lever/postings-api), [Greenhouse](https://developers.greenhouse.io/job-board.html), [SmartRecruiters](https://developers.smartrecruiters.com/docs/posting-api), [source policy](../DATA_SOURCES.md). Public accessibility is not unrestricted permission.

## Consistent scan algorithm

```mermaid
flowchart TD
  D[Due verified source] --> L[Claim scan lease]
  L --> F[Fetch and validate bounded page]
  F --> N[Normalize and stage observations]
  N --> Q{More pages?}
  Q -->|Yes| F
  Q -->|No| V{Complete and valid?}
  V -->|No| X[Failed or partial; no closure or success checkpoint]
  V -->|Yes| T[Atomic completion: observations, missing policy, checkpoint and outbox]
  T --> R[Release lease and record health]
```

Use a stable run_id, source-specific lease/fencing and bounded page/record/time limits. Detect repeating cursors, duplicate pages, malformed responses, partial results and unexpected empty feeds. Avoid counting a rerun of an already committed scan as a distinct missing observation. New valid observations may be staged or committed idempotently; partial scans cannot advance the complete-scan cursor, mark unseen jobs missing, or close vacancies. Complete-scan success and missing/closure updates are transactional. Preserve distinct observations, ignore stale updates, enforce alias identity. A failure remains visible in ingestion history with a redacted error; reconcile ambiguous outcomes.

## Identity and vacancy lifecycle

Canonical job UUID independent of source. Unique (source_id, external_id) mapping to one canonical job. Same source ID and newer hash → update, not duplicate. Match cross-source candidates using canonical URL, verified employer, title/location and similarity; uncertain matches remain separate for review. Preserve all aliases and timestamps.

Use DISCOVERED → ACTIVE, updates as events (or UPDATED transitional state), MISSING only after a complete scan, CLOSED only on explicit reliable closure or repeated distinct successful scans after configured grace, REOPENED on fresh reliable presence. A canonical job stays active if other authoritative current aliases show it open. Missing/closed state per alias is distinct from canonical lifecycle. Failed scans, 429/5xx, stale snapshots and interrupted pagination never prove closure. Document thresholds and multi-source conflict precedence.

## Scheduling and costs

| Tier | Illustrative interval, subject to provider policy |
| --- | --- |
| Priority Montpellier tech sources | 15–60 minutes |
| Regional active recruiting | 1–3 hours |
| High-potential French sources | 6 hours |
| Other verified sources | Daily/weekly |
| Dormant or unverified | Revalidation weekly/monthly, not continuous job crawling |

Respect Retry-After, per-host/provider concurrency, bounded retries with jitter, timeouts, conditional requests when supported, circuit breaker and daily request/credit limits. No rate-limit circumvention. Budget discovery separately from recurring scans. Estimate requests = sum of source scan frequencies × measured pages + retries + discovery. Registry capacity 500k companies is not a requirement to scan 500k sites per day. Store permitted raw references only as needed and apply retention.

## Quality gates

Fixture tests: single/multi-page, duplicate and malformed pages, repeat cursor, timeout/429/5xx, interrupted scan, stale observation, idempotent retry, conflicting aliases, repeated successful missing scans and grace, reopen, multiple aliases, transactional checkpoint rollback, simultaneous workers and rate/budget cap. Use disposable PostgreSQL integration tests. Track source health, last success, p50/p95 collection lag (only where posting date is known), coverage, unique relevant jobs/week, duplicate precision and cost per relevant job. A real pilot requires owner authorization, validated source policy, bounded requests and evidence; fixtures do not establish national coverage.
