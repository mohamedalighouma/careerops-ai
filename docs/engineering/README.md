# CareerOps AI engineering handbook

Status: proposed in CO-015 (#18), 2026-12-15. The owner selected V1 first, progressive V2 migration, and a persistent Codex mission. This handbook specifies the implementation approach; it does not assert that proposed functionality, native Goal resumption, or repository controls are active.

## Start here

[Project presentation](../presentations/README.md): dated English presentation and reference material; not a live implementation status report.

| Document | Purpose |
| --- | --- |
| [Master goal](MASTER_GOAL.md) | Durable Codex mission, authority, acceptance and continuation rules |
| [V1 architecture](ARCHITECTURE_V1.md) | Runtime, domain boundaries, persistence, APIs, events and security |
| [ATS collection design](ATS_ENGINE.md) | Discovery, provider interface, scan consistency, deduplication and scheduling |
| [Delivery plan](EXECUTION_PLAN.md) | Dependency-aware roadmap and measurable exit gates |
| [Git workflow](GIT_WORKFLOW.md) | Trunk-based development, worktrees, PRs, approval and release policy |
| [Bug and incident playbook](BUG_MANAGEMENT.md) | Regression tests, prioritization, hotfixes, RCA and recovery |
| [Testing and delivery](QUALITY_AND_CI.md) | Test matrix, CI/CD, security and performance evidence |
| [V2 migration](MIGRATION_V2.md) | Strangler Fig extraction, data ownership, cutover and recovery |
| [Persistent execution](GOAL_RECOVERY.md) | Checkpoints, limits, safe resume and AgentOps integration |
| [Resume state](RESUME_STATE.md) | Recoverable checkpoint; refresh against GitHub before acting |
| [Operations and security](OPERATIONS.md) | Deployment, source policy, telemetry, budgets and recovery |

## Precedence

Owner-approved scope and [AGENTS.md](../../AGENTS.md) govern permissions and merge authority. GitHub issues/PRs, current Git objects and CI are the authoritative implementation evidence. [VISION](../../VISION.md), [ARCHITECTURE](../../ARCHITECTURE.md), [ROADMAP](../../ROADMAP.md), [BACKLOG](../../BACKLOG.md), [DECISIONS](../../DECISIONS.md) and [PROGRESS](../../PROGRESS.md) remain the project-level index. The handbook refines their technical implementation, not authorization. If documents conflict, stop the disputed action and reconcile through an issue and reviewed ADR. Do not silently relax policy.

## Current baseline

Verified on 2026-12-15: main 203fa696cbcd4832e4a84a943846b8e767d3148a, CO-001–003 merged (#15–17), CO-004 (#4) open. No open PRs at the time of the preflight, before this documentation change. No live ATS pilot or production deployment is evidenced by those merged changes. Main was reported unprotected; branch-protection recommendations are not active settings. AgentOps Bridge is separate; its actual launch capability must be verified before depending on it.

## Quick start for Codex

Read the master goal and resume state, reconcile current branches/PRs/CI and active execution ownership, continue the existing CO-004 scope from current main, and never self-merge. Native Goal and recovery configuration are conditional on supported, verified controls in the actual environment. See the [recovery runbook](GOAL_RECOVERY.md).
