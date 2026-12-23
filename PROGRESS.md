# Progress and agent handoff

#90 · Read-only Playwright inspection identified Datadog's embedded Greenhouse
and Doctolib's embedded Ashby applications. Both showed reCAPTCHA. Updated
the public inventory and regenerated coverage. The inventory consistency test
passed. No application or candidate data was transmitted during inspection.

#90 · Added an audited resolution for distinct requisitions held as possible
duplicates. Matching claims remain intact and each pair requires explicit
operator confirmation before retry. The worker checks duplicates before opening
the browser. Python 3.12 passed 57 standalone tests and Ruff passed on all
20 standalone Python files. Retested the queue after preserving reconciled
negative claims across later pre-submission failures. No live applications were
made in this increment. Next verify current CI and independent review.

#90 · Addressed independent review of Cegid upload and final-form controls.
The worker now persists an upload claim before transmission, checks live
ownership for each upload request and preserves uncertain uploads for operator
reconciliation. Final forms and payloads require the expected job identifier and
reject unrecognized hidden controls. Forms without an explicit identifier stop.
Python 3.12 passed 56 standalone unittest tests including local Chromium,
upload revocation, schema migration and crash recovery fixtures. Ruff passed
on all 20 standalone Python files. The SQLite claim tables gain a stage column
with existing claims preserved as submissions. No further
live submissions or paid services were used. Preserve the latest claim ledger
on rollback. Next obtain fresh independent review and CI on the current head.

#90 · Added a guarded Cegid DigitalRecruiters workflow for two reviewed
postings. Read-only checks verified the public job identities and consent
steps. Local Chromium fixtures cover upload, redirects, validation, final
submission, receipt handling and worker restart. Private application data
remains outside the repository.

Review corrections clear or block preselected optional consent, transact
feed ingestion on the worker connection, import uncertain legacy claims
before browser access and include reconciled confirmations in totals.
Rollback preserves the latest claim ledger. Regression tests cover each case.

The 100-target inventory retains observed and unverified levels. Lever forms
at Scaleway and Swile present CAPTCHA. Greenhouse, SmartRecruiters and Ashby
remain research only. Other platform adapters remain unimplemented.
Ruff check and format check passed on 21 Python files. Python 3.12 passed
50 standalone unittest tests, including Chromium fixtures. No migration or
paid API is required. Revert this increment to remove the Cegid workflow.
See [JobPilot](services/jobpilot/README.md) for limitations and recovery.
Next obtain independent review and current CI for the implementation PR.

#90 · Moved pilot into services/jobpilot. Independent Python CLI, local SQLite claims and loopback API. Extracted package ran 11 unittest checks with site packages disabled. Two live feeds yielded 63 records and six title/location matches. No live submissions or paid APIs. Next validate additional tenants and isolated synthetic browser forms.

#90 · France-wide pilot branch. Seeded 100 unverified names and isolated batch, local crash guard and single-form prototype. Python 3.12 unittest discovery for test_france_batch.py passed 8 tests. No browser, PostgreSQL, full CI, live application or paid service used. Next verify pilot tenants and integrate PostgreSQL claims after #89 review.

PR #89 correction. Reproduced remote cohort and PostgreSQL response failures. Suppress conflicting workplace counters while retaining jobs. The France remote control uses 40 remote observations and remains high. Ruff, pytest -q (457), reporting (15), isolated tests/radar_integration.py and tests/radar_demo.ps1 -Test passed. No migration or paid calls. Compute cost unknown. Next fresh independent review and CI.

Verified #88 merge 68b3803 equals the tested ce6d2ee files. Main CI 50145559243 passed. Cancelled status run 50145559293 was followed by successful refresh 50145588400 on the same revision. Regional trial 6a448c8 ready for independent review.
Local #9 and #35 on #88 candidate ce6d2ee. Adapted 79d5537 with reviewed national and remote scopes, separate deferred results, and region-bound receipt previews. Outside-France evidence excludes a posting even if distance conflicts. Remote searches suppress unverified alerts. Ruff, pytest -q (456), reporting (15), isolated Compose tests/radar_integration.py and Chrome via tests/radar_demo.ps1 -Test passed. No migration or paid calls. Compute cost unknown. Revert scope changes to roll back. Verify #88 integration before publishing.

PR #88 follow-up. Ten late metadata mismatches reproduced then fixed for submissions and clicks. Ruff, pytest -q (456), reporting (15), isolated PostgreSQL Radar and Chrome passed. No migration or paid calls. Compute cost unknown. Next fresh independent review and CI.

PR #88 correction. Reproduced four denominator failures and one PostgreSQL response failure. Known late vacancies remain in the population without contributing late values. Invalid targets supply no counter payload. Ruff, pytest -q (446), reporting (15), isolated tests/radar_integration.py and tests/radar_demo.ps1 -Test passed. No migration or paid calls. Compute cost unknown. Next fresh independent review and CI.

Verified #87 merge a0a816d and main CI 50140748010 plus reporter 50140747890. Adapted b3c5566 and 30881b6 for #35 with explicit listing, employer, publication and canonical job checks. Ruff, pytest -q (442), reporting (15), isolated Compose tests/radar_integration.py and pwsh -NoProfile -File tests/radar_demo.ps1 -Test passed. Chrome checked the 20th percentile, exposure of counts and usable coverage, interest separation, optional ordering and expiry. Separate tests.capacity passed with 500k companies, 1M historical jobs, 16.92 ms median reservation and zero provider calls. No inference, migration or paid calls. Compute cost unknown. Revert this increment to roll back. Next review and later-window evaluation when authorized data exists.

Verified #86 merge 11ad7b0 and main CI 50139200062 plus reporter 50139200153. Adapted b8b5977, 380ed3e and a0622b6 to the current Radar. Corrected an initial test import from a later skill-demand branch by using the matching cohort suite. Ruff, pytest -q (414), reporting (15), isolated Compose tests/radar_integration.py and pwsh -NoProfile -File tests/radar_demo.ps1 -Test passed. Chrome checked regional fallback, sparse abstention and zero requests during scenario edits. Disposable stacks removed. No migration, inference or paid calls. Compute cost unknown. Revert this increment to roll back. Next independent review and separate model validation.

Verified #85 merge e1e45d6, main CI 50137925147 and reporter 50137925276. Adapted a94aa3d and ece33d9 for localhost synthetic Radar. Ruff, pytest -q (360), reporting (15), and pwsh -NoProfile -File tests/radar_demo.ps1 -Test passed. Desktop and 375px Chrome covered evidence, direct filters, alert isolation, real 409 rollback, and selective receipts (1, 0, 1). The disposable stack was removed. No migration, live access or paid calls. Compute cost unknown. Stop the demo and revert this increment for rollback. Next independent review and market evidence.

PR #85 correction. Reproduced disputed direct reviews entering primary on PostgreSQL. Seven conflicts now stay out of direct-only results and receipts. Broad searches show review reasons. Isolated tests/radar_integration.py, Ruff, pytest -q (360) and reporting (15) passed. No schema changes or paid calls. Compute cost unknown. Next fresh independent review and CI.

Verified #84 merge 81f9d39 has no file changes from 2810d24. Main CI 50135673837 and reporter 50135674013 passed. Radar trial da50b87 uses this exact base tree. See docs/JOB_RADAR.md for selection, limits and rollback.

Local #9 trial with #84 candidate 2810d24. Adapted f51f72d and 419950e for reviewed Montpellier results and selective idempotent internal receipts. Corrected the crowded fixture to distinguish missing location from unknown employer. Ruff, pytest -q (360), reporting (15), Compose pytest (36 shared and 1 Radar), tests.capacity (500k companies), Alembic checks and round trips via 0016 and 0011, and both restore checks passed. No live access or paid calls. Compute cost unknown. Back up receipts before downgrading 0017 to 0016, which drops them. Revert the code and restore guard together. Reconcile with reviewed main before publication.

Local #9 on #83. Synthetic Gmail review preview filters current eligible links by title, observation age and trusted city distance within 30 km. Direct-only hides all unverified cards. Ruff, pytest -q (299), reporting (15) and Compose tests/feeds_integration.py (3) passed. No migration, live access or paid calls. Compute cost unknown. Revert the isolated preview to roll back. Next connect to Radar after #84.

PR #84 outer clause correction. Six bilingual tests failed before masking local notes and passed after. They compare both placements for mandatory wording, experience and alternatives, including offsets. Ruff, pytest -q (360) and reporting (15) passed. No database changes or paid calls. Compute cost unknown. Next fresh independent review and CI.

PR #84 heading scope correction. Reproduced parenthesis and comma failures. Eight bilingual shortlist cases preserve mandatory checks across inline and multiline headings. Ruff, pytest -q (354) and reporting (15) passed. No database changes or paid calls. Compute cost unknown. Next fresh independent review and CI.

PR #84 second correction. Reproduced 7 failures across mixed markers and experience ranges. Ruff, pytest -q (346) and reporting (15) passed after correction. No database changes or paid calls. Compute cost unknown. Next fresh review and CI.

