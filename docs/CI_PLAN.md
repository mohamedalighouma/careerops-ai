# CI and agent automation plan

CO-001 adds .github/workflows/ci.yml triggered on pull requests and pushes with read-only default permissions, pinned dependencies, lint and pytest, then a PostgreSQL integration test. Do not add an always-green placeholder check or mark tests as passing without execution.

Development dispatch remains separate and inactive. Use only supported, authorized execution with bounded concurrency. Follow [AGENTS.md](../AGENTS.md) for guarded routine integration and [status reporting](STATUS.md) for evidence. CI and reporting cannot approve, merge, dispatch developers or deploy to production.
