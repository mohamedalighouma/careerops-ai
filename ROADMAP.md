# Roadmap — V1 → V1.5 → V2

See the [dependency-aware execution plan](docs/engineering/EXECUTION_PLAN.md) for detailed issue mapping, exit criteria and evidence. GitHub Issues are authoritative; this proposed sequence does not automatically alter issue scope or priority.

| Milestone | Scope | Exit criteria |
| --- | --- | --- |
| M0 | Foundation CO-001–003 | Merged; synthetic verification, migrations, CI |
| M1 | Architecture readiness | Module interfaces, contracts, tasks/outbox in reviewed increments |
| M2 | Acquisition | CO-004 first ATS adapter, early company discovery, verified sources, scheduler, permitted pilot |
| M3 | Job Radar | Employer identity, matching, regional UI/digest |
| M4 | Market and positioning | Coverage-aware observatory, skills, verified profile, CV variants |
| M5 | Acquisition | Prospecting drafts, CRM, follow-up and approval |
| M6 | Performance | Funnel events, experiments, strategy recommendations |
| M7 | Conversion | Consented interview inputs, negotiation, offer comparison |
| M8 | V1 readiness | Security, synthetic scale benchmarks, backup/restore and authorized deployment gates |
| H1–H4 | V1.5 hybrid | Incremental extraction of collection, discovery, AI gateway and workers when justified |
| V2 | Microservices | Independent deployability, owned data, validated contracts and migration, approved Kubernetes/GitOps test |

Next existing implementation issue: #4, Lever fixture-backed adapter. Move discovery earlier through reviewed issue reconciliation; do not create overlapping work. V1 first, not an immediate distributed rewrite. Live pilot and production validation are separate from synthetic implementation evidence. See [master goal](docs/engineering/MASTER_GOAL.md) and [migration playbook](docs/engineering/MIGRATION_V2.md).
