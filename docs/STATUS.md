# CareerOps AI status and evidence

[Project dashboard #26](https://github.com/mohamedalighouma/careerops-ai/issues/26) is the single reporting record. Keep it open. Use the timestamp and source links to assess freshness. Use manual refresh until the default-branch workflow has a verified delivery receipt. [CO-017](https://github.com/mohamedalighouma/careerops-ai/issues/25) tracks the separate event-driven workflow and real delivery test. A successful fixture test alone establishes no live delivery.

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

## Event reporting

[Project status](https://github.com/mohamedalighouma/careerops-ai/actions/workflows/status.yml) runs after integration on issue changes, PR conversation comments, main pushes, completion of CI or Status signal, and manual dispatch on main. The unprivileged Status signal job handles PR changes and submitted, edited or dismissed reviews. It receives no repository permissions and performs no checkout. Review thread resolution alone may require a manual refresh. No periodic runner or new account is needed.

The writer checks the repository and main ref, uses pinned checkout at the event SHA with credentials discarded and runs only the main revision of reporting/status.py in isolated Python. It reads no artifacts, cache, PR code or executable event input. Only this reporting job requests issues write plus read access to contents, PRs and Actions. The token comes from GitHub. No repository setting or permanent token is required. GitHub issue write is repository-wide, so the script fixes its PATCH target to #26 and refuses redirects. Do not grant broader rights to work around a failure.

### Dashboard ownership

The managed region starts at the first line with `<!-- careerops-status-dashboard:v1 -->` and ends at `<!-- careerops-status-end:v1 -->`. Both must occur exactly once. Keep dated operator notes after the end marker. The reporter preserves those notes and rechecks the body before writing. GitHub offers no transaction coupling the reads to the write. Avoid concurrent manual edits and compare issue history if a conflict is suspected.

- Automated evidence covers issue counts, main and PR revisions, matching CI runs, active issue by unambiguous CO branch convention, technical review status, GitHub review decision, unresolved thread counts and the five most recently updated merged PRs. Unknown decisions do not imply approval. The report never authorizes merges.
- Maintainers record milestones, component readiness, local work, test details, approval constraints, actual execution state, owner decisions and next action below the marker. Link implementation claims to evidence. Never infer live collection, staffing, hiring outcomes or token balance from GitHub.
- The report reads at most five pages of 100 issues, five open PRs, 100 threads per PR, the last 20 comments per PR and up to 20 matching workflow runs per revision. Excess issue or PR pages fail closed. Missing review summaries, truncated threads and unmatched CI are marked unknown. CI links are evidence of the named workflow only. Verify all required checks separately.
- A single concurrency group serializes writers. New events can supersede pending runs. Every run re-reads current state. Ignore dashboard events and exclude the reporting workflow from its completion triggers. A SHA-256 digest and exact content check suppress unchanged writes. The timestamp and linked trigger identify the last changed snapshot. See job summaries for subsequent unchanged checks.
- Reads retry transient failures at most twice. No retry on throttling or uncertain writes. HTTP timeout 12 seconds, job timeout four minutes. Runner minutes and API quotas still apply. No paid fallback.

### Test, verify and recover

Run `python -I -m unittest discover -s reporting -p 'test_*.py'` offline. Mock responses exercise updates without credentials. Once integrated, check the main push run and subsequent CI completion. Compare the summary, #26 history, timestamp, main SHA, CI run and preserved operator notes. Record the event and run links on #25. An unchanged run proves reconciliation only. A changed issue body with matching receipt proves delivery.

If evidence is incomplete, inspect the read-only summary. On a failed write, re-read #26 before retrying. Reconcile manually using the procedure above or choose **Run workflow** on main. A stale event cannot publish against a newer main. If an event is missed or the workflow is unavailable, keep the last verified time and mark the report stale manually. Revert the reporting change through review to stop automatic updates and retain the issue. No branch or data rollback is required.

[GitHub event semantics](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) · [Token recursion behavior](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)