PR #84 review correction. Reproduced five heading and decimal failures and two bilingual shortlist failures. Shared heading markers now preserve mandatory sections. Fractional or ambiguous duration stays unresolved and cannot earn full coverage. Ruff, pytest -q (339) and reporting (15) passed. Database code unchanged. Fresh CI and review required. No paid calls, compute cost unknown.

## 2026-12-17 · #8 Offline matching and PostgreSQL search

Adapted 8088fda on corrected #83. Bound synthetic CV evidence to revision and offsets. Compared literal, bilingual concept and fused retrieval. Ruff check and format, pytest -q (331), reporting unittest discovery (15), Compose pytest (36 core plus 1 lexical), tests.capacity (500k companies), Alembic check and round trips through gh17 and 0011, and tests/fixture_restore.ps1 passed. See docs/OFFLINE_RETRIEVAL.md for migration risk and rollback. No private CVs, model downloads or paid calls. Compute cost unknown. Next independent review and #9 integration.

## 2026-12-17 · #83 Undated registry evidence

Both employer tests reproduced the hold on 95d2b76 before the fix. Only a company with zero sites may take the standalone fixture path. Tests now reject scheduling and attribution for undated legacy sites until trusted reimport. Ruff check and format, pytest -q (299), reporting unittest (15), shared PostgreSQL suites (36), employer tests (2), migration round trips via gh14 and 0011 and restore (2 with interrupted rollback) passed. tests.capacity matched 150 leases in 487.302 ms. No new migration or provider calls. No additional spend, compute cost unknown. Require fresh review.

## 2026-12-17 · #7 Reversible scheduled employer attribution

Ported registry and poster evidence from 87dc261 onto #82 (a407613). Ruff check and format, pytest -q (299), reporting unittest (15), Docker PostgreSQL suites (36), isolated employer suite (2), Alembic checks and round trips via gh14 and 0011, plus fixture_restore.ps1 (2 and interrupted rollback) passed. The same-day replacement registry run withdrew a synthetic Montpellier poster. tests.capacity verified 150 concurrent leases in 481.163 ms on 500k companies and 1M historical jobs. No live access or paid calls, compute cost unknown. Back up before gh14 rollback because it removes site provenance. Next integrate #8 retrieval and #9 Radar.

## 2026-12-17 · #31 Scheduled receipt integrity

Ported observation and receipt checks onto #81 (16de9c3). Ruff check and format, pytest -q (299), reporting unittest (15), Docker PostgreSQL suites (35), worker crash (1), mixed-provider archive (1) and tests/fixture_restore.ps1 (2 and interrupted rollback) passed. Alembic check and round trips via gh12 and 0011 passed. Removed rows, changed IDs and shifted timestamps invalidate counting and archive reads. No live access or paid calls, compute cost unknown. Preserve backups before rollback to gh12 because downgrading discards evidence. Legacy windows may lack proof. Next connect #7 to current verified receipts.

## 2026-12-17 · #11 Bind reservations to employer evidence

Ported d50ea65 onto #80 (6823bed). Ruff check and format, pytest -q (298), reporting unittest (15), Docker PostgreSQL suites (35), Alembic check and round trips via gh04 and 0011 passed. tests/fixture_restore.ps1 passed both checks and interrupted restore rollback. python -m tests.capacity with 500,000 synthetic companies and 10,000 due boards matched every registration for 150 concurrent leases in 642.795 ms. No provider calls or paid services, compute cost unknown. Drain workers and preserve a backup before downgrading gh12 because gh04 discards the new attribution fields. Next bind exact observation and receipt evidence for #7.

## 2026-12-17 · #7 Employer claims and digest candidate review

Reused 87dc261 rules on #79. No legal identity inferred from a title. Active digest candidates disappear on catalogue withdrawal, changed content, expiry of the observation window, mirror designation, closure or policy withdrawal. Synthetic evaluation in docs/EMPLOYERS.md recorded 11 correct declarations and 13 abstentions, 2/4 expected duplicate hints and 0/7 false suggestions. Ruff check and format, pytest -q (298), reporting unittest (15), Docker PostgreSQL suites (35), Alembic check, downgrade 0011, upgrade head, current --check-heads and check passed. Read only, no migration or live data. No paid calls, actual compute cost unknown. Revert to remove. Next bind verified poster evidence and integrate #9 search.

## 2026-12-17 · #5 Atomic fixture digest sync

Integrated #78 (085c85a). Ruff check and format, pytest -q (289), unittest discover -s reporting (15), Docker PostgreSQL suites (35), Alembic check, downgrade 0011, upgrade head, current --check-heads and check passed. A synthetic digest yielded two France additions including one Montpellier role and one ATS repeat in two logical attempts. Replay added zero. Interrupted writes rolled back. Two expired-history callers added one Lyon job once. No mailbox, migration or paid service. Actual compute cost unknown. Disable fixture sync and revert to roll back. Next verify #7 eligibility through #9 Radar.

## 2026-12-16 · #5 Label-scoped digest parsing

pytest -q tests/test_digest.py (10), Ruff lint and format, pytest -q (283) and reporting unittest (15) passed on #76. #77 changed documentation only. Synthetic digest yielded two additional candidate URLs over one ATS URL and zero on replay. No live jobs measured. No mailbox, remote content, paid requests or migrations. Actual compute cost unknown. Remove parser and tests to roll back. Next verify durable sync and job eligibility.

## 2026-12-16 · #31 Offline incremental vacancy yield

pytest -q tests/test_source_yield.py passed 6 checks. SmartRecruiters and Adzuna fixtures plus a simulated alert credited two distinct jobs in five ATS attempts including a retry. The feed added no jobs and one unresolved destination. One synthetic role via three channels counts once, replay adds zero, a second role adds one. Failed attempts count. No migration, live access or paid calls. Actual costs unknown. Remove the standalone reducer to roll back. PostgreSQL now resolves SmartRecruiters links at the exact successful snapshot before applying the eligible cohort. Reconciled #76. Ruff lint and format, pytest -q (279), reporting unittest (15), Docker PostgreSQL suites (34), Alembic gh04 to 0011 and back passed with zero reopened receipts. Next connect #75 employer evidence and #7 eligibility.

## 2026-12-16 · #31 Bounded five-provider fixture dispatch

Integrated the remaining schedulers and shared per-invocation worker bound on the corrected #73 tree. Ruff checks and formatting, pytest -q (273), reporting unittest (15), Docker PostgreSQL suites (34), fleet and mixed archive (one each) passed. Alembic gh04 to 0011 and back passed with no drift or reopened prior receipts. Disable queues and drain workers before reverting. No live requests or paid services. Actual resource cost unknown. Next verify employer identity for the Montpellier pilot.

## 2026-12-16 · #31 Fleet recovery after rejected completion

Reconciled 8fe68b3. The rejected Ashby listing left zero jobs, aliases or observations. No retry before expiry. A replacement lease committed one job and one matching receipt. Both prepaid charges survived. Ruff check and format, pytest -q (273), reporting unittest (15), Docker PostgreSQL suites (34), crash and fleet tests on separate databases and gh04 → 0011 → gh04 passed with zero prior receipts unblocked. Synthetic only, no migration or spending. Drain workers before reverting fleet calls. Queue after provider scheduling.

## 2026-12-16 · #10 / #31 shared fixture workers

Rotated five providers under three worker slots. A 429 paused Greenhouse and an injected Ashby completion rejection rolled back its run while retaining the lease. Three other scans succeeded. Five prepaid charges totaled 112 synthetic credits. Ruff check and format, pytest (273), reporting unittest (15), PostgreSQL (32), Alembic check and gh04 → 0011 → gh04 passed with zero reopened receipts. Worker crash and FIXTURE_FLEET=1 tests passed consecutively on separate disposable databases. CI workflow updated locally. No new migration, spend or live requests. Disable fleet calls and drain leases before reverting. Next persist interrupted dispatch evidence.

## 2026-12-16 · #31 Scheduled adapters after archive isolation

Reconciled #73 head 4919c13. Ruff check and format, pytest -q (267), reporting unittest (15), Docker PostgreSQL suites (34), isolated mixed checkpoint regression and gh04 → 0011 → gh04 passed with zero prior receipts unblocked. Synthetic only, no migration or spending. Drain provider queues before reverting. Keep the Lever archive filter.

## 2026-12-16 · #31 Preserve active jobs across scheduled partial-provider scans

Reconciled 5990708. Two empty scans advanced cursors without changing either active alias. Each provider completed five reservations for ten credits and five requests. Ownership withdrawal prevented further requests. Drain queues before rollback. Ruff check and format, pytest -q (267), reporting unittest (15), Docker PostgreSQL suites (34) and gh04 to 0011 and back passed with zero prior receipts unblocked. Synthetic only, no migration or spending. Revert this increment to restore the previous adapter scope.

## 2026-12-16 · #31 SmartRecruiters fixture scheduling

Three scheduled scans reserved 300 synthetic credits and made seven mock requests. PostgreSQL verified that an INTERNAL final detail preserved both existing jobs and that a 99-listing board stopped after one request. The remaining 99 requests could not fund another scan. At the exact ceiling, two pages and 98 details passed without retries. One retry exhausted the budget before the last detail. Ruff check and format, pytest (267), reporting unittest (15), PostgreSQL (32), Alembic check and gh04 → 0011 → gh04 passed with zero reopened receipts. No new migration, spend or live collection. Disable SmartRecruiters queues and drain leases before reverting.

