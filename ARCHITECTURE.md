# Architecture — V1 first, V2 by progressive extraction

Owner-selected direction: deliver the full career intelligence vision as a modular monolith first, then extract independently deployable domains through a hybrid V1.5 and V2 event-driven microservices. Detailed design is proposed in the [engineering handbook](docs/engineering/README.md); the implemented baseline covers foundation, schema, synthetic SIRENE import, fixture Lever collection, domain evidence and career links.

- [Job acquisition architecture](docs/engineering/JOB_ACQUISITION_ENGINE.md) — discovery, parallel collection, lifecycle, historical data and the 5,000/hour acceptance test.
- [Machine learning and compensation](docs/engineering/MACHINE_LEARNING.md) — CDI pay, freelance TJM, matching and evaluation.
- [V1 architecture](docs/engineering/ARCHITECTURE_V1.md): context, runtime, domains, ownership, events, APIs, AI and persistence.
- [ATS engine](docs/engineering/ATS_ENGINE.md): verified employer endpoints, adapters, complete-scan lifecycle, identity, scheduler and source health.
- [V2 service architecture](docs/engineering/ARCHITECTURE_V2.md) — post-V1 runtime, ownership, ML, data, cluster and capacity targets. See the [ordered tickets](BACKLOG.md#post-v1-delivery).
- [Migration V2](docs/engineering/MIGRATION_V2.md): Strangler Fig, contracts, data transfer, single writer, shadow verification and cutover.
- [Operations](docs/engineering/OPERATIONS.md): security, cost, deployment and reliability.
- [Current schema](docs/SCHEMA.md) and [SIRENE importer](docs/SIRENE.md): implemented baseline.

## Summary

```mermaid
flowchart LR
  S[SIRENE, ATS, permitted feeds] --> C[Company discovery and collection]
  C --> J[Job intelligence]
  J --> P[(PostgreSQL)]
  P --> M[Market, positioning, matching]
  M --> A[Acquisition and conversion]
  A --> F[Performance feedback]
  F --> M
  P --> U[FastAPI and UI]
```

V1: one backend, API/worker containers, PostgreSQL/DuckDB, outbox and domain ports, frontend and Compose. V1.5: extract ATS collection, discovery and AI gateway where justified. V2: independently deployable bounded contexts, service-owned data, RabbitMQ, Kubernetes/Helm/Argo CD after measured need and approval. No shared cross-service writes, no big-bang rewrite, no premature platform spending. AgentOps Bridge remains independent of application runtime.

Scale goals (not measured capacity): 500,000 companies, 10,000 verified fixture sources and 5 million historical vacancies after the 1 million checkpoint. V1 includes the [working lake and ML pipeline](https://github.com/mohamedalighouma/careerops-ai/issues/40). Start with a useful regional pipeline and authorized source pilot. Verify source coverage, actual performance and cost. All live access, deployment, paid resources and approval rules remain subject to AGENTS.md.
