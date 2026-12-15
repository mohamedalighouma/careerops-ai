# Company domain evidence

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
canonical global Lever board with the tenant syntax used by the adapter.
An independent fixture entry for that exact URL must supply the same SIREN.
There is no network transport, browser, script execution or URL guessing.

Each check allows two pages, 65,536 characters per inspected page, 64 links
per page, 512 characters per link and one owner lookup. Missing required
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
