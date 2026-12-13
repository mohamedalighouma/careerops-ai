# Codex and ChatGPT operating model

## Setup checklist (not active yet)
1. Open Codex and connect the private GitHub repository. Select the main branch and a cloud environment if available.
2. Review repository access and sandbox/network permissions. Do not add production credentials to the coding environment.
3. Start CO-001 with the prompt below. Review the first PR and CI results.
4. Configure a daily Codex automation if available for the selected cloud environment, otherwise use an approved GitHub Actions/Codex API integration. Local schedules require a running device. Verify actual scheduling and usage limits.
5. Optionally connect a ChatGPT Work scheduled review or authorized GitHub event workflow to inspect PRs, CI and issue status; it is not an implicit live connection between independent chats.
6. Configure protected main / required checks if available, an owner merge gate, a kill switch and explicit budget. Do not install paid API credentials without owner approval.

## Codex first task
Read AGENTS.md and all linked planning files. Implement CO-001 only. Create a dedicated branch, a minimal FastAPI /health endpoint, PostgreSQL Compose service with a safe local configuration, migration scaffold, pytest unit tests, lint and CI. No live integrations, real personal data or paid services. Run tests, update PROGRESS.md and open a PR referencing the issue. If unable to run Docker or CI, clearly state that limitation. Do not merge.

## Recurring Codex prompt
Read AGENTS.md and PROGRESS.md and inspect open issues, PRs and CI. Resume unfinished work, or pick one highest-priority ready issue. Make a small tested change and open/update a PR. Record actual test evidence, blockers, costs and next action. Stop after the bounded work unit; do not create overlapping PRs. Never merge your own PR, deploy or spend without approval.

## Reviewer prompt
Inspect changes, CI output, acceptance criteria, security/privacy, migration safety, data provenance and cost implications. Leave actionable review comments and prioritize the next unblocked issue. Do not claim execution or merge without evidence. Notify the owner of blockers and approval requests.

## Proposed daily cycle (Europe/Paris)
07:00 plan; 08:00 implement; on PR/CI completion review; 18:00 summarize. Event-driven review is preferable to rigid timing. Prevent concurrent changes with single-flight/concurrency controls, retry limits and no recursive trigger loops. API/Actions usage may be billed separately. Use official setup docs: https://developers.openai.com/codex/ and https://github.com/openai/codex-action.
