"""Synthetic Cegid metadata and real Chromium workflow tests. No external submissions."""

import hashlib
import json
import threading
import unittest
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

import api
import engine
from cegid_browser import CegidBrowser
from cegid_posting import parse_cegid_posting
from lever import (
    CEGID_EMPLOYER,
    CEGID_REF,
    CEGID_URL,
    Blocked,
    Document,
    Posting,
    Profile,
    parse_url,
    posting_url,
)


def metadata():
    return {
        "@type": "JobPosting",
        "title": "Ingénieur Cloud SRE - F/H/NB",
        "identifier": {"value": "4726431-132966955"},
        "hiringOrganization": {"name": "Cegid"},
        "jobLocation": {"address": {"addressCountry": "France", "addressLocality": "Lyon"}},
        "employmentType": ["FULL_TIME"],
        "validThrough": "2099-05-07T08:31:15+00:00",
        "description": "<p>Vous travaillez avec Kubernetes et Terraform.</p>",
    }


def html(record):
    return (
        '<script type="application/ld+json">' + json.dumps(record) + "</script><p>CDI Postuler</p>"
    )


class CegidMetadataTests(unittest.TestCase):
    def test_strict_identity_and_queue(self):
        self.assertEqual(parse_url(CEGID_URL), (CEGID_EMPLOYER, CEGID_REF))
        self.assertEqual(posting_url(CEGID_EMPLOYER, CEGID_REF), CEGID_URL)
        self.assertEqual(api.detect(CEGID_URL)["platform"], "digitalrecruiters")
        for url in (
            CEGID_URL + "?source=x",
            CEGID_URL + "#x",
            CEGID_URL.replace("jobs.cegid.com", "jobs.cegid.com.evil.invalid"),
        ):
            with self.subTest(url=url), self.assertRaises(Blocked):
                parse_url(url)
        with TemporaryDirectory() as tmp:
            db = engine.connect(Path(tmp))
            try:
                self.assertEqual(
                    engine.enqueue(db, CEGID_URL, True), engine.enqueue(db, CEGID_URL, True)
                )
            finally:
                db.close()

    def test_qualifications_are_scoped_to_the_posting(self):
        record = metadata() | {
            "title": "Ingénieur Cloud Operations - F/H/NB",
            "identifier": {"value": "4613135-132966955"},
        }
        page = html(record) + '<section id="profile"><p>Linux et Python</p></section>'
        job = parse_cegid_posting(page, "4613135")
        self.assertIn("Linux", job.description)
        self.assertIn("Python", job.description)

    def test_verified_metadata(self):
        job = parse_cegid_posting(html(metadata()), CEGID_REF)
        self.assertEqual((job.employer, job.country, job.commitment), (CEGID_EMPLOYER, "FR", "CDI"))
        self.assertIn("Kubernetes", job.description)
        for key, value in (
            ("identifier", {"value": "different"}),
            ("hiringOrganization", {"name": "Other"}),
            (
                "jobLocation",
                {"address": {"addressCountry": "Germany", "addressLocality": "Berlin"}},
            ),
            ("employmentType", ["PART_TIME"]),
            ("validThrough", "2000-01-01T00:00:00+00:00"),
        ):
            with self.subTest(key=key), self.assertRaises(Blocked):
                parse_cegid_posting(html(metadata() | {key: value}), CEGID_REF)
        with self.assertRaises(Blocked):
            parse_cegid_posting(html(metadata()).replace("Postuler", "Closed"), CEGID_REF)


