# Resume checkpoint — initial documentation snapshot

Recorded 2026-12-15 during CO-015 documentation preflight. This is a starting checkpoint, not a live execution lease or evidence of a native active Goal. Reconcile on every resume.

| Field | Value |
| --- | --- |
| Product milestone | M2 next: first ATS adapter |
| Verified main at preflight | 203fa696cbcd4832e4a84a943846b8e767d3148a |
| Merged product issues | CO-001, CO-002, CO-003 (#1–3; PRs #15–17) |
| Next implementation issue | CO-004 (#4), first fixture-backed Lever adapter |
| Documentation issue | CO-015 (#18), separate handbook PR |
| Implementation branch/PR | No open PR visible at preflight; active local/cloud work not independently established |
| Local SHA / execution ID | Unknown; inspect actual execution and Git worktree |
| Latest main CI | Previously recorded passing run 49128965915; refresh before action |
| Review findings | CO-003 prior correction merged; inspect current PRs for new findings |
| Current blockers | Live provider authorization, independent approval identity and verified automated dispatch/resume remain separate gates |
| Safe to resume | Conditional: prove no other active worker and reconcile current state |
| Next exact action | Read #4 handoff, check current main, branch claims and PRs; continue existing authorized Lever implementation or create one focused branch only if no prior work exists |
| Usage/reset | Unknown; inspect supported controls, never guess or repeatedly retry |

Last verified main CI reference: https://github.com/mohamedalighouma/careerops-ai/actions/runs/49128965915. Existing handoff: https://github.com/mohamedalighouma/careerops-ai/issues/4#issuecomment-7675188882.

## Update template

- UTC timestamp, milestone, issue, branch and PR
- Base SHA / local SHA / remote SHA / execution receipt / claim owner
- Completed steps and next precise unfinished operation
- Tests: command, environment, exact SHA, result; CI links and review status
- Blockers, usage limit/reset if provider exposes it, costs and external effects
- Safe-to-resume decision, unknowns, active-worker reconciliation and terminal proof

Do not record tokens, secrets, private CVs, interview transcripts or hidden reasoning. See [recovery](GOAL_RECOVERY.md).
