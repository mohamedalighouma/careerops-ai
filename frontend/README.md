# Job Radar fixture demo

From the repository root with Docker Compose and PowerShell installed, run the following command.

```powershell
pwsh -NoProfile -File tests/radar_demo.ps1
```

Open [Job Radar](http://127.0.0.1:4173). The demo binds the frontend to loopback only. Keep port 4173 free. The database, fixture API and browser proxy use a disposable project. Press Ctrl+C to stop. The script removes its project and volume. A fresh run builds synthetic data again. Do not expose this unauthenticated demo, supply personal data or target shared services.

Search for DevOps, inspect the score details and review uncertain matches. Try Consultant with Direct only disabled. Select individual shortlist cards and choose Record selected. The service checks the preview and writes a receipt once per job and subscription. A changed filter requires a fresh selection. Disable Direct only and search DevOps to inspect the separate synthetic Gmail alert. Its timestamp is the observation time. Alerts cannot be selected. It sends nothing. Original posting links use synthetic paths on an external host. Opening them manually leaves the local demo. The one-hour grant limits search eligibility.

## Browser test

Use Node 24, a locally installed Chrome and Docker Compose. From the repository root use these commands.

```powershell
npm.cmd ci --prefix frontend --ignore-scripts --no-audit --no-fund
$env:CHROME_PATH = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
pwsh -NoProfile -File tests/radar_demo.ps1 -Test
```

The test runs Playwright Core against the disposable stack. It blocks off-origin requests and checks desktop and narrow layouts, score evidence, filters, repeat recording and changed-preview feedback. No browser download. The browser changes the freshness window on a save request, verifies a real HTTP 409 and then confirms that a new selection still produces a receipt.

The server forwards JSON only to the fixture endpoint. The health service remains independent. The preview hash detects changes and provides no authentication. No real CV, live salary, map, competition metric or forecast is supplied by the demo.
