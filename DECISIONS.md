# Architecture decision log

## ADR-001 — Geographic and employer focus
Status: accepted for planning. Montpellier + 30 km and direct CDI first; France expansion later. This improves useful opportunities per unit cost. ESN and unknown are explicit classifications; never infer direct employment without evidence.

## ADR-002 — Modular monolith before distributed deployment
Status: proposed. Python, FastAPI, PostgreSQL, DuckDB, Docker Compose and pytest. Scale with bounded async workers and Redis when measured bottlenecks justify them. Defer Kubernetes and n8n as infrastructure dependencies until needed.

## ADR-003 — Bulk company data and API-first jobs
Status: proposed. SIRENE Parquet bulk import, public ATS adapters and authorized feeds. Gmail alerts supplement access. Firecrawl/Exa only for targeted enrichment. Provider pricing and access change; no live use before validation.

## ADR-004 — Human approval gates
Status: accepted for planning. Agents may plan, code, test, open PRs and draft outreach. No self-merge, paid purchase, production release, unapproved credential use or external messaging. Treat external content as untrusted.

## ADR-005 — Shared GitHub handoff
Status: proposed. Issues, PRs, CI and PROGRESS.md are the durable agent coordination surface. Scheduled development is separate from application collection. Initially use Codex Cloud manually; automate only after authorization, budget and permissions are confirmed.

## ADR-006 — Delegated routine PR approval and merge
Status: accepted by owner on 2026-12-13. Supersedes only the individual routine-merge approval requirement in ADR-004/005. ChatGPT may independently review and merge routine Codex PRs after exact-head CI and independent review, resolution of security and review findings, and compliance with GitHub protection. Codex cannot merge its own work. All other owner gates remain. See AGENTS.md for the authoritative procedure.

## ADR-007 — Job source identity (CO-002)
Proposed in #2. Keep job UUIDs independent of provider identifiers. Enforce one
job per source and external ID in PostgreSQL. Retain the newest observation per
alias. Importers must resolve conflicts explicitly before changing a mapping.
This supports replay and multiple source links without fuzzy matching or a
historical payload archive.

## ADR-008 — Local SIRENE stock import
Proposed for #3. Use DuckDB to project and filter paired stocks, then stream
bounded batches into a temporary PostgreSQL table. Commit the upserts,
department snapshot cursor and successful run together. Do not infer removals
from a filtered stock. See docs/SIRENE.md for diffusion and retention limits.

Department cursors order imports within one source. Since a SIRET can occur
in multiple departments, compare its own stock date atomically on conflict.
A company observation may cover a different site and cannot date every address.

## ADR-009 — Functionally ambitious V1, progressive V2
Status: owner-selected direction; detailed implementation proposed in #18. Refines ADR-002: modular monolith with explicit domain ownership and versioned event contracts; PostgreSQL transactional outbox/tasks first; extract collection/discovery/AI/worker contexts when justified. Strangler Fig, single authoritative writer, shadow verification, reversible cutover or tested forward recovery. RabbitMQ and Kubernetes later. See [architecture](docs/engineering/ARCHITECTURE_V1.md) and [migration](docs/engineering/MIGRATION_V2.md). No deployment activation.

## ADR-010 — Trunk-based workflow and persistent goal
Status: proposed in #18. Short-lived issue-linked branches, regression-first corrections, exact-head CI/review, no self-merge, no permanent develop or V2 branch. Persist the master goal, execution plan and resume checkpoint. Native Codex Goal/resume and AgentOps dispatch remain conditional on supported verified execution and single-flight controls. No change to ADR-006 authority, no branch-rule activation, no paid fallback. See [Git workflow](docs/engineering/GIT_WORKFLOW.md) and [recovery](docs/engineering/GOAL_RECOVERY.md).

## ADR-011 — Complete scans and source-scoped absence
Proposed for #4. Accept a bounded complete result or a controlled failure.
Keep missing evidence per source alias. A failure cannot advance a cursor or
close a job. Replay is keyed by board and UTC scan instant. The mock adapter
uses a source row lock. Revisit network isolation and leases before live use.

