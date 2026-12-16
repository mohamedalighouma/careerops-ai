"""Completeness checks for synthetic ATS JSON pages."""

import re

import httpx2 as http

from backend.collection import IncompleteScan


def fixture_json(response: http.Response) -> object:
    """Only complete JSON pages under the fixture pagination contract."""
    # Fixtures use plain JSON. Decoded bytes cannot verify an encoded wire size.
    size = len(response.content)
    declared = response.headers.get("content-length")
    if (
        size > 2_000_000
        or response.headers.get("content-encoding", "identity").strip().lower()
        != "identity"
        or (
            declared is not None
            and (
                "transfer-encoding" in response.headers
                or not re.fullmatch(r"[0-9]+", declared)
                or (declared.lstrip("0") or "0") != str(size)
            )
        )
        or response.headers.get("content-type", "").split(";")[0].strip().lower()
        != "application/json"
        or any(
            header in response.headers
            for header in (
                "link",
                "content-range",
                "x-next-page",
                "x-next-cursor",
                "x-has-more",
                "x-total-pages",
            )
        )
    ):
        raise IncompleteScan("invalid_response")
    return response.json(object_pairs_hook=_unique, parse_constant=_reject_constant)


def _reject_constant(_: str) -> None:
    raise ValueError("Invalid JSON constant")


def _unique(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field")
    return result
