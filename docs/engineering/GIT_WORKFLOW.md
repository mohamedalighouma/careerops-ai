# Git, pull requests and releases

Use lightweight trunk-based development. Main is the stable integration branch; protection is a recommendation until the owner configures and verifies it. No permanent develop branch, no long-lived V2 fork. Scope every change to an issue and a short-lived PR.

## Branch taxonomy

| Prefix | Purpose |
| --- | --- |
| feat/CO-XXX-description | New business behavior |
| fix/CO-XXX-description | Regression/ordinary defect |
| hotfix/CO-XXX-description | Urgent supported release correction |
| migration/CO-XXX-description | Architectural or data ownership transition |
| refactor/CO-XXX-description | Behavior-preserving change |
| test/CO-XXX-description | Test improvement |
| perf/CO-XXX-description | Measured performance improvement |
| docs/CO-XXX-description | Documentation |
| security/CO-XXX-description | Security correction |
| chore/CO-XXX-description | Maintenance |
| release/vX.Y | Temporary supported release maintenance when necessary |

Existing feature branches remain valid; never rename or duplicate active branches just to enforce naming.

## Normal workflow

```mermaid
gitGraph
  commit id: "verified main"
  branch feat/CO-004-ats
  checkout feat/CO-004-ats
  commit id: "adapter and tests"
  commit id: "review correction"
  checkout main
  merge feat/CO-004-ats id: "reviewed integration"
  branch fix/CO-XXX-regression
  checkout fix/CO-XXX-regression
  commit id: "test and fix"
  checkout main
  merge fix/CO-XXX-regression id: "verified fix"
  branch migration/CO-XXX-extract
  checkout migration/CO-XXX-extract
  commit id: "contract and extraction"
  checkout main
  merge migration/CO-XXX-extract id: "verified migration"
```

The diagram is conceptual. Apply the effective [integration policy](../../AGENTS.md) on trusted main.

Safe local preflight (inspect output before modifying anything):

```sh
git status --short --branch
git fetch origin --prune
git branch -vv
git worktree list
git log -5 --oneline origin/main
```

Check remote issues, open PRs, branch claims, running workers and current base. Never reset, stash, delete or overwrite unknown work. If an issue already has a branch/PR, resume it after reconciling ownership. For a new authorized task on a clean worktree, use git switch -c feat/CO-XXX-description origin/main (or an isolated git worktree add -b ... origin/main). Commit coherent slices with Conventional Commits: feat(collection): add Lever pagination; fix(jobs): prevent stale closure; test(collection): cover interrupted scans. Push only the claimed feature branch. Integrate newer main with a normal non-force merge when needed; re-run exact-head CI and review. No force-push shared branches.

## PR lifecycle

Issue → claim → branch → small tested changes → self-review → draft/ready PR → CI → independent review → corrections → legitimate approval → guarded merge → post-merge CI → next issue. One active implementation PR per existing AGENTS.md. Documentation and urgent fixes must not collide with an active implementation; coordinate before writes. Do not claim concurrent ownership simply because no PR exists.

PR description must include linked issue, scope and acceptance, before/after behavior, architecture impact, tests and exact head, CI link, migration/compatibility, security/privacy, performance, rollback and known limitations. Drafts are incomplete; mark ready only when scoped local checks pass. Review findings: reproduce, add regression, correct on same branch, re-run tests, record new head, obtain fresh independent review. Resolve threads only after verified corrections. Do not disable tests or reclassify findings to make a PR mergeable.

### Independent local preparation

While CI or review is pending, fix actionable feedback first. Otherwise record an issue claim, verify current main and isolate a bounded independent slice with git worktree add on a dedicated issue branch. List dependencies and preserve local edits. Commit a recoverable checkpoint. No duplicate worker or concurrent edits to the same checkout. Local preparation grants no publication or integration authority.

Before publishing, confirm ownership, ensure the implementation PR slot is free, compare with current main, reconcile changes and retest. Defer dependent steps until prerequisites are integrated and verified. A larger review queue requires tested single-owner claims, dependency ordering and non-overlapping writes.

### Merge checklist

Codex may execute eligible routine merges, including its own implementation, only under the effective delegation on main. The authority-changing PR itself requires independent review and eligible owner or maintainer integration. Follow the [evidence procedure](../STATUS.md).

- Ready, authorized, exact current head/base, expected target and no conflicts.
- Complete diff reviewed, scope accepted, no unexpected or risky changes.
- All applicable required checks pass for exact current head and current tested base/merge result.
- Independent technical review on exact head; no unresolved findings, security issues or threads.
- Valid eligible formal approval where required; respect AGENTS.md and GitHub rules. Same account as author cannot self-approve. Bot comments are not formal APPROVED votes.
- Migration/rollback reviewed; re-read head, base and mergeability immediately before expected-head-SHA guarded merge.
- Verify merge and main CI. Do not unblock dependent work on failed post-merge validation.

If any mandatory evidence is missing, record blocker and stop that action. ChatGPT's existing delegation applies only to routine eligible Codex PRs and never to its own implementation. It does not extend to AgentOps Bridge.

## Governance proposal (not activated)

Owner should verify available GitHub plan/rulesets, then separately approve PR-only main, exact required checks, independent eligible reviewers, stale-review dismissal, conversation resolution, restricted privileged workflows and no main force pushes/deletion. Consider CODEOWNERS and dependency/security scanning. A distinct authorized maintainer must be genuinely eligible; do not create an identity merely to bypass restrictions or require nonexistent reviewers. Record proposed rules and dry-run in a sandbox. Never weaken controls to get a green merge.

## Releases

Use immutable semantic version tags after validation and approved publication, changelog, commit SHA, versioned images/digests, SBOM and checksums where applicable. Release branches only for actual supported maintenance. Hotfix affected release from verified tag/branch, review and forward-port to main and other affected branches. Do not rewrite main history. Production deployment, credentials and billing require separate approval.
