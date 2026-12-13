# Roadmap

All milestones are pending implementation unless PROGRESS.md contains verified evidence.

| Milestone | Scope | Exit criteria |
|---|---|---|
| M0 Foundation | Repo, local dev, CI, schema, tests | Reproducible Compose startup, migrations, health endpoint and green checks |
| M1 Company Radar | SIRENE import, regional employers | Idempotent import, provenance, sample reconciliation, regional filter and 200-target review |
| M2 Job Radar | First ATS adapter, Gmail and additional APIs | End-to-end fixture pipeline, deduplication, retries, source status, real pilot only with authorization |
| M3 Matching | Skills, direct employer evidence, UI and digest | Search/filter, explainable scores, classification sample review, no fake data |
| M4 National scale | Bulk registry, adaptive scheduling, worker capacity | 500k synthetic benchmark, actual import counts reported, quota and cost measurements |
| M5 Acquisition | CRM, CV versions, company signals and outreach drafts | Approval gate, follow-ups, measurable funnel; no unattended outreach |
| M6 Conversion | Interviews, portfolio and negotiation | Consented notes/transcripts, training and feedback workflow |
| M7 Production | VPS, security, backups, monitoring and recovery | Owner-approved deployment, restore exercise and runbook |

Sequence M0–M3 first. Continue actual job search in parallel with application development. No dates are promises; estimate effort only after benchmarking. 
