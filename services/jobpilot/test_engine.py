"""Queue, policy, API and recovery tests using synthetic data."""

import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import api
import engine
import registry
from client import JobPilotClient
from lever import Blocked, Posting, Profile, parse_url
from settings import Settings

REF = "11111111-1111-4111-8111-111111111111"
REF2 = "22222222-2222-4222-8222-222222222222"
URL = f"https://jobs.lever.co/scaleway/{REF}"
JOB = Posting(
    "FR0052",
    REF,
    "Platform Engineer",
    "Paris",
    "You and your team use Kubernetes and Terraform",
    "FR",
    "Permanent",
)


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.db = engine.connect(self.home)
        self.addCleanup(self.db.close)
        self.id = engine.enqueue(self.db, URL, True)
        engine.mode(self.db, "RUNNING")
        self.assertTrue(engine.acquire(self.db, "first"))
        self.assertEqual(engine.take(self.db, "first")["id"], self.id)
        engine.record_posting(self.db, self.id, "first", JOB)

    def ready(self):
        for state in ("OPENING", "FILLING", "VALIDATING", "READY_TO_SUBMIT"):
            engine.transition(self.db, self.id, "first", state)

    def test_strict_url_and_idempotency(self):
        self.assertEqual(parse_url(URL + "/apply?source=example"), ("FR0052", REF))
        for bad in (
            "https://jobs.lever.co.evil.invalid/scaleway/" + REF,
            "https://jobs.lever.co@evil.invalid/scaleway/" + REF,
            "https://jobs.lever.co:443/scaleway/" + REF,
            "https://jobs.lever.co/other/" + REF,
            URL + "/apply/extra",
            URL + "#fragment",
            "http://jobs.lever.co/scaleway/" + REF,
        ):
            with self.subTest(bad=bad), self.assertRaises(Blocked):
                parse_url(bad)
        self.assertEqual(engine.enqueue(self.db, URL + "/apply", True, key="key"), self.id)
        with self.assertRaises(Blocked) as error:
            engine.enqueue(self.db, f"https://jobs.lever.co/scaleway/{REF2}", True, key="key")
        self.assertEqual(error.exception.code, "IDEMPOTENCY_CONFLICT")

    def test_claim_survives_crash_and_fences_old_worker(self):
        self.ready()
        self.assertTrue(engine.claim(self.db, self.id, "first", "a" * 64))
        self.assertTrue(engine.post_allowed(self.db, self.id, "first"))
        self.db.execute("UPDATE worker_control SET lease_until=0 WHERE id=1")
        self.assertTrue(engine.acquire(self.db, "second"))
        self.assertFalse(engine.post_allowed(self.db, self.id, "first"))
        self.assertEqual(engine.application(self.db, self.id)["state"], "SUBMITTED_UNCONFIRMED")
        self.assertIsNone(engine.take(self.db, "second"))
        with self.assertRaises(Blocked):
            engine.retry(self.db, self.id, True)
        engine.reconcile(self.db, self.id, True, "receipt-123")
        self.assertEqual(engine.application(self.db, self.id)["state"], "RECONCILED_CONFIRMED")
        with self.assertRaises(Blocked):
            engine.retry(self.db, self.id, True)

    def test_preclaim_crash_is_recoverable(self):
        engine.transition(self.db, self.id, "first", "FILLING")
        self.db.execute("UPDATE worker_control SET lease_until=0 WHERE id=1")
        self.assertTrue(engine.acquire(self.db, "second"))
        self.assertEqual(engine.take(self.db, "second")["id"], self.id)
        self.assertFalse(engine.claim(self.db, self.id, "first", "a" * 64))

    def test_upload_claim_fences_stop_crash_and_retry(self):
        engine.transition(self.db, self.id, "first", "FILLING")
        self.assertTrue(engine.claim_upload(self.db, self.id, "first", "a" * 64))
        self.assertTrue(engine.upload_allowed(self.db, self.id, "first"))
        engine.mode(self.db, "PAUSED")
        self.assertFalse(engine.upload_allowed(self.db, self.id, "first"))
        engine.mode(self.db, "STOPPED")
        self.assertFalse(engine.upload_allowed(self.db, self.id, "first"))
        engine.mode(self.db, "RUNNING")
        self.db.execute("UPDATE worker_control SET lease_until=0 WHERE id=1")
        self.assertFalse(engine.upload_allowed(self.db, self.id, "first"))
        self.assertTrue(engine.acquire(self.db, "second"))
        self.assertEqual(engine.application(self.db, self.id)["state"], "UPLOAD_UNCONFIRMED")
        self.assertIsNone(engine.take(self.db, "second"))
        with self.assertRaises(Blocked):
            engine.retry(self.db, self.id, True)
        engine.reconcile(self.db, self.id, False, "checked-upload")
        engine.retry(self.db, self.id, True)
        self.assertEqual(
            self.db.execute("SELECT stage FROM submission_claim_history").fetchone()[0], "UPLOAD"
        )

    def test_upload_claim_upgrades_to_submission_and_stop_preserves_claim(self):
        engine.transition(self.db, self.id, "first", "FILLING")
        self.assertTrue(engine.claim_upload(self.db, self.id, "first", "a" * 64))
        for state in ("VALIDATING", "READY_TO_SUBMIT"):
            engine.transition(self.db, self.id, "first", state)
        self.assertFalse(engine.claim(self.db, self.id, "first", "b" * 64))
        self.assertTrue(engine.claim(self.db, self.id, "first", "a" * 64))
        self.assertFalse(engine.upload_allowed(self.db, self.id, "first"))
        self.assertTrue(engine.post_allowed(self.db, self.id, "first"))
        engine.finish(self.db, self.id, "first", "SUBMITTED_CONFIRMED")
        self.assertEqual(engine.application(self.db, self.id)["state"], "SUBMITTED_CONFIRMED")

    def test_upload_failure_never_requeues(self):
        engine.transition(self.db, self.id, "first", "FILLING")
        self.assertTrue(engine.claim_upload(self.db, self.id, "first", "a" * 64))
        engine.finish(self.db, self.id, "first", "FAILED_RETRYABLE", "WORKER_STOPPED")
        self.assertEqual(engine.application(self.db, self.id)["state"], "UPLOAD_UNCONFIRMED")
        with self.assertRaises(Blocked):
            engine.retry(self.db, self.id, True)

    def test_existing_claim_tables_migrate_to_submission_stage(self):
        import sqlite3

        with TemporaryDirectory() as folder:
            path = Path(folder)
            with closing(sqlite3.connect(path / "jobs.db")) as old:
                old.executescript("""
                  CREATE TABLE submission_claims(employer TEXT,ref TEXT,application_id TEXT,
                    owner TEXT,created TEXT,PRIMARY KEY(employer,ref));
                  INSERT INTO submission_claims VALUES('test','ref','app','worker','time');
                  CREATE TABLE submission_claim_history(seq INTEGER PRIMARY KEY,employer TEXT,
                    ref TEXT,application_id TEXT,owner TEXT,created TEXT,reconciliation TEXT);
                """)
            with closing(engine.connect(path)) as migrated:
                self.assertEqual(
                    migrated.execute("SELECT stage FROM submission_claims").fetchone()[0], "SUBMIT"
                )
                self.assertIn(
                    "stage",
                    {
                        row[1]
                        for row in migrated.execute("PRAGMA table_info(submission_claim_history)")
                    },
                )

    def test_only_reconciled_negative_result_can_be_explicitly_retried(self):
        self.ready()
        self.assertTrue(engine.claim(self.db, self.id, "first", "a" * 64))
        engine.finish(self.db, self.id, "first", "SUBMITTED_UNCONFIRMED")
        with self.assertRaises(Blocked):
            engine.retry(self.db, self.id, True)
        engine.reconcile(self.db, self.id, False, "checked-123")
        engine.retry(self.db, self.id, True)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM submission_claim_history").fetchone()[0], 1
        )
        engine.take(self.db, "first")
        engine.finish(self.db, self.id, "first", "UNSUPPORTED_FORM")
        engine.retry(self.db, self.id, True)
        engine.take(self.db, "first")
        self.ready()
        self.assertTrue(engine.claim(self.db, self.id, "first", "b" * 64))

    def test_stop_prevents_claim_and_post(self):
        self.ready()
        engine.mode(self.db, "STOPPED")
        self.assertFalse(engine.claim(self.db, self.id, "first", "a" * 64))
        self.assertFalse(engine.post_allowed(self.db, self.id, "first"))

    def test_concurrent_claim_is_unique(self):
        self.ready()

        def attempt(_):
            with closing(engine.connect(self.home)) as other:
                return engine.claim(other, self.id, "first", "a" * 64)

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(4))), 1)

    def test_similar_requisition_requires_reconciliation(self):
        self.ready()
        self.assertTrue(engine.claim(self.db, self.id, "first", "a" * 64))
        engine.finish(self.db, self.id, "first", "SUBMITTED_CONFIRMED")
        second = engine.enqueue(self.db, f"https://jobs.lever.co/scaleway/{REF2}", True)
        self.assertEqual(engine.take(self.db, "first")["id"], second)
        other = Posting("FR0052", REF2, JOB.title, JOB.location, JOB.description, "FR", "Permanent")
        engine.record_posting(self.db, second, "first", other)
        engine.transition(self.db, second, "first", "READY_TO_SUBMIT")
        with self.assertRaises(Blocked) as error:
            engine.claim(self.db, second, "first", "b" * 64)
        self.assertEqual(error.exception.code, "POSSIBLE_DUPLICATE")

    def test_distinct_requisition_resolution_is_scoped_and_audited(self):
        self.ready()
        self.assertTrue(engine.claim(self.db, self.id, "first", "a" * 64))
        engine.finish(self.db, self.id, "first", "SUBMITTED_CONFIRMED")
        second = engine.enqueue(self.db, f"https://jobs.lever.co/scaleway/{REF2}", True)
        self.assertEqual(engine.take(self.db, "first")["id"], second)
        other = Posting("FR0052", REF2, JOB.title, JOB.location, JOB.description, "FR", "Permanent")
        engine.record_posting(self.db, second, "first", other)
        with self.assertRaises(Blocked) as error:
            engine.check_duplicate(self.db, second, "first")
        self.assertEqual(error.exception.code, "POSSIBLE_DUPLICATE")
        engine.finish(self.db, second, "first", "POSSIBLE_DUPLICATE")
        self.assertEqual(engine.duplicate_candidates(self.db, second)[0]["id"], self.id)
        self.assertEqual(engine.duplicate_candidates(self.db, second)[0]["resolved"], 0)
        with self.assertRaises(Blocked):
            engine.resolve_duplicate(self.db, second, self.id, "checked", False)
        engine.resolve_duplicate(self.db, second, self.id, "checked", True)
        self.assertEqual(engine.duplicate_candidates(self.db, second)[0]["resolved"], 1)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM duplicate_resolutions").fetchone()[0], 1
        )
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM submission_claims").fetchone()[0], 1)
        engine.retry(self.db, second, True)
        self.assertEqual(engine.take(self.db, "first")["id"], second)
        engine.check_duplicate(self.db, second, "first")
        engine.transition(self.db, second, "first", "READY_TO_SUBMIT")
        self.assertTrue(engine.claim(self.db, second, "first", "b" * 64))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM submission_claims").fetchone()[0], 2)

    def test_legacy_claim_is_imported_before_browser_and_reconcilable(self):
        self.db.execute(
            "INSERT INTO claims(employer,ref,status) VALUES(?,?,'unconfirmed')", ("FR0052", REF)
        )
        with self.assertRaises(Blocked) as error:
            engine.check_prior_claim(self.db, self.id, "first")
        self.assertEqual(error.exception.code, "RECONCILIATION_REQUIRED")
        engine.finish(self.db, self.id, "first", "RECONCILIATION_REQUIRED")
        self.assertEqual(engine.application(self.db, self.id)["state"], "SUBMITTED_UNCONFIRMED")
        engine.reconcile(self.db, self.id, False, "checked-legacy")
        engine.retry(self.db, self.id, True)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM submission_claim_history").fetchone()[0], 1
        )

    def test_old_legacy_block_can_be_reconciled_and_counted(self):
        import api

        self.db.execute(
            "INSERT INTO claims(employer,ref,status) VALUES(?,?,'unconfirmed')", ("FR0052", REF)
        )
        self.db.execute(
            "UPDATE application_queue SET state='RECONCILIATION_REQUIRED',owner=NULL WHERE id=?",
            (self.id,),
        )
        engine.reconcile(self.db, self.id, True, "checked-legacy")
        self.assertEqual(api.stats(self.db)["confirmed"], 1)
        with self.assertRaises(Blocked):
            engine.retry(self.db, self.id, True)

    def test_pacing_defers_without_consuming_an_attempt(self):
        self.assertTrue(engine.pace(self.db, self.id, "first", 60))
        second = engine.enqueue(self.db, f"https://jobs.lever.co/scaleway/{REF2}", True)
        engine.take(self.db, "first")
        self.assertFalse(engine.pace(self.db, second, "first", 60))
        row = engine.application(self.db, second)
        self.assertEqual((row["state"], row["attempts"]), ("QUEUED", 0))
        self.assertGreater(row["next_attempt"], 0)

    def test_rate_limit_backoff_and_retry_bound(self):
        engine.finish(self.db, self.id, "first", "FAILED_RETRYABLE", "RATE_LIMITED", max_attempts=1)
        self.assertEqual(engine.application(self.db, self.id)["state"], "FAILED_PERMANENT")
        self.assertIsNotNone(self.db.execute("SELECT next_request FROM employer_pacing").fetchone())

    def test_bulk_queue_is_persistent(self):
        from uuid import UUID

        for i in range(1, 1001):
            ref = str(UUID(int=i))
            engine.enqueue(self.db, f"https://jobs.lever.co/swile/{ref}", True)
        self.assertEqual(len(engine.applications(self.db)), 1001)


