"""Local job discovery, matching, and application status API. Python 3.11+."""

import argparse
import json
import os
import re
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.request import urlopen
from uuid import NAMESPACE_URL, uuid5

from france_batch import Application, Outcome, process, targets

HOME = Path(os.environ.get("JOBPILOT_HOME", Path.home() / ".jobpilot"))
BOARDS = {"FR0052": "scaleway", "FR0080": "swile"}
ROLE = re.compile(r"dev[ -]?(sec)?ops|kubernetes|\bsre\b|site reliability|platform engineer|cloud engineer|ingénieur (cloud|plateforme)", re.I)
SKIP = re.compile(r"\b(lead|manager|intern(ship)?|stage|alternance|director|apprenti)\b", re.I)


def connect(folder=HOME):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "jobs.db", timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs(
            employer TEXT, ref TEXT, title TEXT, location TEXT, url TEXT,
            active INTEGER, PRIMARY KEY(employer,ref));
        CREATE TABLE IF NOT EXISTS claims(
            employer TEXT, ref TEXT, status TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(employer,ref));
    """)
    return db


def ingest(db, employer, records):
    if employer not in BOARDS or not isinstance(records, list):
        raise ValueError("Invalid source")
    board = BOARDS[employer]
    with db:
        db.execute("UPDATE jobs SET active=0 WHERE employer=?", (employer,))
        for row in records:
            title, ref = row["text"], row["id"]
            location = row["categories"].get("location") or ""
            if not ROLE.search(title) or SKIP.search(title):
                continue
            country = (row.get("country") or "").upper()
            if country and country != "FR":
                continue
            if not country and not re.search(
                r"\bFrance\b", location, re.I
            ):
                continue
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", ref):
                raise ValueError("Invalid requisition")
            url = f"https://jobs.lever.co/{board}/{ref}"
            db.execute(
                "INSERT OR REPLACE INTO jobs VALUES (?,?,?,?,?,1)",
                (employer, ref, title, location, url),
            )


def scan(db):
    failures = 0
    for employer, board in BOARDS.items():
        try:
            rows = []
            for offset in range(0, 10000, 100):
                url = f"https://api.lever.co/v0/postings/{board}?mode=json&limit=100&skip={offset}"
                with urlopen(url, timeout=15) as response:
                    page = json.load(response)
                if not isinstance(page, list):
                    raise ValueError("Unexpected feed")
                rows.extend(page)
                if len(page) < 100:
                    break
            else:
                raise ValueError("Pagination incomplete")
            ingest(db, employer, rows)
            print(board, len(rows), "records read")
        except Exception as error:
            failures += 1
            print(board, type(error).__name__, "previous data retained")
    return failures


class Ledger:
    def __init__(self, db, employer):
        self.db, self.employer = db, employer

    def claim(self, job: Application) -> bool:
        with self.db:
            return self.db.execute(
                "INSERT OR IGNORE INTO claims(employer,ref,status) VALUES(?,?,'unconfirmed')",
                (self.employer, job.requisition.strip()),
            ).rowcount == 1

    def finish(self, job: Application, outcome: Outcome) -> None:
        with self.db:
            self.db.execute(
                "UPDATE claims SET status=? WHERE employer=? AND ref=?",
                (outcome.value, self.employer, job.requisition.strip()),
            )


def apply(db, config):
    from france_form import FormRoute, SingleForm
    from playwright.sync_api import sync_playwright

    known = {row.target_id for row in targets()}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for item in config:
            try:
                employer, ref = item["employer"], item["ref"].strip()
                if employer not in known:
                    raise ValueError("Unknown employer")
                company = uuid5(NAMESPACE_URL, employer)
                job = Application(uuid5(company, ref), company, ref, **item["checks"])
                if not job.eligible():
                    print(employer, "blocked")
                    continue
                route = FormRoute(company, ref, **item["route"])
                if not route.url.startswith("https://"):
                    raise ValueError("HTTPS required")
                with closing(browser.new_context(service_workers="block")) as context:
                    def guard(request_route):
                        request = request_route.request
                        if (request.method, request.url) in {
                            ("GET", route.url), ("POST", route.action)
                        }:
                            request_route.continue_()
                        else:
                            request_route.abort()

                    context.route("**/*", guard)
                    page = context.new_page()
                    page.set_default_timeout(7000)
                    page.goto(route.url)
                    adapter = SingleForm(page, route, item["fields"], Path(item["cv"]))
                    print(employer, process(job, Ledger(db, employer), adapter))
            except Exception as error:
                print("Application exception", type(error).__name__)
        browser.close()


def report(db, path):
    if path == "/health":
        return {"ok": True, "targets": len(targets()), "feeds": len(BOARDS)}
    queries = {
        "/jobs": "SELECT * FROM jobs WHERE active=1 ORDER BY employer,ref",
        "/applications": "SELECT * FROM claims ORDER BY created DESC",
    }
    if path in queries:
        return [dict(row) for row in db.execute(queries[path])]
    return None


def server(db, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") not in {
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            }:
                return self.send_error(403)
            data = report(db, self.path)
            if data is None:
                return self.send_error(404)
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

    return HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["serve", "scan", "apply", "jobs", "applications"], nargs="?", default="serve")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--batch", type=Path)
    args = parser.parse_args()
    with closing(connect()) as db:
        if args.command == "serve":
            with server(db, args.port) as http:
                print(f"Listening at http://127.0.0.1:{http.server_port}/health", flush=True)
                http.serve_forever()
        elif args.command == "scan":
            raise SystemExit(int(bool(scan(db))))
        elif args.command == "apply":
            if not args.batch:
                parser.error("Pass --batch with a trusted private file")
            apply(db, json.loads(args.batch.read_text(encoding="utf-8-sig")))
        else:
            print(json.dumps(report(db, "/" + args.command), indent=2))
