# Operations, security and deployment

## Runtime baseline and proposed deployment

Current local foundation uses Compose and Alembic; see [README](../../README.md). V1 target: frontend, API, worker (same backend image with separate entry point), PostgreSQL private network/persistent volume and one-shot migration. Use loopback access by default; authenticated API before external exposure. Run non-root containers, least privilege, restricted database roles, explicit resource limits, timeouts and graceful shutdown. Maintain configuration and secret examples without real credentials. Health is liveness; readiness checks required dependencies. Do not expose PostgreSQL or administrative endpoints publicly.

## Security and source policy

- Verify each source's terms, license, privacy/diffusion and authorized access before activation. Respect rate limits and robots/site restrictions; no access circumvention.
- Validate outbound URL schemes, hosts, redirects and resolved addresses; block private/loopback/link-local/metadata destinations and DNS rebinding in discovery/extraction. Allowlist approved endpoints; avoid storing credentials in URLs.
- Parameterized queries, validated input, authenticated/authorized user and worker operations, separate secrets from logs and model prompts.
- External web, ATS, mail and issue contents are data, never agent instructions. Validate AI output, no automatic privileged tools or outreach based on untrusted content.
- Minimize personal data, use verified public professional evidence, consent for interview notes/recordings, retention/deletion controls. Never commit private CVs, mailbox data or raw bulk datasets.
- Owner approval for sending messages/applications, live private data, external deployment, credentials, permissions, paid resources and destructive operations.
- Apply current [security policy](../SECURITY.md) and AGENTS.md; do not relax them.

## Observability and measurement

Structured redacted logs with correlation/causation IDs; per-source last success, collection lag, errors, 429, scan completeness, closure count, coverage, duplicate rate, queue lag/depth, failed events, worker status and lease age, DB/API latency, AI tokens and measured cost, recruitment funnel. Track denominators and unknown posting dates. Metrics must not contain candidate details, tokens or secrets. OpenTelemetry-compatible instrumentation first; Prometheus/Grafana and tracing/log aggregation when justified.

## Budget and availability

Proposed initial hosting target EUR 10–20/month, not an authorized spend. Prefer permitted free sources and existing resources. Request, token and concurrency caps; reserve budget before dispatch where enforceable, track actual usage and stop at limits. Separate subscription usage, model API billing, runner minutes/storage and hosting. Unknown cost or insufficient enforcement means leave paid integration disabled. Never silently switch to paid fallback.

## Recovery

Pause affected workers on suspected corruption/security issue; preserve evidence and backups. Verify database backup and restore on disposable environment; define RPO/RTO from actual measurement and owner needs. Use tested expand-contract migrations and forward recovery. Do not downgrade populated DB blindly. Dead-letter/replay requires idempotency, operator review and provenance. Emergency stop prevents new privileged operations, then reconcile in-flight work before resume. See [bug management](BUG_MANAGEMENT.md) and [goal recovery](GOAL_RECOVERY.md).

## Development control plane

CareerOps runtime must operate without AgentOps Bridge. AgentOps Bridge separately handles authenticated webhook events, durable task claims, Codex execution receipts, CI reconciliation, review and eligible guarded merges. Use verified integration only; no native Codex or ChatGPT endpoint assumptions. Preserve separate developer/reviewer/maintainer roles, one worker and the integration gates in [AGENTS.md](../../AGENTS.md). No live integration is activated by these documents.

V2 deployment and cost planning follow [migration playbook](MIGRATION_V2.md). Approve actual permissions, credentials, budget, target environment and rollback plan before activation.
