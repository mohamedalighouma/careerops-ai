"""Playwright workflow for Lever-hosted application forms."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urljoin, urlsplit

from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from lever import Blocked, Document, Posting, Profile, normalize

if TYPE_CHECKING:
    from playwright.async_api import Page, Route


@dataclass(frozen=True)
class Evidence:
    url: str
    marker: str
    http_status: int


SUCCESS = (
    "Application submitted!",
    "Thank you for applying.",
    "Your application has been submitted.",
    "We have received your application.",
    "Votre candidature a bien été envoyée.",
    "Nous avons bien reçu votre candidature.",
    "Votre candidature a été enregistrée.",
    "Merci pour votre candidature.",
)
SENSITIVE = re.compile(
    r"disabilit|handicap|medical|health|santé|rqth|gender|gender identity|"
    r"sexual|orientation sexuelle|ethnic|racial|race\b|ethnie|religio|religion|"
    r"pronoun|pronoms|social security|social insurance|cpf\b|national identity",
    re.I,
)
DECLARATION = re.compile(
    r"consent|privacy|confidentialité|data processing|personal data|données personnelles|"
    r"work authori[sz]ation|authori[sz]ed to work|right to work|droit de travailler|"
    r"autorisation de travail|sponsor|visa|"
    r"certif|attest|declare|déclar|terms|conditions",
    re.I,
)
OPTIONAL_CONSENT = re.compile(
    r"marketing|newsletter|talent pool|future opportunit|future roles|"
    r"other opportunities|autres offres|vivier|communications commerciales",
    re.I,
)


# Lever groups custom questions in application-label / application-field pairs.
FIELD_INSPECTION = """form => Array.from(form.querySelectorAll('input,textarea,select'))
  .filter(e => !['hidden','submit','button'].includes(e.type))
  .map(e => {
    const field = e.closest('.application-field');
    const label = field?.parentElement?.querySelector('.application-label');
    const visible = !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
    return {
      name:e.name, type:e.type, tag:e.tagName.toLowerCase(), visible,
      required:e.required || !!e.closest('.required-field') || !!label?.querySelector('.required'),
      prompt:label?.querySelector('.text')?.textContent?.trim() || '',
      label:Array.from(e.labels || []).map(x => x.textContent.trim()).join(' '),
      options:e.tagName === 'SELECT' ? Array.from(e.options).map(o=>o.textContent.trim()) : [],
      checked:e.checked || false,
      populated:e.type === 'file' ? !!e.files?.length : !!e.value
    };
  })"""


class LeverBrowser:
    """One isolated page. The caller supplies the durable claim immediately before click."""

    CONFIRMATION_TIMEOUT_MS = 7000

    def __init__(
        self,
        page: Page,
        job: Posting,
        profile: Profile,
        document: Document,
        post_authorized: Callable[[], bool],
    ) -> None:
        self.page = page
        self.job = job
        self.profile = profile
        self.document = document
        self.post_authorized = post_authorized
        self.armed = False
        self.sealed = False
        self.posted = False
        self.response_status = 0
        self.skipped: set[str] = set()

    @property
    def thanks(self) -> str:
        return self.job.url.removesuffix("/apply") + "/thanks"

    async def guard(self, route: Route) -> None:
        request = route.request
        url = request.url
        parts = urlsplit(url)
        origin = urlsplit(self.job.url)
        is_static = (
            parts.scheme == origin.scheme
            and parts.netloc == origin.netloc
            and not parts.query
            and not parts.fragment
            and parts.path.startswith(("/js/", "/css/", "/images/", "/assets/", "/fonts/"))
            and parts.path.lower().endswith(
                (".js", ".css", ".png", ".svg", ".jpg", ".ico", ".woff", ".woff2")
            )
        )
        permitted = request.method == "GET" and (
            url == self.job.url
            or (is_static and not self.sealed)
            or (self.posted and url == self.thanks)
        )
        if request.method == "POST" and url == self.job.url and self.armed and not self.posted:
            if not self.post_authorized() or not request.headers.get("content-type", "").startswith(
                "multipart/form-data;"
            ):
                await route.abort()
                return
            self.posted = True
            response = await route.fetch(max_redirects=0, timeout=30000)
            self.response_status = response.status
            if 300 <= response.status < 400:
                target = urljoin(url, response.headers.get("location", ""))
                if response.status != 303 or target != self.thanks:
                    await route.abort()
                    return
            await route.fulfill(response=response)
        elif permitted:
            # Do not let a redirect carry the browser outside the verified destination.
            response = await route.fetch(max_redirects=0, timeout=30000)
            if 300 <= response.status < 400:
                await route.abort()
            else:
                await route.fulfill(response=response)
        else:
            await route.abort()

    async def check_page(self) -> None:
        if self.page.url != self.job.url:
            raise Blocked("UNEXPECTED_REDIRECT")
        if await self.page.locator('input[type="password"]').count():
            raise Blocked("AUTH_REQUIRED")
        # Lever's hosted form may require hCaptcha when its submit button is clicked.
        captcha = await self.page.locator('#h-captcha, .h-captcha, iframe[src*="captcha"]').count()
        scripts = await self.page.locator("script:not([src])").all_text_contents()
        if captcha or any("hcaptcha.execute" in s for s in scripts):
            raise Blocked("CAPTCHA_REQUIRED")
        headings = await self.page.locator("h1").all_text_contents()
        if not any(normalize(t) == normalize(self.job.title) for t in headings):
            raise Blocked("JOB_IDENTITY_MISMATCH")
        form = self.page.locator("#application-form")
        if await form.count() != 1 or not await form.is_visible():
            raise Blocked("UNSUPPORTED_FORM")
        valid = await form.evaluate(
            "(f) => f.method === 'post' && f.enctype === 'multipart/form-data' && f.action === location.href"
        )
        if not valid:
            raise Blocked("UNTRUSTED_DESTINATION")
        button = form.locator('#btn-submit[data-qa="btn-submit"]')
        if await button.count() != 1 or not await button.is_visible():
            raise Blocked("UNSUPPORTED_FORM")
        if normalize(await button.inner_text()) not in {
            "submit application",
            "envoyer ma candidature",
        }:
            raise Blocked("UNSUPPORTED_FORM")

    def answer(self, prompt: str, required: bool) -> str | None:
        key = normalize(prompt)
        if not key:
            if required:
                raise Blocked("MISSING_INFORMATION")
            return None
        if SENSITIVE.search(key) or OPTIONAL_CONSENT.search(key):
            if required:
                raise Blocked("UNSUPPORTED_QUESTION")
            return None
        value = self.profile.answer_for(key, self.job)
        if DECLARATION.search(key) and key not in self.profile.declarations:
            value = None
        if not value and required:
            raise Blocked("MISSING_INFORMATION")
        return value

    async def diagnostic(self) -> dict:
        """Return structural counts only, without labels, values, names or HTML."""
        return await self.page.evaluate(
            """() => {
              const fields = [...document.querySelectorAll('#application-form input, #application-form textarea, #application-form select')];
              const kinds = ['text','email','tel','url','file','radio','checkbox','number','textarea','select-one','password'];
              const counts = {};
              for (const e of fields) {
                const kind = kinds.includes(e.type) ? e.type : 'other';
                counts[kind] = (counts[kind] || 0) + 1;
              }
              return {form_count: document.querySelectorAll('#application-form').length,
                password_present: !!document.querySelector('input[type=password]'),
                captcha_present: !!document.querySelector('#h-captcha, .h-captcha, iframe[src*=captcha]'),
                field_counts: counts};
            }"""
        )

    async def prepare(self) -> None:
        # Stop resource requests before putting candidate information in the page.
        self.sealed = True
        await self.check_page()
        form = self.page.locator("#application-form")
        if await self.hidden_consent(form):
            raise Blocked("UNSUPPORTED_QUESTION")
        fields = await form.evaluate(FIELD_INSPECTION)
        groups: dict[str, list[dict]] = {}
        for field in fields:
            if not field["visible"] and field["checked"]:
                raise Blocked("UNSUPPORTED_QUESTION")
            if field["visible"] or field["type"] == "file":
                groups.setdefault(field["name"], []).append(field)
        if not {"name", "email", "resume"} <= groups.keys():
            raise Blocked("UNSUPPORTED_FORM")
        actions: list[tuple[str, str, str | int]] = []
        uploads: list[tuple[str, bytes]] = []

        def skip_optional(name: str, group: list[dict]) -> None:
            # A preselected control would otherwise be included in the native POST.
            self.skipped.add(name)
            for index, field in enumerate(group):
                if field["type"] == "checkbox":
                    if field["checked"]:
                        actions.append((name, "uncheck", index))
                elif field["type"] == "radio":
                    if field["checked"]:
                        raise Blocked("UNSUPPORTED_QUESTION")
                elif field["populated"]:
                    raise Blocked("UNSUPPORTED_QUESTION")

        for name, group in groups.items():
            first = group[0]
            required = any(f["required"] for f in group)
            kind = first["type"]
            if name == "resume" and kind == "file":
                continue
            if kind == "file":
                prompt = normalize(first["prompt"])
                document = self.profile.supporting_documents.get(prompt)
                if document:
                    uploads.append((name, document.read()))
                elif required:
                    raise Blocked("MISSING_DOCUMENT")
                continue
            if name in self.profile.fields and kind in {"text", "email", "tel", "url"}:
                actions.append((name, "fill", self.profile.fields[name]))
                continue
            if name in {"name", "email"}:
                raise Blocked("MISSING_INFORMATION")
            if name.startswith("surveysResponses["):
                if required:
                    raise Blocked("UNSUPPORTED_QUESTION")
                skip_optional(name, group)
                continue
            prompt = first["prompt"] or (first["label"] if kind == "checkbox" else "")
            value = self.answer(prompt, required)
            if value is None:
                skip_optional(name, group)
                continue
            if kind == "radio":
                matches = [
                    i for i, f in enumerate(group) if normalize(f["label"]) == normalize(value)
                ]
                if len(matches) != 1:
                    raise Blocked("ANSWER_OPTION_MISMATCH")
                actions.append((name, "check", matches[0]))
            elif first["tag"] == "select":
                matches = [o for o in first["options"] if normalize(o) == normalize(value)]
                if len(matches) != 1:
                    raise Blocked("ANSWER_OPTION_MISMATCH")
                actions.append((name, "select", matches[0]))
            elif kind in {"text", "textarea", "number", "email", "tel", "url"}:
                actions.append((name, "fill", value))
            elif (
                kind == "checkbox"
                and len(group) == 1
                and normalize(value) in {"yes", "oui", "true"}
                and normalize(prompt) in self.profile.declarations
            ):
                actions.append((name, "check", 0))
            else:
                raise Blocked("UNSUPPORTED_QUESTION")
        # Resolve all mandatory answers before writing candidate information.
        for name, action, value in actions:
            locator = form.locator("[name=" + json.dumps(name) + "]")
            if action == "fill":
                if await locator.count() != 1:
                    raise Blocked("UNSUPPORTED_FORM")
                await locator.fill(str(value))
                if await locator.input_value() != value:
                    raise Blocked("FIELD_VALIDATION_FAILED")
            elif action == "check":
                await locator.nth(int(value)).check()
                if not await locator.nth(int(value)).is_checked():
                    raise Blocked("FIELD_VALIDATION_FAILED")
            elif action == "uncheck":
                await locator.nth(int(value)).uncheck()
                if await locator.nth(int(value)).is_checked():
                    raise Blocked("FIELD_VALIDATION_FAILED")
            elif action == "select":
                await locator.select_option(label=str(value))
                if await locator.locator("option:checked").inner_text() != value:
                    raise Blocked("FIELD_VALIDATION_FAILED")
        document_bytes = self.document.read()
        upload = form.locator('input[type="file"][name="resume"]')
        if await upload.count() != 1:
            raise Blocked("UNSUPPORTED_FORM")
        await upload.set_input_files(
            {"name": "resume.pdf", "mimeType": "application/pdf", "buffer": document_bytes}
        )
        if not await upload.evaluate("(e) => e.files.length === 1 && e.files[0].size > 0"):
            raise Blocked("DOCUMENT_UPLOAD_FAILED")
        for name, data in uploads:
            locator = form.locator("[name=" + json.dumps(name) + "]")
            if await locator.count() != 1:
                raise Blocked("UNSUPPORTED_FORM")
            await locator.set_input_files(
                {"name": "document.pdf", "mimeType": "application/pdf", "buffer": data}
            )
            if not await locator.evaluate("(e) => e.files.length === 1 && e.files[0].size > 0"):
                raise Blocked("DOCUMENT_UPLOAD_FAILED")
        await self.validate()

    async def hidden_consent(self, form) -> bool:
        return await form.evaluate(
            """f => Array.from(f.querySelectorAll('input[type=hidden]')).some(e =>
              /marketing|newsletter|talent.?pool|survey|consent|privacy/i.test(e.name)
              && !['', '0', 'false', 'no'].includes(e.value.trim().toLowerCase()))"""
        )

    async def validate(self) -> None:
        await self.check_page()
        form = self.page.locator("#application-form")
        if await self.hidden_consent(form):
            raise Blocked("UNSUPPORTED_QUESTION")
        for field in await form.evaluate(FIELD_INSPECTION):
            if field["name"] in self.skipped and (
                field["checked"] if field["type"] in {"checkbox", "radio"} else field["populated"]
            ):
                raise Blocked("UNSUPPORTED_QUESTION")
        valid = await form.evaluate(
            """f => f.checkValidity() && !f.querySelector('[aria-invalid="true"]')
            && !f.querySelector('button[formaction],button[formmethod]')"""
        )
        if not valid:
            raise Blocked("FIELD_VALIDATION_FAILED")
        for marker in SUCCESS:
            if await self.page.get_by_text(marker, exact=True).count():
                raise Blocked("PREEXISTING_CONFIRMATION")

    async def submit(self, claim: Callable[[], bool]) -> Evidence:
        await self.validate()
        if not claim():
            raise Blocked("EXISTING_CLAIM")
        if not self.post_authorized():
            raise Blocked("WORKER_STOPPED")
        self.armed = True
        try:
            await self.page.locator('#application-form #btn-submit[data-qa="btn-submit"]').click(
                timeout=15000
            )
            pattern = re.compile("^(?:" + "|".join(re.escape(s) for s in SUCCESS) + ")$")
            confirmation = self.page.get_by_text(pattern).filter(visible=True).first
            try:
                await confirmation.wait_for(state="visible", timeout=self.CONFIRMATION_TIMEOUT_MS)
            except PlaywrightTimeoutError as error:
                raise Blocked("SUBMITTED_UNCONFIRMED") from error
            marker = (await confirmation.inner_text()).strip()
            if (
                marker in SUCCESS
                and self.posted
                and self.response_status in (200, 201, 303)
                and self.page.url in (self.job.url, self.thanks)
            ):
                return Evidence(self.page.url, marker, self.response_status)
            raise Blocked("SUBMITTED_UNCONFIRMED")
        finally:
            self.armed = False
