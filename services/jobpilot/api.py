"""Loopback-only HTTP API. Mutations require the private local token."""

from __future__ import annotations

import hmac
import json
import os
import secrets
import subprocess
import sys
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import engine
import registry
from lever import CEGID_EMPLOYER, EMPLOYERS, Blocked, parse_url

MAX_BODY = 1_000_000


def token(home: Path) -> str:
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = home / "api.token"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write(secrets.token_urlsafe(32))
    value = path.read_text(encoding="ascii").strip()
    if len(value) < 32:
        raise RuntimeError("Invalid local API token")
    return value


def start_worker(home: Path, db) -> None:
    engine.mode(db, "RUNNING")
    row = db.execute("SELECT owner,lease_until FROM worker_control WHERE id=1").fetchone()
    if row["owner"] and row["lease_until"] > time.time():
        return
    env = os.environ.copy()
    env["JOBPILOT_HOME"] = str(home.resolve())
    options = {
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        options["start_new_session"] = True
    subprocess.Popen(
        [sys.executable, str(Path(__file__).with_name("app.py")), "worker", "--managed"], **options
    )


def platform_info() -> list[dict]:
    return [
        {
            "name": "Lever",
            "domains": ["jobs.lever.co"],
            "tenants": [e.tenant for e in EMPLOYERS.values()],
            "authentication": "unsupported",
            "documents": ["pdf"],
            "steps": ["single_page"],
            "confirmation": "new success heading after accepted same-job POST",
            "status": "synthetic_workflow",
            "live_submission_verified": False,
            "limitations": ["CAPTCHA and unknown required questions are skipped"],
        },
        {
            "name": "DigitalRecruiters",
            "domains": ["jobs.cegid.com"],
            "tenants": ["Cegid"],
            "authentication": "unsupported",
            "documents": ["pdf"],
            "steps": ["consent", "cv_upload", "finalize"],
            "confirmation": "new confirmation after accepted same-job POST",
            "status": "synthetic_workflow",
            "live_submission_verified": False,
            "limitations": [
                "reviewed Cegid postings only",
                "CAPTCHA and unknown fields are skipped",
            ],
        },
    ]


def employer_info() -> list[dict]:
    return registry.inventory()


def detect(url: str) -> dict:
    employer, ref = parse_url(url)
    return {
        "platform": "digitalrecruiters" if employer == CEGID_EMPLOYER else "lever",
        "employer": employer,
        "tenant": "Cegid" if employer == CEGID_EMPLOYER else EMPLOYERS[employer].tenant,
        "ref": ref,
        "status": "registered",
    }


def stats(db) -> dict:
    counts = {
        row["state"]: row["n"]
        for row in db.execute("SELECT state,COUNT(*) n FROM application_queue GROUP BY state")
    }
    return {
        "states": counts,
        "confirmed": counts.get("SUBMITTED_CONFIRMED", 0) + counts.get("RECONCILED_CONFIRMED", 0),
    }


def require_keys(data: dict, allowed: set[str]) -> None:
    if set(data) - allowed:
        raise Blocked("INVALID_REQUEST")


def enqueue_request(db, data: dict, key: str | None) -> dict:
    require_keys(data, {"job_url", "candidate_profile", "auto_submit", "source"})
    if data.get("candidate_profile", "default") != "default":
        raise Blocked("INVALID_REQUEST")
    app_id = engine.enqueue(
        db, data.get("job_url", ""), data.get("auto_submit", False), data.get("source", "api"), key
    )
    row = engine.application(db, app_id)
    return {
        "application_id": app_id,
        "status": row["state"],
        "automatic_submission": bool(row["auto_submit"]),
    }


def make_server(home: Path, port: int = 8765) -> ThreadingHTTPServer:
    secret = token(home)
    with closing(engine.connect(home)):
        pass

    class Handler(BaseHTTPRequestHandler):
        server_version = "JobPilot"

        def log_message(self, format, *args):
            pass

        def respond(self, status: int, data) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def authorized(self, public: bool = False) -> bool:
            port = self.server.server_port
            if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
                self.respond(403, {"error": "FORBIDDEN"})
                return False
            if self.headers.get("Origin") is not None:
                self.respond(403, {"error": "FORBIDDEN"})
                return False
            if not public and not hmac.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + secret
            ):
                self.respond(401, {"error": "UNAUTHORIZED"})
                return False
            return True

        def do_GET(self):
            path = urlsplit(self.path).path
            if not self.authorized(public=path == "/health"):
                return
            try:
                with closing(engine.connect(home)) as db:
                    if path == "/health":
                        data = {"status": "ok"}
                    elif path == "/v1/platforms":
                        data = platform_info()
                    elif path == "/v1/employers":
                        data = employer_info()
                    elif path == "/v1/coverage":
                        data = registry.coverage()
                    elif path == "/v1/applications":
                        data = engine.applications(db)
                    elif path == "/v1/statistics":
                        data = stats(db)
                    elif path == "/v1/exceptions":
                        data = [r for r in engine.applications(db) if r["error"]]
                    elif path.startswith("/v1/applications/"):
                        parts = path.split("/")
                        if len(parts) == 5 and parts[4] == "events":
                            data = engine.events(db, parts[3])
                        elif len(parts) == 5 and parts[4] == "diagnostics":
                            data = engine.diagnostic(db, parts[3])
                        elif len(parts) == 5 and parts[4] == "duplicates":
                            data = engine.duplicate_candidates(db, parts[3])
                        elif len(parts) == 4:
                            data = engine.application(db, parts[3])
                        else:
                            raise Blocked("NOT_FOUND")
                    else:
                        raise Blocked("NOT_FOUND")
                self.respond(200, data)
            except Blocked as error:
                self.respond(404, {"error": error.code})
            except Exception:
                self.respond(500, {"error": "INTERNAL_ERROR"})

        def do_POST(self):
            if not self.authorized():
                return
            try:
                if self.headers.get_content_type() != "application/json":
                    raise Blocked("INVALID_REQUEST")
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_BODY:
                    raise Blocked("INVALID_REQUEST")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise Blocked("INVALID_REQUEST")
                path = urlsplit(self.path).path
                with closing(engine.connect(home)) as db:
                    if path == "/v1/detect":
                        require_keys(data, {"job_url"})
                        result = detect(data.get("job_url", ""))
                    elif path == "/v1/applications":
                        result = enqueue_request(db, data, self.headers.get("Idempotency-Key"))
                    elif path == "/v1/applications/bulk":
                        require_keys(data, {"jobs", "candidate_profile", "auto_submit", "source"})
                        jobs = data.get("jobs")
                        if not isinstance(jobs, list) or not 1 <= len(jobs) <= 1000:
                            raise Blocked("INVALID_REQUEST")
                        key = self.headers.get("Idempotency-Key")
                        if key and len(key) > 160:
                            raise Blocked("INVALID_REQUEST")
                        for item in jobs:
                            if not isinstance(item, dict) or set(item) != {"job_url"}:
                                raise Blocked("INVALID_REQUEST")
                            parse_url(item["job_url"])
                        if data.get("candidate_profile", "default") != "default":
                            raise Blocked("INVALID_REQUEST")
                        ids = engine.enqueue_many(
                            db,
                            [item["job_url"] for item in jobs],
                            data.get("auto_submit", False),
                            data.get("source", "api"),
                            key,
                        )
                        result = [
                            {
                                "application_id": app_id,
                                "status": engine.application(db, app_id)["state"],
                                "automatic_submission": bool(
                                    engine.application(db, app_id)["auto_submit"]
                                ),
                            }
                            for app_id in ids
                        ]
                    elif path in {"/v1/worker/start", "/v1/worker/pause", "/v1/worker/stop"}:
                        require_keys(data, set())
                        if path.endswith("/start"):
                            start_worker(home, db)
                        else:
                            engine.mode(db, "PAUSED" if path.endswith("/pause") else "STOPPED")
                        result = {
                            "mode": db.execute(
                                "SELECT mode FROM worker_control WHERE id=1"
                            ).fetchone()[0]
                        }
                    elif path.startswith("/v1/applications/"):
                        parts = path.split("/")
                        if len(parts) != 5:
                            raise Blocked("NOT_FOUND")
                        if parts[4] == "retry":
                            require_keys(data, {"auto_submit"})
                            engine.retry(db, parts[3], data.get("auto_submit", False))
                        elif parts[4] == "reconcile":
                            require_keys(data, {"confirmed", "reference"})
                            engine.reconcile(
                                db, parts[3], data.get("confirmed"), data.get("reference")
                            )
                        elif parts[4] == "resolve-duplicate":
                            require_keys(data, {"against", "reference", "distinct"})
                            engine.resolve_duplicate(
                                db,
                                parts[3],
                                data.get("against"),
                                data.get("reference"),
                                data.get("distinct"),
                            )
                        else:
                            raise Blocked("NOT_FOUND")
                        result = engine.application(db, parts[3])
                    else:
                        raise Blocked("NOT_FOUND")
                self.respond(200, result)
            except (Blocked, ValueError, TypeError, KeyError) as error:
                code = error.code if isinstance(error, Blocked) else "INVALID_REQUEST"
                self.respond(404 if code == "NOT_FOUND" else 400, {"error": code})
            except Exception:
                self.respond(500, {"error": "INTERNAL_ERROR"})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
