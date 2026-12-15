"""Refresh only the managed region of CareerOps issue 26 from trusted main."""

import hashlib
import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

REPO = "mohamedalighouma/careerops-ai"
WEB = f"https://github.com/{REPO}"
API = f"https://api.github.com/repos/{REPO}"
TARGET = f"{API}/issues/26"
MARK = "<!-- careerops-status-dashboard:v1 -->"
END = "<!-- careerops-status-end:v1 -->"
GRAPH = "https://api.github.com/graphql"
EVENTS = {"push", "workflow_run", "workflow_dispatch", "issues", "issue_comment"}
Json = dict[str, Any]

# No titles, branch names, PR bodies or arbitrary comment text enter the report.
QUERY = """
query Snapshot($cursor: String) {
  repository(owner:"mohamedalighouma", name:"careerops-ai") {
    defaultBranchRef { name target { oid } }
    issues(first:100, after:$cursor, orderBy:{field:CREATED_AT,direction:ASC}) {
      totalCount pageInfo { endCursor hasNextPage }
      nodes { number state title }
    }
    active: pullRequests(first:5, states:OPEN) {
      totalCount
      nodes {
        number headRefName headRefOid baseRefOid baseRefName isDraft reviewDecision
        reviewThreads(first:100) { totalCount nodes { isResolved } }
        comments(last:20) { nodes { url author { __typename login } body } }
      }
    }
    merged: pullRequests(first:5, states:MERGED, orderBy:{field:UPDATED_AT,direction:DESC}) {
      nodes { number mergedAt mergeCommit { oid } }
    }
  }
}
"""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def request(url: str, payload: Json | None = None) -> Json:
    method = "GET" if payload is None else ("POST" if url == GRAPH else "PATCH")
    if method == "PATCH" and url != TARGET:
        raise ValueError("Unexpected write target")
    req = Request(
        url,
        method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
        },
    )
    for attempt in range(3):
        try:
            with build_opener(NoRedirect()).open(req, timeout=12) as response:
                result = json.loads(response.read(4_000_000))
            if not isinstance(result, dict) or result.get("errors"):
                raise ValueError("Incomplete GitHub response")
            return result
        except (URLError, TimeoutError) as exc:
            # Never repeat a possibly committed write. Defer throttling to the next event.
            if (
                method == "PATCH"
                or attempt == 2
                or (isinstance(exc, HTTPError) and exc.code not in {500, 502, 503, 504})
            ):
                raise
            time.sleep(2**attempt)
    raise RuntimeError("Request budget exhausted")


def sha(value: str) -> str:
    if not re.fullmatch("[0-9a-f]{40}", value):
        raise ValueError("Invalid revision")
    return value


def number(value: int) -> int:
    if type(value) is not int or value < 1:
        raise ValueError("Invalid identifier")
    return value


def snapshot() -> tuple[Json, list[Json]]:
    cursor = None
    issues: dict[int, Json] = {}
    for _ in range(5):
        repo = request(GRAPH, {"query": QUERY, "variables": {"cursor": cursor}})[
            "data"
        ]["repository"]
        if repo["defaultBranchRef"]["name"] != "main":
            raise ValueError("Unexpected default branch")
        page = repo["issues"]
        for issue in page["nodes"]:
            issues[number(issue["number"])] = issue
        if not page["pageInfo"]["hasNextPage"]:
            if len(issues) != page["totalCount"] or 26 not in issues:
                raise ValueError("Incomplete issue inventory")
            return repo, list(issues.values())
        cursor = page["pageInfo"]["endCursor"]
    raise ValueError("Issue page limit exceeded")


def counts(issues: list[Json]) -> str:
    totals = {
        key: [0, 0]
        for key in ("Product", "Documentation", "Governance", "Unclassified")
    }
    for issue in issues:
        if issue["number"] == 26:
            continue
        match = re.match(r"CO-([0-9]{3})\b", issue["title"])
        code = int(match[1]) if match else 0
        category = "Unclassified"
        if 1 <= code <= 14:
            category = "Product"
        elif code in (15, 16):
            category = "Documentation"
        elif code == 17:
            category = "Governance"
        if issue["state"] not in {"OPEN", "CLOSED"}:
            raise ValueError("Unknown issue state")
        totals[category][0] += issue["state"] == "CLOSED"
        totals[category][1] += 1
    return " · ".join(
        f"{key} {done}/{total}" for key, (done, total) in totals.items() if total
    )


