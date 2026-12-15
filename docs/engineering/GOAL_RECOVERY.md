# Persistent Codex Goal and safe recovery

A durable repository goal is not proof of a native active Goal or automatic continuation. Use native Goal controls only if supported by the actual Codex client and account. Consult current official documentation at https://developers.openai.com/codex/ before configuring an execution method. This handbook does not enable automation or add credentials. Context compaction, subscription usage, rate limits and goal budget are different.

## State model

```mermaid
stateDiagram-v2
  [*] --> Reconcile
  Reconcile --> Running: authorized and exclusive claim
  Reconcile --> Blocked: ownership or permission unknown
  Running --> Checkpoint: coherent increment
  Checkpoint --> Running: capacity and work remain
  Running --> Running: independent local preparation during review
  Running --> WaitingForReview: no independent work remains
  Running --> WaitingForCapacity: usage limit
  Running --> Blocked: genuine dependency
  WaitingForReview --> Reconcile: supported relevant event
  WaitingForCapacity --> Reconcile: supported resume and available capacity
  Blocked --> Reconcile: verified blocker cleared
  Running --> Completed: all acceptance evidence
  Running --> Paused: owner stop
  Paused --> Reconcile: owner resume
```

## Persistent files

AGENTS.md controls authority. MASTER_GOAL.md holds durable mission; EXECUTION_PLAN.md is the ordered plan; RESUME_STATE.md holds last recoverable state; PROGRESS.md is chronological evidence; GitHub Issues/PRs, CI and Git are authoritative. Record every meaningful increment: issue, branch, base/local/remote SHA, PR, execution identifier when actually exposed, current ownership, completed/remaining steps, tests/CI, unresolved findings, blockers, next exact operation and safe resume flag. Do not include secrets, private data or hidden reasoning. Do not wait until the last token to checkpoint.

Before a known limit, finish a coherent step if safe, save work, run relevant tests, commit and push to the existing authorized feature branch if appropriate, update checkpoint and report actual stopping reason. If interrupted abruptly, reconcile working tree and remote state; do not assume the checkpoint is complete.

## Limit and recovery matrix

| Condition | Safe recovery |
| --- | --- |
| Context window/compaction | Reload focused repository checkpoint; continue same goal |
| Subscription usage exhausted | Stop; record provider-reported reset if available; resume only once capacity and supported mechanism confirmed |
| Temporary rate limit | Respect Retry-After and bounded backoff; no repeated model calls |
| Goal budget exhausted | Use supported goal controls only within authorization |
| Execution timeout/crash | Reconcile actual process/remote receipt; fence ambiguous execution, prove terminal state before replacement |
| Expired authentication | Owner restores approved access; no unauthorized credential creation |
| Review/merge or external dependency | Record blocker; wake on supported relevant event, not arbitrary comments |
| Owner pause | Do not resume until owner explicitly re-enables |

Do not rotate identities/accounts or switch to separately billed APIs to circumvent limits. Do not promise automatic quota reset resumption unless proven. Never use a GitHub comment or local lease expiration as proof a remote coding task started or stopped.

## Resume procedure

1. Verify owner has not paused project, supported execution is available and any exposed usage/reset information permits work. If unknown, fail closed rather than probing repeatedly.
2. Reconcile native Goal, current local/cloud workers, AgentOps claims/receipts, Git worktrees and remote branches/PRs. Establish one exclusive execution owner with durable claim; an ambiguous prior start/cancel blocks another dispatch until terminal proof.
3. Read trusted main AGENTS.md, MASTER_GOAL.md, EXECUTION_PLAN.md, RESUME_STATE.md, relevant issue and progress. Compare actual head/base, CI and review state.
4. Resume the existing task, branch and PR; never overwrite unknown local changes, restart completed milestones or create a duplicate PR.
5. Work within authorized capacity; checkpoint and report only meaningful progress or new blockers. Release/reconcile claim only when actual terminal state is known.

## Copyable goal launch

> Establish or resume a supported persistent Goal: complete CareerOps AI V1 and progressively migrate to V2 according to docs/engineering/MASTER_GOAL.md and linked handbook. Reconcile current GitHub and execution state; continue authorized unblocked tasks with tests, review corrections and recoverable checkpoints. Preserve Git policy and all approval boundaries. Stop at verified completion, genuine blockers, owner pause or usage limits; resume via a verified supported mechanism. Do not start parallel development.

## Optional recovery automation (inactive proposal)

Prefer verified native resumption or AgentOps Bridge event-driven dispatch. If unavailable, a single controlled recovery check (e.g. hourly) may be evaluated with owner authorization, not as the primary coding loop. It must not overlap existing local/cloud/AgentOps workers or the active Goal. Disable duplicate schedules before activation and test single-flight behavior.

> Inspect existing Goal and actual execution ownership. If complete, owner-paused, active, capacity unavailable or prior execution ambiguous, exit without changes. If stopped and an authorized supported resume route is confirmed, reconcile main/branches/PRs/CI/review/RESUME_STATE and resume the existing task only. No duplicate starts, paid fallback, unsupported APIs, permission changes or unguarded integration. Never approve your own work or integrate your delegation. Checkpoint and report meaningful changes or real blockers.

A scheduler that merely runs a prompt is not a verified Codex resumer. If unsupported, document the smallest manual owner action. AgentOps Bridge is a separate control plane, not a CareerOps runtime dependency. Its real dispatch, independent approval, CI event reconciliation and recovery must be demonstrated before activation. Do not modify its repository from this Goal.

## Local recovery limits

One existing local heartbeat targets the original CareerOps thread. Inspect current status before relying on it. It checks prior terminal state, Goal status, capacity and exclusive ownership. It cannot grant permissions, clear a limit or set an inactive Goal to active. There is no verified unattended restart receipt. If the Goal is paused, the owner can use the [supported Goal controls](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex) in the original thread. Resume only after the actual blocker clears. Never start a second worker to compensate.
