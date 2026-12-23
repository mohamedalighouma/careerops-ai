import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from urllib.request import urlopen
from uuid import UUID

from service import Application, Ledger, connect, ingest, report, server


class Standalone(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = connect(self.folder)
        self.addCleanup(self.db.close)
        self.row = dict(text="SRE", id="abc", country="FR", categories={"location": "Lille"})

    def test_incremental(self):
        rows = [
            self.row,
            dict(self.row, text="Lead DevOps", id="skip"),
            dict(self.row, country="BE", id="abroad"),
        ]
        for _ in range(2):
            ingest(self.db, "FR0052", rows)
        self.assertEqual(len(report(self.db, "/jobs")), 1)
        with self.assertRaises(KeyError):
            ingest(self.db, "FR0052", [{}])
        self.assertEqual(len(report(self.db, "/jobs")), 1)
        ingest(self.db, "FR0052", [])
        self.assertEqual(report(self.db, "/jobs"), [])

    def test_ingestion_rolls_back_on_worker_autocommit_connection(self):
        import engine

        with closing(engine.connect(self.folder)) as db:
            ingest(db, "FR0052", [self.row])
            before = [tuple(row) for row in report(db, "/jobs")]
            with self.assertRaises(KeyError):
                ingest(db, "FR0052", [dict(self.row, id="another"), {}])
            self.assertEqual([tuple(row) for row in report(db, "/jobs")], before)
            self.assertFalse(db.in_transaction)

    def test_claim_survives_restart(self):
        job = Application(UUID(int=1), UUID(int=2), "abc")
        self.assertTrue(Ledger(self.db, "FR0052").claim(job))
        self.db.close()
        with closing(connect(self.folder)) as other:
            self.assertFalse(Ledger(other, "FR0052").claim(job))
            self.assertEqual(report(other, "/applications")[0]["status"], "unconfirmed")

    def test_loopback(self):
        with server(self.db, 0) as http:
            result = []

            def read():
                with urlopen(f"http://127.0.0.1:{http.server_port}/health", timeout=3) as r:
                    result.append(json.load(r))

            thread = Thread(target=read)
            http.timeout = 4
            thread.start()
            http.handle_request()
            thread.join()
            self.assertEqual(result, [{"ok": True, "targets": 100, "feeds": 2}])
