"""Verified Lever posting metadata and private candidate configuration."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID

from registry import inventory


@dataclass(frozen=True)
class Employer:
    name: str
    tenant: str
    careers: str
    evidence: str


# Only reviewed, checked-in tenant bindings can become submission destinations.
REVIEWED_LEVER_TENANTS = {"FR0052": "scaleway", "FR0080": "swile"}
EMPLOYERS = {
    item["id"]: Employer(item["name"], item["tenant"], item["career_url"], item["evidence"])
    for item in inventory()
    if item["platform"] == "lever"
    and item["level"] >= 3
    and REVIEWED_LEVER_TENANTS.get(item["id"]) == item["tenant"]
}


CEGID_EMPLOYER = "FR0062"
CEGID_REF = "4726431"
CEGID_URL = "https://jobs.cegid.com/fr/annonce/4726431-ingenieur-cloud-sre-fhnb-69009-lyon"
CEGID_POSTINGS = {
    CEGID_REF: (CEGID_URL, "4726431-132966955", "Ingénieur Cloud SRE - F/H/NB"),
    "4613135": (
        "https://jobs.cegid.com/fr/annonce/4613135-ingenieur-cloud-operations-fhnb-69009-lyon",
        "4613135-132966955",
        "Ingénieur Cloud Operations - F/H/NB",
    ),
}


class Blocked(Exception):
    """A stable, non-sensitive failure category suitable for the ledger."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


@dataclass(frozen=True)
class Posting:
    employer: str
    ref: str
    title: str
    location: str
    description: str
    country: str
    commitment: str

    @property
    def url(self) -> str:
        return posting_url(self.employer, self.ref)


def posting_url(employer: str, ref: str) -> str:
    if employer == CEGID_EMPLOYER:
        if ref not in CEGID_POSTINGS:
            raise Blocked("UNSUPPORTED_PLATFORM")
        return CEGID_POSTINGS[ref][0]
    return f"https://jobs.lever.co/{EMPLOYERS[employer].tenant}/{ref}/apply"


def parse_url(value: str) -> tuple[str, str]:
    try:
        for ref, (url, _, _) in CEGID_POSTINGS.items():
            if value == url:
                return CEGID_EMPLOYER, ref
        parts = urlsplit(value)
        if (
            parts.scheme != "https"
            or parts.netloc != "jobs.lever.co"
            or parts.username is not None
            or parts.fragment
        ):
            raise ValueError
        path = parts.path.strip("/").split("/")
        if len(path) not in (2, 3) or (len(path) == 3 and path[2] != "apply"):
            raise ValueError
        tenant, ref = path[:2]
        if str(UUID(ref)) != ref:
            raise ValueError
        employer = next(key for key, item in EMPLOYERS.items() if item.tenant == tenant)
        return employer, ref
    except (ValueError, TypeError, StopIteration, AttributeError) as error:
        raise Blocked("UNSUPPORTED_PLATFORM") from error


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def verify_posting(employer: str, ref: str) -> Posting:
    """Read the fixed public endpoint and require matching canonical URLs."""
    if employer == CEGID_EMPLOYER:
        if ref not in CEGID_POSTINGS:
            raise Blocked("UNSUPPORTED_PLATFORM")
        from cegid_posting import verify_cegid

        return verify_cegid(CEGID_POSTINGS[ref][0], ref)
    if employer not in EMPLOYERS or parse_url(posting_url(employer, ref)) != (employer, ref):
        raise Blocked("UNSUPPORTED_PLATFORM")
    tenant = EMPLOYERS[employer].tenant
    url = f"https://api.lever.co/v0/postings/{tenant}/{ref}?mode=json"
    try:
        with build_opener(NoRedirect()).open(
            Request(url, headers={"Accept": "application/json"}), timeout=20
        ) as response:
            data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise Blocked("INVALID_POSTING")
        item = json.loads(data)
    except HTTPError as error:
        if error.code == 404:
            raise Blocked("JOB_CLOSED") from error
        if error.code == 429:
            raise Blocked("RATE_LIMITED") from error
        raise Blocked("POSTING_UNAVAILABLE") from error
    except (OSError, ValueError, TypeError) as error:
        raise Blocked("POSTING_UNAVAILABLE") from error
    try:
        if (
            item["id"] != ref
            or parse_url(item["hostedUrl"]) != (employer, ref)
            or item["applyUrl"] != posting_url(employer, ref)
        ):
            raise Blocked("INVALID_POSTING")
        categories = item["categories"]
        return Posting(
            employer,
            ref,
            str(item["text"]),
            str(categories.get("location") or ""),
            str(item.get("descriptionPlain") or ""),
            str(item.get("country") or "").upper(),
            str(categories.get("commitment") or ""),
        )
    except (KeyError, TypeError) as error:
        raise Blocked("INVALID_POSTING") from error


