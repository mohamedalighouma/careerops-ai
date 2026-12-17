# Job Radar fixture workflow

When a title declaration conflicts with the trusted review, direct-only search hides the result. Broader search shows the conflict reason in the review lane with employer status unknown. It cannot be recorded.

Use an isolated PostgreSQL database at Alembic revision 0017. The Python functions take trusted synthetic inputs. They do not read a mailbox or send notifications.

## Employer listings

Call `backend.radar.radar` inside a READ COMMITTED transaction with a UTC observation time, a title query, verified claims and reviews keyed by job UUID. Leave the subscription unset for a read-only preview.

- A review must match the poster's source, company, career verification time and content hash. The default direct-only filter requires an affirmative review. A title alone cannot verify the employer.
- Confirmed distances over 30 km from Montpellier and posting dates older than the freshness window (seven days by default) fail the regional filter. Missing distance or publication evidence requires review. First seen is separate from publication time.
- The lexical cursor scans past excluded candidates. Ranking considers at most 100 primary candidates and up to 100 review candidates encountered before that cutoff. Results include original posting links and reasons. Diversity can defer eligible candidates, so the first ten are not a global optimum.
- To record internal receipts, pass a trusted subscription UUID and the selected primary job IDs as a nonempty frozenset of strings. Omitting the selection records all primary results. Never accept a subscription identity from an untrusted request. A receipt records a canonical job once per subscription. It does not record delivery or an application.
- On `StaleDigest`, discard the selection and preview again. A competing writer can invalidate evidence or make the required locks unavailable. The receipt savepoint rolls back on a failed final check.

## Unverified alerts

`backend.digest_review.radar_alerts` returns no alerts by default. With direct-only disabled it filters an authorized synthetic catalogue by case-insensitive title substrings, trusted city distance and observation time. Observation time cannot establish the posting date. Unknown distances are omitted. Publisher and original link remain visible. These cards are preview-only and cannot enter employer receipts.

## Verification and rollback

Run `tests/radar_integration.py` on a freshly upgraded empty database separate from `tests/feeds_integration.py`. The latter exercises the synthetic Gmail path. See the [local browser demo](../frontend/README.md) for a disposable end-to-end exercise.

Stop fixture writers and preserve needed receipts before running `alembic downgrade 0016`. This drops the receipt table. Revert the corresponding code and restore guard together. Restoring a previous subscription without its receipts can make saved jobs appear new again.
