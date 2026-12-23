"""Persistent, single-browser JobPilot worker."""

from __future__ import annotations

import asyncio
from contextlib import closing, suppress
from dataclasses import asdict
from functools import partial
from pathlib import Path

import engine
from cegid_browser import CegidBrowser
from lever import CEGID_EMPLOYER, Blocked, Profile, verify_posting
from lever_browser import LeverBrowser
from settings import Settings


async def run_worker(home: Path, visible: bool = False, once: bool = False) -> int:
    from playwright.async_api import async_playwright

    owner = engine.worker_id()
    settings = Settings.load(home)
    with closing(engine.connect(home)) as db:
        if not engine.acquire(db, owner, settings.max_attempts):
            return 1

        async def renew() -> None:
            while True:
                await asyncio.sleep(15)
                if not engine.heartbeat(db, owner):
                    return

        heartbeat = asyncio.create_task(renew())
        try:
            async with async_playwright() as pw:
                browser = None
                try:
                    while True:
                        control = db.execute(
                            "SELECT mode FROM worker_control WHERE id=1"
                        ).fetchone()[0]
                        if control == "STOPPED":
                            return 0
                        if not engine.active(db, owner):
                            if not engine.heartbeat(db, owner):
                                return 1
                            await asyncio.sleep(1)
                            continue
                        row = engine.take(db, owner)
                        if row is None:
                            if once:
                                return 0
                            await asyncio.sleep(2)
                            continue
                        app_id = row["id"]
                        context = None
                        adapter = None
                        try:
                            engine.check_prior_claim(db, app_id, owner)
                            if not engine.pace(
                                db, app_id, owner, settings.min_seconds_between_applications
                            ):
                                continue
                            posting = await asyncio.to_thread(
                                verify_posting, row["employer"], row["ref"]
                            )
                            engine.record_posting(db, app_id, owner, posting)
                            engine.check_duplicate(db, app_id, owner)
                            profile = Profile.load(home / "profile.json")
                            profile.check(posting, bool(row["auto_submit"]))
                            document = profile.document(posting)
                            engine.transition(db, app_id, owner, "OPENING")
                            if browser is None or not browser.is_connected():
                                browser = await pw.chromium.launch(headless=not visible)
                            context = await browser.new_context(
                                service_workers="block", accept_downloads=False
                            )
                            page = await context.new_page()
                            browser_args = (
                                page,
                                posting,
                                profile,
                                document,
                                partial(engine.post_allowed, db, app_id, owner),
                            )
                            if posting.employer == CEGID_EMPLOYER:
                                adapter = CegidBrowser(
                                    *browser_args,
                                    partial(
                                        engine.claim_upload, db, app_id, owner, document.sha256
                                    ),
                                    partial(engine.upload_allowed, db, app_id, owner),
                                )
                            else:
                                adapter = LeverBrowser(*browser_args)
                            await context.route("**/*", adapter.guard)
                            response = await page.goto(
                                posting.url,
                                wait_until="networkidle"
                                if posting.employer == CEGID_EMPLOYER
                                else "domcontentloaded",
                                timeout=45000,
                            )
                            if response and response.status == 429:
                                raise Blocked("RATE_LIMITED")
                            if response is None or response.status != 200:
                                raise Blocked("POSTING_UNAVAILABLE")
                            engine.transition(db, app_id, owner, "FILLING")
                            await adapter.prepare()
                            engine.transition(db, app_id, owner, "VALIDATING")
                            await adapter.validate()
                            engine.transition(db, app_id, owner, "READY_TO_SUBMIT")
                            evidence = await adapter.submit(
                                partial(engine.claim, db, app_id, owner, document.sha256)
                            )
                            engine.finish(
                                db, app_id, owner, "SUBMITTED_CONFIRMED", evidence=asdict(evidence)
                            )
                        except Blocked as error:
                            code = error.code
                            if adapter and code in {
                                "UNSUPPORTED_FORM",
                                "UNSUPPORTED_QUESTION",
                                "MISSING_INFORMATION",
                                "CAPTCHA_REQUIRED",
                                "AUTH_REQUIRED",
                                "FIELD_VALIDATION_FAILED",
                                "UNTRUSTED_DESTINATION",
                                "JOB_IDENTITY_MISMATCH",
                            }:
                                with suppress(Exception):
                                    structure = await asyncio.wait_for(
                                        adapter.diagnostic(), timeout=3
                                    )
                                    engine.save_diagnostic(db, app_id, owner, code, structure)
                            state = (
                                "FAILED_RETRYABLE"
                                if code in {"POSTING_UNAVAILABLE", "WORKER_STOPPED", "RATE_LIMITED"}
                                else code
                            )
                            if code == "EXISTING_CLAIM":
                                state = "ALREADY_APPLIED"
                            engine.finish(
                                db,
                                app_id,
                                owner,
                                state,
                                code,
                                max_attempts=settings.max_attempts,
                                max_retry_delay=settings.max_retry_delay_seconds,
                            )
                        except Exception as error:
                            # Never store exception messages, HTML, paths or candidate data.
                            engine.finish(
                                db,
                                app_id,
                                owner,
                                "FAILED_RETRYABLE",
                                type(error).__name__,
                                max_attempts=settings.max_attempts,
                                max_retry_delay=settings.max_retry_delay_seconds,
                            )
                        finally:
                            if context is not None:
                                with suppress(Exception):
                                    await context.close()
                finally:
                    if browser is not None:
                        with suppress(Exception):
                            await browser.close()
        finally:
            heartbeat.cancel()
            with suppress(asyncio.CancelledError):
                await heartbeat
            engine.release(db, owner)
