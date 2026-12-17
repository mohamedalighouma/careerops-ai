# Employer and duplicate evidence

A publisher is the origin of a lead. It does not identify a legal employer.
Only independently verified poster evidence can support a direct-only search.
An explicit title declaration can dispute an existing review. Missing labels,
competing claims and confidential client names never create a client identity.
A declared SIREN is a claim pending directory verification.

Use duplicate_suggestions on a complete cohort of verified postings. The
same legal poster, case-sensitive requisition, normalized role, location and
contract can produce a review hint. A disputed owner invalidates the batch.
No job, alias or score is changed. Removing evidence removes the hint on
recomputation. Never suppress a result on a suggestion alone.

## Reproducible synthetic evaluation

Run python -m pytest -q tests/test_employers.py tests/test_duplicate_review.py.
In 24 titles the classifier made 11 correct declarations (4 direct, 3 ESN
and 4 intermediary) and abstained on 13, including 4 missed labels. On
11 paired cases the rules suggested 2 of 4 expected pairs, missed 2 and
suggested none of the 7 negatives. No merges are performed. These small
fixtures do not establish precision on real vacancies.

## Digest candidate review

backend.digest_review.alert_candidates reads at most 500 approved synthetic
vacancies for an inclusive observation window. Provide the current catalogue
and allowed publishers from the fixture owner. The function checks the
source policy, active alias, publisher, public URL, city, title and posting
hash. Withdrawing the catalogue entry, marking it as a mirror or closing
the job removes it from results. The window uses the stored observation
time. A repeated digest does not refresh it.

Each candidate separates channel, publisher and original URL. The legal
poster list is empty by design. Keep these records out of verified-only
results until current independent ownership evidence is available.
No message data is exposed. Verify with test_digest_checkpoint_and_recovery
in tests/feeds_integration.py against a disposable migrated database.

## Reversible poster lookup

Use resolve_batch for up to 100 job IDs or resolve_shortlist for up to
three ranking lanes of 100. Only current synthetic Lever aliases qualify.
Each alias needs one uncontested company, a current registration matching
the reserved company and career revision, an unblocked export grant, a
complete committed snapshot and matching posting content. Missing evidence
or conflicting aliases produce an abstention. An explicit client disclosure
can reference a separate active directory entry by matching SIREN and legal
name. It cannot change the poster or establish a direct hiring relationship.

For database-backed duplicate review use review_duplicates on the entire
company cohort. Stop on incomplete evidence or budget exhaustion. A third
matching job beyond the displayed page invalidates an apparent pair.
No lookup writes a job owner, merges listings or sends messages.

Migration gh17 follows gh14. It stores the commune and originating registry
run for each new or refreshed site. Imported companies need a site from a
successful current department snapshot matching the company observation
date. Reimport trusted snapshots for legacy sites. Only standalone synthetic
fixtures with no establishment rows retain their separate fixture evidence
path. Undated legacy sites cannot authorize scheduling or attribution. A
trusted reimport must first establish current site evidence. No live registry coverage is implied.

Run tests/employers_integration.py on a fresh isolated database as in CI.
The tests cover the full synthetic import-to-poster path, same-day withdrawal,
late renewals, content changes, conflicting owners and ambiguous duplicates.
Drain workers and retain a backup before downgrading to gh14. Downgrade
removes site provenance and the composite index. Use the matching restore guard.
