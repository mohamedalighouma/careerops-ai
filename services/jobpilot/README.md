# JobPilot

Independent local pilot for one candidate. Copy this directory anywhere. Python 3.11+ is the only dependency for discovery, tests and HTTP. No AI, account, cloud, CareerOps or Docker dependency. No background scheduling is installed.

## Windows PowerShell

    py -3 service.py scan
    py -3 service.py jobs
    py -3 service.py serve

Open http://127.0.0.1:8765/jobs after starting the server. Stop with Ctrl+C. Run scan again in another terminal for fresh results. Use python3 instead of py -3 on Linux. Run tests with py -3 -m unittest.

GET /health gives configuration counts, GET /jobs lists matched records from the last successful snapshot of each feed, GET /applications lists claims. CareerOps can poll these from the same host. For example, use Invoke-RestMethod http://127.0.0.1:8765/jobs and key records by employer and ref. Local read-only endpoint, no authentication, never expose to a network.

Two initial public Lever feed configurations (Scaleway and Swile) have been read successfully once. A failed scan returns a nonzero exit status and preserves that feed's previous snapshot. Check freshness before use. Matching uses titles and explicit France location evidence. The 100 names in the CSV are rollout targets, not connected portals. The service never turns search results directly into an application.

## Optional application prototype

Only for a locally trusted, tested route. Install with py -3 -m pip install playwright and py -3 -m playwright install chromium. Use py -3 service.py apply --batch C:\private\batch.json. This command can submit real applications. There is no confirmation prompt. Never accept batch files from a website. Keep documents and batch files outside Git. Example disabled configuration follows.

```json
[{
  "employer":"FR0052","ref":"DEMO",
  "checks":{"direct":false,"france_eligible":false,"match_approved":false,"requirements_met":false,"history_checked":false,"submission_permitted":false},
  "route":{"url":"https://example.invalid/job","action":"https://example.invalid/send","form":"#application","final_label":"Submit application","cv_label":"CV","receipt":"#receipt"},
  "fields":{"First name":"Example"},"cv":"C:/private/CV.pdf"
}]
```

All six checks require trusted upstream verification. No employer form has been certified. Only simple same-origin HTML forms with data-requisition-id and a new receipt carrying data-status="submitted" and the same data-requisition-id are supported. Scripts, external resources and alternate routes are blocked. No generic consent or authentication handling. Use the same canonical employer ID and requisition across all runs. Check history from previous tools separately before enabling a route.

SQLite lives in ~/.jobpilot/jobs.db. JOBPILOT_HOME overrides the folder. Preserve this private directory across upgrades. Do not run competing instances with different stores. An unconfirmed claim prevents automatic retries after a crash. Reconcile any uncertain result directly with the employer.