def ci(revision: str, pr: int | None = None, base: str | None = None) -> str:
    event = "pull_request" if pr else "push"
    url = f"{API}/actions/workflows/ci.yml/runs?event={event}&head_sha={sha(revision)}&per_page=20"
    runs = request(url)["workflow_runs"]
    for run in runs:
        if run["head_sha"] != revision or run["event"] != event:
            continue
        if pr:
            refs = [ref for ref in run["pull_requests"] if ref["number"] == pr]
            if not refs:
                continue
            if refs[0]["base"]["sha"] != base:
                return "stale base"
        elif run["head_branch"] != "main":
            continue
        state = run["conclusion"] or run["status"]
        if state not in {
            "queued",
            "in_progress",
            "success",
            "failure",
            "cancelled",
            "skipped",
            "timed_out",
            "action_required",
            "waiting",
            "pending",
        }:
            state = "unknown"
        return f"[{state}]({WEB}/actions/runs/{number(run['id'])})"
    return "unknown (no matching run)"


def review(pr: Json) -> str:
    threads = pr["reviewThreads"]
    nodes = threads["nodes"]
    unresolved = (
        str(sum(not node["isResolved"] for node in nodes))
        if len(nodes) == threads["totalCount"]
        else "unknown"
    )
    decision = pr["reviewDecision"]
    if decision not in {"APPROVED", "CHANGES_REQUESTED", "REVIEW_REQUIRED"}:
        decision = "unknown"
    technical = "unknown"
    for comment in reversed(pr["comments"]["nodes"]):
        author = comment["author"] or {}
        if author.get("__typename") != "Bot" or author.get("login") not in {
            "chatgpt-codex-connector",
            "chatgpt-codex-connector[bot]",
        }:
            continue
        match = re.search(r"<!-- codex-review-state:v1 (.+?) -->", comment["body"])
        if not match:
            continue
        record = json.loads(match[1])["code_review"]
        if record["commit_sha"] != pr["headRefOid"]:
            technical = "stale"
        elif record["status"] == "completed":
            if record["has_unresolved_findings"] is True:
                technical = "findings"
            elif record["has_unresolved_findings"] is False:
                technical = "no open findings"
        elif record["status"] == "running":
            technical = "running"
        prefix = f"{WEB}/pull/{number(pr['number'])}#issuecomment-"
        if re.fullmatch(re.escape(prefix) + r"[1-9][0-9]*", comment["url"]):
            technical = f"[{technical}]({comment['url']})"
        break
    return f"technical {technical} · GitHub decision {decision} · unresolved threads {unresolved}"


def linked_issue(branch: str, issues: list[Json]) -> str:
    code = re.search(r"(?:^|/)CO-([0-9]{3})\b", branch, re.IGNORECASE)
    if code:
        matches = [
            number(row["number"])
            for row in issues
            if row["number"] != 26 and re.match(rf"CO-{code[1]}\b", row["title"])
        ]
        if len(matches) == 1:
            return f"[#{matches[0]}]({WEB}/issues/{matches[0]})"
    return "unknown"


