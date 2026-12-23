"""Optional synchronous Playwright adapter for audited single-page workflows."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit
from uuid import UUID

from france_batch import Application

if TYPE_CHECKING:
    from playwright.sync_api import Page


@dataclass(frozen=True)
class FormRoute:
    company_id: UUID
    requisition: str
    url: str
    action: str
    form: str
    final_label: str
    cv_label: str
    receipt: str


class SingleForm:
    """Use only with trusted routes and a fresh isolated page per opportunity."""

    def __init__(
        self,
        page: "Page",
        route: FormRoute,
        fields: dict[str, str],
        cv: Path,
    ) -> None:
        self.page = page
        self.route = route
        self.fields = fields.copy()
        self.cv = cv

    def ready(self, job: Application) -> bool:
        route = self.route
        origin = urlsplit(route.url)
        action = urlsplit(route.action)
        if (
            origin.scheme != "https"
            or not origin.hostname
            or origin.username is not None
            or action.scheme != "https"
            or action.netloc != origin.netloc
            or job.company_id != route.company_id
            or job.requisition != route.requisition
            or self.page.url != route.url
            or not self.fields
            or not all(value.strip() for value in self.fields.values())
            or not self.cv.is_file()
            or self.page.locator(route.receipt).count()
        ):
            return False
        form = self.page.locator(route.form)
        return (
            form.count() == 1
            and form.is_visible()
            and form.get_attribute("data-requisition-id") == job.requisition
            and form.evaluate("(f) => f.method === 'post' && f.action") == route.action
            and not self.page.locator('iframe, [class*="captcha" i]').count()
        )

    def send(self, job: Application) -> str | None:
        raise RuntimeError("Legacy submission is disabled. Use the fenced JobPilot worker.")
