"""SQLite queue, submission fencing and crash recovery for JobPilot."""

from __future__ import annotations

import hashlib
import json
import os
import random
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from uuid import NAMESPACE_URL, uuid4, uuid5

from lever import Blocked, Posting, normalize, parse_url, posting_url, utc_now

HOME = Path(os.environ.get("JOBPILOT_HOME", Path.home() / ".jobpilot"))
LEASE_SECONDS = 90
PRECLAIM = ("CHECKING", "OPENING", "FILLING", "VALIDATING", "READY_TO_SUBMIT")


def connect(home: Path = HOME) -> sqlite3.Connection:
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(home / "jobs.db", timeout=15, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=15000")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
      CREATE TABLE IF NOT EXISTS jobs(
        employer TEXT, ref TEXT, title TEXT, location TEXT, url TEXT,
        active INTEGER, PRIMARY KEY(employer,ref));
      CREATE TABLE IF NOT EXISTS claims(
        employer TEXT, ref TEXT, status TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(employer,ref));
      CREATE TABLE IF NOT EXISTS application_queue(
        id TEXT PRIMARY KEY, employer TEXT NOT NULL, ref TEXT NOT NULL,
        url TEXT NOT NULL, source TEXT NOT NULL, auto_submit INTEGER NOT NULL,
        state TEXT NOT NULL, title TEXT, location TEXT, attempts INTEGER NOT NULL DEFAULT 0,
        next_attempt REAL NOT NULL DEFAULT 0, owner TEXT, error TEXT,
        cv_hash TEXT, evidence TEXT, fingerprint TEXT, created TEXT NOT NULL, updated TEXT NOT NULL,
        UNIQUE(employer,ref));
      CREATE TABLE IF NOT EXISTS application_events(
        seq INTEGER PRIMARY KEY AUTOINCREMENT, application_id TEXT NOT NULL,
        state TEXT NOT NULL, detail TEXT, created TEXT NOT NULL,
        FOREIGN KEY(application_id) REFERENCES application_queue(id));
      CREATE TABLE IF NOT EXISTS request_keys(
        key_hash TEXT PRIMARY KEY, application_id TEXT NOT NULL,
        FOREIGN KEY(application_id) REFERENCES application_queue(id));
      CREATE TABLE IF NOT EXISTS submission_claims(
        employer TEXT NOT NULL, ref TEXT NOT NULL, application_id TEXT NOT NULL UNIQUE,
        owner TEXT NOT NULL, created TEXT NOT NULL, stage TEXT NOT NULL DEFAULT 'SUBMIT', PRIMARY KEY(employer,ref),
        FOREIGN KEY(application_id) REFERENCES application_queue(id));
      CREATE TABLE IF NOT EXISTS submission_claim_history(
        seq INTEGER PRIMARY KEY AUTOINCREMENT, employer TEXT NOT NULL, ref TEXT NOT NULL,
        application_id TEXT NOT NULL, owner TEXT NOT NULL, created TEXT NOT NULL,
        reconciliation TEXT NOT NULL, stage TEXT NOT NULL DEFAULT 'SUBMIT');
      CREATE TABLE IF NOT EXISTS duplicate_resolutions(
        application_id TEXT NOT NULL REFERENCES application_queue(id),
        conflicting_id TEXT NOT NULL REFERENCES application_queue(id), fingerprint TEXT NOT NULL,
        reference TEXT NOT NULL, created TEXT NOT NULL,
        PRIMARY KEY(application_id,conflicting_id,fingerprint));
      CREATE TABLE IF NOT EXISTS worker_control(
        id INTEGER PRIMARY KEY CHECK(id=1), mode TEXT NOT NULL,
        owner TEXT, lease_until REAL NOT NULL DEFAULT 0);
      INSERT OR IGNORE INTO worker_control(id,mode) VALUES(1,'PAUSED');
      CREATE TABLE IF NOT EXISTS employer_pacing(
        employer TEXT PRIMARY KEY, next_request REAL NOT NULL);
      CREATE TABLE IF NOT EXISTS diagnostics(
        application_id TEXT PRIMARY KEY REFERENCES application_queue(id),
        payload TEXT NOT NULL, created TEXT NOT NULL);
    """)
    columns = {row[1] for row in db.execute("PRAGMA table_info(application_queue)")}
    if "fingerprint" not in columns:
        db.execute("ALTER TABLE application_queue ADD COLUMN fingerprint TEXT")
    for table in ("submission_claims", "submission_claim_history"):
        if "stage" not in {row[1] for row in db.execute(f"PRAGMA table_info({table})")}:
            db.execute(f"ALTER TABLE {table} ADD COLUMN stage TEXT NOT NULL DEFAULT 'SUBMIT'")
    db.execute(
        "CREATE INDEX IF NOT EXISTS queue_fingerprint ON application_queue(employer,fingerprint)"
    )
    return db


def fingerprint(job: Posting) -> str:
    # Similar postings are held for reconciliation, never silently merged.
    raw = json.dumps([normalize(job.title), normalize(job.location)], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def record_posting(db: sqlite3.Connection, app_id: str, owner: str, job: Posting) -> None:
    db.execute(
        "UPDATE application_queue SET title=?,location=?,fingerprint=? WHERE id=? AND owner=?",
        (job.title, job.location, fingerprint(job), app_id, owner),
    )


@contextmanager
def transaction(db: sqlite3.Connection) -> Iterator[None]:
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        db.execute("ROLLBACK")
        raise
    else:
        db.execute("COMMIT")


def event(db: sqlite3.Connection, app_id: str, state: str, detail: str | None = None) -> None:
    db.execute(
        "INSERT INTO application_events(application_id,state,detail,created) VALUES(?,?,?,?)",
        (app_id, state, detail, utc_now()),
    )


def enqueue(
    db: sqlite3.Connection,
    url: str,
    auto_submit: bool = False,
    source: str = "cli",
    key: str | None = None,
) -> str:
    with transaction(db):
        return _enqueue(db, url, auto_submit, source, key)


def _enqueue(db, url, auto_submit, source, key) -> str:
    employer, ref = parse_url(url)
    if type(auto_submit) is not bool or source not in {"cli", "api", "careerops-ai", "database"}:
        raise Blocked("INVALID_REQUEST")
    if key is not None and (not isinstance(key, str) or not 1 <= len(key) <= 200):
        raise Blocked("INVALID_REQUEST")
    app_id = str(uuid5(NAMESPACE_URL, posting_url(employer, ref)))
    digest = hashlib.sha256(key.encode()).hexdigest() if key else None
    if digest:
        existing = db.execute(
            "SELECT application_id FROM request_keys WHERE key_hash=?", (digest,)
        ).fetchone()
        if existing and existing[0] != app_id:
            raise Blocked("IDEMPOTENCY_CONFLICT")
    now = utc_now()
    changed = db.execute(
        """INSERT OR IGNORE INTO application_queue
           (id,employer,ref,url,source,auto_submit,state,created,updated)
           VALUES(?,?,?,?,?,?,'QUEUED',?,?)""",
        (app_id, employer, ref, posting_url(employer, ref), source, int(auto_submit), now, now),
    ).rowcount
    if changed:
        event(db, app_id, "QUEUED")
    if digest:
        db.execute("INSERT OR IGNORE INTO request_keys VALUES(?,?)", (digest, app_id))
    return app_id


def enqueue_many(
    db, urls: list[str], auto_submit: bool, source: str, key: str | None = None
) -> list[str]:
    with transaction(db):
        return [
            _enqueue(db, url, auto_submit, source, f"{key}:{index}" if key else None)
            for index, url in enumerate(urls)
        ]


def mode(db: sqlite3.Connection, value: str) -> None:
    if value not in {"RUNNING", "PAUSED", "STOPPED"}:
        raise ValueError("Invalid worker mode")
    db.execute("UPDATE worker_control SET mode=? WHERE id=1", (value,))


def acquire(db: sqlite3.Connection, owner: str, max_attempts: int = 3) -> bool:
    now = time.time()
    with transaction(db):
        changed = db.execute(
            """UPDATE worker_control SET owner=?,lease_until=?
               WHERE id=1 AND mode='RUNNING' AND (owner IS NULL OR lease_until<?)""",
            (owner, now + LEASE_SECONDS, now),
        ).rowcount
        if not changed:
            return False
        # A persisted claim is never made eligible for another click.
        for row in db.execute(
            "SELECT id, state, attempts FROM application_queue WHERE state IN "
            "('CHECKING','OPENING','FILLING','VALIDATING','READY_TO_SUBMIT','SUBMITTING')"
        ).fetchall():
            claimed = db.execute(
                "SELECT stage FROM submission_claims WHERE application_id=?", (row["id"],)
            ).fetchone()
            state = (
                ("UPLOAD_UNCONFIRMED" if claimed["stage"] == "UPLOAD" else "SUBMITTED_UNCONFIRMED")
                if claimed
                else ("QUEUED" if row["attempts"] < max_attempts else "FAILED_PERMANENT")
            )
            db.execute(
                "UPDATE application_queue SET state=?,owner=NULL,error='WORKER_RECOVERY',updated=? WHERE id=?",
                (state, utc_now(), row["id"]),
            )
            event(db, row["id"], state, "WORKER_RECOVERY")
    return True


def heartbeat(db: sqlite3.Connection, owner: str) -> bool:
    return (
        db.execute(
            "UPDATE worker_control SET lease_until=? WHERE id=1 AND owner=? AND lease_until>?",
            (time.time() + LEASE_SECONDS, owner, time.time()),
        ).rowcount
        == 1
    )


def release(db: sqlite3.Connection, owner: str) -> None:
    db.execute(
        "UPDATE worker_control SET owner=NULL,lease_until=0 WHERE id=1 AND owner=?", (owner,)
    )


def active(db: sqlite3.Connection, owner: str) -> bool:
    return bool(
        db.execute(
            "SELECT 1 FROM worker_control WHERE id=1 AND owner=? AND mode='RUNNING' AND lease_until>?",
            (owner, time.time()),
        ).fetchone()
    )


def take(db: sqlite3.Connection, owner: str) -> sqlite3.Row | None:
    with transaction(db):
        if not active(db, owner):
            return None
        row = db.execute(
            """SELECT * FROM application_queue WHERE state='QUEUED' AND next_attempt<=?
               ORDER BY created,id LIMIT 1""",
            (time.time(),),
        ).fetchone()
        if not row:
            return None
        db.execute(
            """UPDATE application_queue SET state='CHECKING',owner=?,attempts=attempts+1,updated=?
               WHERE id=?""",
            (owner, utc_now(), row["id"]),
        )
        event(db, row["id"], "CHECKING")
        return db.execute("SELECT * FROM application_queue WHERE id=?", (row["id"],)).fetchone()


def pace(db: sqlite3.Connection, app_id: str, owner: str, seconds: int) -> bool:
    """Reserve an employer slot or defer this item without consuming an attempt."""
    with transaction(db):
        row = db.execute(
            "SELECT employer FROM application_queue WHERE id=? AND owner=? AND state='CHECKING'",
            (app_id, owner),
        ).fetchone()
        if not row or not active(db, owner):
            raise Blocked("WORKER_STOPPED")
        now = time.time()
        slot = db.execute(
            "SELECT next_request FROM employer_pacing WHERE employer=?", (row[0],)
        ).fetchone()
        if slot and slot[0] > now:
            db.execute(
                "UPDATE application_queue SET state='QUEUED',owner=NULL,attempts=attempts-1,"
                "next_attempt=?,updated=? WHERE id=?",
                (slot[0], utc_now(), app_id),
            )
            event(db, app_id, "QUEUED", "EMPLOYER_RATE_LIMIT")
            return False
        db.execute(
            "INSERT INTO employer_pacing VALUES(?,?) ON CONFLICT(employer) "
            "DO UPDATE SET next_request=excluded.next_request",
            (row[0], now + seconds),
        )
        return True


def transition(db: sqlite3.Connection, app_id: str, owner: str, state: str) -> None:
    if state not in PRECLAIM:
        raise ValueError("Invalid transition")
    with transaction(db):
        if not active(db, owner):
            raise Blocked("WORKER_STOPPED")
        changed = db.execute(
            "UPDATE application_queue SET state=?,updated=? WHERE id=? AND owner=? AND state IN "
            "('CHECKING','OPENING','FILLING','VALIDATING','READY_TO_SUBMIT')",
            (state, utc_now(), app_id, owner),
        ).rowcount
        if changed != 1:
            raise Blocked("WORKER_STOPPED")
        event(db, app_id, state)


def adopt_legacy_claim(db: sqlite3.Connection, row: sqlite3.Row, created: str) -> None:
    """Preserve an uncertain legacy attempt as a durable, reconcilable claim."""
    changed = db.execute(
        "INSERT OR IGNORE INTO submission_claims(employer,ref,application_id,owner,created) VALUES(?,?,?,?,?)",
        (row["employer"], row["ref"], row["id"], "legacy-import", created),
    ).rowcount
    durable = db.execute(
        "SELECT application_id FROM submission_claims WHERE employer=? AND ref=?",
        (row["employer"], row["ref"]),
    ).fetchone()
    if not durable or durable[0] != row["id"]:
        raise Blocked("RECONCILIATION_REQUIRED")
    if changed:
        event(db, row["id"], "LEGACY_CLAIM_IMPORTED")


def check_prior_claim(db: sqlite3.Connection, app_id: str, owner: str) -> None:
    """Check legacy history before opening a browser or uploading a document."""
    code = None
    with transaction(db):
        row = db.execute(
            "SELECT * FROM application_queue WHERE id=? AND owner=? AND state='CHECKING'",
            (app_id, owner),
        ).fetchone()
        if not row or not active(db, owner):
            raise Blocked("WORKER_STOPPED")
        prior = db.execute(
            "SELECT status,created FROM claims WHERE employer=? AND ref=?",
            (row["employer"], row["ref"]),
        ).fetchone()
        if prior and prior["status"] == "confirmed":
            code = "ALREADY_APPLIED"
        elif prior and prior["status"] != "not_submitted":
            adopt_legacy_claim(db, row, prior["created"])
            code = "RECONCILIATION_REQUIRED"
        elif db.execute(
            "SELECT 1 FROM submission_claims WHERE application_id=?", (app_id,)
        ).fetchone():
            code = "RECONCILIATION_REQUIRED"
    if code:
        raise Blocked(code)


def check_similar_claim(db: sqlite3.Connection, row: sqlite3.Row) -> None:
    if (
        row["fingerprint"]
        and db.execute(
            """SELECT 1 FROM submission_claims c JOIN application_queue q ON q.id=c.application_id
           WHERE q.employer=? AND q.fingerprint=? AND q.id<>?
           AND NOT EXISTS (SELECT 1 FROM duplicate_resolutions r WHERE r.application_id=?
               AND r.conflicting_id=q.id AND r.fingerprint=q.fingerprint) LIMIT 1""",
            (row["employer"], row["fingerprint"], row["id"], row["id"]),
        ).fetchone()
    ):
        raise Blocked("POSSIBLE_DUPLICATE")


def check_duplicate(db: sqlite3.Connection, app_id: str, owner: str) -> None:
    with transaction(db):
        row = db.execute(
            "SELECT * FROM application_queue WHERE id=? AND owner=? AND state='CHECKING'",
            (app_id, owner),
        ).fetchone()
        if not row or not active(db, owner):
            raise Blocked("WORKER_STOPPED")
        check_similar_claim(db, row)


def duplicate_candidates(db: sqlite3.Connection, app_id: str) -> list[dict]:
    row = application(db, app_id)
    if not row["fingerprint"]:
        return []
    return [
        dict(candidate)
        for candidate in db.execute(
            """SELECT q.id,q.ref,q.title,q.location, EXISTS(
             SELECT 1 FROM duplicate_resolutions r WHERE r.application_id=?
               AND r.conflicting_id=q.id AND r.fingerprint=q.fingerprint) AS resolved
           FROM application_queue q JOIN submission_claims c ON c.application_id=q.id
           WHERE q.employer=? AND q.fingerprint=? AND q.id<>? ORDER BY q.id""",
            (app_id, row["employer"], row["fingerprint"], app_id),
        )
    ]


def resolve_duplicate(
    db: sqlite3.Connection, app_id: str, conflicting_id: str, reference: str, distinct: bool
) -> None:
    if (
        distinct is not True
        or not isinstance(conflicting_id, str)
        or not isinstance(reference, str)
        or not re_full_reference(reference)
    ):
        raise Blocked("INVALID_REQUEST")
    with transaction(db):
        row = db.execute("SELECT * FROM application_queue WHERE id=?", (app_id,)).fetchone()
        other = db.execute(
            """SELECT q.* FROM application_queue q JOIN submission_claims c ON c.application_id=q.id
               WHERE q.id=?""",
            (conflicting_id,),
        ).fetchone()
        if not row or not other:
            raise Blocked("NOT_FOUND")
        if (
            row["state"] != "POSSIBLE_DUPLICATE"
            or row["owner"] is not None
            or app_id == conflicting_id
            or not row["fingerprint"]
            or row["employer"] != other["employer"]
            or row["fingerprint"] != other["fingerprint"]
            or db.execute(
                "SELECT 1 FROM submission_claims WHERE application_id=?", (app_id,)
            ).fetchone()
        ):
            raise Blocked("INVALID_STATE")
        changed = db.execute(
            "INSERT OR IGNORE INTO duplicate_resolutions VALUES(?,?,?,?,?)",
            (app_id, conflicting_id, row["fingerprint"], reference, utc_now()),
        ).rowcount
        if changed:
            event(db, app_id, "DUPLICATE_RESOLVED", "OPERATOR_CONFIRMED_DISTINCT")


def claim_upload(db: sqlite3.Connection, app_id: str, owner: str, cv_hash: str) -> bool:
    """Persist intent before a document leaves the machine."""
    with transaction(db):
        row = db.execute("SELECT * FROM application_queue WHERE id=?", (app_id,)).fetchone()
        if not row or row["owner"] != owner or row["state"] != "FILLING" or not active(db, owner):
            return False
        if (
            db.execute(
                "SELECT 1 FROM claims WHERE employer=? AND ref=? AND status<>'not_submitted'",
                (row["employer"], row["ref"]),
            ).fetchone()
            or db.execute(
                "SELECT 1 FROM submission_claims WHERE application_id=?", (app_id,)
            ).fetchone()
        ):
            return False
        check_similar_claim(db, row)
        db.execute(
            "INSERT INTO submission_claims(employer,ref,application_id,owner,created,stage) "
            "VALUES(?,?,?,?,?,'UPLOAD')",
            (row["employer"], row["ref"], app_id, owner, utc_now()),
        )
        db.execute(
            "INSERT INTO claims(employer,ref,status) VALUES(?,?,'unconfirmed') "
            "ON CONFLICT(employer,ref) DO UPDATE SET status='unconfirmed'",
            (row["employer"], row["ref"]),
        )
        db.execute(
            "UPDATE application_queue SET cv_hash=?,updated=? WHERE id=?",
            (cv_hash, utc_now(), app_id),
        )
        event(db, app_id, "UPLOAD_CLAIMED")
        return True


def upload_allowed(db: sqlite3.Connection, app_id: str, owner: str) -> bool:
    return active(db, owner) and bool(
        db.execute(
            """SELECT 1 FROM submission_claims c JOIN application_queue q ON q.id=c.application_id
           WHERE c.application_id=? AND c.owner=? AND q.owner=? AND q.state='FILLING' AND c.stage='UPLOAD'""",
            (app_id, owner, owner),
        ).fetchone()
    )


def claim(db: sqlite3.Connection, app_id: str, owner: str, cv_hash: str) -> bool:
    with transaction(db):
        row = db.execute("SELECT * FROM application_queue WHERE id=?", (app_id,)).fetchone()
        if (
            not row
            or row["owner"] != owner
            or row["state"] != "READY_TO_SUBMIT"
            or not active(db, owner)
        ):
            return False
        # Preserve claims created by the original prototype as well.
        existing = db.execute(
            "SELECT status,created FROM claims WHERE employer=? AND ref=?",
            (row["employer"], row["ref"]),
        ).fetchone()
        upload = db.execute(
            "SELECT owner,stage FROM submission_claims WHERE application_id=?", (app_id,)
        ).fetchone()
        own_upload = bool(
            upload
            and upload["owner"] == owner
            and upload["stage"] == "UPLOAD"
            and row["cv_hash"] == cv_hash
            and existing
            and existing["status"] == "unconfirmed"
        )
        if upload and not own_upload:
            return False
        if existing and existing["status"] != "not_submitted" and not own_upload:
            if existing["status"] != "confirmed":
                adopt_legacy_claim(db, row, existing["created"])
            return False
        check_similar_claim(db, row)
        if own_upload:
            db.execute(
                "UPDATE submission_claims SET stage='SUBMIT' WHERE application_id=?", (app_id,)
            )
        else:
            db.execute(
                "INSERT INTO submission_claims(employer,ref,application_id,owner,created) VALUES(?,?,?,?,?)",
                (row["employer"], row["ref"], app_id, owner, utc_now()),
            )
        db.execute(
            "INSERT INTO claims(employer,ref,status) VALUES(?,?,'unconfirmed') "
            "ON CONFLICT(employer,ref) DO UPDATE SET status='unconfirmed'",
            (row["employer"], row["ref"]),
        )
        db.execute(
            "UPDATE application_queue SET state='SUBMITTING',cv_hash=?,updated=? WHERE id=?",
            (cv_hash, utc_now(), app_id),
        )
        event(db, app_id, "SUBMITTING")
        return True


def post_allowed(db: sqlite3.Connection, app_id: str, owner: str) -> bool:
    return active(db, owner) and bool(
        db.execute(
            """SELECT 1 FROM submission_claims c JOIN application_queue q ON q.id=c.application_id
           WHERE c.application_id=? AND c.owner=? AND q.owner=? AND q.state='SUBMITTING' AND c.stage='SUBMIT'""",
            (app_id, owner, owner),
        ).fetchone()
    )


def finish(
    db: sqlite3.Connection,
    app_id: str,
    owner: str,
    state: str,
    error: str | None = None,
    evidence: dict | None = None,
    max_attempts: int = 3,
    max_retry_delay: int = 300,
) -> None:
    with transaction(db):
        row = db.execute("SELECT * FROM application_queue WHERE id=?", (app_id,)).fetchone()
        if not row or row["owner"] != owner:
            return
        claimed = db.execute(
            "SELECT stage FROM submission_claims WHERE application_id=?", (app_id,)
        ).fetchone()
        if claimed and (claimed["stage"] == "UPLOAD" or state != "SUBMITTED_CONFIRMED"):
            state = (
                "UPLOAD_UNCONFIRMED" if claimed["stage"] == "UPLOAD" else "SUBMITTED_UNCONFIRMED"
            )
        if state == "FAILED_RETRYABLE" and not claimed:
            state = "QUEUED" if row["attempts"] < max_attempts else "FAILED_PERMANENT"
        delay = (
            min(max_retry_delay, 2 ** row["attempts"] * random.uniform(15, 25))
            if state == "QUEUED"
            else 0
        )
        if error == "RATE_LIMITED" and not claimed:
            backoff = min(max_retry_delay, 2 ** row["attempts"] * random.uniform(15, 25))
            db.execute(
                "INSERT INTO employer_pacing VALUES(?,?) ON CONFLICT(employer) "
                "DO UPDATE SET next_request=MAX(next_request,excluded.next_request)",
                (row["employer"], time.time() + backoff),
            )
        db.execute(
            """UPDATE application_queue SET state=?,error=?,evidence=?,owner=NULL,
               next_attempt=?,updated=? WHERE id=?""",
            (
                state,
                error,
                json.dumps(evidence) if evidence else None,
                time.time() + delay,
                utc_now(),
                app_id,
            ),
        )
        if claimed:
            status = "confirmed" if state == "SUBMITTED_CONFIRMED" else "unconfirmed"
            db.execute(
                "UPDATE claims SET status=? WHERE employer=? AND ref=?",
                (status, row["employer"], row["ref"]),
            )
        event(db, app_id, state, error)


def retry(db: sqlite3.Connection, app_id: str, auto_submit: bool) -> None:
    if type(auto_submit) is not bool:
        raise Blocked("INVALID_REQUEST")
    with transaction(db):
        row = db.execute("SELECT * FROM application_queue WHERE id=?", (app_id,)).fetchone()
        if not row:
            raise Blocked("NOT_FOUND")
        prior = db.execute(
            "SELECT status FROM claims WHERE employer=? AND ref=?", (row["employer"], row["ref"])
        ).fetchone()
        claim = db.execute(
            "SELECT * FROM submission_claims WHERE application_id=?", (app_id,)
        ).fetchone()
        if prior and prior[0] != "not_submitted":
            raise Blocked("RECONCILIATION_REQUIRED")
        if row["state"] == "RECONCILED_NOT_SUBMITTED" and not claim:
            raise Blocked("RECONCILIATION_REQUIRED")
        if claim:
            if not prior or row["state"] != "RECONCILED_NOT_SUBMITTED":
                raise Blocked("RECONCILIATION_REQUIRED")
            db.execute(
                "INSERT INTO submission_claim_history(employer,ref,application_id,owner,created,reconciliation,stage) "
                "VALUES(?,?,?,?,?,?,?)",
                (
                    claim["employer"],
                    claim["ref"],
                    app_id,
                    claim["owner"],
                    claim["created"],
                    row["evidence"],
                    claim["stage"],
                ),
            )
            db.execute("DELETE FROM submission_claims WHERE application_id=?", (app_id,))
        if row["state"] in PRECLAIM or row["state"] in {
            "QUEUED",
            "SUBMITTING",
            "SUBMITTED_CONFIRMED",
            "SUBMITTED_UNCONFIRMED",
            "UPLOAD_UNCONFIRMED",
            "RECONCILIATION_REQUIRED",
            "RECONCILED_CONFIRMED",
            "ALREADY_APPLIED",
        }:
            raise Blocked("INVALID_STATE")
        db.execute(
            """UPDATE application_queue SET state='QUEUED',auto_submit=?,attempts=0,
               next_attempt=0,error=NULL,owner=NULL,updated=? WHERE id=?""",
            (int(auto_submit), utc_now(), app_id),
        )
        event(db, app_id, "QUEUED", "EXPLICIT_RETRY")


def reconcile(db: sqlite3.Connection, app_id: str, confirmed: bool, reference: str) -> None:
    if (
        type(confirmed) is not bool
        or not isinstance(reference, str)
        or not re_full_reference(reference)
    ):
        raise Blocked("INVALID_REQUEST")
    with transaction(db):
        row = db.execute("SELECT * FROM application_queue WHERE id=?", (app_id,)).fetchone()
        if not row:
            raise Blocked("NOT_FOUND")
        prior = db.execute(
            "SELECT status,created FROM claims WHERE employer=? AND ref=?",
            (row["employer"], row["ref"]),
        ).fetchone()
        durable = db.execute(
            "SELECT 1 FROM submission_claims WHERE application_id=?", (app_id,)
        ).fetchone()
        if not prior:
            raise Blocked("RECONCILIATION_REQUIRED")
        if (
            row["state"] == "RECONCILIATION_REQUIRED"
            and prior
            and prior["status"] not in {"confirmed", "not_submitted"}
        ):
            adopt_legacy_claim(db, row, prior["created"])
        elif row["state"] == "SUBMITTED_UNCONFIRMED" and not durable and prior:
            adopt_legacy_claim(db, row, prior["created"])
        elif row["state"] not in {"SUBMITTED_UNCONFIRMED", "UPLOAD_UNCONFIRMED"} or not durable:
            raise Blocked("INVALID_STATE")
        state = "RECONCILED_CONFIRMED" if confirmed else "RECONCILED_NOT_SUBMITTED"
        evidence = json.dumps({"method": "operator", "reference": reference})
        db.execute(
            "UPDATE application_queue SET state=?,evidence=?,updated=? WHERE id=?",
            (state, evidence, utc_now(), app_id),
        )
        db.execute(
            "UPDATE claims SET status=? WHERE employer=? AND ref=?",
            ("confirmed" if confirmed else "not_submitted", row["employer"], row["ref"]),
        )
        event(db, app_id, state, "OPERATOR_RECONCILIATION")


def re_full_reference(value: str) -> bool:
    # Store only a short opaque reference, never email content or a URL.
    import re

    return bool(re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value))


def application(db: sqlite3.Connection, app_id: str) -> dict:
    row = db.execute("SELECT * FROM application_queue WHERE id=?", (app_id,)).fetchone()
    if not row:
        raise Blocked("NOT_FOUND")
    return dict(row)


def applications(db: sqlite3.Connection) -> list[dict]:
    return [
        dict(row) for row in db.execute("SELECT * FROM application_queue ORDER BY created DESC,id")
    ]


def events(db: sqlite3.Connection, app_id: str) -> list[dict]:
    application(db, app_id)
    return [
        dict(row)
        for row in db.execute(
            "SELECT state,detail,created FROM application_events WHERE application_id=? ORDER BY seq",
            (app_id,),
        )
    ]


def save_diagnostic(
    db: sqlite3.Connection, app_id: str, owner: str, code: str, structure: dict
) -> None:
    # Callers provide only fixed categories and counts, never labels, values or HTML.
    if not db.execute(
        "SELECT 1 FROM application_queue WHERE id=? AND owner=?", (app_id, owner)
    ).fetchone():
        return
    payload = json.dumps({"category": code, "structure": structure})
    db.execute(
        "INSERT INTO diagnostics VALUES(?,?,?) ON CONFLICT(application_id) "
        "DO UPDATE SET payload=excluded.payload,created=excluded.created",
        (app_id, payload, utc_now()),
    )


def diagnostic(db: sqlite3.Connection, app_id: str) -> dict:
    application(db, app_id)
    row = db.execute(
        "SELECT payload,created FROM diagnostics WHERE application_id=?", (app_id,)
    ).fetchone()
    if not row:
        return {"available": False}
    return {"available": True, "created": row["created"], **json.loads(row["payload"])}


def worker_id() -> str:
    return str(uuid4())
