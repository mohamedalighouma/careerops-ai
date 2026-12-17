"""Offline aggregate counters only. No acquisition, persistence or prediction."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import chain

LIMIT = 10000
TOLERANCE = timedelta(hours=1)
COMPLETED = {"submissions", "unique_completed"}
INTEREST = {"views", "clicks", "starts", "uncertain"}


@dataclass(frozen=True)
class Scope:
    platform: str
    metric: str
    definition: str
    version: str
    channel: str
    coverage: str
    family: str
    seniority: str
    contract: str
    remote: bool
    seats: int
    repost: bool = False


@dataclass(frozen=True)
class Snapshot:
    scope: Scope
    listing: str
    vacancy: str
    episode: str
    employer: str
    area: str
    published: datetime | None
    measured: datetime
    available: datetime
    provenance: str
    low: int | None
    high: int | None
    healthy: bool = True


@dataclass(frozen=True)
class Result:
    area: str
    days: int
    population: int
    usable: int
    employers: int
    reason: str
    competition: str = "unknown"
    interest: str = "unknown"
    percentiles: tuple[float, float] | None = None
    sensitivity: tuple[float, float] | None = None

    @property
    def disclosure(self) -> float | None:
        return self.usable / self.population if self.population else None


def _valid(row: Snapshot) -> bool:
    scope = row.scope
    return (
        row.healthy is True
        and all(
            isinstance(s, str) and s.strip()
            for s in (
                row.listing,
                row.vacancy,
                row.episode,
                row.employer,
                row.provenance,
                scope.platform,
                scope.definition,
                scope.version,
                scope.channel,
                scope.family,
                scope.seniority,
                scope.coverage,
            )
        )
        and scope.metric in COMPLETED | INTEREST
        and scope.contract in {"CDI", "freelance"}
        and scope.coverage == "complete"
        and type(scope.seats) is int
        and scope.seats > 0
        and type(scope.remote) is bool
        and type(scope.repost) is bool
        and row.area in {"Montpellier", "Occitanie", "France"}
        and row.published is not None
        and row.published <= row.measured <= row.available
        and type(row.low) is int
        and row.low >= 0
        and (row.high is None or type(row.high) is int and row.high >= row.low)
    )


def _counter(rows: list[Snapshot], age: timedelta, cutoff: datetime) -> Snapshot | None:
    # Exclude an ambiguous canonical family instead of choosing the lowest listing.
    # Late values are unusable, but their known identity still matters.
    # A different episode, employer, date or area cannot lend its count.
    if (
        len({(r.listing, r.episode, r.employer, r.published, r.area) for r in rows})
        != 1
    ):
        return None
    rows = [r for r in rows if r.published and r.available <= r.published + age]
    if not rows:
        return None
    rows.sort(key=lambda r: r.measured)
    first = rows[0]
    last = rows[-1]
    if (
        not first.published
        or not first.published + age - TOLERANCE
        <= last.measured
        <= first.published + age
        <= cutoff
    ):
        return None
    floor = 0
    previous = None
    for row in rows:
        if not _valid(row):
            return None
        if (
            previous
            and previous.measured == row.measured
            and (previous.low, previous.high) != (row.low, row.high)
        ):
            return None
        if row.low < floor:
            return None
        floor = row.low
        previous = row
    return last


def _band(rank: float) -> str:
    return "low" if rank < 25 else "high" if rank > 75 else "moderate"


def _ranks(
    target: Snapshot, rows: list[Snapshot], missing: int
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Double the tie weights so all contributions are integers until division."""
    by_employer: dict[str, tuple[int, int, int]] = {}
    lower = upper = 0
    for row in rows:
        lo = (
            0
            if row.high is None
            else int(row.high < target.low) + int(row.high <= target.low)
        )
        hi = (
            2
            if target.high is None
            else int(row.low < target.high) + int(row.low <= target.high)
        )
        lower += lo
        upper += hi
        count, left, right = by_employer.get(row.employer, (0, 0, 0))
        by_employer[row.employer] = (count + 1, left + lo, right + hi)
    n = len(rows)
    observed = (50 * lower / n, 50 * upper / n)
    # Stress both observed and missing-inclusive ranks with and without each
    # employer. Missing rows may all belong to other employers.
    minimum, maximum = observed
    for count, left, right in chain([(0, 0, 0)], by_employer.values()):
        size = n - count + missing
        minimum = min(minimum, 50 * (lower - left) / size)
        maximum = max(maximum, 50 * (upper - right + 2 * missing) / size)
    return observed, (minimum, maximum)


def compare(
    target: Snapshot, history: Iterable[Snapshot], hours: int, as_of: datetime
) -> list[Result]:
    """History includes hidden counters and earlier measurements of the target."""
    if hours not in (24, 72, 168) or as_of.utcoffset() != timedelta(0):
        raise ValueError("Expected UTC checkpoint")
    age = timedelta(hours=hours)
    unknown = [Result(target.area, 0, 0, 0, 0, "invalid or stale counter")]
    if target.scope.remote and target.area != "France":
        return unknown
    if not target.published or target.published.utcoffset() != timedelta(0):
        return unknown
    cutoff = target.published + age
    if not cutoff <= as_of <= cutoff + TOLERANCE:
        return unknown
    groups = defaultdict(list)
    owners = defaultdict(set)
    for i, row in enumerate(chain((target,), history)):
        if i > LIMIT:
            raise ValueError("Snapshot limit exceeded")
        if row.scope != target.scope:
            continue
        if any(
            t.utcoffset() != timedelta(0)
            for t in (row.available, row.measured, row.published)
            if t is not None
        ):
            return unknown
        # Membership is knowable at the target checkpoint. The value must
        # separately have been available at this listing's age checkpoint.
        if row.available > cutoff or row.published is None:
            continue
        owners[row.listing, row.episode].add(row.vacancy)
        groups[row.vacancy].append(row)
    conflicts = {v for ids in owners.values() if len(ids) > 1 for v in ids}
    if target.vacancy in conflicts:
        return unknown
    if (
        not groups.get(target.vacancy)
        or _counter(groups.pop(target.vacancy), age, cutoff) != target
    ):
        return unknown
    scopes = [(target.area, 90), (target.area, 180)]
    if target.area == "Montpellier":
        scopes.append(("Occitanie", 180))
    results = []
    for area, days in scopes:
        population = 0
        usable = []
        for rows in groups.values():
            if not any(
                target.published - timedelta(days=days)
                <= r.published
                < target.published
                and (r.area == area or area == "Occitanie" and r.area == "Montpellier")
                for r in rows
            ):
                continue
            population += 1
            candidate = _counter(rows, age, cutoff)
            if candidate and candidate.vacancy not in conflicts:
                usable.append(candidate)
        n = len(usable)
        employers = len({r.employer for r in usable})
        info = (area, days, population, n, employers)
        if n < 30 or employers < 5:
            results.append(Result(*info, "sparse cohort"))
            continue
        observed, sensitivity = _ranks(target, usable, population - n)
        band = _band(sensitivity[0])
        reason = "matched"
        if band != _band(sensitivity[1]):
            band = "unknown"
            reason = (
                "ambiguous bounds"
                if _band(observed[0]) != _band(observed[1])
                else "unstable cohort"
            )
        completed = target.scope.metric in COMPLETED
        results.append(
            Result(
                *info,
                reason,
                band if completed else "unknown",
                "unknown" if completed else band,
                observed,
                sensitivity,
            )
        )
        break
    return results