## 2026-12-16 · #31 Ashby and Recruitee fixture scheduling

Each provider reserved six credits across three mock scans and made three requests. Replay retained the job ID. Ashby skipped unlisted roles and rejected continuation metadata. Recruitee rejected a missing prior revision. Neither failure advanced the cursor. Restored two credits and withdrew ownership evidence for each provider, then verified zero new leases and both credits intact. Ruff check and format, pytest (265), reporting unittest (15), PostgreSQL (31), Alembic check and gh04 → 0011 → gh04 passed with zero reopened receipts. No new migration, live calls or spend. Disable the two queues and drain leases before reverting.

## 2026-12-16 · #73 Mixed-provider checkpoint isolation

Reproduced PermissionError on Lever replay after a scheduled Greenhouse listing. Scoped the archive to Lever before limiting rows. The isolated mixed-provider regression passed with a pending receipt and again after capture with a one-row limit. Two operational receipts, one archived Lever run. Ruff check and format, pytest -q (265), reporting unittest (15), six Docker PostgreSQL suites (31), gh04 → 0011 → gh04 and fixture_restore.ps1 passed with zero prior receipts reopened. No migration or spending. Keep isolation when rolling back scheduling. Fresh review requested.

## 2026-12-16 · #31 Reconcile Greenhouse scheduling with partial-board safeguards

Reconciled 0a4c759. Greenhouse provider budget and pressure checks passed alongside partial-list retry tests. Disable Greenhouse queues and drain leases before rollback. Ruff check and format, pytest -q (265), reporting unittest (15), Docker PostgreSQL suites (31) and gh04 to 0011 and back passed with zero prior receipts unblocked. Synthetic only, no migration or spending. Revert this increment to restore the previous adapter scope.

## 2026-12-16 · #31 provider budgets and wave dispatch

Greenhouse now reserves two attempts per scan. Two completed reservations charged four credits for three measured requests (one retry and a later 429). The pressure test uses the initial provider error count because earlier fixtures share the database. The next wave stopped after one additional error. Lever FIXTURE_WINDOW=dispatch passed with two parallel workers and 2,000 receipts. Ruff check and format, pytest (265), reporting unittest (15), PostgreSQL (29), Alembic check and gh04 → 0011 → gh04 passed with zero reopened receipts. No new migration, live calls or spend. Disable Greenhouse queues and drain leases before reverting the budget change.

## 2026-12-16 · #31 Greenhouse fixture batches

Added opt-in Greenhouse run_batch with mirror-aware eligibility, request preflight, provider cooldown and coverage. Isolated the synthetic tenant after a shared fixture correctly rejected an older revision. PostgreSQL verified success, 429 without retry, cooldown and disputed ownership without additional charges. Ruff check and format, pytest (265), reporting unittest (15), PostgreSQL (29), worker_crash.py (1), Alembic check and gh04 → 0011 → gh04 passed with zero reopened receipts. No new migration, live requests or purchases. Disable Greenhouse queues to roll back. Six credits reserved per scan pending provider-specific budgets.

## 2026-12-16 · #31 Verify five-provider registration after partial-list correction

Reconciled 070be33. Registration and competing Greenhouse mirror tests passed alongside the partial-provider retry and ledger checks. Ruff check and format, pytest -q (265), reporting unittest (15), Docker PostgreSQL suites (31) and gh04 to 0011 and back passed with zero prior receipts unblocked. Synthetic only, no migration or spending. Revert this increment to restore the previous adapter scope.

## 2026-12-16 · #11 / #31 offline ATS registration

Extended discovery and idempotent fixture registration to Greenhouse, Ashby, Recruitee and SmartRecruiters. PostgreSQL verified endpoint mapping, rival Greenhouse mirrors and denial of leases even with enabled queues. Ruff check and format, pytest (265), reporting unittest (15), six PostgreSQL suites (29), Alembic check and gh04 → 0011 → gh04 passed with zero reopened receipts. No new migration, live requests or spend. Revert this increment to stop new registrations, retaining historical evidence. Next verify one scheduled adapter at a time.

## 2026-12-16 · #31 Ledger on the request accounting tree

Preserved #68 documentation and reconciled with #70 tree 550d195. Ruff check and format, pytest -q (256), reporting unittest (15), Docker PostgreSQL suites (30), worker_crash.py::test_worker_death and gh04 → 0011 → gh04 passed with zero prior receipts unblocked. Synthetic only, no spend. Stop workers and preserve ledger evidence before downgrade. Queue after #70.

## 2026-12-16 · #31 Reconcile partial-provider requests with reservations

Integrated 6da0a10c. Verified unscheduled Ashby and Recruitee scans with retries record neither lease charges nor scheduled observations. Ruff check and format, pytest -q (256), reporting unittest (15), Docker PostgreSQL suites (30), worker_crash.py::test_worker_death and Alembic downgrade 0011 and upgrade gh04 passed with zero prior receipts unblocked. Synthetic only, no spending. Stop workers and preserve the ledger before downgrade to gh03. Queue after request accounting.

## 2026-12-16 · #31 registration required for every reservation

PostgreSQL reproduced six unauthorized synthetic leases for an unknown provider. Require registered_sources at reservation and completion. The concurrent quota test now supplies synthetic registrations only during allocation and verifies denial after withdrawal. Ruff check and format, pytest (256), reporting (15), PostgreSQL (28), Alembic check and 0011 → gh04 replay passed with zero reopened receipts. No new migration, network collection or spend. Leave unsupported providers disabled until registration evidence exists. Roll back by disabling affected queues.

## 2026-12-16 · #31 worker recovery in CI (local)

Added the three subprocess failures to CI after the database returns from base to head. On disposable PostgreSQL, Alembic downgrade base, upgrade head, current --check-heads and check passed. CHECKPOINT_STEP=crash pytest tests/worker_crash.py::test_worker_death passed in 4.92s. Compose removed the volume. No live calls, purchases or permission changes. Hosted CI pending publication. Revert the workflow step to return to manual execution.

## 2026-12-16 · #10 and #31 Reservation benchmark isolation

Reproduced a foreign-key failure in python -m tests.capacity after gh04. Both temporary and concurrent benchmark schemas now include the ledger. Checks reconcile lease fingerprints and exact charges, including zero rows after savepoint rollback. Disposable PostgreSQL with 500,000 companies, 1,000,000 jobs and 10,000 due registered boards produced concurrent batches of 50 and 100 in 1,265.534 ms, 900 credits and zero public charges. Ruff and format passed, pytest -q 256 and reporting unittest 15 passed. No provider calls, spending or migration. Keep the fix with gh04 because reverting it breaks the isolated benchmark.

## 2026-12-16 · #31 Read-only recovery report

Added aggregate JSON discovery and Lever reservation reporting. Fresh processes after three simulated crashes verified a half-open window containing 12 completed and 12 abandoned credits, unknown abandoned attempts and no board, source or token output. Ruff and format passed, pytest -q 256, reporting unittest 15, disposable CHECKPOINT_STEP=crash passed. No additional migration, live access or spending. Revert this increment to remove the CLI while retaining the gh04 ledger.

## 2026-12-16 · #31 Reservation recovery

Migration gh04 records quota charges in the reservation transaction and links completed leases to their runs. Ruff and format passed, pytest -q 248, reporting unittest 15 and six disposable PostgreSQL suites 28. Alembic downgrade 0011 and upgrade gh04 passed with zero reopened receipts. CHECKPOINT_STEP=crash passed all three subprocess interruptions. Two completed and two abandoned reservations accounted for 24 credits. fixture_restore.ps1 passed. Synthetic only, no live use or spending. Drain leases before migration. Downgrade to gh03 drops ledger history and requires matching application and restore guard.

## 2026-12-16 · #31 Request accounting on e48ec4d

Reconciled the #69 cooldown and #68 documentation. Reran Ruff check and format, pytest -q (248), reporting unittest (15), Docker PostgreSQL suites (30), gh03 → 0011 → gh03 and fixture_restore.ps1 including interrupted rollback. All passed with zero reopened receipts. No live access or spending. Downgrade loses request counters. Restore the matching gh02 code and quarantine guard. Next obtain independent review.

## 2026-12-16 · #31 Request counters on partial responses

Integrated d75c04d. Ashby and Recruitee each made eight mock requests across six runs, including two retries. An empty successful retry records two attempts, one retry and zero listings. Four omitted jobs remained unchanged. Ruff check and format, pytest -q (248), reporting unittest (15), six Docker PostgreSQL suites (30), Alembic downgrade 0011 and upgrade gh03 passed with zero reopened receipts. fixture_restore.ps1 passed including interrupted rollback. No live access or spending. Downgrade to gh02 loses counters and needs matching code and restore guard. Queue after provider cooldown.

## 2026-12-16 · #31 Durable per-run request counts

