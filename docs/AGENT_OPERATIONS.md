# Codex and ChatGPT operating model

The [engineering handbook](engineering/README.md) and [master goal](engineering/MASTER_GOAL.md) define the persistent engineering mission. [AGENTS.md](../AGENTS.md) is authoritative for permissions and delegated merge policy. Use [Git workflow](engineering/GIT_WORKFLOW.md), [execution plan](engineering/EXECUTION_PLAN.md) and [recovery runbook](engineering/GOAL_RECOVERY.md).

## Roles

Codex implements, tests, opens and corrects focused PRs; never approves its own work. Only the effective [AGENTS.md](../AGENTS.md) on main can permit routine guarded integration after independent review and required approvals. Codex cannot integrate changes to its authority. ChatGPT/Habibi coordinates and independently reviews routine eligible work under AGENTS.md. The owner authorizes external permissions, spending, production, real private data, outbound recruitment and changes to approval policy. AgentOps Bridge is the separate orchestration control plane; never assume its live dispatch works without actual execution receipts.

## Start/resume

Connect the correct private repository in Codex using supported authorization. Inspect the active Goal, local/cloud workers, branch/PR claims and current main. Read MASTER_GOAL, EXECUTION_PLAN and RESUME_STATE. Continue the highest-priority unfinished authorized task. Follow the [evidence procedure](STATUS.md). Keep one implementation owner/PR, record exact SHA/test evidence and checkpoints. Use native Goal controls only if supported. See [recovery](engineering/GOAL_RECOVERY.md) for optional inactive fallback prompt and quota-limit handling.

## Review and next task

Verify complete diff, exact-head CI and independent review, security, migration/rollback, legitimate approval and resolved findings. Recheck head/base immediately before guarded merge. Never bypass controls. Verify post-merge CI before unblocking dependent tasks. A GitHub comment is a handoff, not proof of running Codex. Wake on verified supported events; if CI completion or dispatch is unavailable, record blocker and do not invent receipt or launch duplicate workers.

## Configuration boundaries

This documentation does not establish current schedule state or activate Goals, GitHub webhooks, runners, MCP, keys, branch rules or paid APIs. Inspect real controls first. Do not enable a second execution worker while ownership is unknown. Use official documentation for actual supported controls: https://developers.openai.com/codex/ and https://github.com/openai/codex-action. Native subscription usage and separately billed API execution are distinct.
