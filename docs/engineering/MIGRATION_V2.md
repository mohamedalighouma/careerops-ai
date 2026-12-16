# V1 → V1.5 → V2 migration playbook

## Decision

**After V1 only.** Keep V1.5 and V2 blocked until all V1 requirements, including [#40](https://github.com/mohamedalighouma/careerops-ai/issues/40), the authorized regional pilot and recovery checks, have reviewed evidence on main. Record the entry decision in [#59](https://github.com/mohamedalighouma/careerops-ai/issues/59). A closed issue alone cannot unblock migration. See the [target architecture](ARCHITECTURE_V2.md) and [implementation sequence](../../BACKLOG.md#post-v1-delivery).

V1 is functionally ambitious but operationally simple. V2 is a deployment/data ownership evolution, not a rewrite or a second permanent branch. Migrate through short-lived PRs from main. Advance only after useful V1 behavior is verified and the extraction rationale is measurable. Keep CareerOps independent of its development control plane.

```mermaid
flowchart LR
  V1[Modular monolith + PostgreSQL] --> H[Hybrid: collection, discovery, AI gateway]
  H --> V2[Independent bounded-context services]
  V2 --> K[Kubernetes and GitOps]
```

## Extraction order

| Stage | Candidate | Reason / entry gate |
| --- | --- | --- |
| V1 | Domain ports and outbox | Useful regional pipeline, contract tests, data ownership |
| V1.5-1 | ATS collector workers | Independent scaling, rate isolation; source contract stable |
| V1.5-2 | Company discovery | Different network/cost workload; verified source evidence |
| V1.5-3 | AI gateway | Centralized model budget, isolation, structured outputs |
| V1.5-4 | Scheduler/processors | Proven queue pressure or independent deployment need |
| V2 | Companies, job intelligence, market, profile/positioning, matching, acquisition/CRM, conversion, analytics, notifications | Extract only where independent deployability, ownership or scaling adds value |

Each extraction has an issue, ADR, explicit data owner, versioned API/event contract, independent image, tests, migration and cutover plan, resource budget, security/telemetry and rollback/recovery evidence. Combine related contexts when separation adds no value.

## Per-domain runbook

1. Baseline behavior, performance, dependencies, authoritative writer, data inventory and recovery objectives. Capture contract tests and current metrics.
2. Remove implicit cross-module writes and circular dependencies. Define a stable port and versioned transport DTOs; retain compatibility.
3. Introduce the new service behind the port, independent Docker image and readiness, initially disabled. Add inbox/outbox, correlation, retries, backpressure and dead-letter handling.
4. Expand persistence: create service-owned database/schema and role; plan FK/cross-domain reference changes. Snapshot then bounded incremental catch-up with durable watermark. Validate counts, identity, freshness, hashes/invariants and reconciliation; do not rely on row counts alone.
5. Shadow reads or calculations with external effects disabled. Compare equivalent results, latency and error rates. No duplicate outreach, provider scans or writes.
6. Cutover: freeze/fence old writer, drain or reconcile pending operations, confirm final watermark and validate, then route the port/feature flag to the new writer. Maintain one authoritative writer at all times. No uncontrolled dual writes.
7. Monitor correctness, queue lag, error rates, latency, throughput and cost. Define thresholds before activation; test failure and replay.
8. Rollback: before new writes, revert routing and resume fenced original writer only after reconciliation. After ownership moves, reverting traffic alone is unsafe; replicate/reconcile back under a controlled freeze or use tested forward recovery. Document point of no return. Restore only with authorization and verified backups.
9. Contract: remove legacy code/schema only after compatibility window, migration evidence, owner-approved destructive changes where applicable, and independent review.

## Target infrastructure

```mermaid
flowchart TD
  U[Frontend] --> G[APISIX + Keycloak]
  G --> S[Business service APIs]
  S <--> B[RabbitMQ]
  W[Collection and discovery workers] <--> B
  A[AI gateway] <--> B
  S --> D[(Service-owned databases)]
  W --> D
  A --> D
  B --> O[Telemetry and audit projections]
```

The database node depicts logically separate ownership, not a shared writable database across services. One physical PostgreSQL instance can host isolated databases/roles initially. Use RabbitMQ durable queues, publisher confirms and consumer acknowledgements, retry/dead-letter policies and transactional outbox/inbox. At-least-once delivery with idempotent business effects; no global ordering. Service-to-service auth, NetworkPolicies, secrets separation and no cross-owned DB writes. Rebuildable search/analytics projections; PostgreSQL remains authoritative for owned data.

Prepare Helm, RKE2/Kubernetes, Argo CD, HPA/KEDA, requests/limits, probes, graceful termination, External Secrets, Prometheus/Grafana, Loki, OpenTelemetry/Tempo. APISIX/Keycloak are proposed gateway/identity choices. Redis, pgvector, OpenSearch, object storage, Istio, Terraform/Ansible added when justified and approved. No paid or external deployment implied. Test in local Compose and authorized disposable cluster before production.

## Completion gates

Each migration PR: contract compatibility, no lost/duplicated data or effects, ownership cutover tested, representative failure/recovery, observed cost/performance, independent review and passing exact-head CI. V2 exit: required V1 behavior preserved, services independently deployable and testable, no cross-owned writes, reproducible cluster/GitOps config, documented restore/forward recovery. Record real results; a diagram or mocked migration is not an operational proof.
