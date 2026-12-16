# Offline feed discovery

## Cross-scope conflicts

A new scope may repeat an external ID at the same observation time if the normalized posting hash agrees. A conflicting title, URL or provider timestamp at that same time raises `conflicting_feed_observation`. The whole incoming transaction rolls back, including earlier rows and the quota debit. Correct the fixture and retry that scope. The previous committed observation remains intact. Older observations cannot overwrite newer content. Completed same-scope windows remain ignored before parsing.

## Complete synthetic windows

Supply exactly one contiguous sequence of integer page keys starting at the provider’s first page. Boolean and floating-point aliases are rejected. The declared row count must be reached on the last supplied page. A zero-result window has one empty page. Extra pages, including empty ones, invalidate the entire window. The caller must retry with corrected data. A failed parse leaves both the previous scope checkpoint and the shared quota intact. An already committed window remains an ignored replay.

[CO-006](https://github.com/mohamedalighouma/careerops-ai/issues/6) uses synthetic dictionaries only. No transport,
credential handling or live access is implemented. Before any activation
verify provider terms, pricing, quotas, attribution, retention, supported
regions and owner approval.

| Fixture | First page | Response | Event time |
| --- | --- | --- | --- |
| [Adzuna search](https://developer.adzuna.com/docs/search) | 1 | results, count | created |
| [TheirStack search](https://theirstack.com/en/docs/api-reference/jobs/search_jobs_v1) | 0 | data, metadata.total_results | discovered_at |

Call backend.collection.feeds.discover with enable_fixtures=True, an
aware UTC upper bound and explicit page and record budgets. These are
local scenario caps, not provider pricing or entitlements. One call
accepts up to 100 pages and 10,000 rows, at most 100 per page. Count
every supplied row read before filtering. Require stable exact totals
for the synthetic window. Missing pages, duplicates, inconsistent totals,
invalid rows and exhausted budgets yield no checkpoint. Never use a
partial search to close jobs.

Provide a prior checkpoint for the same provider and query scope.
The caller supplies the bounded response window and must persist its
checkpoint only with successful ingestion. Replay includes 24 hours of
overlap for late arrivals. Upsert by provider and external ID. Older
arrivals require a backfill. The pure parser returns results in memory.
Search event times do not establish original publication dates.

Treat titles and URLs as untrusted. Keep the provider, ID, title, UTC
event time and HTTPS source URL. Ignore unrelated fields such as contact
details. Never follow links automatically, log raw responses or infer
employer identity from the feed. Tests use synthetic .invalid URLs.

## Database ingestion

Call backend.collection.feed_store.ingest with an engine, provider,
stable non-secret scope identifier, synthetic pages and UTC window end.
Also supply the two budgets and explicit fixture opt-in. Assign distinct
scope identifiers to different query parameters. The database stores a
SHA-256 scope digest. Use no personal data or secrets in scope identifiers.

A provider source lock serializes overlapping windows. Successful runs
record pages and rows read before overlap filtering. Window checkpoints,
job links and run evidence commit together. The same or older window end
for that scope is ignored. Another scope can discover additional IDs at
the same time. A stale listing cannot replace a newer observation. Missing
IDs do not trigger lifecycle changes. Adzuna created maps to job_sources.source_created_at.
TheirStack discovered_at maps to job_sources.source_discovered_at.
Both retain UTC provider evidence separately from observed_at, which
uses the window end. Neither field sets jobs.posted_at. Failed attempts roll back and require retry.
Each provider needs its own scan_quotas row keyed by adzuna or theirstack.
Without one, ingestion fails closed. One committed page consumes one
request and each input row consumes one simulated credit, including rows
outside the overlap. This is a fixture convention only. Lock the quota
before the provider source. Concurrent searches share the remaining
balance. Failed transactions and ignored replays do not debit it.
There is no automatic replenishment. A real network adapter would need
pre-request reservations and accounting for failed requests.

Migration 0009 follows 0008.
Stop writers and export checkpoints and discovery timestamps before downgrade.
Downgrade drops source_discovered_at. Dropping feed_windows
removes scope history but preserves sources, job links and run rows.
Restore checkpoints before resuming to avoid reprocessing completed windows.
