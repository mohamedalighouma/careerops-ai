# CareerOps AI engineering handbook

Status: proposed in CO-015 (#18), 2026-12-15. The owner selected V1 first, progressive V2 migration, and a persistent Codex mission. This handbook specifies the implementation approach; it does not assert that proposed functionality, native Goal resumption, or repository controls are active.

## Start here

[Project presentation](../presentations/README.md): dated English presentation and reference material; not a live implementation status report.

| Document | Purpose |
| --- | --- |
| [Master goal](MASTER_GOAL.md) | Durable Codex mission, authority, acceptance and continuation rules |
| [V1 architecture](ARCHITECTURE_V1.md) | Runtime, domain boundaries, persistence, APIs, events and security |
| [ATS collection design](ATS_ENGINE.md) | Discovery, provider interface, scan consistency, deduplication and scheduling |
| [Job acquisition engine](JOB_ACQUISITION_ENGINE.md) | Three engines, historical storage, scaling and 5,000 observations/hour benchmark |
| [Machine learning](MACHINE_LEARNING.md) | Salary and TJM, skills, ranking, feedback and model validation |
| [Delivery plan](EXECUTION_PLAN.md) | Dependency-aware roadmap and measurable exit gates |
| [Git workflow](GIT_WORKFLOW.md) | Trunk-based development, worktrees, PRs, approval and release policy |
| [Bug and incident playbook](BUG_MANAGEMENT.md) | Regression tests, prioritization, hotfixes, RCA and recovery |
| [Testing and delivery](QUALITY_AND_CI.md) | Test matrix, CI/CD, security and performance evidence |
| [V2 architecture](ARCHITECTURE_V2.md) | Post-V1 service boundaries, data, ML, security, sizing and [ordered tasks](../../BACKLOG.md#post-v1-delivery) |
| [V2 migration](MIGRATION_V2.md) | Strangler Fig extraction, data ownership, cutover and recovery |
| [Persistent execution](GOAL_RECOVERY.md) | Checkpoints, limits, safe resume and AgentOps integration |
| [Resume state](RESUME_STATE.md) | Recoverable checkpoint; refresh against GitHub before acting |
| [Operations and security](OPERATIONS.md) | Deployment, source policy, telemetry, budgets and recovery |

## Precedence

Owner-approved scope and [AGENTS.md](../../AGENTS.md) govern permissions and merge authority. GitHub issues/PRs, current Git objects and CI are the authoritative implementation evidence. [VISION](../../VISION.md), [ARCHITECTURE](../../ARCHITECTURE.md), [ROADMAP](../../ROADMAP.md), [BACKLOG](../../BACKLOG.md), [DECISIONS](../../DECISIONS.md) and [PROGRESS](../../PROGRESS.md) remain the project-level index. The handbook refines their technical implementation, not authorization. If documents conflict, stop the disputed action and reconcile through an issue and reviewed ADR. Do not silently relax policy.

## Current baseline

Verified at [main 44381cf](https://github.com/mohamedalighouma/careerops-ai/commit/44381cff6858c7345773a761ee6d8577f0b8b146). The foundation, schema, synthetic SIRENE import, Lever collection, domain evidence and career links are integrated. See [#26](https://github.com/mohamedalighouma/careerops-ai/issues/26) for current work. No live pilot, deployment or automated dispatch is implied.

## Quick start for Codex

Read the master goal and resume state. Reconcile GitHub state and worker ownership, then follow [AGENTS.md](../../AGENTS.md) on main. Use [status reporting](../STATUS.md) and the [recovery runbook](GOAL_RECOVERY.md).
