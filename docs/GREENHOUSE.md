# Greenhouse fixture snapshots

Use Greenhouse with enable_fixtures=True and httpx2.MockTransport. The default budget allows three attempts and 1,000 rows. The adapter verifies the full jobs list against meta.total before excluding prospect rows with null internal_job_id. It rejects duplicate post IDs, continuation hints, inconsistent response sizes, invalid timestamps and unexpected job URLs. Public post IDs identify jobs within a board.

Migration gh01 stores provider revisions in job_sources.source_updated_at separately from observation and publication. Future revisions, older revisions and changed content at an unchanged revision fail before applying any rows. An omitted job has no revision to compare. Closure still depends on repeated complete snapshots and the configured grace period.

Run pytest -q tests/test_greenhouse.py and the disposable PostgreSQL collection integration suite. No scheduler, live access, credentials or application submission are enabled for Greenhouse. Verify authorization, provider terms, retention and request accounting before any live pilot.

Downgrading to 0015 loses revision timestamps. Restore the corresponding collector and quarantine guard together. Revalidate source history before resuming.
