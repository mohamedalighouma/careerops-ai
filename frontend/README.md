# Job Radar fixture demo

A remote counter requires a reviewed remote workplace and a France-wide remote comparison group. On-site counters require an on-site review. Montpellier counts additionally require reviewed distance within 30 km. Incompatible evidence is omitted before ordering.

### Search area

Montpellier +30 km remains the default. France includes reviewed French workplaces and roles eligible for remote work in France. France remote only requires explicit remote evidence. Missing review evidence cannot qualify a role for the shortlist. Remote counters use their own comparison group. Changing scope requires a fresh preview. Receipts deduplicate across views. More matches shows eligible roles deferred by the ten-role or two-per-employer limit within the bounded candidate pool. Only the shortlist is recorded.

French competition cards distinguish observed submissions from platform interest. The optional priority toggle moves scores of at least 70 with low observed competition first without hiding other results or changing receipts. Synthetic ratings expire one hour after the checkpoint, checked every ten seconds in the browser.

### Synthetic comparisons

Expand the comparison below stated pay. Reviewed fixture roles use a frozen sample separate from search results. The demo tries Montpellier within 30 km over 90 then 180 days before widening to Occitanie over 180 days. Only comparable closed bounds from at least 20 distinct vacancies across five employers produce medians. Up to five links navigate to in-page fixture records. Supplier and salary observations stay separate. These figures do not represent the live market.

### Private comparison

Open Compare my request under fixed annual gross or supplier daily HT. The initial request uses the upper endpoint when known, otherwise the lower endpoint. Change it to compare with the disclosed maximum. Conditional bonuses stay separate. Daily billing subtracts holidays and gaps from working days, then portage and yearly expenses from turnover. Target rates round up to cents. Client budgets require an explicit margin or markup basis and never modify supplier calculations. These are illustrative pre-tax figures. Use synthetic values only. Edits live in component memory and reset on unmount or Reset scenario. Closing the disclosure alone retains edits.

Salary examples are synthetic. Set Fixed gross €/year to 56000 to retain the €60,000 annual offer. An overlapping range requires review. Expand Stated pay evidence to inspect the clause. Search Consultant with Direct only disabled to inspect separate supplier and client amounts. No tax conversion or take-home estimate.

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
