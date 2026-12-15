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
domains, daily quotas, expiry and outbound access. Career pages, ATS detection,
policy registration and recurring validation remain open under #11.
