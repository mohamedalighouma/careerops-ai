# Company domain evidence

## Offline ATS registration

A verified employer domain and corroborated career page can identify a Lever, Greenhouse, Ashby, Recruitee or SmartRecruiters fixture. Match exact hosts and tenant identifiers. The boards and job-boards Greenhouse hosts share one identity for each tenant. Conflicting owner evidence fails validation, and competing current company claims block registration even without a rival registration. Registration records the fixture API endpoint and provenance. It never creates a queue or grants collection rights. All five providers qualify for scheduled fixture reservations. Pass the lowercase provider name, e.g. provider="ashby", to run_batch or dispatch_fixtures with explicit fixture enablement and mock transports. Each Greenhouse, Ashby or Recruitee scan reserves two credits for one request and one possible retry. Lever reserves six for three pages with one retry each. SmartRecruiters prepays 100 credits for a shared ceiling of 100 list, detail and retry attempts. With 50 results per page, 98 listings fit only if no retries are needed. A failed scan retains the prepaid reservation. A 429 pauses that provider. A rival mirror claim removes eligibility and enabled coverage. Before each wave, dispatch checks database latency and failed scans for the selected provider in the last five minutes. Export lag applies only to Lever, the sole archive provider.

## Offline coverage snapshot

Call `backend.discovery_coverage.discovery_coverage(conn)` on the fixture database for a single statement-time snapshot. Active companies form the denominator. Verified and corroborated count current positive domain and career evidence. Disputed counts companies sharing a corroborated board, including unregistered rivals. Registered counts exact links to the current career check, even if expired or revoked. Expired counts those links whose domain evidence is at least 30 days old. These diagnostic groups overlap.

Eligible uses the collection reservation identity and permission query. Enabled further requires an enabled queue entry for the matching provider. Neither count guarantees available quota, an unexpired lease, live permission or current job postings. The report returns only counts and the PostgreSQL statement timestamp. It makes no writes and does not trigger collection.

### Scale reproduction

Use the [short disposable setup](engineering/CAPACITY.md) with `-e FIXTURE_WINDOW=coverage` before `checks python`. A fresh database receives 500,000 active fixture companies, 10,000 verified registrations and 20 enabled boards. The test makes no transport requests and reads three snapshots under a 30-second statement timeout each. Durations exclude fixture setup. On 2026-12-16 these took 1.289, 1.289 and 1.409 seconds. These synthetic proportions are test inputs, not estimates of real board coverage.

CO-011 starts with offline verification. Only synthetic directory results are
supported. No network client, real domain, credential, crawl, schedule or
collection permission is involved. A verified result applies to this fixture
directory only. It is never a hiring signal or an authorization to fetch a URL.

## Run against a disposable migrated fixture database

After importing the synthetic company from tests/test_sirene.py, call the
following with a SQLAlchemy engine. The UTC instant must follow the registry
snapshot and cannot be in the future.

```python
from datetime import UTC, datetime

from backend.discovery import discover, verified_domain

results = {
    "001234567": [
        {
            "siren": "001234567",
            "legal_name": "Synthetic",
            "url": "https://sample.invalid/legal",
        }
    ]
}
discover(engine, results, datetime(2026, 4, 1, tzinfo=UTC), budget=1)
with engine.connect() as conn:
    assert verified_domain(conn, "001234567") == "sample.invalid"
```

The key identifies the company queried. Each value is one complete directory
result, with up to ten entries. Omit failed lookups. An empty list means the
lookup completed without a match. Set an explicit budget of 1–50 company
lookups per invocation. Oversized batches fail before any database writes.

## Decision and replay

- Accept only an active company, a matching nine-digit SIREN, a legal name
  matching after case folding and whitespace normalization, and one distinct
  domain. Only canonical HTTPS legal notices on a single label under .invalid
  are valid. No suffix guesses, redirects or query parameters.
- An absent identifier without corroboration, no results or multiple candidate
  domains leave the match uncertain. A different identifier, name or existing
  company domain records a conflict. The company record remains unchanged.
- Lock target companies in UUID order and append evidence atomically. Store
  the provider, registry timestamp and identity, UTC observation, reference
  rows and decision reason. Ignore earlier observations within the snapshot
  and identical latest replays. Different evidence for the latest instant
  aborts the batch. Use a later observation for revalidation.
