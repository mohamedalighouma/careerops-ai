# Proposal for merge-triggered development

**Inactive.** No new workflow, service, key, permission or budget has been enabled.
Keep the hourly local check until an approved replacement passes a dry run.

## Recommended design

Start a fresh [Codex GitHub Action](https://developers.openai.com/codex/github-action/)
job on an ephemeral GitHub-hosted Linux runner. This launches a new noninteractive
session with GitHub handoff context. It does not wake the desktop conversation.
No inbound webhook server or always-on laptop is required. Dispatch happens on
the event, with latency for runner availability, CI and review gates.

1. Put a reviewed dispatcher on protected main. Use the existing CI workflow's
   [workflow_run completed event](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run).
   Accept only successful push runs of the expected CI workflow ID on main in
   this repository. Require its head SHA to equal the live main SHA. Verify a
   [merged PR associated with that commit](https://docs.github.com/en/rest/commits/commits#list-pull-requests-associated-with-a-commit)
   targets main and its merge SHA matches. Skip direct pushes, PR builds, forks,
   stale runs and failed CI. This waits for post-merge CI instead of hourly polling.
   Never consume upstream artifacts or caches in the privileged dispatcher.
2. Serialize using one repository-wide [concurrency group](https://docs.github.com/en/actions/concepts/workflows-and-actions/concurrency)
   with cancel-in-progress false. Re-read all open work and dependencies on each
   wake so coalesced events do not lose tasks. Check a persistent receipt keyed
   by repository, merge SHA and issue, and claim the task via atomic creation
   of a deterministic issue branch. Skip existing claims, open implementation
   PRs or missing prerequisites. Require manual recovery of abandoned claims.
3. Use a fixed prompt and trusted main checkout at that SHA with credentials
   persistence disabled. Treat issue text as data. Require a reviewed, allowlisted
   task, otherwise exit before model usage. Pin all actions to verified full SHAs
   and pin CLI and model versions. Give Codex workspace-write, drop-sudo and no
   general network access. No Docker socket, production credentials or publishing
   token in the model sandbox. Pass only a patch to a clean unprivileged test job.
4. Test with synthetic data and disposable services on a separate runner without
   secrets. In a separate trusted publisher validate patch size, paths, modes
   and base SHA. Reject symlinks, workflows, permission files, secrets, unexpected
   binaries and policy edits. Never execute generated code with write credentials.
   Publish only to the claimed branch and open a focused PR. Require all current
   AGENTS.md gates including independent review and CI before delegated merge.
   The proposed dispatch job cannot approve, merge, deploy or dispatch recursively.

## Authentication and cost controls

- Default to read-only GITHUB_TOKEN for contents, actions, issues and pull requests.
  After approval store a dedicated restricted OpenAI project key as an Actions
  environment secret OPENAI_API_KEY, passed only to the official action. Do not
  reuse personal desktop credentials. Approve the project, model, data handling
  and API billing separately.
- For branch claims and PR publication use a repository-only GitHub App with
  contents and pull requests write, no administration or workflow write. Protect
  main against the app. Keep app ID and installation ID in configuration and its
  private key in a restricted environment. Mint [short-lived installation tokens](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app)
  only in trusted jobs. Rotate and revoke on compromise. Verify actual CI dispatch
  with the chosen merge identity. [GITHUB_TOKEN event suppression](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)
  can prevent the main push from launching CI. If no main run exists, stop and
  report it. Never bypass checks.
- Estimate per session from [OpenAI rates](https://developers.openai.com/api/docs/pricing/)
  as input and output tokens times their respective per-million rates divided
  by one million, plus tools, [Actions minutes and storage](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
  beyond quota. For example, 10 billable standard Linux minutes at USD 0.006/min
  cost USD 0.06 before model and storage charges. Actual quota and prices must be
  checked before activation. No fixed API cost follows from a ChatGPT subscription.
- Proposed limits are one issue per run, 20 minutes, two starts per day and no
  automatic retry. Require an owner-approved hard spend ceiling enforced before
  calls, with a metering gateway if needed. Alerts and timeouts alone cannot
  enforce it. Leave disabled if enforcement is unavailable.

## Activation checklist for the owner

Approve permissions and costs first. Test in a sandbox repository with a no-op
job and no model key. Exercise merge, duplicate delivery, direct push, failed CI,
stale SHA and open PR. Verify a single claim and no secrets in logs. Pause the
desktop development schedule before enabling the dispatcher. Keep the independent
reviewer separate. Gate every job on an opt-in repository variable, default off.
To stop, switch it off, cancel active runs, revoke keys and reconcile claims
before resuming manual or hourly development.