@dataclass(frozen=True)
class LocalPosting(Posting):
    base: str = ""

    @property
    def url(self):
        return self.base + "/fr/annonce/fixture"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def reply(self, body, status=200):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/fr/annonce/fixture":
            self.reply("""<h1>Ingénieur Cloud SRE</h1><button onclick="openForm()">Postuler</button>
              <script>function openForm(){let f=document.createElement('iframe');
              f.src='/fr/consent?jobAdId=4726431-132966955';document.body.appendChild(f)}</script>""")
        elif path == "/fr/consent":
            extra = '<div class="captcha"></div>' if self.server.mode == "captcha" else ""
            checked = "checked" if self.server.mode == "prechecked" else ""
            self.reply(
                extra
                + """<input type="checkbox" name="acceptTalentPool" CHECKED>
              <input type="file" onchange="upload(this)">
              <script>async function upload(e){
              if(document.querySelector('[name=acceptTalentPool]').checked) return;
              await fetch('/server/plupload/upload',{method:'POST',body:e.files[0]});
              await fetch('/server/cv/process',{method:'POST',body:'fixture'});
              top.location.href='/fr/annonce/fixture/candidature'}</script>""".replace(
                    "CHECKED", checked
                )
            )
        elif path == "/fr/annonce/fixture/candidature":
            self.send_response(302)
            self.send_header("Location", "/fr/candidature/fixture/oneClick/finalize?source=career")
            self.end_headers()
        elif path == "/fr/candidature/fixture/oneClick/finalize":
            action = (
                "https://example.invalid/"
                if self.server.mode == "untrusted"
                else "/fr/candidature/fixture/oneClick/finalize"
            )
            extra = '<input name="unknown" required>' if self.server.mode == "extra" else ""
            if self.server.mode == "hidden_consent":
                extra += '<input type="hidden" name="acceptTalentPool" value="yes">'
            job_id = "other-job" if self.server.mode == "wrong_job" else "4726431-132966955"
            stale = (
                "<p>Votre candidature a bien été envoyée</p>" if self.server.mode == "stale" else ""
            )
            self.reply(
                stale
                + f"""<form method="post" action="{action}">
              <input type="hidden" name="jobAdId" value="{job_id}">
              <select name="candidate_gender"><option>Ne se prononce pas</option></select>
              <input name="candidate_first_name" required><input name="candidate_last_name" required>
              <input name="candidate_email" type="email" required>
              <select name="candidate_phone_number_area"><option>France (+33)</option></select>
              <input name="candidate_phone_number">{extra}
              <button type="submit">Valider</button></form>"""
            )
        else:
            self.reply("Not found", 404)

    def do_POST(self):
        data = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path.startswith("/server/"):
            self.server.uploads.append((self.path, data))
            self.reply("ok")
        else:
            self.server.posts.append((self.path, data))
            if self.server.mode == "unconfirmed":
                self.reply("<p>Processing</p>")
            elif self.server.mode == "failure":
                self.reply("<p>Votre candidature a bien été envoyée</p>", 500)
            else:
                self.reply("<p>Votre candidature a bien été envoyée</p>")


class CegidBrowserTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.tmp = TemporaryDirectory()
        path = Path(cls.tmp.name) / "fixture.pdf"
        path.write_bytes(b"%PDF-1.4 synthetic")
        cls.doc = Document(path, hashlib.sha256(path.read_bytes()).hexdigest(), "fr", ())

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.tmp.cleanup()

    async def asyncSetUp(self):
        self.server.mode = "success"
        self.server.uploads = []
        self.server.posts = []
        self.pw = await async_playwright().start()
        self.browser = await self.pw.chromium.launch()
        self.context = await self.browser.new_context(service_workers="block")
        self.page = await self.context.new_page()
        self.job = LocalPosting(
            CEGID_EMPLOYER,
            CEGID_REF,
            "Ingénieur Cloud SRE",
            "Lyon",
            "Kubernetes Terraform",
            "FR",
            "CDI",
            self.base,
        )
        self.profile = Profile(
            {"name": "Example Candidate", "email": "example@example.invalid"},
            {},
            frozenset(),
            ("Kubernetes", "Terraform"),
            (self.doc,),
            frozenset(),
            True,
            True,
            True,
            True,
        )
        self.claimed = False
        self.upload_claimed = False
        self.upload_live = True
        self.adapter = CegidBrowser(
            self.page,
            self.job,
            self.profile,
            self.doc,
            lambda: self.claimed,
            self.reserve_upload,
            lambda: (
                self.upload_claimed
                and self.upload_live
                and not (self.server.mode == "revoke_after_upload" and self.server.uploads)
            ),
        )
        self.adapter.CONFIRMATION_TIMEOUT_MS = 500
        await self.context.route("**/*", self.adapter.guard)

    async def asyncTearDown(self):
        await self.context.close()
        await self.browser.close()
        await self.pw.stop()

    async def open(self):
        self.upload_claimed = False
        self.adapter.upload_requests.clear()
        await self.page.goto(self.job.url, wait_until="networkidle")
        await self.adapter.prepare()

    def claim(self):
        self.claimed = True
        return True

    def reserve_upload(self):
        if self.upload_claimed or not self.upload_live:
            return False
        self.upload_claimed = True
        return True

    async def test_worker_queue_receipt_and_restart(self):
        from contextlib import closing
        from unittest.mock import patch

        import worker

        with TemporaryDirectory() as folder:
            home = Path(folder)
            profile = {
                "fields": self.profile.fields,
                "verified_skills": ["Kubernetes", "Terraform"],
                "documents": [
                    {
                        "path": str(self.doc.path),
                        "sha256": self.doc.sha256,
                        "language": "fr",
                        "fallback": True,
                    }
                ],
                "previous": [{"employer": CEGID_EMPLOYER, "ref": CEGID_REF}],
                "history_reviewed": True,
                "auto_submit_authorized": True,
                "france_work_authorized": True,
                "matching_reviewed": True,
            }
            loaded = home / "profile.json"
            loaded.write_text(json.dumps(profile), encoding="utf-8")
            self.assertIn((CEGID_EMPLOYER, CEGID_REF), Profile.load(loaded).previous)
            profile["previous"] = []
            loaded.write_text(json.dumps(profile), encoding="utf-8")
            with closing(engine.connect(home)) as db:
                app_id = engine.enqueue(db, CEGID_URL, True)
                engine.mode(db, "RUNNING")
            with patch.object(worker, "verify_posting", return_value=self.job):
                self.assertEqual(await worker.run_worker(home, once=True), 0)
                self.assertEqual(await worker.run_worker(home, once=True), 0)
            with closing(engine.connect(home)) as db:
                row = engine.application(db, app_id)
                self.assertEqual(row["state"], "SUBMITTED_CONFIRMED")
                self.assertEqual(json.loads(row["evidence"])["http_status"], 200)
                self.assertEqual(engine.enqueue(db, CEGID_URL, True), app_id)
            self.assertEqual(len(self.server.posts), 1)

    async def test_preselected_talent_pool_is_cleared(self):
        self.server.mode = "prechecked"
        await self.open()
        await self.adapter.submit(self.claim)
        self.assertEqual(len(self.server.posts), 1)

    async def test_complete_once(self):
        await self.open()
        self.assertEqual(len(self.server.uploads), 2)
        evidence = await self.adapter.submit(self.claim)
        self.assertEqual(evidence.url, self.job.url)
        self.assertEqual(evidence.http_status, 200)
        self.assertEqual(len(self.server.posts), 1)
        self.assertNotIn(b"acceptTalentPool", self.server.posts[0][1])
        self.assertIn(b"example%40example.invalid", self.server.posts[0][1])

    async def test_no_submission_without_claim(self):
        await self.open()
        with self.assertRaises(Blocked) as caught:
            await self.adapter.submit(lambda: False)
        self.assertEqual(caught.exception.code, "EXISTING_CLAIM")
        self.assertEqual(self.server.posts, [])

    async def test_guard_blocks_unarmed_post(self):
        await self.page.goto(self.job.url)
        result = await self.page.evaluate("""async () => {
          try { await fetch('/fr/candidature/fixture/oneClick/finalize',{method:'POST'}); return false }
          catch { return true }
        }""")
        self.assertTrue(result)
        self.assertEqual(self.server.posts, [])

    async def test_rejects_security_and_unknown_fields(self):
        for mode, code in (
            ("captcha", "CAPTCHA_REQUIRED"),
            ("extra", "UNSUPPORTED_QUESTION"),
            ("untrusted", "UNTRUSTED_DESTINATION"),
            ("hidden_consent", "UNSUPPORTED_QUESTION"),
            ("wrong_job", "JOB_IDENTITY_MISMATCH"),
            ("stale", "PREEXISTING_CONFIRMATION"),
        ):
            with self.subTest(mode=mode):
                self.server.mode = mode
                self.adapter.phase = "read"
                with self.assertRaises(Blocked) as caught:
                    await self.open()
                self.assertEqual(caught.exception.code, code)
                self.assertEqual(self.server.posts, [])
                self.upload_claimed = False
                self.adapter.upload_requests.clear()

    async def test_revoked_upload_and_changed_payload_are_blocked(self):
        self.upload_live = False
        await self.page.goto(self.job.url)
        self.adapter.phase = "upload"
        result = await self.page.evaluate("""async () => {
          try { await fetch('/server/plupload/upload', {method:'POST',body:'fixture'}); return false }
          catch { return true }
        }""")
        self.assertTrue(result)
        self.assertEqual(self.server.uploads, [])
        self.adapter.phase = "read"
        self.upload_live = True
        self.upload_claimed = False
        self.adapter.upload_requests.clear()
        await self.open()
        await self.page.locator("form").evaluate(
            "f => f.addEventListener('submit', () => { let e = document.createElement('input'); e.name='acceptTalentPool'; e.value='yes'; f.appendChild(e) })"
        )
        self.adapter.CONFIRMATION_TIMEOUT_MS = 500
        with self.assertRaises(Blocked):
            await self.adapter.submit(self.claim)
        self.assertEqual(self.server.posts, [])

    async def test_revocation_between_upload_requests(self):
        self.server.mode = "revoke_after_upload"
        await self.page.goto(self.job.url)
        self.adapter.phase = "upload"
        result = await self.page.evaluate("""async () => {
          await fetch('/server/plupload/upload', {method:'POST',body:'fixture'});
          try { await fetch('/server/cv/process', {method:'POST',body:'fixture'}); return false }
          catch { return true }
        }""")
        self.assertTrue(result)
        self.assertEqual([path for path, _ in self.server.uploads], ["/server/plupload/upload"])

    async def test_no_confirmation_is_uncertain(self):
        for mode in ("unconfirmed", "failure"):
            with self.subTest(mode=mode):
                self.server.mode = mode
                self.claimed = False
                await self.open()
                with self.assertRaises(Blocked) as caught:
                    await self.adapter.submit(self.claim)
                self.assertEqual(caught.exception.code, "SUBMITTED_UNCONFIRMED")
                self.assertTrue(self.adapter.posted)
                self.adapter.posted = False
                self.adapter.phase = "read"
