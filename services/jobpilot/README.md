# JobPilot

JobPilot is a standalone local Python service for direct-employer applications. It uses SQLite, Chromium and Playwright. Normal execution needs no AI service, paid infrastructure or CareerOps process.

## Current coverage

Lever has a shared single-page workflow for Scaleway and Swile. Read-only inspection of both live forms found hCaptcha, so JobPilot skips them. The Cegid DigitalRecruiters workflow supports two explicitly reviewed postings with a consent iframe, PDF upload and final form. Both workflows have end-to-end local Chromium fixtures. Live submission evidence is kept in the private local ledger.

The 100 target files in `employers/` preserve the existing registry. Cegid has a fixture-tested workflow. Scaleway, Swile, Alan, Qonto, Mistral and Ivalua have observed forms. Septeo has an observed application route with CAPTCHA. Greenhouse, SmartRecruiters and Ashby have no submission adapter yet. Run `python app.py coverage` for the machine-readable report. Level 0 means registered, 1 career site verified, 2 discovery observed, 3 form detected, 4 form completion implemented, 5 fixture submission tested, and 6 genuine submission confirmed. Platform fixture results do not establish an employer's live submission status.

## Install

On Windows with Python 3.12 and PowerShell, run from this directory.

    .\install.ps1
    .\start.ps1 -Unattended
    .\stop.ps1

The installer creates a virtual environment, installs Chromium, initializes private storage, runs tests and checks API health. Configure the profile before enabling submissions. The background process survives closing the terminal. To start at logon, explicitly run `.\install_scheduler.ps1`. The optional task uses the current user. Remove it in Task Scheduler when no longer needed.

On Linux, use Python 3.11 or newer.

    python3 -m venv .venv
    . .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m playwright install --with-deps chromium
    python app.py setup
    python app.py doctor
    python -m unittest discover -v
    python app.py run --unattended

The Linux browser dependency installation may require administrator privileges. Install system dependencies using your distribution's approved method if needed.

## Private configuration

Setup creates `~/.jobpilot/profile.json`, `settings.json`, `api.token` and `jobs.db`. Set `JOBPILOT_HOME` to use another private directory outside the repository. Keep the entire directory private and backed up. Setup preserves existing files. The example profile starts with submission disabled.

Run `python app.py configure` for the one-time interactive setup. It preserves existing values and asks for explicit authorization. Additional answer mappings and prior applications can be entered in the private JSON file.

Populate `fields` with verified values. Lever accepts `name`, `email`, `phone`, `location`, `org` and the keys `urls[LinkedIn]`, `urls[GitHub]`, `urls[Portfolio]` and `urls[Other]`. The optional `details` object stores additional verified facts. Exact French and English labels can use its name, address, location and availability fields. Employment and education history are stored for reference and are never inferred.

Add each existing PDF to `documents` using its absolute path, SHA-256, language `fr` or `en`, and optional technology tags. Set `fallback` to true only for a verified general-purpose CV. A document hash is checked before upload. For supporting PDFs, map the exact form question to a document in `supporting_documents`. Use `Get-FileHash -Algorithm SHA256 <path>` on Windows to obtain a hash.

Use `questions` for verified answers. Each entry has an `id`, `synonyms` with `fr` and `en` lists, `answer`, `answer_type` of text, boolean or choice, `source`, `verified` set to true, and `confidence` set to 1.0. Optional `employers` restricts the answer to listed target IDs. Exact `answers` mappings are also supported. Legally significant prompts require an exact entry in `declarations`. Optional marketing and sensitive questions are skipped. Unknown required questions stop that application.

Set `history_reviewed`, `france_work_authorized`, `matching_reviewed` and `auto_submit_authorized` to true only after verifying each fact and authorizing the matching policy. Add existing employer and requisition pairs to `previous`. Configure verified skills, exclusions and the minimum skill match count. The current policy requires explicit France and permanent employment evidence, a matching role and verified skills. Unsupported or ambiguous jobs are skipped.

Settings bound pre-submission attempts, spacing per employer and retry delay. A rate limit backs off the employer. There is one worker, one browser and one active context at a time. Authentication and CAPTCHA are unsupported. The reviewed Cegid workflow handles its consent iframe and upload step. Other multi-step forms stop the application and the queue continues.

## Run

