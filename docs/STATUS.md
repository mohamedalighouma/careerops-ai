# CareerOps AI status and evidence

[Project dashboard #26](https://github.com/mohamedalighouma/careerops-ai/issues/26) is the single reporting record. Keep it open. Use the timestamp and source links to assess freshness. The current procedure is manual. [CO-017](https://github.com/mohamedalighouma/careerops-ai/issues/25) tracks the separate event-driven workflow and real delivery test. No automatic refresh or unattended execution is established here.

## Refresh after each meaningful increment

1. Read [issues](https://github.com/mohamedalighouma/careerops-ai/issues?q=is%3Aissue), [PRs](https://github.com/mohamedalighouma/careerops-ai/pulls), exact reviews and threads, [main](https://github.com/mohamedalighouma/careerops-ai/commits/main) and [Actions](https://github.com/mohamedalighouma/careerops-ai/actions). Follow pagination. Count closed over total separately for product CO-001–014, documentation CO-015–016 and governance CO-017. Exclude pull requests and #26. Flag unmapped work or incomplete pages. Do not extrapolate project completion from issue counts.
2. Verify branch, head, base, CI event, run and tested revision. Report technical review separately from required approvals. Record recent integrations and their main CI. Distinguish local preparation, pushed work, integration, deployment and live verification. Synthetic tests establish fixture behavior only.
3. Re-read #26 and verify the opening marker `<!-- careerops-status-dashboard:v1 -->`. Preserve the marker and owner notes. On unexpected edits, reconcile before writing. Update only its body when evidence changes. Include successful refresh time in UTC and Europe/Paris, source, milestone, component status, blockers, owner decisions and next action. Link evidence. Read back the saved result.
4. On incomplete evidence, mark affected fields unknown or stale and keep the last successful timestamp. If writing fails, record the failure on the issue or in the Actions summary. Never infer merge rights, live results, usage balance or automatic delivery.

## Evidence record for both issue and PR

Append a dated entry for each meaningful change. Link records in both directions. Preserve prior evidence and distinguish pending checks from failures. Use explicit “not applicable” with a reason where needed.

| Field | What to record |
| --- | --- |
| UTC and ownership | Issue, PR, single owner, branch, dependencies, exact base and head, local commit and tree if different |
| Intent | Plan, acceptance criteria, design choice, implementation and affected modules |
| Validation | Actual commands, environment, counts, failures, regression and root cause, CI and independent review links |
| Safety | Security and privacy impact, cost, migration, compatibility, rollback and recovery |
| Decision | Open findings, eligible approval evidence when required, integration gates, merge SHA and main CI |
| Continuation | Blockers, next precise task, checkpoint and actual execution status |

Keep stable instructions and architecture in Git. Attach the resulting SHA and later run receipts to the issue and PR so recording evidence does not invalidate the reviewed commit. Update [PROGRESS](../PROGRESS.md), [resume state](engineering/RESUME_STATE.md), [roadmap](../ROADMAP.md), [backlog](../BACKLOG.md), [decisions](../DECISIONS.md), README and affected module docs where their content changes. Never put secrets, private data or untrusted executable content into reports.

## Integration and recovery

[AGENTS.md](../AGENTS.md) on trusted main governs integration. A feature branch cannot authorize its own merge. A failed or unsupported guard, unclear actor eligibility or missing review evidence blocks the merge. Record the precise failure without exposing credentials. Continue isolated local preparation under the [Git workflow](engineering/GIT_WORKFLOW.md). Before a limit, checkpoint the exact next operation, tests and dependencies. Follow [recovery](engineering/GOAL_RECOVERY.md) and never launch a duplicate session.
