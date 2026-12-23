"""Real Chromium tests against a local, synthetic Lever form."""

import hashlib
import threading
import unittest
from contextlib import closing
from dataclasses import dataclass, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

from lever import Blocked, Document, Posting, Profile
from lever_browser import LeverBrowser

FIXTURE = Path(__file__).with_name("fixtures") / "lever_form.html"
REF = "11111111-1111-4111-8111-111111111111"


@dataclass(frozen=True)
class LocalPosting(Posting):
    base: str = ""

    @property
    def url(self) -> str:
        return f"{self.base}/scaleway/{self.ref}/apply"


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        mode = self.server.mode
        if mode == "redirect":
            self.send_response(302)
            self.send_header("Location", "https://example.invalid/")
            self.end_headers()
            return
        text = FIXTURE.read_text(encoding="utf-8")
        title = "Wrong title" if mode == "wrong_title" else "Platform Engineer"
        question = (
            "Unknown mandatory question"
            if mode == "missing"
            else "Do you have a right to work in France?"
        )
        extra = {
            "captcha": '<div id="h-captcha"></div>',
            "login": '<input type="password">',
            "stale": "<h2>Application submitted!</h2>",
        }.get(mode, "")
        if mode == "prechecked":
            text = text.replace(
                'name="cards[marketing][field0]"', 'name="cards[marketing][field0]" checked'
            )
        attachment = (
            (
                '<div><div class="application-label"><div class="text">Cover letter</div></div>'
                '<div class="application-field required-field"><input type="file" '
                'name="cards[cover][field0]" required></div></div>'
            )
            if mode in {"attachment", "missing_attachment"}
            else ""
        )
        if mode == "preselected_survey":
            attachment = '<input type="radio" name="surveysResponses[fixture]" checked>'
        if mode == "hidden_consent":
            attachment = '<input type="hidden" name="marketingConsent" value="1">'
        self.reply(
            200,
            text.replace("{{TITLE}}", title)
            .replace("{{QUESTION}}", question)
            .replace("{{EXTRA}}", extra)
            .replace("{{ATTACHMENT}}", attachment),
        )

    def do_POST(self):
        data = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.posts.append(data)
        if self.server.mode == "redirect_post":
            self.send_response(307)
            self.send_header("Location", "https://example.invalid/")
            self.end_headers()
        elif self.server.mode == "failure":
            self.reply(500, "<h1>Application submitted!</h1>")
        elif self.server.mode == "unconfirmed":
            self.reply(200, "<h1>Processing</h1>")
        else:
            self.reply(200, "<h1>Application submitted!</h1>")

    def reply(self, status, text):
        data = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class LeverBrowserTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.tmp = TemporaryDirectory()
        path = Path(cls.tmp.name) / "synthetic.pdf"
        path.write_bytes(b"%PDF-1.4 synthetic fixture")
        cls.doc = Document(path, hashlib.sha256(path.read_bytes()).hexdigest(), "en", ())

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.tmp.cleanup()

    async def asyncSetUp(self):
        self.server.mode = "success"
        self.server.posts = []
        self.pw = await async_playwright().start()
        self.browser = await self.pw.chromium.launch()
        self.context = await self.browser.new_context(service_workers="block")
        self.page = await self.context.new_page()
        self.job = LocalPosting(
            "FR0052",
            REF,
            "Platform Engineer",
            "France",
            "You and your team work with Kubernetes",
            "FR",
            "Permanent",
            self.base,
        )
        self.profile = Profile(
            {"name": "Example Candidate", "email": "example@example.invalid"},
            {
                "describe your kubernetes experience": "Synthetic verified experience",
                "do you have a right to work in france?": "Yes",
            },
            frozenset({"do you have a right to work in france?"}),
            ("Kubernetes",),
            (self.doc,),
            frozenset(),
            True,
            True,
        )
        self.claims = []
        self.adapter = LeverBrowser(
            self.page, self.job, self.profile, self.doc, lambda: bool(self.claims)
        )
        self.adapter.CONFIRMATION_TIMEOUT_MS = 250
        await self.context.route("**/*", self.adapter.guard)

    async def asyncTearDown(self):
        await self.context.close()
        await self.browser.close()
        await self.pw.stop()

    async def open(self, mode="success"):
        self.server.mode = mode
        await self.page.goto(self.job.url, wait_until="domcontentloaded")

    def claim(self):
        if self.claims:
            return False
        self.claims.append(True)
        return True

    async def test_complete_real_browser_submission(self):
        await self.open()
        await self.adapter.prepare()
        self.assertEqual(
            await self.page.locator('[name="name"]').input_value(), "Example Candidate"
        )
        self.assertFalse(await self.page.locator('[name="cards[marketing][field0]"]').is_checked())
        evidence = await self.adapter.submit(self.claim)
        self.assertEqual(evidence.marker, "Application submitted!")
        self.assertEqual(len(self.server.posts), 1)
        self.assertIn(b'filename="resume.pdf"', self.server.posts[0])
        self.assertIn(b"Synthetic verified experience", self.server.posts[0])
        self.assertNotIn(b"Subscribe to marketing", self.server.posts[0])
        self.assertEqual(len(self.claims), 1)

    async def test_required_supporting_document(self):
        await self.open("missing_attachment")
        with self.assertRaises(Blocked) as error:
            await self.adapter.prepare()
        self.assertEqual(error.exception.code, "MISSING_DOCUMENT")
        self.adapter.profile = replace(
            self.profile, supporting_documents={"cover letter": self.doc}
        )
        await self.open("attachment")
        await self.adapter.prepare()
        evidence = await self.adapter.submit(self.claim)
        self.assertEqual(evidence.marker, "Application submitted!")
        self.assertIn(b'filename="document.pdf"', self.server.posts[0])

    async def test_diagnostics_contain_no_candidate_values(self):
        await self.open()
        await self.adapter.prepare()
        data = await self.adapter.diagnostic()
        self.assertEqual(data["form_count"], 1)
        self.assertEqual(data["field_counts"]["file"], 1)
        self.assertNotIn("Example Candidate", str(data))
        self.assertNotIn("example.invalid", str(data))

    async def test_resources_are_blocked_after_candidate_data_is_filled(self):
        await self.open()
        await self.adapter.prepare()
        blocked = await self.page.evaluate(
            """async () => {
              try { await fetch('/assets/secret.js'); return false; }
              catch { return true; }
            }"""
        )
        self.assertTrue(blocked)

    async def test_blockers_prevent_upload_and_click(self):
        for mode, code in (
            ("captcha", "CAPTCHA_REQUIRED"),
            ("login", "AUTH_REQUIRED"),
            ("missing", "MISSING_INFORMATION"),
            ("stale", "PREEXISTING_CONFIRMATION"),
            ("wrong_title", "JOB_IDENTITY_MISMATCH"),
        ):
            with self.subTest(mode=mode):
                await self.open(mode)
                with self.assertRaises(Blocked) as error:
                    await self.adapter.prepare()
                self.assertEqual(error.exception.code, code)
        self.assertEqual(self.server.posts, [])
        self.assertEqual(self.claims, [])

    async def test_worker_queue_to_browser_to_receipt_and_restart(self):
        import json
        from unittest.mock import patch

        import engine
        import worker

        with TemporaryDirectory() as folder:
            home = Path(folder)
            profile = {
                "fields": self.profile.fields,
                "answers": self.profile.answers,
                "declarations": list(self.profile.declarations),
                "verified_skills": ["Kubernetes", "Terraform"],
                "documents": [
                    {"path": str(self.doc.path), "sha256": self.doc.sha256, "language": "en"}
                ],
                "previous": [],
                "history_reviewed": True,
                "auto_submit_authorized": True,
                "france_work_authorized": True,
                "matching_reviewed": True,
            }
            (home / "profile.json").write_text(json.dumps(profile), encoding="utf-8")
            job = LocalPosting(
                "FR0052",
                REF,
                "Platform Engineer",
                "Paris",
                "You and your team work with Kubernetes and Terraform",
                "FR",
                "Permanent",
                self.base,
            )
            with closing(engine.connect(home)) as db:
                app_id = engine.enqueue(db, "https://jobs.lever.co/scaleway/" + REF, True)
                engine.mode(db, "RUNNING")
            with patch.object(worker, "verify_posting", return_value=job):
                self.assertEqual(await worker.run_worker(home, once=True), 0)
                self.assertEqual(await worker.run_worker(home, once=True), 0)
            with closing(engine.connect(home)) as db:
                result = engine.application(db, app_id)
                self.assertEqual(result["state"], "SUBMITTED_CONFIRMED")
                self.assertEqual(json.loads(result["evidence"])["http_status"], 200)
                self.assertEqual(
                    engine.enqueue(db, "https://jobs.lever.co/scaleway/" + REF, True), app_id
                )
            self.assertEqual(len(self.server.posts), 1)

    async def test_optional_consent_is_cleared_and_selected_surveys_block(self):
        await self.open("prechecked")
        await self.adapter.prepare()
        marketing = self.page.locator('[name="cards[marketing][field0]"]')
        self.assertFalse(await marketing.is_checked())
        await self.adapter.submit(self.claim)
        self.assertNotIn(b"cards[marketing]", self.server.posts[0])
        await self.open("preselected_survey")
        with self.assertRaises(Blocked) as caught:
            await self.adapter.prepare()
        self.assertEqual(caught.exception.code, "UNSUPPORTED_QUESTION")
        self.assertEqual(len(self.server.posts), 1)
        await self.open("hidden_consent")
        with self.assertRaises(Blocked):
            await self.adapter.prepare()
        await self.open()
        await self.adapter.prepare()
        await self.page.locator('[name="cards[marketing][field0]"]').check()
        with self.assertRaises(Blocked):
            await self.adapter.validate()

    async def test_redirect_is_blocked(self):
        self.server.mode = "redirect"
        with self.assertRaises(PlaywrightError):
            await self.page.goto(self.job.url)
        self.assertEqual(self.server.posts, [])

    async def test_claim_required_before_click(self):
        await self.open()
        await self.adapter.prepare()
        with self.assertRaises(Blocked) as error:
            await self.adapter.submit(lambda: False)
        self.assertEqual(error.exception.code, "EXISTING_CLAIM")
        self.assertEqual(self.server.posts, [])

    async def test_stop_fences_network_post(self):
        await self.open()
        await self.adapter.prepare()
        self.adapter.post_authorized = lambda: False
        with self.assertRaises((Blocked, PlaywrightError)):
            await self.adapter.submit(self.claim)
        self.assertEqual(self.server.posts, [])

    async def test_uncertain_or_failed_response_never_confirms(self):
        for mode in ("unconfirmed", "failure", "redirect_post"):
            with self.subTest(mode=mode):
                self.claims.clear()
                await self.context.unroute("**/*")
                self.adapter = LeverBrowser(
                    self.page, self.job, self.profile, self.doc, lambda: bool(self.claims)
                )
                self.adapter.CONFIRMATION_TIMEOUT_MS = 250
                await self.context.route("**/*", self.adapter.guard)
                await self.open(mode)
                await self.adapter.prepare()
                with self.assertRaises((Blocked, PlaywrightError)):
                    await self.adapter.submit(self.claim)
        self.assertEqual(len(self.server.posts), 3)


if __name__ == "__main__":
    unittest.main()