- Read only the newest decision. A newer conflict or uncertainty suppresses a
  previous match. A changed registry snapshot, identifier, name, inactive
  company or incompatible assigned domain invalidates the lookup.

## Operations

Migration 0005 adds domain_checks with a company and observation primary key.
Revert discovery callers before downgrading to 0004. Downgrade drops discovery
history and preserves registry records and source settings. Use disposable
databases for rollback tests. No retention period for real data is approved.

Run the unit suite and tests/discovery_integration.py against a fresh database.
The integration test imports synthetic Parquet, exercises replay and revocation,
and leaves an existing domain for CI to verify after downgrade. Before a live
pilot, separately review the provider, evidence authority, retention, shared
domains, daily quotas, expiry and outbound access. Policy registration, additional providers and
recurring validation remain open under #11.

## From a verified domain to a Lever board

Using the synthetic company and domain verified above, provide two complete
HTML fixtures and a separate synthetic directory mapping board URLs to SIRENs.

```python
from backend.careers import current_board, inspect_careers

board = "https://jobs.lever.co/independent-tenant"
pages = {
    "https://sample.invalid/": '<a href="/jobs">Jobs</a>',
    "https://sample.invalid/jobs": f'<a href="{board}">Open roles</a>',
}
inspect_careers(
    engine,
    "001234567",
    pages,
    {board: "001234567"},
    datetime(2026, 4, 2, tzinfo=UTC),
)
with engine.connect() as conn:
    assert current_board(conn, "001234567") == board
```

The parser reads only simple fixture markup and explicit anchor links.
It accepts one distinct same-origin /jobs, /careers, /recrutement or /carrieres
path, root-relative or absolute. The next page must link to one distinct
supported board identity with the tenant syntax used by the adapter.
An independent fixture entry for that identity must supply the same SIREN.
There is no network transport, browser, script execution or URL guessing.

Each check allows two pages, 65,536 characters per inspected page, 64 links
per page, 512 characters per link and one board identity check. Missing required
pages, unsupported tags (including script and style in any form), ambiguous
href attributes or budget errors abort the
transaction. Only supply complete fixtures. This parser does not verify HTML
completeness, browser rendering, ownership in the real world or live policy.

An absent or ambiguous link, missing owner or conflicting identity produces
a negative decision that suppresses an earlier match. The database keeps the
decision, domain reference, UTC instant, selected canonical links and synthetic
owner where available. Raw HTML is discarded. Older scans are ignored within
a domain snapshot. A different decision at the latest timestamp is rejected.
Even a successful domain refresh requires a new board check. The candidate
never grants collection permission, creates jobs or modifies source cursors.

Migration 0006 adds career_checks. Stop readers and writers before reverting.
Downgrade to 0005 drops career history and retains domain verification.
CI exercises tests/careers_integration.py and checks domain evidence after
rollback. Further providers, policy controls and live verification require
separate work.

## Offline source registration

After domain and career verification, call `register_fixture(engine, siren, now)`
with an aware UTC observation time. The fixture policy uses a provisional
30-day interval from the domain check, the older link in the evidence chain.
At the boundary refresh both checks before registering again. A new source
uses the provider API URL and the existing fixtures-only policy. A locked
source row serializes competing claims. A conflicting historical owner,
kind or policy requires manual reconciliation. Replay preserves cursors,
jobs and provenance. Registration grants no permission to fetch.

`due_for_revalidation(conn, now, budget=10)` returns up to 1–100 SIRENs,
oldest domain check first with SIREN as tie breaker. It reads current
evidence only. Revoked or superseded decisions drop out of the list.
It neither schedules work nor performs network requests.

For more than one page use `revalidation_page(conn, now, budget=10, after=key)`.
Start with `key = None`. Keep the same UTC time for this pass. After inspecting
each item retain its returned key (domain timestamp and SIREN), even when
a fixture is temporarily unavailable. The next page starts strictly after
that key, so refreshing or removing earlier items does not shift the page.
Stop on an empty page or when the overall budget runs out. Restart from
the beginning on the next pass to revisit skipped or newly due companies.
The caller owns the checkpoint. Each query sees current evidence.