## ADR-012 — Separate domain evidence from collection authority

Proposed for #11. Append bounded synthetic verification results to domain_checks.
Resolve the newest decision against current company identity at read time.
Never overwrite companies.domain or register a collection source as a side effect.
This preserves evidence and allows a later conflict to invalidate an earlier match.
See [domain verification](docs/DISCOVERY.md) for rollback and limits.

## ADR-013 — Bind board discovery to a specific domain observation

Proposed for #11. A synthetic owner record and the explicit link chain must
agree before returning a Lever board. Bind each check to its domain evidence
by composite foreign key. A newer domain decision invalidates old board
results, even for an unchanged domain. Keep discovery independent of collection
authority and never retain raw HTML. See [discovery](docs/DISCOVERY.md).

## ADR-014 — Conditional routine integration and local continuity

Owner direction recorded in [#25](https://github.com/mohamedalighouma/careerops-ai/issues/25). Effective only after independent review and eligible owner or maintainer integration into main. Supersedes only conflicting routine integration and waiting provisions in ADR-004, ADR-005, ADR-006 and ADR-010. Earlier records remain historical. [AGENTS.md](AGENTS.md) controls every merge.

Standing authorization removes repeated routine confirmation. Codex may execute a guarded routine merge of its implementation only after independent review, all required separate approvals and successful current CI. Never self-approve or integrate delegation changes. ChatGPT retains its existing independent role. Preserve one published implementation and one worker. Isolate independent local preparation and reconcile before publication. [Dashboard #26](https://github.com/mohamedalighouma/careerops-ai/issues/26) records evidence without rewriting main. Automatic reporting is a separate change.

Rollback by owner revocation or independently reviewed revert. Stop affected merges immediately on revocation. No runtime, credential, protection, spending or deployment changes.

## ADR-015 — Default-branch status reporting

For #25, keep #26 as the only status target. Separate the unprivileged PR signal from the trusted metadata reader and writer. Hash only stable evidence. Preserve operator notes and report missing facts as unknown. Use manual dispatch and read-only job summaries for recovery. No main rewrites, development dispatch, approvals, merges or payments. See [status operations](docs/STATUS.md).

## ADR-016 — Opt-in React fixture frontend

Proposed for #9. Bundle React with esbuild in a separate container. Use a same-origin Node server for static files and a single fixed API route. Keep the fixture FastAPI factory on the Compose network and preserve the credential-free health service. The fixture API receives synthetic reviews and a profile from its bootstrap process. It never accepts profile uploads. Review receipts require a matching preview and a database transaction. This supports local browser testing without an external runtime, hosted assets or browser-side database credentials. Authentication, production tenancy and deployment remain out of scope. See [frontend instructions](frontend/README.md).

## ADR-017 — Standalone JobPilot submission fencing

Proposed for #90. Keep the local worker and its SQLite ledger independent of
CareerOps. Use reviewed tenant bindings and a platform-specific Playwright
workflow. Commit a unique claim before the final click and allow only the
verified same-job submission destination. Preserve legacy claims and records.

An uncertain result requires reconciliation. An explicitly reconciled
negative result can be retried by an operator while retaining the prior claim
in the audit history. CAPTCHA and unsupported authentication stop that
application. Do not bypass these controls. Roll back by stopping the worker
and preserving the latest private claim ledger. Reconcile attempts made after a
backup before restarting from restored data. No production
deployment, scheduler installation or genuine application is implied.

Cegid records the claim before the first CV upload and upgrades its stage
before final submission. Each upload checks current worker ownership. The final
form must carry the expected job identifier and only recognized hidden fields.
An interrupted upload requires reconciliation before an explicit retry. Existing
claim rows migrate to the submission stage. Preserve the latest claim ledger
and stage history when rolling back.

Similar requisitions can be released only after an operator confirms the
specific pair is distinct. Record the fingerprint and evidence reference
without changing the original claim. An explicit retry is still required.
