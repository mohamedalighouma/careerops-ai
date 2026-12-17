"""Offline comparisons over authorized, canonical employer observations."""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from statistics import median, quantiles

from backend.pay import EuroTerm


@dataclass(frozen=True)
class Market:
    role: str
    experience: str
    responsibility: str
    contract: str
    remote: bool


@dataclass(frozen=True)
class Listing:
    vacancy: str
    employer: str
    market: Market
    observed: datetime
    occitanie: bool
    distance_km: float
    term: EuroTerm | None
    active: bool = True


@dataclass(frozen=True)
class Estimate:
    median_low: float
    median_high: float
    midpoint_quartiles: tuple[float, ...]
    employer_median: float


@dataclass(frozen=True)
class Cohort:
    area: str
    since: datetime
    as_of: datetime
    total: int
    disclosed: int
    open_bounds: int
    usable: int
    employers: int
    largest_share: float
    sources: tuple[str, ...]
    estimate: Estimate | None
    examples: tuple[str, ...] = ()

    @property
    def disclosure(self) -> float | None:
        return self.disclosed / self.total if self.total else None


def latest_unambiguous(rows: list[Listing], as_of: datetime) -> list[Listing]:
    latest: dict[str, list[Listing]] = {}
    for row in rows:
        if row.observed > as_of or not row.vacancy.strip():
            continue
        group = latest.get(row.vacancy)
        if not group or group[0].observed < row.observed:
            latest[row.vacancy] = [row]
        elif group[0].observed == row.observed:
            group.append(row)
    result = []
    for group in latest.values():
        first = group[0]
        if not first.active or not first.employer.strip():
            continue

        # Ignore channel-specific provenance only when comparing simultaneous adverts.
        def comparable(row: Listing) -> Listing:
            if row.term is None:
                return row
            return replace(row, term=replace(row.term, source="", span=(0, 0)))

        if len({comparable(r) for r in group}) == 1:
            result.append(min(group, key=lambda r: r.term.source if r.term else ""))
    return result


def compare(rows: list[Listing], market: Market, as_of: datetime) -> list[Cohort]:
    """Return each attempted scope. Amounts in cents. No implicit pay conversions."""
    if as_of.utcoffset() != timedelta(0) or market.contract not in {"CDI", "supplier"}:
        raise ValueError("Expected UTC and CDI or supplier")
    candidates = [
        r for r in latest_unambiguous(rows, as_of) if r.market == market and r.occitanie
    ]
    reports = []
    for days, local in [(90, True), (180, True), (180, False)]:
        since = as_of - timedelta(days=days)
        sample = [
            r
            for r in candidates
            if r.observed >= since and (not local or 0 <= r.distance_km <= 30)
        ]
        disclosed = opened = 0
        lows = []
        highs = []
        sources = []
        examples = []
        employers: dict[str, list[float]] = defaultdict(list)
        for r in sample:
            t = r.term
            if (
                not t
                or t.observed != r.observed
                or not t.source.strip()
                or not t.version.strip()
            ):
                continue
            if market.contract == "CDI":
                if t.kind != "salary":
                    continue
                disclosed += 1
                if t.period != "year" or t.basis != "gross" or not t.fixed:
                    continue
            else:
                if t.kind != "supplier_rate":
                    continue
                disclosed += 1
                if t.period != "day" or t.basis != "ht" or t.recipient != "supplier":
                    continue
            low, high = t.lower_cents, t.upper_cents
            if low is None or high is None:
                opened += 1
                continue
            if not 0 < low <= high:
                continue
            lows.append(low)
            highs.append(high)
            sources.append(t.source)
            if len(examples) < 5:
                examples.append(r.vacancy)
            employers[r.employer].append((low + high) / 2)
        estimate = None
        if len(lows) >= 20 and len(employers) >= 5:
            mids = [v for values in employers.values() for v in values]
            estimate = Estimate(
                median(lows),
                median(highs),
                tuple(quantiles(mids, method="inclusive")),
                median(median(v) for v in employers.values()),
            )
        reports.append(
            Cohort(
                "Montpellier +30 km" if local else "Occitanie",
                since,
                as_of,
                len(sample),
                disclosed,
                opened,
                len(lows),
                len(employers),
                max(map(len, employers.values()), default=0) / len(lows) if lows else 0,
                tuple(sorted(sources)),
                estimate,
                tuple(examples),
            )
        )
        if estimate:
            break
    return reports