class ProfileTests(unittest.TestCase):
    def test_interactive_configuration_preserves_private_profile(self):
        from unittest.mock import patch

        from configure import configure

        with TemporaryDirectory() as folder:
            home = Path(folder)
            path = home / "profile.json"
            path.write_text('{"fields": {"name": "Example Candidate"}}', encoding="utf-8")
            answers = [""] * 9 + ["Kubernetes, Terraform", "yes", "no", "yes", "no"]
            with patch("builtins.input", side_effect=answers), patch("builtins.print"):
                configure(home)
            profile = Profile.load(path)
            self.assertEqual(profile.skills, ("Kubernetes", "Terraform"))
            self.assertTrue(profile.history_reviewed)
            self.assertFalse(profile.authorized)

    def test_policy_requires_explicit_review_and_verified_skills(self):
        fields = {"name": "Example Candidate", "email": "example@example.invalid"}
        base = dict(
            fields=fields,
            answers={},
            declarations=frozenset(),
            skills=("Kubernetes", "Terraform"),
            documents=(),
            previous=frozenset(),
            history_reviewed=True,
            authorized=True,
        )
        with self.assertRaises(Blocked):
            Profile(**base).check(JOB, True)
        profile = Profile(**base, france_work_authorized=True, matching_reviewed=True)
        profile.check(JOB, True)
        with self.assertRaises(Blocked):
            profile.check(JOB, False)
        with self.assertRaises(Blocked):
            Profile(
                **(base | {"skills": ("Kubernetes",)}),
                france_work_authorized=True,
                matching_reviewed=True,
            ).check(JOB, True)
        with self.assertRaises(Blocked):
            Profile(
                **(base | {"previous": frozenset({("FR0052", REF)})}),
                france_work_authorized=True,
                matching_reviewed=True,
            ).check(JOB, True)

    def test_inventory_and_settings(self):
        rows = registry.inventory()
        self.assertEqual(len(rows), 100)
        self.assertEqual({r["id"] for r in rows if r["platform"] == "lever"}, {"FR0052", "FR0080"})
        self.assertEqual(len(registry.coverage()["employers"]), 100)
        snapshot = Path(__file__).with_name("coverage.json")
        self.assertEqual(json.loads(snapshot.read_text(encoding="utf-8")), registry.coverage())
        with TemporaryDirectory() as folder:
            home = Path(folder)
            self.assertEqual(Settings.load(home).max_attempts, 3)
            (home / "settings.json").write_text('{"max_attempts": 0}', encoding="utf-8")
            with self.assertRaises(Blocked):
                Settings.load(home)

    def test_verified_question_bank_and_document_fallback(self):
        import hashlib

        with TemporaryDirectory() as folder:
            home = Path(folder)
            pdf = home / "example.pdf"
            pdf.write_bytes(b"%PDF-1.4 synthetic")
            config = {
                "fields": {"name": "Example Candidate", "email": "example@example.invalid"},
                "details": {"notice_period": "One month"},
                "questions": [
                    {
                        "id": "k8s",
                        "synonyms": {"fr": ["Expérience Kubernetes"], "en": []},
                        "answer": "Verified synthetic answer",
                        "answer_type": "text",
                        "source": "synthetic CV",
                        "verified": True,
                        "confidence": 1.0,
                    }
                ],
                "documents": [
                    {
                        "path": str(pdf),
                        "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
                        "language": "fr",
                        "fallback": True,
                    }
                ],
            }
            path = home / "profile.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            profile = Profile.load(path)
            self.assertEqual(
                profile.answer_for("Expérience Kubernetes", JOB), "Verified synthetic answer"
            )
            self.assertEqual(profile.answer_for("Notice period", JOB), "One month")
            self.assertTrue(profile.document(JOB).fallback)
            config["questions"][0]["verified"] = False
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(Blocked):
                Profile.load(path)


