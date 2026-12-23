"""One-time interactive editing of the private candidate profile."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

from lever import Blocked, Profile


def configure(home: Path) -> None:
    path = home / "profile.json"
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    fields = raw.setdefault("fields", {})
    print("Press Enter to keep an existing value or skip an optional value.")
    for key in (
        "name",
        "email",
        "phone",
        "location",
        "org",
        "urls[LinkedIn]",
        "urls[GitHub]",
        "urls[Portfolio]",
    ):
        value = input(f"{key} [{'set' if fields.get(key) else 'empty'}] ").strip()
        if value:
            fields[key] = value
    print("Enter a verified PDF path to add a CV, or press Enter to finish.")
    while value := input("CV path ").strip():
        document = Path(value.strip('"')).expanduser().resolve(strict=True)
        if document.suffix.lower() != ".pdf" or document.stat().st_size > 5_000_000:
            raise Blocked("INVALID_DOCUMENT")
        data = document.read_bytes()
        if not data.startswith(b"%PDF-"):
            raise Blocked("INVALID_DOCUMENT")
        language = input("Language [fr/en] ").strip().lower()
        if language not in {"fr", "en"}:
            raise Blocked("INVALID_DOCUMENT")
        fallback = input("Verified general-purpose fallback? [yes/no] ").strip() == "yes"
        raw.setdefault("documents", []).append(
            {
                "path": str(document),
                "sha256": hashlib.sha256(data).hexdigest(),
                "language": language,
                "tags": [],
                "fallback": fallback,
            }
        )
    skills = input("Verified skills, comma-separated [Enter keeps current] ").strip()
    if skills:
        raw["verified_skills"] = [s.strip() for s in skills.split(",") if s.strip()]
    for key, prompt in (
        ("history_reviewed", "Have you checked previous applications?"),
        ("france_work_authorized", "Are you authorized to work in France?"),
        ("matching_reviewed", "Have you reviewed the role, contract and skill matching policy?"),
        ("auto_submit_authorized", "Do you authorize automatic submissions for eligible jobs?"),
    ):
        value = input(f"{prompt} [yes/no/Enter to keep] ").strip().lower()
        if value not in {"", "yes", "no"}:
            raise Blocked("INVALID_REQUEST")
        if value:
            raw[key] = value == "yes"
    fd, temporary = tempfile.mkstemp(prefix="profile-", suffix=".tmp", dir=home)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(raw, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        Profile.load(Path(temporary))
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    print("Private profile saved. Edit profile.json for history, documents and screening answers.")