Migration gh03 distinguishes actual requests and retries from reserved capacity. Verified zero attempts on a provider pause before transport, one on a pause between pages, and nulls on legacy records. Ruff and format passed, pytest -q 248, reporting unittest 15 and six PostgreSQL suites 28. Alembic downgrade 0011 and upgrade gh03 passed with clean checks and zero reopened receipts. FIXTURE_WINDOW=degraded reconciled measured requests against independent transport counts (120, 108 including two retries, 120) with 120 reserved per phase. fixture_restore.ps1 passed. Synthetic fixtures only, no spending. Downgrade to gh02 discards run counts. Restore matching application and quarantine guard. Uncommitted crashes still lack a per-run record.

## 2026-12-16 · #31 Scheduled cooldown after partial-list correction

Integrated #57 and local 98b8777. Added a one-of-five response test for Ashby and Recruitee. Each returned job updates while all four omitted records remain unchanged. Ruff check and format, pytest -q (248), reporting unittest (15), Docker PostgreSQL suites (30), Alembic downgrade 0011 and upgrade gh02 passed, zero reopened receipts. fixture_restore.ps1 passed. No live access or spending. Stop workers before downgrading to gh01 and restore the matching guard. Queue after #58.

## 2026-12-16 · #31 Scheduled Lever provider cooldown

Migration gh02 stores provider retry deadlines and suspension. Verified durable throttling despite a rejected lease completion, no request from a second reserved board, no additional charge during cooldown, and interruption between pages without partial writes. Ruff and format passed, pytest -q 248, reporting unittest 15 and six PostgreSQL suites 28. Alembic downgrade 0011 and upgrade gh02 passed, zero reopened receipts. Disposable cadence and fixture_restore.ps1 passed. FIXTURE_WINDOW=degraded recorded 5,000 / 4,000 / 5,000 observations across baseline, four faults and recovery. No live access or spending. Stop scheduled workers before rollback to gh01 because downgrade loses provider limits. Restore matching code and guard and verify limits before restart.

## 2026-12-16 · #31 Reconcile partial responses with drop detection

Retained #57 upserts and excluded both partial providers from full-board drop checks. Ruff check and format, pytest -q (248), reporting unittest (15), Docker PostgreSQL suites (29), Alembic downgrade 0011 and upgrade gh01 passed with zero reopened receipts. No new migration or spending. Revert drop detection separately from the partial-response fix. Queue after #57.

## 2026-12-16 · #31 Partial ATS snapshots

Reproduced a four-to-one snapshot incorrectly advancing the scheduled board. Added a provisional 75% drop guard using only the previous visible population. Verified repeated rejection without cursor or receipt changes, valid ID turnover, corrected same-time retry, and successful seven-to-two then two-to-one transitions. Ruff and format passed, pytest -q 248, reporting unittest 15, PostgreSQL 27. Alembic downgrade 0011 and upgrade gh01 passed with clean checks and zero reopened receipts. No migration or paid service. Revert this increment to retain only the empty scan guard. Smaller omissions can escape detection and genuine mass reductions can require review.

## 2026-12-16 · #31 Sudden empty ATS scans

Reproduced a scheduled empty scan incorrectly succeeding after two visible jobs. The collector now records unexpected_empty while preserving the previous snapshot. Two consecutive failures of that kind suspend the scheduled board. PostgreSQL verified unchanged aliases, cursor and receipt counts, retained charges, no reservation after suspension, and SmartRecruiters recovery. Ruff and format passed, pytest -q 243, reporting unittest 15 and six PostgreSQL suites 26. Alembic downgrade 0011 and upgrade gh01 passed with clean checks and zero reopened receipts. Synthetic only, no migration or spending. Revert this increment to roll back. Review any suspended boards separately.

## 2026-12-16 · #56 Partial board responses

Both new PostgreSQL regressions reproduced ACTIVE becoming MISSING on omission at ac242aa. Ashby and Recruitee now upsert only. Repeated shortened and empty responses beyond grace preserve omitted rows and update present jobs. Ruff check and format, pytest -q (240), reporting unittest (15), six Docker PostgreSQL suites (27) and Alembic downgrade 0011 and upgrade gh01 passed with zero prior receipts reopened. No live data, migration or spending. Roll back by disabling these fixtures. Request fresh independent review.

## 2026-12-16 · #31 Ashby, Recruitee and SmartRecruiters fixture collection

Reconciled the three fixture adapters with the isolated Greenhouse tree. Added PostgreSQL checks for replay, incomplete Ashby snapshots, omitted Recruitee revisions and SmartRecruiters detail conflicts after a changed first row. Each preserves the complete prior state and recovers with stable job IDs. Ruff and format passed, pytest -q 240 and reporting unittest 15 passed. Six disposable PostgreSQL suites passed 25. Alembic downgrade 0011 and upgrade gh01 passed with clean checks and zero reopened receipts. No new migration, credentials, live requests or spending. Revert this increment to roll back. Queue after Greenhouse.

## 2026-12-16 · #31 Greenhouse fixture snapshots

Reconciled the opt-in Greenhouse adapter with the Lever completeness changes and #53. Revision gh01 adds nullable source_updated_at after 0015. Existing postings without revision times keep their prior hashes. Ruff check and format passed, pytest -q 195 and reporting unittest 15 passed. Six disposable PostgreSQL suites passed 22 including revision conflicts, closure and reopening. Alembic downgrade 0011 and upgrade gh01 passed with clean checks and zero reopened receipts. fixture_restore.ps1 and legacy_checkpoint.ps1 passed. Synthetic fixtures only, no live use or spending. Downgrade to 0015 loses revision timestamps and requires the previous restore guard and code. Queue after the Lever change.

## 2026-12-16 · #31 Lever snapshot completeness

Ported only the Lever safeguards onto the reviewed #53 tree. Before the fix 26 Lever cases failed. After the fix all 41 Lever tests passed. Ruff check and format passed, pytest -q passed 170, reporting unittest passed 15, and six Compose PostgreSQL suites passed 21. Failed terminal pages preserved vacancy absence state. Alembic check, downgrade 0011, upgrade head, current --check-heads and check passed at 0015 with zero reopened receipts. Synthetic fixtures only, no migration, live calls or spending. Revert this increment to roll back. Verify the integrated #53 base before publication.

## 2026-12-16 09:09 UTC · CO-006 feed checkpoint integrity

Reconciled the earlier pagination and observation fixes with the #52 tree. Contiguous integer page keys and the declared total must agree on the final supplied page. Conflicting same-time incremental evidence rolls back all incoming rows, quota and checkpoint. Two competing TheirStack scopes with sufficient quota and different discovery timestamps produced one successful commit and one conflict. The winning replay was ignored and a corrected retry succeeded.

Ruff check and format --check passed. pytest -q passed 143, unittest discover -s reporting passed 15, Compose pytest on schema, SIRENE, collection, discovery, careers and feeds passed 21. Alembic check, downgrade 0011, upgrade head, current --check-heads and check passed at 0015 with zero reopened receipts. tests/fixture_restore.ps1 passed before the final test-only concurrency addition. Synthetic fixtures only, no migration, live access or purchases. Revert this increment to roll back. Verify main and PR ownership before publication.

## 2026-12-16 09:04 UTC · CO-011 coverage snapshot

Verified #51 integrated as ce0bde9 with identical files and successful push CI 49759077502. Added a read-only PostgreSQL statement for the discovery funnel, including unregistered rival claims and expired evidence. Only Lever fixture eligibility is measured.

Ruff check and format --check passed after normalizing line endings. pytest -q passed 137, unittest discover -s reporting passed 15, Compose pytest for schema, SIRENE, collection, discovery, careers and feeds passed 21. Alembic check, downgrade 0011, upgrade head, current --check-heads and check passed at 0015 with zero reopened receipts. FIXTURE_CAPACITY=1 FIXTURE_WINDOW=coverage passed on 500,000 synthetic companies, 10,000 eligible and 20 enabled boards in three reads (1.289, 1.289, 1.409 seconds). No migration, live requests or purchases. Revert the change to remove the report. Next verify independent review and CI before extending provider support.

## 2026-12-16 · CO-010 Adaptive fixture scheduling

#50 merged at 2293558 with [green main CI](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49755864710). Added bounded failure backoff, consecutive empty scan delay, access and malformed-response suspension, numeric and HTTP-date Retry-After handling. Ruff check and format, pytest -q (137), reporting unittest (15), PostgreSQL suites (20), Alembic downgrade 0011 and upgrade 0015 with both drift checks passed. CHECKPOINT_STEP=cadence passed in 0.94 s. FIXTURE_WINDOW=dispatch passed in 4.80 s with 2,000 receipts. No new DDL, live access or spending. To roll back revert the scheduling change and review existing suspensions manually. Next verify CI and independent review.

## 2026-12-16 · #50 Registration review correction

With both registry owners withdrawn and export grants still active, the dispatch regression initially reported one second of lag. After checking current registration for uncovered sources, lag persisted with one owner, cleared with neither and returned upon restoration. FIXTURE_WINDOW=dispatch passed in 5.01 s. Ruff, pytest -q (119), reporting unittest (15), PostgreSQL integrations (20), migration round trip and worker death passed. No change to archive denial, DDL, costs or live access. Next request independent review of the corrected head.

## 2026-12-16 · CO-010 Measured dispatch pressure

