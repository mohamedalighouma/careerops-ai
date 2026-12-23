"""France-wide rollout. Target names are leads, never submission authority."""

import csv
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class Target:
    target_id: str
    name: str
    segment: str
    wave: int


TARGETS_PATH = Path(__file__).with_name("france_targets.csv")


def targets(path: Path = TARGETS_PATH) -> list[Target]:
    rows: list[Target] = []
    ids: set[str] = set()
    names: set[str] = set()
    with path.open(encoding="utf-8", newline="") as stream:
        for record in csv.DictReader(stream):
            item = Target(**(record | {"wave": int(record["wave"])}))
            name = " ".join(item.name.casefold().split())
            if not name or not item.target_id.strip() or item.wave < 1:
                raise ValueError("Invalid rollout target")
            if item.target_id in ids or name in names:
                raise ValueError("Duplicate rollout target")
            rows.append(item)
            names.add(name)
            ids.add(item.target_id)
    return sorted(rows, key=lambda row: row.wave)


class Outcome(StrEnum):
    BLOCKED = "blocked"
    EXISTING = "existing_claim"
    FAILED = "preflight_error"
    UNKNOWN = "unconfirmed"
    CONFIRMED = "confirmed"


@dataclass(frozen=True)
class Application:
    # Private single-candidate worker. Resolve aliases before enqueueing.
    job_id: UUID
    company_id: UUID
    requisition: str
    direct: bool = False
    france_eligible: bool = False
    match_approved: bool = False
    requirements_met: bool = False
    history_checked: bool = False
    submission_permitted: bool = False

    def eligible(self) -> bool:
        return bool(self.requisition.strip()) and all(
            flag is True
            for flag in (
                self.direct,
                self.france_eligible,
                self.match_approved,
                self.requirements_met,
                self.history_checked,
                self.submission_permitted,
            )
        )


class Ledger(Protocol):
    def claim(self, job: Application) -> bool:
        """Commit a unique claim before any upload. Never expire it on restart."""
        ...

    def finish(self, job: Application, outcome: Outcome) -> None: ...


class Adapter(Protocol):
    def ready(self, job: Application) -> bool:
        """Read only. Verify employer, destination, job, answers and open status."""
        ...

    def send(self, job: Application) -> str | None:
        """Return the matching requisition only after a new verified receipt."""
        ...


def process(job: Application, ledger: Ledger, adapter: Adapter) -> Outcome:
    try:
        if not job.eligible() or adapter.ready(job) is not True:
            return Outcome.BLOCKED
        if not ledger.claim(job):
            return Outcome.EXISTING
    except Exception:
        return Outcome.FAILED

    outcome = Outcome.UNKNOWN
    try:
        if adapter.send(job) == job.requisition:
            outcome = Outcome.CONFIRMED
    except Exception:
        # Never retry after the claim, even when the browser timed out.
        pass
    try:
        ledger.finish(job, outcome)
    except Exception:
        return Outcome.UNKNOWN
    return outcome


def run_batch(
    jobs: Iterable[tuple[Application, Adapter]], ledger: Ledger
) -> Iterator[tuple[UUID, Outcome]]:
    for job, adapter in jobs:
        yield job.job_id, process(job, ledger, adapter)


class LocalGuard:
    """Single-machine crash guard in an existing private directory outside Git.

    Supplement to the CRM. Never remove claims during automatic recovery.
    """

    def __init__(self, directory: Path) -> None:
        self.directory = directory.resolve(strict=True)

    def _path(self, job: Application) -> Path:
        from hashlib import sha256

        digest = sha256(job.requisition.strip().encode()).hexdigest()
        return self.directory / f"{job.company_id.hex}-{digest}"

    def claim(self, job: Application) -> bool:
        try:
            self._path(job).mkdir(mode=0o700)
        except FileExistsError:
            return False
        return True

    def finish(self, job: Application, outcome: Outcome) -> None:
        with (self._path(job) / "result").open("x", encoding="ascii") as stream:
            stream.write(outcome.value)
