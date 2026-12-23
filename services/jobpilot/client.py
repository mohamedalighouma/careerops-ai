"""Dependency-free loopback client for optional CareerOps integration."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class JobPilotClient:
    def __init__(self, token_file: Path, port: int = 8765, timeout: int = 15) -> None:
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Invalid loopback port")
        self.base = f"http://127.0.0.1:{port}"
        self.token_file = token_file
        self.timeout = timeout
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def _request(self, path: str, data: dict | None = None, key: str | None = None):
        token = self.token_file.read_text(encoding="ascii").strip()
        headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
        if key:
            headers["Idempotency-Key"] = key
        request = Request(
            self.base + path,
            headers=headers,
            data=json.dumps(data).encode() if data is not None else None,
        )
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                body = response.read(2_000_001)
                if len(body) > 2_000_000:
                    raise RuntimeError("JobPilot response too large")
                return json.loads(body)
        except (HTTPError, URLError, ValueError) as error:
            raise RuntimeError("JobPilot request failed") from error

    def enqueue(self, job_url: str, *, auto_submit: bool = False, key: str | None = None) -> dict:
        return self._request(
            "/v1/applications",
            {
                "job_url": job_url,
                "auto_submit": auto_submit,
                "source": "careerops-ai",
            },
            key,
        )

    def bulk(self, urls: list[str], *, auto_submit: bool = False, key: str | None = None) -> list:
        return self._request(
            "/v1/applications/bulk",
            {
                "jobs": [{"job_url": url} for url in urls],
                "auto_submit": auto_submit,
                "source": "careerops-ai",
            },
            key,
        )

    def status(self, application_id: str) -> dict:
        return self._request("/v1/applications/" + str(UUID(application_id)))

    def events(self, application_id: str) -> list:
        return self._request("/v1/applications/" + str(UUID(application_id)) + "/events")