ROLE = re.compile(
    r"\b(devops|devsecops|kubernetes|sre|site reliability|platform engineer|"
    r"engineer[, ]+platform|cloud engineer|ingénieur cloud|ingénieur plateforme)\b",
    re.I,
)
EXCLUDE = re.compile(
    r"\b(intern|internship|stage|alternance|apprentice|manager|director|lead)\b", re.I
)
COMMITMENTS = {"permanent", "full-time (long term)", "cdi"}


@dataclass(frozen=True)
class Document:
    path: Path
    sha256: str
    language: str
    tags: tuple[str, ...]
    fallback: bool = False

    def read(self) -> bytes:
        try:
            if self.path.suffix.lower() != ".pdf":
                raise Blocked("INVALID_DOCUMENT")
            with self.path.open("rb") as stream:
                data = stream.read(5_000_001)
            if not data.startswith(b"%PDF-") or len(data) > 5_000_000:
                raise Blocked("INVALID_DOCUMENT")
            if hashlib.sha256(data).hexdigest() != self.sha256:
                raise Blocked("DOCUMENT_HASH_MISMATCH")
            return data
        except OSError as error:
            raise Blocked("MISSING_DOCUMENT") from error

    def validate(self) -> None:
        self.read()


@dataclass(frozen=True)
class Question:
    id: str
    synonyms: tuple[str, ...]
    answer: str
    answer_type: str
    source: str
    employers: tuple[str, ...]


DETAIL_LABELS = {
    "first_name": ("prénom", "votre prénom", "first name", "given name"),
    "last_name": ("nom", "votre nom", "last name", "family name"),
    "address": ("adresse", "adresse postale", "street address", "postal address"),
    "postal_code": ("code postal", "postal code", "zip code"),
    "city": ("ville", "city"),
    "country": ("pays", "country"),
    "availability": ("disponibilité", "availability"),
    "notice_period": ("préavis", "notice period"),
    "salary_expectations": ("prétentions salariales", "salary expectations"),
}


