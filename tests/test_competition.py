from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import repeat

import pytest

from backend.competition import LIMIT, Scope, Snapshot, compare

NOW = datetime(2026, 12, 16, tzinfo=UTC)
DAY = timedelta(days=1)
SCOPE = Scope(
    "demo",
    "submissions",
    "completed",
    "v1",
    "direct",
    "complete",
    "DevOps",
    "senior",
    "CDI",
    False,
    1,
)


def sample(i: int, count: int | None, scope: Scope = SCOPE) -> Snapshot:
    end = NOW - i * DAY
    return Snapshot(
        scope,
        str(i),
        str(i),
        "original",
        str(i % 5),
        "Montpellier",
        end - DAY,
        end,
        end,
        "fixture",
        count,
        count,
    )


TARGET = sample(0, 10)
ROWS = [sample(i, 5 if i <= 6 else 10 if i <= 10 else 20) for i in range(1, 41)]


@pytest.mark.parametrize(
    "metric",
    ["submissions", "unique_completed", "clicks", "starts", "views", "uncertain"],
)
def test_acceptance_and_isolation(metric):
    scope = replace(SCOPE, metric=metric)
    target = replace(TARGET, scope=scope)
    rows = [replace(r, scope=scope) for r in ROWS]
    (result,) = compare(target, rows + rows + [target], 24, NOW)
    assert result.percentiles == (20, 20)
    assert (result.population, result.employers, result.disclosure) == (40, 5, 1)
    if metric in {"submissions", "unique_completed"}:
        assert (result.competition, result.interest) == ("low", "unknown")
    else:
        assert (result.competition, result.interest) == ("unknown", "low")


@pytest.mark.parametrize(
    "changes",
    [
        {"published": None},
        {"low": None, "high": None},
        {"healthy": False},
        {"measured": NOW - timedelta(minutes=61)},
        {"available": NOW + DAY},
        {"low": -1},
        {"low": True},
        {"scope": replace(SCOPE, coverage="partial")},
    ],
)
def test_unusable(changes):
    assert (
        compare(replace(TARGET, **changes), ROWS, 24, NOW)[-1].competition == "unknown"
    )


def test_reset_late_data_and_zero():
    earlier = replace(TARGET, low=11, high=11, measured=NOW - timedelta(minutes=5))
    assert compare(TARGET, ROWS + [earlier], 24, NOW)[0].competition == "unknown"
    assert (
        compare(TARGET, ROWS + [replace(earlier, available=NOW + DAY)], 24, NOW)[
            0
        ].competition
        == "low"
    )
    assert compare(sample(0, 0), ROWS, 24, NOW)[0].competition == "low"
    assert compare(TARGET, ROWS, 24, NOW + DAY)[0].competition == "unknown"


def test_censored_and_thresholds():
    assert (
        compare(replace(TARGET, high=None), ROWS, 24, NOW)[0].competition == "unknown"
    )
    assert (
        compare(replace(TARGET, low=100, high=None), ROWS, 24, NOW)[0].competition
        == "high"
    )
    for n in (10, 30):
        (result,) = compare(
            TARGET, [sample(i, 0 if i <= n else 30) for i in range(1, 41)], 24, NOW
        )
        assert result.competition == "moderate"


def test_sparse_and_fallback():
    rows = (
        ROWS[:12]
        + [replace(r, area="Occitanie") for r in ROWS[12:]]
        + [sample(41, None)]
    )
    a, b, c = compare(TARGET, rows, 24, NOW)
    assert (a.days, b.days, a.usable, b.competition) == (90, 180, 12, "unknown")
    assert (c.area, c.disclosure, c.competition) == ("Occitanie", 40 / 41, "low")
    assert (
        compare(TARGET, [replace(r, employer="one") for r in ROWS], 24, NOW)[
            -1
        ].competition
        == "unknown"
    )


@pytest.mark.parametrize(
    "change",
    [
        {"seats": 3},
        {"remote": True},
        {"contract": "freelance"},
        {"repost": True},
        {"version": "v2"},
        {"platform": "other"},
    ],
)
def test_separate_scope(change):
    rows = [replace(r, scope=replace(SCOPE, **change)) for r in ROWS]
    assert compare(TARGET, rows, 24, NOW)[-1].population == 0