def render(repo: Json, issues: list[Json]) -> str:
    main = sha(repo["defaultBranchRef"]["target"]["oid"])
    lines = [
        "## GitHub evidence",
        "",
        f"Closed issues · {counts(issues)}",
        "",
        f"Main [{main}]({WEB}/commit/{main}) · CI {ci(main)}",
        "",
        "### Open pull requests",
        "",
    ]
    active = repo["active"]
    if active["totalCount"] != len(active["nodes"]):
        raise ValueError("Incomplete PR inventory")
    if not active["nodes"]:
        lines.append("No open pull requests.")
    for pr in sorted(active["nodes"], key=lambda row: row["number"]):
        n = number(pr["number"])
        head, base = sha(pr["headRefOid"]), sha(pr["baseRefOid"])
        state = "draft" if pr["isDraft"] else "ready for review"
        target = (
            "main"
            if pr["baseRefName"] == "main" and base == main
            else "other or stale base"
        )
        lines.extend(
            [
                f"- [#{n}]({WEB}/pull/{n}) · {state} · {target} · issue by branch {linked_issue(pr['headRefName'], issues)}",
                f"  - Head [{head}]({WEB}/commit/{head}) · base [{base}]({WEB}/commit/{base})",
                f"  - CI {ci(head, n, base)} · {review(pr)}",
            ]
        )
    lines.extend(["", "### Recently updated merged PRs", ""])
    for item in repo["merged"]["nodes"]:
        n = number(item["number"])
        commit = item["mergeCommit"]
        link = (
            "unknown SHA"
            if not commit
            else f"[{sha(commit['oid'])[:10]}]({WEB}/commit/{commit['oid']})"
        )
        lines.append(f"- [#{n}]({WEB}/pull/{n}) · {link}")
    return "\n".join(lines)


def dashboard() -> str:
    issue = request(TARGET)
    body = issue["body"]
    if (
        issue["state"] != "open"
        or issue["number"] != 26
        or "pull_request" in issue
        or not body.startswith(MARK + "\n")
        or body.count(MARK) != 1
        or body.count(END) != 1
    ):
        raise ValueError("Missing or ambiguous dashboard marker")
    return body


def refresh(event: str, run_id: int, summary: list[str] | None = None) -> str:
    if event not in EVENTS:
        raise ValueError("Unknown event")
    old = dashboard()
    repo, issues = snapshot()
    main = sha(repo["defaultBranchRef"]["target"]["oid"])
    if main != os.environ["GITHUB_SHA"]:
        raise ValueError("Stale workflow revision")
    evidence = render(repo, issues)
    if summary is not None:
        summary.append(evidence)
    digest = hashlib.sha256(evidence.encode()).hexdigest()
    prefix, notes = old.split(END)
    marker = f"<!-- sha256:{digest} -->"
    if prefix.endswith(f"{marker}\n{evidence}\n"):
        return "Unchanged"
    now = datetime.now(UTC)
    paris = now.astimezone(ZoneInfo("Europe/Paris"))
    stamp = f"{now:%Y-%m-%d %H:%M UTC} / {paris:%Y-%m-%d %H:%M %Z} Europe/Paris"
    new = (
        f"{MARK}\n# CareerOps AI — project status\n\n"
        f"Last successful content refresh · {stamp} · [{event}]({WEB}/actions/runs/{number(run_id)})\n\n"
        "Snapshot only. Later changes are unverified. Unknown or stale evidence cannot authorize a merge.\n\n"
        f"{marker}\n{evidence}\n{END}{notes}"
    )
    if dashboard() != old or request(f"{API}/commits/main")["sha"] != main:
        raise ValueError("Dashboard or main changed during refresh")
    if request(TARGET, {"body": new})["body"] != new or dashboard() != new:
        raise ValueError("Dashboard write unverified")
    return "Updated"


def main() -> int:
    summary: list[str] = []
    result = (
        "Stale or unknown. Check the last verified snapshot and reconcile manually."
    )
    try:
        if (
            os.environ["GITHUB_REPOSITORY"] != REPO
            or os.environ["GITHUB_REF"] != "refs/heads/main"
        ):
            raise ValueError("Untrusted context")
        result = refresh(
            os.environ["GITHUB_EVENT_NAME"], int(os.environ["GITHUB_RUN_ID"]), summary
        )
        return 0
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        # Never echo HTTP bodies, tokens, arbitrary titles or exception text.
        return 1
    finally:
        message = f"[CareerOps dashboard]({WEB}/issues/26) · {result}"
        print(message)
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(
            "\n\n".join([message, *summary]) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    sys.exit(main())