@dataclass(frozen=True)
class Profile:
    fields: dict[str, str]
    answers: dict[str, str]
    declarations: frozenset[str]
    skills: tuple[str, ...]
    documents: tuple[Document, ...]
    previous: frozenset[tuple[str, str]]
    history_reviewed: bool
    authorized: bool
    france_work_authorized: bool = False
    matching_reviewed: bool = False
    minimum_skill_matches: int = 2
    excluded_terms: tuple[str, ...] = ()
    supporting_documents: dict[str, Document] = field(default_factory=dict)
    questions: tuple[Question, ...] = ()
    details: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> Profile:
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            fields = raw.get("fields", {})
            allowed = {
                "name",
                "email",
                "phone",
                "location",
                "org",
                "urls[LinkedIn]",
                "urls[GitHub]",
                "urls[Portfolio]",
                "urls[Other]",
            }
            if not isinstance(fields, dict) or set(fields) - allowed:
                raise ValueError
            if not all(isinstance(v, str) and v.strip() for v in fields.values()):
                raise ValueError
            answers = {normalize(k): v for k, v in raw.get("answers", {}).items()}
            if not all(isinstance(v, str) and v.strip() for v in answers.values()):
                raise ValueError
            skills = raw.get("verified_skills", [])
            excluded = raw.get("excluded_terms", [])
            if (
                not isinstance(skills, list)
                or not all(isinstance(s, str) and len(s.strip()) >= 2 for s in skills)
                or not isinstance(excluded, list)
                or not all(isinstance(s, str) and s.strip() for s in excluded)
            ):
                raise ValueError

            def document(d: dict) -> Document:
                if (
                    not isinstance(d.get("path"), str)
                    or not isinstance(d.get("sha256"), str)
                    or not re.fullmatch(r"[a-fA-F0-9]{64}", d["sha256"])
                    or not isinstance(d.get("tags", []), list)
                    or not all(isinstance(t, str) and t.strip() for t in d.get("tags", []))
                    or d.get("language", "") not in {"", "fr", "en"}
                ):
                    raise ValueError
                return Document(
                    Path(d["path"]).expanduser(),
                    d["sha256"].lower(),
                    d.get("language", ""),
                    tuple(d.get("tags", ())),
                    d.get("fallback") is True,
                )

            documents = tuple(document(d) for d in raw.get("documents", []))
            supporting = {
                normalize(prompt): document(d)
                for prompt, d in raw.get("supporting_documents", {}).items()
            }
            questions = []
            seen = set(answers)
            for item in raw.get("questions", []):
                if not isinstance(item["synonyms"], dict) or any(
                    not isinstance(item["synonyms"].get(lang, []), list) for lang in ("fr", "en")
                ):
                    raise ValueError
                synonyms = tuple(
                    normalize(s) for lang in ("fr", "en") for s in item["synonyms"].get(lang, [])
                )
                if (
                    not synonyms
                    or seen.intersection(synonyms)
                    or item.get("verified") is not True
                    or item.get("confidence") != 1.0
                    or item.get("answer_type") not in {"text", "boolean", "choice"}
                    or not all(
                        isinstance(item.get(k), str) and item[k].strip()
                        for k in ("id", "answer", "source")
                    )
                ):
                    raise ValueError
                employers = tuple(item.get("employers", ()))
                if any(e not in EMPLOYERS and e != CEGID_EMPLOYER for e in employers):
                    raise ValueError
                seen.update(synonyms)
                questions.append(
                    Question(
                        item["id"],
                        synonyms,
                        item["answer"],
                        item["answer_type"],
                        item["source"],
                        employers,
                    )
                )
            details = raw.get("details", {})
            if not isinstance(details, dict):
                raise ValueError
            previous = frozenset(
                (
                    p["employer"],
                    p["ref"]
                    if p["employer"] == CEGID_EMPLOYER and p["ref"] in CEGID_POSTINGS
                    else str(UUID(p["ref"])),
                )
                for p in raw.get("previous", [])
            )
            return cls(
                fields,
                answers,
                frozenset(normalize(x) for x in raw.get("declarations", [])),
                tuple(skills),
                documents,
                previous,
                raw.get("history_reviewed") is True,
                raw.get("auto_submit_authorized") is True,
                raw.get("france_work_authorized") is True,
                raw.get("matching_reviewed") is True,
                raw.get("minimum_skill_matches", 2),
                tuple(excluded),
                supporting,
                tuple(questions),
                details,
            )
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            raise Blocked("INVALID_PROFILE") from error

    def answer_for(self, prompt: str, job: Posting) -> str | None:
        key = normalize(prompt)
        if key in self.answers:
            return self.answers[key]
        for question in self.questions:
            if key in question.synonyms and (
                not question.employers or job.employer in question.employers
            ):
                return question.answer
        for field_name, labels in DETAIL_LABELS.items():
            value = self.details.get(field_name)
            if key in labels and isinstance(value, str) and value.strip():
                return value
        return None

    def check(self, job: Posting, auto_submit: bool) -> None:
        if not auto_submit or not self.authorized:
            raise Blocked("SUBMISSION_NOT_AUTHORIZED")
        if not self.history_reviewed:
            raise Blocked("HISTORY_NOT_REVIEWED")
        if not self.france_work_authorized or not self.matching_reviewed:
            raise Blocked("ELIGIBILITY_NOT_REVIEWED")
        if type(self.minimum_skill_matches) is not int or not 1 <= self.minimum_skill_matches <= 20:
            raise Blocked("INVALID_PROFILE")
        if (job.employer, job.ref) in self.previous:
            raise Blocked("ALREADY_APPLIED")
        if job.country != "FR" or normalize(job.commitment) not in COMMITMENTS:
            raise Blocked("NOT_ELIGIBLE")
        if not ROLE.search(job.title) or EXCLUDE.search(job.title):
            raise Blocked("NOT_ELIGIBLE")
        text = normalize(job.title + " " + job.description)
        if any(
            normalize(term) in text
            for term in self.excluded_terms
            if isinstance(term, str) and term.strip()
        ):
            raise Blocked("NOT_ELIGIBLE")
        skills = {
            normalize(skill) for skill in self.skills if isinstance(skill, str) and skill.strip()
        }
        matches = sum(
            bool(re.search(r"(?<!\w)" + re.escape(skill) + r"(?!\w)", text)) for skill in skills
        )
        if matches < self.minimum_skill_matches:
            raise Blocked("NO_VERIFIED_SKILL_MATCH")
        if not self.fields.get("name") or not self.fields.get("email"):
            raise Blocked("MISSING_INFORMATION")

    def document(self, job: Posting) -> Document:
        text = normalize(job.title + " " + job.description)
        fr = sum(
            bool(re.search(r"\b" + word + r"\b", text))
            for word in ("vous", "nous", "votre", "pour", "avec", "les")
        )
        en = sum(
            bool(re.search(r"\b" + word + r"\b", text))
            for word in ("you", "our", "your", "with", "the", "and")
        )
        language = None if max(fr, en) < 3 or fr == en else ("fr" if fr > en else "en")
        candidates = [d for d in self.documents if language and d.language == language]
        if not candidates:
            candidates = [d for d in self.documents if d.fallback]
        if not candidates:
            raise Blocked("UNKNOWN_JOB_LANGUAGE" if not language else "MISSING_DOCUMENT")
        chosen = max(candidates, key=lambda d: sum(normalize(t) in text for t in d.tags if t))
        chosen.validate()
        return chosen


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