def test_conflicting_listing_and_bounded_input():
    assert (
        compare(TARGET, ROWS + [replace(ROWS[0], vacancy="alias")], 24, NOW)[0].usable
        == 39
    )
    with pytest.raises(ValueError, match="limit"):
        compare(TARGET, repeat(TARGET, LIMIT + 1), 24, NOW)


@pytest.mark.parametrize("metric", ["submissions", "clicks"])
def test_hidden_counts_can_reverse_band(metric):
    scope = replace(SCOPE, metric=metric)
    rows = [replace(r, scope=scope) for r in ROWS] + [
        sample(i, None, scope) for i in range(41, 51)
    ]
    (result,) = compare(replace(TARGET, scope=scope), rows, 24, NOW)
    assert result.percentiles == (20, 20)
    assert result.sensitivity[0] < 25 < result.sensitivity[1]
    assert result.competition == result.interest == "unknown"
    assert result.reason == "unstable cohort"


def test_dominant_employer_does_not_create_false_low():
    rows = [
        replace(row, employer="large") if i >= 10 else row for i, row in enumerate(ROWS)
    ]
    (result,) = compare(TARGET, rows, 24, NOW)
    assert result.employers == 6
    assert result.percentiles == (20, 20)
    assert result.sensitivity[1] == 80
    assert result.competition == "unknown"
    assert compare(TARGET, reversed(rows), 24, NOW) == [result]


def test_missing_and_employer_stresses_together():
    rows = ROWS + [sample(41, None), sample(42, None)]
    (result,) = compare(TARGET, rows, 24, NOW)
    assert 100 * (8 + 2) / 42 < 25
    assert result.sensitivity[1] >= 25
    assert result.reason == "unstable cohort"


@pytest.mark.parametrize("metric", ["submissions", "clicks"])
@pytest.mark.parametrize("count", [None, 99])
def test_late_history_still_counts_toward_population(metric, count):
    scope = replace(SCOPE, metric=metric)
    target = replace(TARGET, scope=scope)
    rows = [replace(row, scope=scope) for row in ROWS]
    late = [
        replace(row, available=row.measured + timedelta(minutes=1))
        for row in (sample(i, count, scope) for i in range(41, 51))
    ]
    (result,) = compare(target, rows + late, 24, NOW)
    assert (result.population, result.usable, result.disclosure) == (50, 40, 0.8)
    assert result.competition == result.interest == "unknown"
    future = [replace(row, available=NOW + DAY) for row in late]
    assert compare(target, rows + future, 24, NOW) == compare(target, rows, 24, NOW)
    assert compare(
        target, rows + [replace(rows[0], available=NOW)], 24, NOW
    ) == compare(target, rows, 24, NOW)


@pytest.mark.parametrize("metric", ["submissions", "clicks"])
@pytest.mark.parametrize(
    "field", ["area", "published", "episode", "employer", "listing"]
)
def test_late_metadata_cannot_move_counters_between_cohorts(metric, field):
    scope = replace(SCOPE, metric=metric)
    target = replace(TARGET, scope=scope)
    rows = [replace(row, scope=scope) for row in ROWS]
    late = [replace(row, available=row.measured + timedelta(minutes=1)) for row in rows]
    if field == "published":
        other = [
            replace(
                row,
                published=row.published - 200 * DAY,
                measured=row.measured - 200 * DAY,
                available=row.available - 200 * DAY,
            )
            for row in rows
        ]
    else:
        other = [
            replace(
                row,
                **{
                    field: "France"
                    if field == "area"
                    else "other-" + getattr(row, field)
                },
            )
            for row in rows
        ]
    for result in compare(target, other + late, 24, NOW):
        assert (result.population, result.usable) == (40, 0)
        assert result.competition == result.interest == "unknown"


def test_remote_comparison_uses_only_france_remote_history():
    scope = replace(SCOPE, remote=True)
    target = replace(TARGET, scope=scope, area="France")
    local = [replace(row, scope=scope) for row in ROWS]
    national = [
        replace(
            row,
            area="France",
            scope=scope,
            listing="remote" + row.listing,
            vacancy="remote" + row.vacancy,
            low=1,
            high=1,
        )
        for row in ROWS
    ]
    onsite = [replace(row, area="France") for row in ROWS]
    result = compare(target, national + local + onsite, 24, NOW)[-1]
    assert (result.population, result.usable, result.competition) == (40, 40, "high")
    assert (
        compare(replace(target, area="Montpellier"), local, 24, NOW)[-1].competition
        == "unknown"
    )