Use an official Lever job URL for an approved employer or an exact reviewed Cegid URL listed in `CEGID_POSTINGS` in `lever.py`. A queue entry must explicitly allow submission in addition to the private profile authorization.

    python app.py apply --url $jobUrl --auto-submit
    python app.py apply --csv jobs.csv --auto-submit
    python app.py apply --json jobs.json --auto-submit
    python app.py scan
    python app.py run --unattended --all-eligible --auto-submit

CSV uses a `job_url` header. JSON accepts a list of URL strings or objects containing `job_url`. Repeated `--url` arguments are supported. `scan` refreshes the two verified Lever public feeds. Cegid postings are queued by their reviewed URLs. `--all-eligible` queues active stored listings and the worker rechecks each one. The `run` command starts the API and worker. Use `--visible` for browser debugging. The same commands work with `.venv\Scripts\python.exe` on Windows.

    python app.py history
    python app.py statistics
    python app.py exceptions
    python app.py diagnose <application-id>
    python app.py pause
    python app.py resume
    python app.py stop

The database keeps state transitions and confirmed receipt markers. Diagnostics contain structural counts and fixed categories only. A durable claim precedes the final click. Cegid also records an upload claim before transmitting the CV and checks worker ownership and control before each upload request. An interrupted upload becomes `UPLOAD_UNCONFIRMED`. An uncertain final submission becomes `SUBMITTED_UNCONFIRMED`. Neither can be automatically retried. Verify whether an application was submitted with the employer before using `reconcile <id> --confirmed yes|no --reference <opaque-reference>`. An explicitly reconciled negative result can be retried with `retry <id> --auto-submit`. Earlier claims and their stages remain in the audit history. Stop fences future posts and cannot retract a request already sent.

For `POSSIBLE_DUPLICATE`, use `duplicate-candidates <id>` to inspect matching
claims. After verifying that two requisitions are distinct, use
`resolve-duplicate <id> --against <other-id> --reference <opaque-reference> --confirm-distinct`.
Resolve each matching claim separately, then explicitly retry. The original
claim remains intact and the resolution applies only to that fingerprint.

## Local API

`run` serves the API on `127.0.0.1:8765`. `python app.py serve` starts only the API. `GET /health` is public on loopback. Other routes require `Authorization: Bearer <local-token>`. Do not expose the port or share the token.

- `GET /v1/platforms`, `/v1/employers`, `/v1/coverage`
- `GET /v1/applications`, `/v1/applications/{id}`, `/v1/applications/{id}/events`, `/v1/applications/{id}/diagnostics`, `/v1/applications/{id}/duplicates`
- `GET /v1/statistics`, `/v1/exceptions`
- `POST /v1/detect` with `job_url`
- `POST /v1/applications` with `job_url`, optional `auto_submit`, `source` and `candidate_profile` set to `default`
- `POST /v1/applications/bulk` with `jobs` containing `job_url` objects and the same optional settings, up to 1,000 entries
- `POST /v1/applications/{id}/retry` or `/reconcile` with the corresponding CLI settings
- `POST /v1/applications/{id}/resolve-duplicate` with `against`, `reference` and `distinct: true`
- `POST /v1/worker/start`, `/pause` or `/stop` with an empty JSON object

An optional `Idempotency-Key` header protects repeated requests. Bulk requests are atomic. The dependency-free `client.py` exposes `JobPilotClient` for a future CareerOps integration and reads the private token from a local file.

## Verification and maintenance

    python -m pip install -r requirements-dev.txt
    python -m ruff check .
    python -m ruff format --check .
    python -m unittest discover -v

Windows also provides `.\test.ps1`. CI runs the same tests with Chromium on Linux. Tests submit only to a loopback fixture. Live inspection must remain read-only unless the candidate and authorization are verified.

The adapters accept only reviewed tenant bindings or exact reviewed Cegid URLs. The browser restricts destinations and permits the final same-job POST only after a durable claim. Cegid upload redirects are restricted to the same origin and final form path. The final form and submitted payload must contain the expected `jobAdId`. Hidden controls are restricted to the job identifier and recognized CSRF fields. Forms without an explicit binding stop for review. A failed Cegid upload workflow stops without automatic reupload. Adding a tenant or posting requires source review, evidence, an updated inventory and browser tests. Incoming URLs cannot modify the trust list. The legacy prototype submission entry points are disabled.

Before upgrading, stop the worker and back up the private directory, including SQLite and any WAL files. Preserve the latest claim ledger during rollback. Reconcile attempts made after the backup before restarting, since restoring an older ledger alone can cause duplicate submissions. The `jobs` and `claims` tables from the original pilot are preserved. PostgreSQL is not required and is not implemented for this standalone version.
