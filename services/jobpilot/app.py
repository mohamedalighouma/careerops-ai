"""Standalone JobPilot CLI and unattended entry point."""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import subprocess
import sys
import threading
import unittest
from contextlib import closing
from pathlib import Path
from urllib.request import urlopen

import api
import engine
import registry
from lever import Blocked, Profile

ROOT = Path(__file__).resolve().parent


def setup(home: Path) -> None:
    with closing(engine.connect(home)):
        pass
    api.token(home)
    target = home / "profile.json"
    try:
        with target.open("x", encoding="utf-8") as output:
            output.write((ROOT / "profile.example.json").read_text(encoding="utf-8"))
        if os.name != "nt":
            target.chmod(0o600)
    except FileExistsError:
        pass
    try:
        with (home / "settings.json").open("x", encoding="utf-8") as output:
            output.write((ROOT / "settings.example.json").read_text(encoding="utf-8"))
    except FileExistsError:
        pass
    print("Private configuration:", target)


def doctor(home: Path) -> int:
    result = {
        "python": sys.version.split()[0],
        "browser": False,
        "api": False,
        "profile_ready": False,
    }
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            result["browser"] = Path(pw.chromium.executable_path).is_file()
    except Exception:
        pass
    try:
        profile = Profile.load(home / "profile.json")
        result["profile_ready"] = bool(
            profile.authorized
            and profile.history_reviewed
            and profile.france_work_authorized
            and profile.matching_reviewed
            and profile.documents
            and profile.fields.get("name")
            and profile.fields.get("email")
            and profile.skills
        )
        if result["profile_ready"]:
            for document in profile.documents:
                document.validate()
    except Blocked:
        result["profile_ready"] = False
    try:
        with api.make_server(home, 0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with urlopen(
                    f"http://127.0.0.1:{server.server_port}/health", timeout=5
                ) as response:
                    result["api"] = json.load(response).get("status") == "ok"
            finally:
                server.shutdown()
                thread.join()
    except Exception:
        pass
    print(json.dumps(result, indent=2))
    return int(not (result["browser"] and result["api"]))


def inputs(args, db) -> list[str]:
    urls = list(args.url or [])
    if args.csv:
        with args.csv.open(encoding="utf-8-sig", newline="") as stream:
            urls.extend(row["job_url"] for row in csv.DictReader(stream))
    if args.json:
        records = json.loads(args.json.read_text(encoding="utf-8-sig"))
        if not isinstance(records, list):
            raise Blocked("INVALID_REQUEST")
        for record in records:
            if isinstance(record, str):
                urls.append(record)
            elif isinstance(record, dict) and set(record) == {"job_url"}:
                urls.append(record["job_url"])
            else:
                raise Blocked("INVALID_REQUEST")
    if args.all_eligible:
        urls.extend(row[0] for row in db.execute("SELECT url FROM jobs WHERE active=1"))
    return urls


def queue_inputs(args, db) -> None:
    urls = inputs(args, db)
    if len(urls) > 10000:
        raise Blocked("BATCH_TOO_LARGE")
    for url in urls:
        try:
            app_id = engine.enqueue(
                db, url, args.auto_submit, "database" if args.all_eligible else "cli"
            )
            print(
                json.dumps(
                    {"application_id": app_id, "status": engine.application(db, app_id)["state"]}
                )
            )
        except Blocked as error:
            print(json.dumps({"error": error.code}))


def add_inputs(parser) -> None:
    parser.add_argument("--url", action="append")
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--all-eligible", action="store_true")
    parser.add_argument("--auto-submit", action="store_true")


def main() -> int:
    parser = argparse.ArgumentParser(description="Standalone local JobPilot")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in (
        "setup",
        "configure",
        "doctor",
        "platforms",
        "employers",
        "history",
        "statistics",
        "exceptions",
        "pause",
        "resume",
        "stop",
        "scan",
        "test-adapters",
        "install-scheduler",
    ):
        sub.add_parser(name)
    serve = sub.add_parser("serve")
    coverage = sub.add_parser("coverage")
    coverage.add_argument("--output", type=Path)
    serve.add_argument("--port", type=int, default=8765)
    worker = sub.add_parser("worker")
    worker.add_argument("--managed", action="store_true", help=argparse.SUPPRESS)
    worker.add_argument("--visible", action="store_true")
    worker.add_argument("--once", action="store_true")
    apply = sub.add_parser("apply")
    add_inputs(apply)
    run = sub.add_parser("run")
    add_inputs(run)
    run.add_argument("--unattended", action="store_true", required=True)
    run.add_argument("--visible", action="store_true")
    run.add_argument("--port", type=int, default=8765)
    run.add_argument("--once", action="store_true")
    detect = sub.add_parser("detect")
    detect.add_argument("--url", required=True)
    retry = sub.add_parser("retry")
    retry.add_argument("id")
    retry.add_argument("--auto-submit", action="store_true")
    reconcile = sub.add_parser("reconcile")
    reconcile.add_argument("id")
    reconcile.add_argument("--confirmed", choices=("yes", "no"), required=True)
    reconcile.add_argument("--reference", required=True)
    duplicate = sub.add_parser("resolve-duplicate")
    duplicate.add_argument("id")
    duplicate.add_argument("--against", required=True)
    duplicate.add_argument("--reference", required=True)
    duplicate.add_argument("--confirm-distinct", action="store_true", required=True)
    candidates = sub.add_parser("duplicate-candidates")
    candidates.add_argument("id")
    diagnose = sub.add_parser("diagnose")
    diagnose.add_argument("id")
    args = parser.parse_args()
    home = engine.HOME
    try:
        if args.command == "setup":
            setup(home)
            return 0
        if args.command == "configure":
            from configure import configure

            if not (home / "profile.json").exists():
                setup(home)
            configure(home)
            return 0
        if args.command == "install-scheduler":
            if os.name != "nt":
                raise Blocked("WINDOWS_REQUIRED")
            return subprocess.call(
                ["powershell.exe", "-NoProfile", "-File", str(ROOT / "install_scheduler.ps1")]
            )
        if args.command == "doctor":
            return doctor(home)
        if args.command == "platforms":
            print(json.dumps(api.platform_info(), indent=2))
            return 0
        if args.command == "employers":
            print(json.dumps(registry.inventory(), indent=2, ensure_ascii=False))
            return 0
        if args.command == "coverage":
            report = json.dumps(registry.coverage(), indent=2, ensure_ascii=False) + "\n"
            if args.output:
                args.output.write_text(report, encoding="utf-8")
            else:
                print(report, end="")
            return 0
        if args.command == "detect":
            print(json.dumps(api.detect(args.url), indent=2))
            return 0
        if args.command == "test-adapters":
            suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*_browser.py")
            return int(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
        if args.command == "serve":
            with api.make_server(home, args.port) as server:
                print(f"Listening on http://127.0.0.1:{server.server_port}", flush=True)
                server.serve_forever()
            return 0
        with closing(engine.connect(home)) as db:
            if args.command in {"apply", "run"}:
                queue_inputs(args, db)
                if args.command == "apply":
                    if not (args.url or args.csv or args.json or args.all_eligible):
                        parser.error("Provide a URL, CSV, JSON or --all-eligible")
                    return 0
            elif args.command == "scan":
                import service

                return int(bool(service.scan(db)))
            elif args.command in {"pause", "stop"}:
                engine.mode(db, "PAUSED" if args.command == "pause" else "STOPPED")
                return 0
            elif args.command == "resume":
                api.start_worker(home, db)
                return 0
            elif args.command == "history":
                print(json.dumps(engine.applications(db), indent=2))
                return 0
            elif args.command == "statistics":
                print(json.dumps(api.stats(db), indent=2))
                return 0
            elif args.command == "exceptions":
                print(json.dumps([r for r in engine.applications(db) if r["error"]], indent=2))
                return 0
            elif args.command == "retry":
                engine.retry(db, args.id, args.auto_submit)
                return 0
            elif args.command == "reconcile":
                engine.reconcile(db, args.id, args.confirmed == "yes", args.reference)
                return 0
            elif args.command == "resolve-duplicate":
                engine.resolve_duplicate(
                    db, args.id, args.against, args.reference, args.confirm_distinct
                )
                return 0
            elif args.command == "duplicate-candidates":
                print(json.dumps(engine.duplicate_candidates(db, args.id), indent=2))
                return 0
            elif args.command == "diagnose":
                print(json.dumps(engine.diagnostic(db, args.id), indent=2))
                return 0
            if args.command == "worker":
                if not args.managed:
                    engine.mode(db, "RUNNING")
        if args.command in {"worker", "run"}:
            from worker import run_worker

            if args.command == "worker":
                return asyncio.run(run_worker(home, args.visible, args.once))
            with api.make_server(home, args.port) as server:
                with closing(engine.connect(home)) as db:
                    engine.mode(db, "RUNNING")
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    return asyncio.run(run_worker(home, args.visible, args.once))
                finally:
                    server.shutdown()
                    thread.join()
    except Blocked as error:
        print(json.dumps({"error": error.code}), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"error": type(error).__name__}), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