#49 merged at 4fd116e with [green main CI](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49749356409). Added PostgreSQL latency, export lag and recent failure checks before each fixture wave. Ruff, pytest -q (119), reporting unittest (15), six PostgreSQL suites (20), Alembic downgrade 0011 and upgrade 0015 with drift checks passed. Dispatch took 6.31 s, worker crash 2.26 s. Legacy indexing, restore and both [quota drills](docs/engineering/CAPACITY.md#competing-dispatchers) passed. No live calls or spending. Stop dispatcher before rollback to 0014. Next verify CI and independent review, then reconcile adaptive cadence.

## 2026-12-16 · CO-010 bounded dispatch (#10, #40)

Verified #48 on main 13b9d23 with push CI 49696138864 green. Ruff check and format --check passed, python -m pytest -q passed 119 tests and python -m unittest discover -s reporting passed 15. Docker Compose passed 20 PostgreSQL tests, Alembic checks before and after the 0011 round trip, 0014 head and zero reopened receipts. [Dispatch drill](docs/engineering/CAPACITY.md#bounded-dispatch-and-backpressure) passed in 4.45 s. Two simultaneous scans, pressure stop, exhausted credits, 503 failures and subset recovery left 2,000 receipts, ten due boards outside the subset and no outstanding leases. Worker crash drill passed in 2.24 s. Removed all three disposable stacks. No migration, live access or extra cost. Revert to serial run_batch. Next evaluate measured pressure and adaptive cadence.

## 2026-12-16 · CO-018 worker exits and degraded recovery (#31, #40)

Verified #47 merged on 6064e42 with push CI 49695367942 green. Ruff check and format --check passed, python -m pytest -q passed 118 tests and python -m unittest discover -s reporting passed 15. [Disposable Compose commands](docs/engineering/CAPACITY.md#worker-crash-drill) passed worker exits in 2.58 s and degraded collection in 32.24 s. Clean, impaired and recovered batches committed 5,000 / 4,000 / 5,000 receipts. No migration, live data or external cost. Removed both disposable stacks. Revert the test and documentation changes to roll back. Next verify the separate sustained experiment at its terminal boundary.

## 2026-12-16 · CO-018 fixture expiry and restore quarantine (#31, #40)

Verified #46 on main 5be5ab2, push CI 49694485210 and reporter passed. Migration 0014 requires finite future export deadlines. Ruff check and format --check passed. python -m pytest -q passed 118 tests and python -m unittest discover -s reporting passed 15. Compose passed 20 PostgreSQL tests, Alembic check before and after the 0011 round trip, zero unblocked prior receipts, downgrade base and upgrade head. [Capacity commands](docs/engineering/CAPACITY.md) passed restart publish/recover, expiry, missing deadline and the short run (15,000 receipts, 5,020 distinct pairs, 14,250 receipts after exclusion). pwsh -NoProfile -File tests/fixture_restore.ps1 passed both tests and verified rollback after injected failure. Temporary stacks removed. No live data or external cost. Downgrade to 0013 preserves exclusions but removes deadline enforcement. Keep exporters disabled. Next test worker crashes around commit.

## 2026-12-16 · CO-018 fixture layers and restart recovery (#31, #40)

Verified #45 on main bf2a9b3 with successful push CI 49693139902. Added temporary Bronze, Silver and Gold Parquet validation and opt-in migration 0013 checkpoints. Ruff check and format --check passed. python -m pytest -q passed 118 tests, unittest discover -s reporting passed 15, and Docker Compose passed 20 PostgreSQL tests. Alembic check passed before and after the 0011 round trip with zero unblocked prior receipts. Downgrade to base and upgrade head passed. Both [restart checks](docs/engineering/CAPACITY.md#restart-recovery-for-small-fixture-partitions) passed with key 2b8be367b0c44bbeefa5766c0ab01033b46de83c0ca7de6ef84e704303a8a1b4. Two unique disposable stacks removed. No live data or external cost. Downgrading to 0012 discards stored checkpoints. Next test quarantine of restored backups. Sustained measurement uses an earlier pinned fixture image.

## 2026-12-16 · #31 scoped eligibility and hourly measurement

External #44 merge 3e38be0 contains reviewed 392f37d. Push CI 49689537241 and reporter 49689537224 passed. Reconciled local 75cafba and 34bdc12. Ruff check and format --check backend migrations tests clean, pytest -q 116 passed, isolated reporting unittest discovery 15 passed. Fresh Compose PostgreSQL 20 integration tests passed including denial on competing claims. Alembic downgrade 0011 and upgrade head with metadata checks passed. Zero unblocked pre-upgrade receipts.

[Historical commands](docs/engineering/CAPACITY.md) previously passed on the same implementation at 1M and 5M rows. Diagnostic passed in 37.46 seconds. The isolated sustained run started on that implementation before publication. First two full UTC hours verified 5,000 distinct pairs each with no overdue boards. Final hour pending. Other local tests shared the host. No live access, schema changes or spending. Revert the test and scoped query together to roll back.

## 2026-12-16 · #31 temporary archive and exclusions

External #43 merge 5f7cd44 contains reviewed 75bc646. Push CI 49688250908 and reporter 49688250880 passed. Reconciled local 9fcc637 against that tree. Ruff check and format --check backend migrations tests clean, pytest -q 116 passed, isolated reporting unittest discovery 15 passed. Fresh Compose PostgreSQL 20 integration tests passed. Alembic check, downgrade 0011, upgrade head, current --check-heads and check passed. Zero unblocked pre-upgrade receipts. [Short rehearsal](docs/engineering/CAPACITY.md) passed with 15,000 receipts before exclusion and 14,250 after. No live access or spending. Stop exporters before downgrade. Independent review and continued retention work required.

## 2026-12-16 · #31 changed-ID review evidence

External #42 merge 7a6905f contains 2f0ba6c. Push CI 49682296956 and reporter 49682296898 passed. Reconciled local cbb2edd onto that tree. Ruff check and format --check backend migrations tests passed. python -m pytest -q passed 116, isolated unittest discovery under reporting passed 15, fresh Compose PostgreSQL passed all six CI integration modules (20 tests). Alembic check, downgrade 0010, upgrade head, current --check-heads and check passed at 0011. No spending or live requests. Downgrade drops review evidence only. Independent review required. Continue separate #31 sustained audit.

## 2026-12-15 · #31 replay and rotation

#37 and #41 integrated on 34c0811. Push CI 49666818876 and status 49666818792 passed. python -m pytest -q passed 116 tests. Ruff check and format --check backend tests migrations passed. The [disposable Compose test](docs/engineering/CAPACITY.md) migrated a fresh PostgreSQL database and passed in 41.49 s. No production changes or purchases. Remove the opt-in test to roll back. Sustained measurement remains separate.

## 2026-12-15 · CO-024 V1 scope

