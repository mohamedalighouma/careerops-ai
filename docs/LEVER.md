# Lever fixture adapter

### Scheduled provider delays

A scheduled 429 stops the scan immediately. A missing Retry-After sets a 60-second cooldown. Invalid or unsupported delays suspend the provider pending review. Migration gh02 stores these controls on scan_quotas. A shorter delay cannot shorten the existing deadline. The cooldown commits before recording the failed run so it survives rejected lease completion. Existing reservations remain charged. New reservations and scheduled page or retry requests check the shared state. Requests already in flight cannot be recalled. Downgrade loses cooldown and suspension state. Stop workers first and restore restrictions before restarting.

### Complete fixture responses

Offset scans require a terminal empty page. Optional X-Total-Count values must agree across pages and match the final number of unique postings. This is a synthetic fixture convention. A count alone never ends pagination. Conflicting continuation headers, duplicate JSON keys, nonstandard numeric constants, unsupported content coding or a mismatched Content-Length fail the scan. Use plain JSON and measure body length in bytes. Failed scans cannot add missing observations. Request, page-size and retry budgets require integers.

The [Lever Postings API](https://github.com/lever/postings-api#get-a-list-of-job-postings)
describes JSON listing requests using skip and limit, posting IDs, titles and
hosted and application links. This implementation accepts only HTTPX2
MockTransport. There is no live entry point, credential, scheduler or application
submission. No employer or salary is inferred.

## Collection contract

Call backend.collection.service.collect with a disposable SQLAlchemy engine,
a Lever instance and a timezone-aware scan instant. See tests/collection_integration.py.
The instant identifies the scan. Retries of the same completed instant and older
scans are ignored. Failed scans may be retried. The source URL is the board identity.

- Only the global fixture host and canonical board/ID paths are supported.
  No redirects, alternate domains or tracking parameters. Optional createdAt and
  postedAt are synthetic epoch millisecond extensions. Creation is never treated
  as publication. Missing dates stay unknown.
- Default page size 50, request budget 50 including retries, maximum 100 each.
  Any nonempty page advances by its actual count. Only an empty JSON array
  completes a scan. Duplicate IDs, malformed pages, oversized responses (over
  2 MB per fixture), permanent failures and exhausted budgets invalidate the scan.
  For unscheduled fixtures retry transport errors, 429 and 500/502/503/504 twice by default with exponential
  backoff and jitter. Respect numeric Retry-After up to 30 seconds. Defer the
  whole scan on unsupported or longer delays.
- A per-source row lock serializes bounded fixture scans. After validation,
  writers lock the board's existing jobs in UUID order before updating aliases.
  PostgreSQL READ COMMITTED gives each subsequent liveness check a fresh view
  of committed closures on other boards. Validated observations,
  provenance, run record and UTC cursor commit together. A handled failure writes
  only source registration and failed run metadata. Unexpected interruption
  rolls back. The adapter buffers the selected fields in memory and performs
  per-record writes. It is not benchmarked for national collection.
- First observation discovers a job. Subsequent observations activate, update
  or reopen it. Each missing alias needs at least two distinct complete scans
  and 48 hours since the first miss by default. Both thresholds must be met.
  Another unclosed alias prevents hiding the job. No cross-source fuzzy merge.
  The cursor marks a complete scan, not a provider-supplied snapshot guarantee.

## Verification and recovery

Run `python -m pytest -q`. Against an empty disposable migrated database with
POSTGRES_* set, run `python -m pytest -q tests/schema_integration.py tests/sirene_integration.py tests/collection_integration.py`.
Use the CI order. Tests create synthetic rows in the disposable database.

Revision 0004 adds nullable metadata and a zero-default counter to job_sources.
Plan for a PostgreSQL table lock. To roll back, stop collectors and revert code
first. Keep the additive columns when possible. On disposable databases only,
`alembic downgrade 0003` retains links but drops application URLs, creation
timestamps and absence evidence. It does not undo job changes. Restoring
populated data requires an approved verified backup.

Before any pilot verify employer ownership, provider terms and quotas, exact
host and timestamp semantics, URL variants, pagination consistency, retention
and current permissions. Add a separately reviewed transport with streaming
bounds, outbound controls, per-provider pacing and timeouts. Avoid holding a
transaction over network I/O. Require a trustworthy completeness signal before
allowing real closures. Offset pagination alone cannot guarantee snapshot consistency.
