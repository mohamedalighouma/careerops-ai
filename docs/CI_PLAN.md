# CI and agent automation plan

CO-001 adds .github/workflows/ci.yml triggered on pull requests and pushes with read-only default permissions, pinned dependencies, lint and pytest, then a PostgreSQL integration test. Do not add an always-green placeholder check or mark tests as passing without execution.

Codex automation is separate. Start with Codex Cloud and one manual PR; then configure a daily cloud schedule if available. A future GitHub Actions integration should use the official Codex action, least privilege, approved API billing, bounded concurrency and a manual dispatch/kill switch. Keep it disabled until the owner approves. Reviewers must not be the same agent that merges. No production deployment from an agent branch.
