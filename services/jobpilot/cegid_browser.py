"""Guarded Cegid DigitalRecruiters one-click workflow for reviewed postings."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urljoin, urlsplit

from playwright.async_api import Error as PlaywrightError

from lever import CEGID_POSTINGS, Blocked, Document, Posting, Profile, normalize
from lever_browser import Evidence

if TYPE_CHECKING:
    from playwright.async_api import Page, Route

SUCCESS = re.compile(
    r"candidature (?:a bien été|a été|est) (?:envoyée|transmise|enregistrée)"
    r"|merci (?:pour|de) (?:votre|cette) candidature"
    r"|nous avons bien reçu votre candidature",
    re.I,
)
FINAL_PATH = re.compile(r"/fr/candidature/[A-Za-z0-9_-]+/oneClick/finalize")
SECURITY = '[class*="captcha" i], iframe[src*="captcha" i], input[type="password"]'
FIELDS = {
    "candidate_gender",
    "candidate_first_name",
    "candidate_last_name",
    "candidate_email",
    "candidate_phone_number_area",
    "candidate_phone_number",
}
HIDDEN_FIELDS = {"jobAdId", "__RequestVerificationToken", "_csrf", "csrf_token", "csrfToken"}


class CegidBrowser:
    CONFIRMATION_TIMEOUT_MS = 7000

    def __init__(
        self,
        page: Page,
        job: Posting,
        profile: Profile,
        document: Document,
        post_authorized: Callable[[], bool],
        claim_upload: Callable[[], bool],
        upload_authorized: Callable[[], bool],
    ) -> None:
        self.page = page
        self.job = job
        self.profile = profile
        self.document = document
        self.post_authorized = post_authorized
        self.claim_upload = claim_upload
        self.upload_authorized = upload_authorized
        self.origin = urlsplit(job.url)
        self.phase = "read"
        self.action = ""
        self.posted = False
        self.response_status = 0
        self.upload_requests: set[str] = set()
        self.upload_error: str | None = None

    def valid_payload(self, request) -> bool:
        if (
            not request.headers.get("content-type", "")
            .lower()
            .startswith("application/x-www-form-urlencoded")
        ):
            return False
        data = parse_qs(request.post_data or "", keep_blank_values=True)
        return (
            not (set(data) - FIELDS - HIDDEN_FIELDS)
            and all(len(values) == 1 for values in data.values())
            and data.get("jobAdId") == [CEGID_POSTINGS[self.job.ref][1]]
        )

    def same_origin(self, url: str) -> bool:
        parts = urlsplit(url)
        return parts.scheme == self.origin.scheme and parts.netloc == self.origin.netloc

    async def guard(self, route: Route) -> None:
        request = route.request
        parts = urlsplit(request.url)
        static = (
            self.phase == "read"
            and parts.scheme == "https"
            and (
                (
                    parts.netloc == "api.digitalrecruiters.com"
                    and request.resource_type == "stylesheet"
                )
                or (
                    parts.netloc in {"home.textkernel.nl", "sdk.privacy-center.org"}
                    and request.resource_type == "script"
                )
            )
        )
        permitted = request.method == "GET" and self.same_origin(request.url)
        upload = (
            self.phase == "upload"
            and request.method == "POST"
            and self.same_origin(request.url)
            and not parts.query
            and parts.path in {"/server/plupload/upload", "/server/cv/process"}
            and parts.path not in self.upload_requests
        )
        if upload:
            if parts.path == "/server/plupload/upload":
                try:
                    upload = not self.upload_requests and self.claim_upload()
                except Blocked as error:
                    self.upload_error = error.code
                    upload = False
            else:
                upload = "/server/plupload/upload" in self.upload_requests
            upload = upload and self.upload_authorized()
        submit = (
            self.phase == "submit"
            and request.method == "POST"
            and request.url == self.action
            and not self.posted
            and self.post_authorized()
            and self.valid_payload(request)
        )
        if not (permitted or upload or submit or static):
            await route.abort()
            return
        if submit:
            self.posted = True
        if upload:
            self.upload_requests.add(parts.path)
        try:
            headers = dict(request.headers)
            if static:
                for key in ("referer", "authorization", "cookie"):
                    headers.pop(key, None)
            response = await route.fetch(max_redirects=0, timeout=30000, headers=headers)
            if submit:
                self.response_status = response.status
            if 300 <= response.status < 400:
                target = urljoin(request.url, response.headers.get("location", ""))
                destination = urlsplit(target)
                # The upload may redirect to the same job's final form. Never forward a POST body.
                allowed = (
                    self.phase == "upload"
                    and response.status in (301, 302, 303)
                    and self.same_origin(target)
                    and not destination.fragment
                    and bool(FINAL_PATH.fullmatch(destination.path))
                )
                if not allowed:
                    await route.abort()
                    return
            await route.fulfill(response=response)
        except PlaywrightError:
            try:
                await route.abort()
            except PlaywrightError:
                pass

    async def diagnostic(self) -> dict:
        return await self.page.evaluate(
            """() => ({
              form_count: document.forms.length,
              password_present: !!document.querySelector('input[type=password]'),
              captcha_present: !!document.querySelector('[class*=captcha i],iframe[src*=captcha i]'),
              field_count: document.querySelectorAll('input,select,textarea').length
            })"""
        )

    async def security_check(self, frame) -> None:
        if await frame.locator('input[type="password"]').count():
            raise Blocked("AUTH_REQUIRED")
        if await frame.locator(SECURITY).count():
            raise Blocked("CAPTCHA_REQUIRED")

    async def prepare(self) -> None:
        # A failed upload may have reached the employer. Avoid automatic reuploads.
        try:
            await self._prepare()
        except PlaywrightError as error:
            if self.upload_error:
                raise Blocked(self.upload_error) from error
            raise Blocked("PRE_SUBMIT_WORKFLOW_FAILURE") from error

    async def _prepare(self) -> None:
        if self.page.url != self.job.url:
            raise Blocked("UNEXPECTED_REDIRECT")
        await self.security_check(self.page)
        headings = await self.page.locator("h1,h2").all_text_contents()
        if not any(normalize(self.job.title) in normalize(t) for t in headings):
            raise Blocked("JOB_IDENTITY_MISMATCH")
        buttons = self.page.get_by_role("button", name="Postuler", exact=True)
        if not await buttons.count():
            raise Blocked("UNSUPPORTED_FORM")
        await buttons.first.click()
        iframe = self.page.frame_locator('iframe[src*="/fr/consent"]')
        upload = iframe.locator('input[type="file"]')
        await upload.wait_for(timeout=15000)
        frames = [f for f in self.page.frames if "/fr/consent?" in f.url]
        if len(frames) != 1 or not self.same_origin(frames[0].url):
            raise Blocked("UNTRUSTED_DESTINATION")
        if parse_qs(urlsplit(frames[0].url).query).get("jobAdId") != [
            CEGID_POSTINGS[self.job.ref][1]
        ]:
            raise Blocked("JOB_IDENTITY_MISMATCH")
        await self.security_check(frames[0])
        if await upload.count() != 1:
            raise Blocked("UNSUPPORTED_FORM")
        # Clear any preselected optional talent-pool consent before uploading.
        talent = frames[0].locator('input[type="checkbox"][name="acceptTalentPool"]')
        if await talent.count() > 1:
            raise Blocked("UNSUPPORTED_QUESTION")
        if await talent.count():
            if await talent.evaluate("(e) => e.required"):
                raise Blocked("UNSUPPORTED_QUESTION")
            if await talent.is_checked():
                await talent.uncheck()
            if await talent.is_checked():
                raise Blocked("FIELD_VALIDATION_FAILED")
        self.phase = "upload"
        try:
            await upload.set_input_files(
                {"name": "CV.pdf", "mimeType": "application/pdf", "buffer": self.document.read()}
            )
            await self.page.wait_for_url(
                lambda u: bool(FINAL_PATH.fullmatch(urlsplit(str(u)).path)), timeout=30000
            )
        finally:
            self.phase = "read"
        await self.check_form()
        form = self.page.locator("form")
        name_parts = self.profile.fields["name"].rsplit(" ", 1)
        if len(name_parts) != 2 or not all(name_parts):
            raise Blocked("MISSING_INFORMATION")
        first, last = name_parts
        await form.locator('[name="candidate_first_name"]').fill(first)
        await form.locator('[name="candidate_last_name"]').fill(last)
        await form.locator('[name="candidate_email"]').fill(self.profile.fields["email"])
        gender = form.locator('[name="candidate_gender"]')
        if await gender.count():
            if not await gender.locator("option").filter(has_text="Ne se prononce pas").count():
                raise Blocked("UNSUPPORTED_QUESTION")
            await gender.select_option(label="Ne se prononce pas")
        phone = self.profile.fields.get("phone", "")
        if phone:
            if not re.fullmatch(r"\+33\d{9}", phone):
                raise Blocked("MISSING_INFORMATION")
            await form.locator('[name="candidate_phone_number_area"]').select_option(
                label="France (+33)"
            )
            await form.locator('[name="candidate_phone_number"]').fill(phone[3:])
        await self.validate()

    async def check_form(self) -> None:
        current = urlsplit(self.page.url)
        if not self.same_origin(self.page.url) or not FINAL_PATH.fullmatch(current.path):
            raise Blocked("UNTRUSTED_DESTINATION")
        await self.security_check(self.page)
        form = self.page.locator("form")
        if await form.count() != 1 or not await form.is_visible():
            raise Blocked("UNSUPPORTED_FORM")
        action = await form.evaluate("(f) => f.action")
        if (
            not self.same_origin(action)
            or urlsplit(action).path != current.path
            or urlsplit(action).query
            or urlsplit(action).fragment
            or await form.evaluate("(f) => f.method") != "post"
        ):
            raise Blocked("UNTRUSTED_DESTINATION")
        fields = await form.evaluate(
            """f => Array.from(f.elements).filter(e =>
              !['hidden','submit','button'].includes(e.type)).map(e => e.name)"""
        )
        if set(fields) - FIELDS or len(fields) != len(set(fields)):
            raise Blocked("UNSUPPORTED_QUESTION")
        hidden = await form.evaluate(
            """f => Array.from(f.querySelectorAll('input[type=hidden]'))
              .map(e => [e.name, e.value])"""
        )
        names = [name for name, _ in hidden]
        if set(names) - HIDDEN_FIELDS or len(names) != len(set(names)):
            raise Blocked("UNSUPPORTED_QUESTION")
        if [value for name, value in hidden if name == "jobAdId"] != [
            CEGID_POSTINGS[self.job.ref][1]
        ]:
            raise Blocked("JOB_IDENTITY_MISMATCH")
        if await form.evaluate(
            """f => Array.from(f.querySelectorAll('button,input[type=submit]'))
              .some(e => e.name)"""
        ):
            raise Blocked("UNSUPPORTED_QUESTION")
        if not {"candidate_first_name", "candidate_last_name", "candidate_email"} <= set(fields):
            raise Blocked("UNSUPPORTED_FORM")
        if await form.locator("[formaction],[formmethod]").count():
            raise Blocked("UNTRUSTED_DESTINATION")
        button = form.get_by_role("button", name="Valider", exact=True)
        if await button.count() != 1 or not await button.is_visible():
            raise Blocked("UNSUPPORTED_FORM")
        self.action = action

    async def validate(self) -> None:
        await self.check_form()
        form = self.page.locator("form")
        if not await form.evaluate(
            "(f) => f.checkValidity() && !f.querySelector('[aria-invalid=true]')"
        ):
            raise Blocked("FIELD_VALIDATION_FAILED")
        first = await form.locator('[name="candidate_first_name"]').input_value()
        last = await form.locator('[name="candidate_last_name"]').input_value()
        email = await form.locator('[name="candidate_email"]').input_value()
        if (
            normalize(first + " " + last) != normalize(self.profile.fields["name"])
            or email.casefold() != self.profile.fields["email"].casefold()
        ):
            raise Blocked("FIELD_VALIDATION_FAILED")
        if SUCCESS.search(await self.page.locator("body").inner_text()):
            raise Blocked("PREEXISTING_CONFIRMATION")

    async def submit(self, claim: Callable[[], bool]) -> Evidence:
        await self.validate()
        if not claim():
            raise Blocked("EXISTING_CLAIM")
        if not self.post_authorized():
            raise Blocked("WORKER_STOPPED")
        self.phase = "submit"
        try:
            await self.page.get_by_role("button", name="Valider", exact=True).click(timeout=15000)
            await (
                self.page.get_by_text(SUCCESS)
                .filter(visible=True)
                .first.wait_for(state="visible", timeout=self.CONFIRMATION_TIMEOUT_MS)
            )
            marker = SUCCESS.search(await self.page.locator("body").inner_text())
            if (
                marker
                and self.posted
                and self.response_status in (200, 201)
                and self.same_origin(self.page.url)
            ):
                return Evidence(self.job.url, marker.group(0), self.response_status)
            raise Blocked("SUBMITTED_UNCONFIRMED")
        except PlaywrightError as error:
            raise Blocked("SUBMITTED_UNCONFIRMED") from error
        finally:
            self.phase = "done"
