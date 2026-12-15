"""Offline contracts for the trusted reporter. No network or token required."""

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import status as s

MAIN = "a" * 40
HEAD = "b" * 40
NOTES = "\nManual component notes and next task.\n"
BODY = f"{s.MARK}\nPrevious\n{s.END}{NOTES}"


def review_comment(revision: str) -> dict:
    record = {
        "code_review": {
            "commit_sha": revision,
            "status": "completed",
            "has_unresolved_findings": False,
        }
    }
    return {
        "body": f"<!-- codex-review-state:v1 {json.dumps(record)} -->",
        "author": {"__typename": "Bot", "login": "chatgpt-codex-connector"},
        "url": s.WEB + "/pull/27#issuecomment-7746753956",
    }


class Fake:
    def __init__(self) -> None:
        self.body = BODY
        self.writes = []
        self.pr = {
            "number": 27,
            "headRefOid": HEAD,
            "headRefName": "feat/CO-017-test",
            "baseRefOid": MAIN,
            "baseRefName": "main",
            "isDraft": False,
            "reviewDecision": None,
            "reviewThreads": {"totalCount": 1, "nodes": [{"isResolved": False}]},
            "comments": {"nodes": [review_comment(HEAD)]},
        }
        self.issues = [
            {"number": n, "title": f"CO-{code:03d} | @untrusted", "state": state}
            for n, code, state in [
                (1, 1, "CLOSED"),
                (11, 11, "OPEN"),
                (22, 16, "OPEN"),
                (25, 17, "OPEN"),
                (26, 3, "OPEN"),
            ]
        ]
        self.repo = {
            "defaultBranchRef": {"name": "main", "target": {"oid": MAIN}},
            "issues": {
                "totalCount": len(self.issues),
                "nodes": self.issues,
                "pageInfo": {"hasNextPage": False},
            },
            "active": {"totalCount": 1, "nodes": [self.pr]},
            "merged": {"nodes": [{"number": 24, "mergeCommit": {"oid": MAIN}}]},
        }
        self.base = MAIN
        self.current = MAIN

    def __call__(self, url: str, payload: dict | None = None) -> dict:
        if url == s.TARGET:
            if payload is not None:
                self.writes.append(payload)
                self.body = payload["body"]
            return {"body": self.body, "number": 26, "state": "open"}
        if url == s.GRAPH:
            return {"data": {"repository": self.repo}}
        if url == s.API + "/commits/main":
            return {"sha": self.current}
        if url.startswith(s.API + "/actions/workflows/ci.yml/runs?"):
            pr = "event=pull_request" in url
            return {
                "workflow_runs": [
                    {
                        "event": "pull_request" if pr else "push",
                        "head_sha": HEAD if pr else MAIN,
                        "pull_requests": [{"number": 27, "base": {"sha": self.base}}],
                        "head_branch": "main",
                        "conclusion": "success",
                        "id": 123,
                    }
                ]
            }
        raise AssertionError("Unexpected endpoint")


class DashboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = Fake()
        self.enterContext(patch.object(s, "request", self.api))
        self.enterContext(patch.dict(os.environ, GITHUB_SHA=MAIN))

    def test_write_and_duplicate(self) -> None:
        self.assertEqual(s.refresh("workflow_run", 1), "Updated")
        self.assertEqual(s.refresh("issues", 2), "Unchanged")
        self.assertEqual(len(self.api.writes), 1)
        self.assertEqual(set(self.api.writes[0]), {"body"})
        self.assertTrue(self.api.body.endswith(NOTES))
        for value in (
            "Product 1/2",
            "Documentation 0/1",
            "Governance 0/1",
            MAIN,
            HEAD,
            "Europe/Paris",
            "UTC",
            "unresolved threads 1",
            "no open findings",
            "decision unknown",
        ):
            self.assertIn(value, self.api.body)
        self.assertNotIn("@untrusted", self.api.body)
        self.api.pr["reviewThreads"]["nodes"][0]["isResolved"] = True
        self.assertEqual(s.refresh("issue_comment", 3), "Updated")
        self.assertIn("unresolved threads 0", self.api.body)

    def test_stale_review_and_base(self) -> None:
        self.api.pr["comments"]["nodes"] = [review_comment(MAIN)]
        self.api.base = "c" * 40
        self.api.pr["reviewThreads"]["totalCount"] = 101
        s.refresh("push", 3)
        for value in ("[stale]", "stale base", "threads unknown"):
            self.assertIn(value, self.api.body)

    def test_issue_mapping_and_read_only_fallback(self) -> None:
        summary = []
        self.api.current = "c" * 40
        with self.assertRaises(ValueError):
            s.refresh("issues", 4, summary)
        self.assertIn("issue by branch [#25]", summary[0])
        self.assertIn("issuecomment-7746753956", summary[0])
        self.assertEqual(s.linked_issue("untrusted", self.api.issues), "unknown")
        self.assertFalse(self.api.writes)

    def test_empty_permissions_and_wrong_ref(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            summary = Path(folder) / "summary"
            with (
                patch.dict(
                    os.environ,
                    GITHUB_STEP_SUMMARY=str(summary),
                    GITHUB_REPOSITORY=s.REPO,
                    GITHUB_REF="refs/heads/topic",
                ),
                patch("sys.stdout"),
            ):
                self.assertEqual(s.main(), 1)
                self.assertFalse(self.api.writes)

    def test_spoofed_review_is_ignored(self) -> None:
        self.api.pr["comments"]["nodes"][0]["author"] = {"login": "contributor"}
        s.refresh("workflow_dispatch", 1)
        self.assertIn("technical unknown", self.api.body)

    def test_protect_owner_text(self) -> None:
        for body in ("", s.MARK + "\nmissing end", BODY + s.END, BODY + s.MARK):
            self.api.body = body
            with self.assertRaises(ValueError):
                s.refresh("push", 3)
        self.assertFalse(self.api.writes)

    def test_concurrent_main_update(self) -> None:
        self.api.current = "c" * 40
        with self.assertRaises(ValueError):
            s.refresh("push", 3)
        self.assertFalse(self.api.writes)

    def test_concurrent_owner_edit(self) -> None:
        def edit(url: str, payload: dict | None = None) -> dict:
            if url == s.GRAPH:
                self.api.body += "owner edit"
            return self.api(url, payload)

        with patch.object(s, "request", edit), self.assertRaises(ValueError):
            s.refresh("push", 3)
        self.assertFalse(self.api.writes)

    def test_reject_incomplete_inventory(self) -> None:
        self.api.repo["issues"]["totalCount"] += 1
        with self.assertRaises(ValueError):
            s.refresh("issues", 4)
        self.assertFalse(self.api.writes)

    def test_bounded_pagination(self) -> None:
        self.api.repo["issues"]["pageInfo"] = {
            "hasNextPage": True,
            "endCursor": "cursor",
        }
        with (
            patch.object(s, "request", wraps=self.api) as request,
            self.assertRaises(ValueError),
        ):
            s.snapshot()
        self.assertEqual(request.call_count, 5)

    def test_no_matching_run(self) -> None:
        with patch.object(s, "request", return_value={"workflow_runs": []}):
            self.assertIn("unknown", s.ci(MAIN))

    def test_no_pr_and_unknown_work(self) -> None:
        self.api.repo["active"] = {"nodes": [], "totalCount": 0}
        self.api.issues[0]["title"] = "Untrusted title"
        s.refresh("issues", 3)
        self.assertIn("No open pull requests", self.api.body)
        self.assertIn("Unclassified 1/1", self.api.body)

    def test_stale_summary(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            summary = Path(folder) / "summary"
            with (
                patch.dict(
                    os.environ,
                    GITHUB_STEP_SUMMARY=str(summary),
                    GITHUB_REPOSITORY=s.REPO,
                    GITHUB_REF="refs/heads/main",
                    GITHUB_RUN_ID="1",
                    GITHUB_EVENT_NAME="push",
                ),
                patch.object(s, "request", side_effect=ValueError("private")),
                patch("sys.stdout", new_callable=io.StringIO) as out,
            ):
                self.assertEqual(s.main(), 1)
                self.assertIn("Stale", summary.read_text())
                self.assertNotIn("private", out.getvalue() + summary.read_text())


class TransportTests(unittest.TestCase):
    def test_transient_retries_bounded(self) -> None:
        with (
            patch.dict(os.environ, GITHUB_TOKEN="dummy"),
            patch.object(s, "build_opener") as opener,
            patch("time.sleep"),
        ):
            call = opener.return_value.open
            call.side_effect = HTTPError(s.TARGET, 503, "unavailable", {}, None)
            with self.assertRaises(HTTPError):
                s.request(s.TARGET)
            self.assertEqual(call.call_count, 3)
            with self.assertRaises(HTTPError):
                s.request(s.TARGET, {"body": "update"})
            self.assertEqual(call.call_count, 4)
            with self.assertRaises(ValueError):
                s.request(s.API + "/issues/25", {"body": "update"})

    def test_workflow_boundaries(self) -> None:
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        signal = (root / "status-signal.yml").read_text()
        writer = (root / "status.yml").read_text()
        self.assertIn("permissions: {}", signal)
        self.assertNotIn("checkout", signal)
        self.assertNotIn("secrets.", signal)
        for phrase in (
            "issues: write",
            "contents: read",
            "actions: read",
            "pull-requests: read",
            "github.event.issue.number != 26",
            "group: careerops-status-26",
            "workflows: [CI, Status signal]",
            "ref: ${{ github.sha }}",
            "python3 -I",
        ):
            self.assertIn(phrase, writer)
        for forbidden in (
            "pull_request_target",
            "contents: write",
            "download-artifact",
            "secrets.",
        ):
            self.assertNotIn(forbidden, writer)