To renew, call `discover`, `inspect_careers` and `register_fixture` in order
with the same fresh observation time and complete synthetic inputs. Retry
the same inputs after an interruption. A new domain decision invalidates
the old board and removes it from this queue, so retain the in-progress
SIREN until renewal completes or a negative decision is recorded.

Migration 0007 links each registration to one source and an exact career
check. Stop writers and export registrations if needed before downgrading
to 0006. Migration 0007 also indexes board URLs to find competing claims. Index
creation may block writes on a populated career history. Downgrade drops
the links and this index. Source rows, collector state and
career checks remain. No automatic reassignment or live provider is enabled.

## Synthetic hiring signals

`fixture_signal(conn, siren, now)` returns the registered source ID, public
board URL, scan time and count of distinct visible jobs. It requires a
current verified fixture registration and a successful scan at or after
the career check, less than 24 hours old in UTC. The 24-hour window is
a provisional fixture default. A missing listing stops contributing on
the first miss, independently of the collector's grace period for closure.
A job explicitly assigned to another company is excluded. No result means
insufficient positive evidence. This query makes no employer assignments
and sends no alerts. It cannot establish real hiring activity.

### Conflicting claims

A registration or signal requires an uncontested board. Look up companies
that have ever corroborated this URL, then compare their latest decisions
against current verified domains. Suppress the signal and reject registration
if another company still corroborates the same board, including when it
has never registered. A superseded or revoked rival claim stops blocking
the original company. The historical source binding still prevents automatic
transfer. Resolve ownership outside this fixture workflow before any live use.

### Offline incremental yield (#31)

Run python -m pytest -q tests/test_source_yield.py. Supply backend.source_yield.measure
with acquisition-ordered samples for one region and window, plus prior canonical
job IDs. Filter to active, relevant vacancies first. Keep fixtures and live data
separate and exclude project leads. Use confirmed shared job IDs only, leaving
unresolved matches as None. First observation receives credit, so keep the same
source order when comparing runs. Include empty and failed requests. Zero or
unknown denominators give no rate. This calculation neither resolves aliases nor
fetches data. No live yield has been measured.

Use confirmed_links with trusted active destinations only. Look up parsed
listing or alert URLs exactly in that index. Unknown redirects and URLs
claimed by multiple jobs remain unresolved even if a claim repeats.
The fixture test measures actual mock transport attempts including retries.
Feed pages stand in for attempts only in this single-page offline example.

For stored SmartRecruiters fixtures, snapshot_links takes the approved source
ID, exact last successful observation time and eligible job IDs. It excludes
missing and closed rows and checks board-wide conflicts before filtering.
An older timestamp cannot select superseded results. The caller still owns
employer verification, acceptable age and regional relevance. Reproduce in
tests/collection_integration.py with test_fixture_source_atomicity.

### Label-scoped Gmail fixture sync (#5)

Run tests/test_digest.py and tests/feeds_integration.py in the disposable
PostgreSQL suite. No mailbox client is installed by this change. Pass only
synthetic messages, approved fixture publishers and a trusted active France
catalogue to backend.collection.digest_store.sync with enable_fixtures=True.
The channel is gmail. The external key combines publisher and vacancy ID.
Message bodies, headers, query strings and thread IDs are never persisted.

The initial label listing and expired-history reconciliation must return a
complete window of at most 50 messages. Subsequent history calls start at
the last committed history ID. Oversized or incomplete windows fail closed.
Every body read requires CareerOps-Jobs on that message. Each success records
one attempt per listing or history call and per scoped body read. These are
logical fixture operations, not provider billing units. Failed transactions
roll back their counts. One synthetic label uses one locked source row.
A repeated notification does no work. A newer event containing old links
does not refresh or reopen listings. Unknown mirrors are unresolved.

The catalogue provides eligibility, city, title and any verified mirror URL.
Use exact destinations for synthetic attribution. Simultaneous ingestion
from different channels still needs canonical identity arbitration under #7.
No live OAuth, polling, push registration, pagination or outbound actions.
Disable the fixture entry point and revert the change to roll back.