class ApiTests(unittest.TestCase):
    def test_loopback_auth_and_queue(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            with api.make_server(home, 0) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_port}"
                secret = api.token(home)

                def request(path, data=None, authorized=True, key=None):
                    headers = {"Content-Type": "application/json"}
                    if authorized:
                        headers["Authorization"] = "Bearer " + secret
                    if key:
                        headers["Idempotency-Key"] = key
                    req = Request(
                        base + path,
                        data=json.dumps(data).encode() if data is not None else None,
                        headers=headers,
                    )
                    with urlopen(req, timeout=5) as response:
                        return json.load(response)

                try:
                    self.assertEqual(request("/health", authorized=False)["status"], "ok")
                    with self.assertRaises(HTTPError) as error:
                        request("/v1/applications", authorized=False)
                    self.assertEqual(error.exception.code, 401)
                    first = request(
                        "/v1/applications", {"job_url": URL, "auto_submit": True}, key="example"
                    )
                    second = request(
                        "/v1/applications",
                        {"job_url": URL + "/apply", "auto_submit": True},
                        key="example",
                    )
                    self.assertEqual(first["application_id"], second["application_id"])
                    self.assertEqual(len(request("/v1/applications")), 1)
                    client = JobPilotClient(home / "api.token", server.server_port)
                    self.assertEqual(client.status(first["application_id"])["state"], "QUEUED")
                    self.assertEqual(client.events(first["application_id"])[0]["state"], "QUEUED")
                    self.assertEqual(
                        request("/v1/applications/" + first["application_id"] + "/duplicates"), []
                    )
                    self.assertEqual(
                        client.enqueue(URL, auto_submit=True)["application_id"],
                        first["application_id"],
                    )
                    request(
                        "/v1/applications",
                        {"job_url": f"https://jobs.lever.co/scaleway/{REF2}"},
                        key="batch:1",
                    )
                    with self.assertRaises(HTTPError):
                        request(
                            "/v1/applications/bulk",
                            {
                                "jobs": [
                                    {
                                        "job_url": "https://jobs.lever.co/swile/33333333-3333-4333-8333-333333333333"
                                    },
                                    {"job_url": URL},
                                ],
                            },
                            key="batch",
                        )
                    self.assertEqual(len(request("/v1/applications")), 2)
                    self.assertEqual(request("/v1/detect", {"job_url": URL})["platform"], "lever")
                    self.assertEqual(request("/v1/worker/stop", {})["mode"], "STOPPED")
                    with self.assertRaises(HTTPError):
                        request("/v1/applications", {"job_url": URL, "match_approved": True})
                finally:
                    server.shutdown()
                    thread.join()


if __name__ == "__main__":
    unittest.main()