Owner requested Big Data and ML implementation in V1. [#40](https://github.com/mohamedalighouma/careerops-ai/issues/40) links the existing work and new [#38](https://github.com/mohamedalighouma/careerops-ai/issues/38) and [#39](https://github.com/mohamedalighouma/careerops-ai/issues/39). See the [delivery sequence](BACKLOG.md#required-v1-delivery-sequence). Planning only. Verify issue references, links and scope against GitHub. No application, migration, cost or approval changes. Continue the existing CO-018 slice before dependent work.

## 2026-12-15 · CO-018 and CO-019 design

[Acquisition](docs/engineering/JOB_ACQUISITION_ENGINE.md) (#31) and [ML with salary and TJM](docs/engineering/MACHINE_LEARNING.md) (#33) in #32. Main 169d837 includes #30 offline scheduling. Checked new links, capacity, scoring and compensation examples. No runtime, trained models, migration, spend or live collection. Next, reconcile ownership and implement offline evidence and benchmark tasks separately.

## Original baseline

Date: 2026-12-13
Historical baseline: CO-002 merged in #16. CO-003 was in review on #17 at the time of the original entry. See the latest appended entry and GitHub for current state.

## Next action
Reconcile the latest GitHub state and [resume checkpoint](docs/engineering/RESUME_STATE.md). CO-004 merged in #20. CO-011 domain evidence merged in #21. Career links merged in #24. CO-017 governance merged in #27. Reporting merged in #28. See the latest entry for delivery evidence and #11.

## Blockers / owner approvals
- Original entry reported local hourly Codex checks. Current execution status must be verified; do not assume schedules remain active.
- GitHub Actions executed successfully on PR #15.
- Provider credentials, terms and quotas must be verified before enabling adapters.
- Hosting, paid APIs, live personal data and outbound communication need separate approval.

## Handoff template (append after every development run)
- Date / issue / branch / PR:
- Completed and evidence:
- Tests executed, pass/fail, commands:
- Unverified work / blockers:
- Costs or external side effects:
- Next smallest task:


## 2026-12-13 · CO-001 (#1) · feat/co-001-foundation

- Added local FastAPI liveness, PostgreSQL, Alembic baseline, pinned Python dependencies, tests and a PR/main CI workflow.
- Python 3.12.14 on Windows. `python -m pytest -q` passed 2 tests. `ruff check backend tests migrations` and `ruff format --check backend tests migrations` passed.
- PostgreSQL 17.12 on loopback. `alembic upgrade head`, `alembic current --check-heads`, `alembic downgrade base`, `alembic current` (empty), two upgrades and a final head check passed at 0001.
- `docker compose --profile test config -q` passed with a synthetic password. Docker Desktop could not start the Linux engine. [CI run 1](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49117323120) passed lint, tests, container builds, Compose startup, HTTP smoke test and PostgreSQL rollback/re-upgrade on PR #15.
- Git CLI authentication unavailable. Used the GitHub connector and verified the local snapshot tree against main at db2d93c.
- No purchases, deployment, provider calls or private data. GitHub Actions usage subject to repository quota.
- Next step is human review of PR #15 with green CI, then CO-002.

## 2026-12-13 · CO-001 follow-up · PR #15

- Automated code review on 34009a0 found no major issues. No unresolved threads. CI run 2 passed. Human approval and merge remain pending.
- Docker Desktop is now working. On an isolated Compose project, built and ran checks, started the API with `docker compose up --build --wait api`, verified /health, downgraded to base (zero version rows), upgraded to 0001 and verified head. Removed the test stack and volume.
- Verified non-root API, no POSTGRES_ variables in the API, loopback-only publishing and no published database ports. Added CI assertions for these properties.
- Native `python -m pytest -q` passed 2 tests. Ruff lint and formatting passed. `uv pip check` passed for 36 packages.
- No architecture changes, purchases, deployment or provider data. Local hourly checks and PR CI consume available usage quotas. Skip unchanged blocked cycles.
- Next step for ChatGPT and owner is review of the CI assertions and maintainer merge if approved. Follow the #2 schema handoff after merge.

## 2026-12-13 · Owner delegation and CO-002 handoff
- Verified PR #15 already merged by repository owner; merge commit d214c92379f43f473651964756c8b90a6b9a72b5. No second merge necessary.
- Owner granted ChatGPT standing authorization for routine PR review, approval and merge subject to exact-head passing CI, current independent review and no unresolved security issues. Codex cannot self-merge. All other approval boundaries remain.
- This owner-directed documentation change does not itself implement CO-002. Next: Codex implements #2 from updated main with fixtures, constraints, provenance, migration and idempotency tests.

## 2026-12-13 · CO-002 (#2) · feat/co-002-normalized-schema

- Started from main 9808ca4 via the GitHub connector. Verified the local tree against GitHub. Added six SQLAlchemy Core tables, migration 0002, replay-safe source observations and synthetic PostgreSQL tests. See ADR-007 and docs/SCHEMA.md.
- Local `python -m pytest -q` and Compose unit run each passed 2 tests. Compose `python -m pytest -q -p no:cacheprovider tests/schema_integration.py` passed 5 tests. Ruff lint and formatting passed.
- Compose startup, API isolation and /health passed. Alembic 0002 → 0001 (zero domain tables) → base (empty version table) → 0002 passed. `alembic check` detected no changes before or after rollback.
- Downgrade drops domain data. Tests used a disposable PostgreSQL volume which was removed. No live integrations, personal data, purchases or deployment. CI uses repository quota.
- Review the linked PR for #2 at its current commit. ChatGPT must verify independent review and CI before merge. Next is CO-003 after merge.

## 2026-12-13 · CO-003 (#3) · feat/co-003-sirene-import

- Main 9808ca4 did not contain #16 during development. Used its reviewed c0bb8b8 schema locally, without duplicating migrations. Check GitHub for current dependency and review status.
- Added DuckDB stock filtering and PostgreSQL COPY, transactional upserts, source cursor, audit runs and CLI. Synthetic department 34 reconciliation selected 1 of 6 companies and 2 of 11 sites. See ADR-008 and docs/SIRENE.md.
- Native and Compose `python -m pytest -q` passed 8 tests each. Compose pytest on tests/schema_integration.py and tests/sirene_integration.py passed 6. Ruff lint and format passed on 16 files. `uv pip check` passed. Compose startup, API isolation, health, Alembic rollback and re-upgrade and drift checks passed. Removed the test volume.
- No live data, paid activation, deployment or permissions changes. CI uses repository quota. docs/MERGE_TRIGGER.md is research only. Current diffusion reconciliation and NAF 2025 support remain outside the tested contract.
- ChatGPT should verify the main base and current independent review and CI before merge. CO-004 is next in backlog order.

## 2026-12-13 · CO-003 review refresh · PR #17

- Verified #16 merged at 7b21127 and #17 now targets main. The main tree matches the CO-002 schema used for development. Incorporated main into the existing CO-003 branch without changing application code or workflow permissions.
- Local `python -m pytest -q` passed 8 tests. Ruff lint and formatting passed on 16 files and `uv pip check` passed. See #17 for fresh PostgreSQL integration and CI evidence. Run 7 covered the previous base only.
- No new architecture decision, deployment or provider use. CI consumes repository quota. Next step is independent review and delegated verification of #17. CO-004 remains unstarted.

## 2026-12-13 · CO-003 review correction · PR #17

- Reproduced the stale Paris address on f651155. Revision 0003 adds a nullable stock date per SIRET. The PostgreSQL regression checks February (34), January (75), then March (75), including stable identity. See docs/SCHEMA.md for rollback and loss of freshness dates.
- Ruff check and format --check passed on backend, migrations and tests (17 files). uv pip check passed. python -m pytest -q passed 8 locally and in Docker. Explicit pytest on tests/schema_integration.py and tests/sirene_integration.py passed 6 on disposable PostgreSQL 17.
- Alembic current --check-heads and check passed at 0003 before and after rollback. Tested 0003 → 0002 → head → 0001 (zero domain tables) → base (empty version table) → head.
- Compose build hit a package TLS trust error. Used the cached checks image with current source and pinned DuckDB from uv. ChatGPT should verify fresh PR CI including clean Compose startup and request independent review. Synthetic data only, no paid activation or access changes. CI uses repository quota.

## 2026-12-15 · CO-015 documentation proposal (#18)

- Verified preflight main 203fa696cbcd4832e4a84a943846b8e767d3148a; CO-001–003 closed and PRs #15–17 merged. CO-004 open. No open PRs at preflight; local/cloud execution ownership not established.
- Proposed engineering handbook covering persistent Goal, V1 architecture, ATS design, Git/bug workflow, CI, V2 migration and safe resume, with linked root documents. Documentation only; no app implementation or new live integration.
- No branch protection, credentials, paid services or execution automation changed. No application tests run by documentation author. Verify documentation diff, links and CI in the PR before eligible independent review and merge. Do not self-merge.
- Next: reconcile #18 documentation review, then resume existing authorized #4 work without duplication. Automatic Codex dispatch and quota-reset resume require separate verified capability.

## 2026-12-15 · CO-004 (#4) · feat/CO-004-lever-fixtures

- Verified #17 merged at 203fa69 with a resolved thread and passing PR run 10. Confirmed main push CI run 11 passed using the push event filter. Revalidated that GitHub tree locally with Compose, 8 unit and 6 PostgreSQL tests and migration rollback/re-upgrade.
- Implemented fixture-only Lever pagination and retries, source-scoped persistence and absence evidence. See docs/LEVER.md and ADR-011. No live integrations or application submissions.
- Native and Compose python -m pytest -q passed 22 tests each. Compose pytest on tests/schema_integration.py tests/sirene_integration.py tests/collection_integration.py passed 7. API startup and /health passed. Alembic check reported no drift before or after 0004 → 0003 → 0001 → base → head. The fixture alias survived the first downgrade. Disposable stack and volume removed.
- Ruff check, format --check and uv pip check passed. CI consumes repository quota. No purchases, deployment or permissions changes.
- Next step is fresh CI and independent review. Live collection is blocked pending provider verification and authorization. No automatic closure on real listings is enabled.

## 2026-12-15 · CO-004 (#4) · PR #20 concurrency correction

- Reproduced review finding 4933039448 on a9243d0 with two concurrent PostgreSQL transactions. Both aliases closed while the shared job stayed ACTIVE. Board-level locks alone did not serialize writers across boards.
- Lock existing jobs in UUID order before processing each board. Separate liveness queries at READ COMMITTED now observe prior committed closures. No additional migration. Large shared boards can increase lock contention. Benchmark before a live pilot.
- The focused regression failed before the fix. Afterward, 22 unit and 8 PostgreSQL tests passed in Compose. Native pytest passed 22. Ruff lint and formatting passed. Startup, alias retention, Alembic rollback, re-upgrade and drift checks passed on a disposable database.
- No live data, paid activation or deployment. Request fresh review and passing CI for the new head. Reverting the fix would restore the race, so keep concurrent collection disabled if reverted.

## 2026-12-15 · CO-004 handbook synchronization

- #19 merged at 72a16e1 with passing main push run 15. Preserved both progress entries and renumbered the collection decision ADR-011. Application code and test inputs are unchanged from 0265921, which passed run 14. Require new CI and independent review on the synchronized head.

## 2026-12-15 · CO-004 delayed board regression on #20

On febf67f, Compose pytest tests/collection_integration.py -k concurrent failed
for 10 days of skew (ACTIVE with both aliases closed) and passed for equal times.
The locked alias state now governs closure. A delayed reappearance restores
visibility while retaining newer job content and last_seen_at. Replay checks remain.

- python -m pytest -q passed 22. Docker Compose checks passed. Disposable
  PostgreSQL pytest across schema, SIRENE and collection passed 9 including
  both timing cases, delayed reopening and the live alias guard.
- API health, Alembic current --check-heads and check passed before and after
  downgrade through 0003, 0001 and base and upgrade head. Alias retained at 0003.
- Ruff check . and format --check backend tests migrations passed. Optional
  format --check . also flags one existing Markdown example in ATS_ENGINE.md,
  left unchanged to keep this correction scoped.
- No new migration or spend. Revert this correction to roll back, which restores
  the delayed closure bug. Await fresh CI and independent review on #20.

## 2026-12-15 · CO-011 offline domain evidence

Verified #20 merged at fd46bf6eabaae79ae31f8cb76e1f220d74e156ac with zero
file differences from 7c5b9d3. Main push run 18 passed. Independent review
and resolved threads were visible. No separate formal approval was visible.
Claimed #11 on feat/CO-011-domain-evidence. No competing PR or discovery branch.

- Added bounded fixture verification, evidence history and latest-decision
  lookup tied to registry identity. No company or source writes by discovery.
- First startup exposed a missing explicit UUID in 0005. Corrected it and
  checked alembic upgrade head --sql. Fresh disposable Compose run passed.
- python -m pytest -q passed 35 locally and in Compose. Ruff check and format
  --check backend tests migrations passed on 27 files. API health passed.
- Compose python -m pytest -q tests/schema_integration.py tests/sirene_integration.py
  tests/collection_integration.py tests/discovery_integration.py passed 10.
  Alembic current --check-heads and check passed before and after downgrades
  through 0004, 0003, 0001 and base and upgrade head. Existing domain and
  alias survived their respective rollback checks.
- No spend or network provider. Await independent review and CI. Keep #11 open
  for career pages, ATS verification, source policies and revalidation.

## 2026-12-15 · CO-016 presentation publication (#22)

- Added a GitHub-readable adaptation of the existing English 28-slide PowerPoint, preserving the original snapshot date and conditional estimates. Linked the presentation from the root README and engineering handbook.
- Original PPTX and PDF are not included yet: connector cannot transfer the local binary attachment directly. Recorded filenames, sizes and SHA-256 digests in docs/presentations/README.md for exact upload verification. Keep #22 open until original file upload is verified.
- Documentation only; no application, workflow, permissions, credential or spending changes. Application tests not run for this documentation change. Independent review and existing CI gates remain required; no self-merge.

## 2026-12-15 · CO-011 career pages and Lever boards

#21 merged at 4947b41396fe871bcaa5d79460455a44fbeb3aeb. Main push run 20
passed with no file differences from independently reviewed 244ae38. No
separate formal approval was visible. Continued #11 on feat/CO-011-career-links.

- Added offline link inspection and evidence history tied to the exact verified
  domain decision. Require independent synthetic owner corroboration. No changes
  to source settings, jobs or collection permission. No spending or live requests.
- python -m pytest tests/test_careers.py -k text_containers failed four cases
  before restricting fixture markup. python -m pytest -q passed 59 after the fix
  locally and in Compose. Ruff check and format --check backend tests migrations
  passed on 31 files.
- Disposable Compose pytest on tests/schema_integration.py tests/sirene_integration.py
  tests/collection_integration.py tests/discovery_integration.py tests/careers_integration.py
  passed 11. API health, Alembic current --check-heads and check passed. Downgrade
  through 0005, 0004, 0003, 0001 and base retained domain evidence, original
  company domain and alias at their respective checks. Upgrade head passed.
- Await independent review and CI. Keep #11 open for policy registration,
  revalidation, additional providers and hiring signals. See docs/DISCOVERY.md.

### #24 correction for review thread 4934841639

On 61d54ea, python -m pytest -q tests/test_careers.py -k self_closing
failed for script and style. Removed both tags from the supported fixture
format and covered ordinary and self-closing forms. Explicit links still pass.
Local and Compose python -m pytest -q passed 62. Ruff lint and format passed
on 31 files. Repeated the disposable Compose checks above with 11 PostgreSQL
tests, health, downgrade, retention, re-upgrade and drift checks passing.
No migration change or spend. Request fresh CI and independent review.

### #24 synchronization with #23

Merged main 61ae5e8b873fcd99ce6e27099c4696fdc515826f into the feature branch
after push CI 24 passed. Preserved both progress entries and the presentation
files. Markdown-only reconciliation. Recheck CI and independent review before
integration. No new runtime changes, migration or spending.

## 2026-12-15 19:10 UTC · CO-017 governance and continuity

Verified [#24](https://github.com/mohamedalighouma/careerops-ai/pull/24) integrated at 44381cff6858c7345773a761ee6d8577f0b8b146
with no file changes from reviewed eec8a6a. [Push CI 26](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49622372817)
passed. One local checkout on docs/CO-017-routine-integration for [#25](https://github.com/mohamedalighouma/careerops-ai/issues/25).
[Dashboard #26](https://github.com/mohamedalighouma/careerops-ai/issues/26) refreshed manually.

- Proposed ADR-014 and updated the handbook, reporting procedure and roadmap.
  The original 29-section brief is preserved as an explicitly historical source.
  Its UTF-8 SHA-256 is e492ea68a56f6ec6d22c02ea393b9fb0466e4746b68c5d147ba0287c9fa04f6e.
- Local python -m pytest -q passed 62. Ruff check and format --check on backend,
  migrations and tests passed for 31 files. Local Python compared the embedded
  text with the original, checked all section numbers, policy clauses and relative
  file targets. No runtime changes. PostgreSQL validation runs in PR CI.
- No migration, spend, permission changes or deployment. Rollback by revocation
  and independent revert. Existing policy controls this PR. No self-approval.
  Link the exact commit, CI and review in the issue and PR as evidence arrives.
  Prepare offline reporting fixtures separately. No activation before adoption.

## 2026-12-15 19:21 UTC · CO-017 event reporting

[Governance PR #27](https://github.com/mohamedalighouma/careerops-ai/pull/27) merged externally at 5a0fbdea248bedc3c196eb8c2625af969cc65cf5.
[CI 27](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49624057724) and [main CI 28](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49624241303) passed.
The [review receipt](https://github.com/mohamedalighouma/careerops-ai/pull/27#issuecomment-7746729141) arrived 64 seconds after merge.
[Requested confirmation](https://github.com/mohamedalighouma/careerops-ai/pull/27#issuecomment-7746753956) before using delegated merge authority.

- Prepared feat/CO-017-event-reporting in a separate worktree from verified main.
  Default-branch reconciliation uses the built-in token, a fixed issue target,
  no PR execution and a read-only summary on write failure. No paid service,
  repository setting, personal credential, deployment or application migration.
- python -I -m unittest discover -s reporting -p 'test_*.py' passed 15 offline.
  Ruff passed on reporting. PyYAML 6.0.3 in a temporary directory parsed three
  workflows. This verifies syntax only. See [operations](docs/STATUS.md).
- Existing local heartbeat now checks this thread only. No automatic recovery
  receipt. Reporting delivery remains unverified until a real main event.
  Revert the workflow and use manual #26 updates if needed.

## 2026-12-15 20:19 UTC · CO-011 registration, revalidation and fixture signals

- [Reporting #28](https://github.com/mohamedalighouma/careerops-ai/pull/28) merged externally at 05eef5e14889506d864fd2ee7a06527721dac6b4. Reviewed tree matched main. [Push refresh](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49637572956) and [completion refresh](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49637826058) updated #26 around [green main CI](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49637572715). [CO-017 evidence and integration restriction](https://github.com/mohamedalighouma/careerops-ai/issues/25#issuecomment-7748555781).
- Reconciled [#11 local work](https://github.com/mohamedalighouma/careerops-ai/issues/11#issuecomment-7748512917) on codex/co-011-source-policy. Migration 0007 links source and career history. Registration preserves collector state. Revalidation pages use a stable timestamp and SIREN key. Synthetic signals count distinct postings from recent successful scans. The 30-day and 24-hour windows are provisional fixture policy.
- [Reproduced disputed ownership](https://github.com/mohamedalighouma/careerops-ai/issues/11#issuecomment-7748421246) with two incorrectly attributed postings. Registration and signals now reject current competing claims. Tests cover revocation, renewal replay, missing and reopened listings, and paging after earlier entries disappear.
- Final Compose checks passed 72 unit and 14 PostgreSQL tests, health, preservation queries and 0007 → base → head with no drift. Isolated reporter suite passed 15 tests. Ruff check and format --check backend migrations tests passed on Windows and the Linux Git archive. Windows Docker context alone misreported executable bits. Git modes were 100644.
- See [policy and rollback](docs/DISCOVERY.md). No live provider, paid service, scheduler or production change. Request independent review, verify exact revision CI and check #26. Keep #11 open pending pilot scope. No self-merge.

## 2026-12-15 20:39 UTC · CO-010 scheduling integration preview

- Local codex/co-010-scheduling uses the reviewed #29 snapshot fe7d31d (GitHub 15d6691) while #29 remains open. Preserved original scheduler checkpoint d540055. [#10 evidence](https://github.com/mohamedalighouma/careerops-ai/issues/10#issuecomment-7749057096).
- [Synthetic benchmark](docs/CAPACITY.md) exercised 500k companies and 1M historical jobs. The local scheduler reserves weighted batches, debits fixture quotas and fences expired claims. Scheduled fixture scans roll back on stale completion. No live access, activation or paid services.
- Migration 0008 follows 0007. Disposable Compose passed 87 unit, 17 PostgreSQL and 15 isolated reporter tests, concurrency repeat, health, downgrade through base, registration preservation and upgrade to head. No drift. Ruff check and format passed locally and in Linux on 40 files.
- Verify main matches the reviewed base after external integration. Reconcile any changes before publishing #10. Preserve quota state before downgrade. Concurrent scale, provider controls and pilot approval remain open.

## 2026-12-15 20:43 UTC · CO-010 scheduled ownership validation

- Reproduced a revoked board accepting a previously issued lease (16 PostgreSQL tests passed, one failed). Added registration, age and ownership checks before reservation, scan and completion. The regression verifies no additional quota debit after revocation.
- Disposable rerun passed 87 unit, 17 PostgreSQL and 15 isolated reporter tests, concurrency repeat and health. Ruff passed locally and in Linux on 40 files. No schema changes or provider calls. Disable scheduled fixtures before any rollback to avoid accepting revoked claims.
- The synthetic queue timing excludes the new ownership query. Profile separately. Verify main after #29 before publication.

## 2026-12-15 20:46 UTC · CO-010 ownership read costs

- Scoped scheduled scan and completion checks to source board history. Verified that unregistered rivals still block both queries and that withdrawal restores eligibility. The provider-wide reservation path remains unoptimized.
- [Synthetic sample](docs/CAPACITY.md) on 500k companies, 10k claims and one registered source measured 2.007 ms targeted versus 574.309 ms full median over three reads each. No live operations or costs.
- Compose passed 87 unit, 17 PostgreSQL, 15 reporter tests, concurrency repeat, health, migration rollback and drift. Ruff passed locally and in Linux on 40 files. Revert this increment to restore full verification without schema changes. Await #29 before publication.

## 2026-12-15 20:50 UTC · CO-010 provider reservation

- Replaced four repeated ownership queries with one statement restricted to due sources and their historical claimants. Regression verifies an unscheduled rival blocks reservation.
- [Benchmark](docs/CAPACITY.md) measured one due source at 1,623.135 ms median before and 14.575 ms after, three trials each. Dense queues remain unmeasured.
- Compose passed 87 unit, 17 PostgreSQL and 15 reporter tests, health, migration rollback and drift. Ruff passed locally and in Linux on 40 files. No schema change or live cost. Revert this increment to restore the previous reservation path. Reconcile after #29.

## 2026-12-15 20:52 UTC · CO-010 dense provider reservations

- [Full benchmark](docs/CAPACITY.md) exercised the scheduler with 10,000 due registrations, 500k synthetic companies and 1M historical jobs. Three trials verified exact persisted tokens, 150 leases across four tiers and exhaustion of 900 simulated credits. Median reserve time was 1,125.736 ms. No provider calls or costs.
- Disposable Compose passed 87 unit, 17 PostgreSQL and 15 reporter tests, health, migration rollback and drift. Ruff passed locally and in Linux on 40 files. Benchmark-only change, reversible without schema changes. Next measure concurrent contention and reconcile #29 before publication.

## 2026-12-15 20:55 UTC · CO-010 independent review handoff

- [#29](https://github.com/mohamedalighouma/careerops-ai/pull/29) merged externally at f96b9916b45decc7642185d39d9fdd0803f14446. Zero changed files against the tested base 15d6691. [Main CI](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49644874201) and [reporting](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49644874239) passed.
- [Two-session experiment](docs/CAPACITY.md) verified 150 distinct leases in 1.607 seconds including both commits on 10,000 due fixtures. One trial only. No live calls, deployment or new costs.
- Final Compose passed 87 unit, 17 PostgreSQL and 15 isolated reporter tests, health, downgrade through 0007 to base, registration preservation, upgrade to 0008 and drift checks. Ruff passed locally and in Linux on 40 files. Stop consumers and preserve quotas before downgrade. Require independent review and CI before integration.

## 2026-12-15 21:08 UTC · CO-006 offline search windows

- [#30](https://github.com/mohamedalighouma/careerops-ai/pull/30) integrated externally at 169d8374f4384f94cf72b5461e17b32968333d5e, matching the reviewed tree. [Push CI](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49647634285) and [reporting](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49647634414).
- [#6](https://github.com/mohamedalighouma/careerops-ai/issues/6) adds opt-in synthetic TheirStack and Adzuna parsing, positive-only observations, provider-wide identity and query-specific checkpoints. Migration 0009 follows 0008. Shared quotas lock before sources. Concurrent searches cannot spend the same credit. No live calls, credentials or cost.
- Disposable Compose passed 100 unit, 19 PostgreSQL and 15 isolated reporter tests, health, downgrade to base with retained job link, upgrade to 0009 and both drift checks. Ruff check and format passed locally and in Linux on 45 files.
- See [contracts and rollback](docs/FEEDS.md). Preserve checkpoints before downgrade. Validate terms, pricing and failed-request accounting before any live use. Coordinate documentation overlap with #32. Independent review required.

## 2026-12-15 21:14 UTC · CO-006 review correction

- [Review finding](https://github.com/mohamedalighouma/careerops-ai/pull/34#discussion_r4936854847) reproduced in tests/feeds_integration.py. TheirStack discovery evidence returned null before correction. Added nullable UTC source_discovered_at in pending revision 0009. Preserve existing adapter hashes when absent. Export discovery metadata before downgrade.
- Regression covers non-UTC input distinct from observation and publication, plus Adzuna creation time. Disposable Compose passed 100 unit, 19 PostgreSQL and 15 reporter tests. Ruff passed locally and in Linux on 45 files. No live operations. Request fresh review on #34.

## 2026-12-15 21:23 UTC · CO-018 bounded fixture worker and committed receipts

- [#32](https://github.com/mohamedalighouma/careerops-ai/pull/32) and [#34](https://github.com/mohamedalighouma/careerops-ai/pull/34) integrated externally. Main c3b8ed33f8d1bb9eed6e4bea72bc11d0727cf999 passed [CI](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49650121411) and [reporting](https://github.com/mohamedalighouma/careerops-ai/actions/runs/49650121276).
- [#31](https://github.com/mohamedalighouma/careerops-ai/issues/31) reuses the scheduler and fixture-only Lever adapter. Migration 0010 records applied listings with each successful leased run. Local Compose enables PostgreSQL commit timestamps. See [accounting, limitations and rollback](docs/FIXTURE_WORKER.md).
- Disposable Compose passed 101 unit, 19 PostgreSQL and 15 isolated reporter tests. Verified registration, failed transport, retry, lease fencing, restart, timestamp capture and distinct hourly counts. Ruff passed locally and in Linux on 49 files. No live access, paid services or throughput claim.
- Next verify independent review and CI. Keep #31 open for export, recovery and three-hour capacity evidence.

## 2026-12-16 · V2 planning [#59](https://github.com/mohamedalighouma/careerops-ai/issues/59)

Added the [V2 design](docs/engineering/ARCHITECTURE_V2.md) and [delivery sequence](BACKLOG.md#post-v1-delivery) with eight dependent issues #60–67. Verified issue order, file links, section anchors and Markdown structure. This planning change leaves V1 execution, application code, infrastructure, deployment and spending unchanged. Resume the active V1 work. Audit the full V1 release evidence before any V1.5 or V2 implementation.

## 2026-12-16 · V1 source priorities [#31](https://github.com/mohamedalighouma/careerops-ai/issues/31)

Aligned the [acquisition backlog](BACKLOG.md#v1-acquisition-priorities) with six verified GitHub issues. Checked priority rows and source coverage by text comparison. Next prepare a named, capped pilot through an existing adapter. Planning only. No live access, new spend or runtime change.

Linked P0 [#75](https://github.com/mohamedalighouma/careerops-ai/issues/75) to #11, #31 and #40. Next compare permitted employer page extraction against ATS-only coverage. No live collection authorized.

## 2026-12-16 · V1 Gmail P0 and source prioritization

Updated [#5](https://github.com/mohamedalighouma/careerops-ai/issues/5), [#6](https://github.com/mohamedalighouma/careerops-ai/issues/6), [#11](https://github.com/mohamedalighouma/careerops-ai/issues/11), [#31](https://github.com/mohamedalighouma/careerops-ai/issues/31), [#39](https://github.com/mohamedalighouma/careerops-ai/issues/39), [#40](https://github.com/mohamedalighouma/careerops-ai/issues/40) and the [acquisition backlog](BACKLOG.md#v1-acquisition-priorities). Checked issue text, source names, priority rows and score weights. Next test a synthetic Gmail digest against an existing ATS mirror. No runtime, mailbox, spending or deployment changes.
