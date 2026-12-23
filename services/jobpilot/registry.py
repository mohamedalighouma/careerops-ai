"""Read the checked-in employer inventory. URLs supplied to the API never edit it."""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLATFORM_TARGETS = (
    "Lever",
    "Greenhouse",
    "SmartRecruiters",
    "Teamtailor",
    "Ashby",
    "Workable",
    "Recruitee",
    "Personio",
    "Workday",
    "SAP SuccessFactors",
    "Oracle Recruiting Cloud",
    "Taleo",
    "iCIMS",
    "Talentsoft",
    "Cegid HR",
    "Cornerstone",
    "BambooHR",
    "Jobvite",
    "DigitalRecruiters",
    "Flatchr",
    "Welcome to the Jungle",
    "Breezy HR",
    "JazzHR",
    "Pinpoint",
    "Jobylon",
    "Softgarden",
    "CareerPlug",
    "Join",
    "Zoho Recruit",
    "Custom HTML",
)


def inventory() -> list[dict]:
    with (ROOT / "france_targets.csv").open(encoding="utf-8-sig", newline="") as stream:
        targets = {row["target_id"]: row["name"] for row in csv.DictReader(stream)}
    records = []
    for path in sorted((ROOT / "employers").glob("*.json")):
        row = json.loads(path.read_text(encoding="utf-8"))
        if path.stem != row["id"] or targets.get(row["id"]) != row["name"]:
            raise ValueError(f"Invalid employer configuration {path.name}")
        if type(row["level"]) is not int or not 0 <= row["level"] <= 6:
            raise ValueError(f"Invalid integration level {path.name}")
        records.append(row)
    if {row["id"] for row in records} != set(targets):
        raise ValueError("Employer inventory differs from france_targets.csv")
    return records


def coverage() -> dict:
    from lever import CEGID_EMPLOYER, EMPLOYERS

    platforms = []
    for name in PLATFORM_TARGETS:
        level = {
            "Lever": 5,
            "DigitalRecruiters": 5,
            "Greenhouse": 3,
            "SmartRecruiters": 2,
            "Ashby": 3,
        }.get(name)
        platforms.append(
            {
                "name": name,
                "level": level,
                "synthetic_browser": "passed"
                if name in {"Lever", "DigitalRecruiters"}
                else "not_tested",
                "last_successful_test": "2026-12-23"
                if name in {"Lever", "DigitalRecruiters"}
                else None,
                "live_submission": "unverified",
                "limitations": ["single-page forms", "CAPTCHA and authentication are skipped"]
                if name == "Lever"
                else (
                    ["reviewed Cegid postings only", "unknown fields and CAPTCHA are skipped"]
                    if name == "DigitalRecruiters"
                    else ["adapter not implemented"]
                ),
            }
        )
    rows = []
    for item in inventory():
        lever = item["id"] in EMPLOYERS
        cegid = (
            item["id"] == CEGID_EMPLOYER
            and item["platform"] == "digitalrecruiters"
            and item["level"] >= 5
        )
        supported = lever or cegid
        rows.append(
            item
            | {
                "platform_detection": "implemented"
                if supported
                else ("observed" if item["platform"] else "unavailable"),
                "application_url_extraction": "implemented"
                if supported
                else ("observed" if item["form_url"] else "unavailable"),
                "form_inspection": "implemented"
                if supported
                else ("observed" if item["level"] >= 3 else "unavailable"),
                "personal_information": "shared_adapter" if supported else "unavailable",
                "document_upload": "pdf_shared_adapter" if supported else "unavailable",
                "screening_questions": "exact_answers_shared_adapter" if lever else "unavailable",
                "multi_step": "reviewed_workflow" if cegid else "unsupported",
                "authentication": "unsupported",
                "final_submission": "shared_adapter" if supported else "unavailable",
                "confirmation": "shared_adapter" if supported else "unavailable",
                "synthetic_browser": "shared_fixture_passed" if supported else "not_tested",
                "live_submission": "unverified",
                "last_successful_application": None,
            }
        )
    return {"platforms": platforms, "employers": rows}
