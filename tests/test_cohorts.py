from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from backend.cohorts import Listing, Market, compare
from backend.pay import extract_euros

NOW = datetime(2026, 1, 1, tzinfo=UTC)
CDI = Market("DevOps", "senior", "IC", "CDI", False)
SUPPLIER = replace(CDI, contract="supplier")


def advert(
    i: int,
    clause: str = "50–60 k€ brut annuel fixe",
    age: int = 0,
    market: Market = CDI,
) -> Listing:
    when = NOW - timedelta(days=age)
    term = extract_euros(clause, "v1", f"https://example.org/{i}", when)[0]
    return Listing(str(i), str(i % 5), market, when, True, 30, term)


def test_counts_disclosure_and_distribution():
    rows = [advert(i) for i in range(20)]
    rows.extend(
        [
            advert(20, "from 50 k€ gross per year fixed"),
            replace(advert(21), term=None),
            advert(22, "4000 € net mensuel"),
        ]
    )
    (report,) = compare(rows + rows, CDI, NOW)
    assert (report.total, report.disclosure, report.open_bounds) == (23, 22 / 23, 1)
    assert (report.usable, report.employers, report.largest_share) == (20, 5, 0.2)
    assert len(report.sources) == 20
    assert report.estimate and report.estimate.midpoint_quartiles == (5500000,) * 3
    assert report.estimate.employer_median == 5500000


def test_revisions_and_reposts_do_not_resurrect_stale_pay():
    old = [advert(i, age=1) for i in range(20)]
    other = advert(0)
    assert other.term
    copies = [other, replace(other, term=replace(other.term, source="other"))]
    updates = [
        replace(advert(1), active=False),
        advert(2),
        advert(2, "70 k€ brut annuel fixe"),
        advert(3, age=-1),
        replace(advert(4), market=SUPPLIER),
    ]
    for rows in [old + copies + updates, list(reversed(old + copies + updates))]:
        report = compare(rows, CDI, NOW)[-1]
        assert report.usable == 17 and report.estimate is None
        assert "other" not in report.sources


def test_separate_supplier_fallback():
    rows = [advert(i, "supplier rate 500 € HT/day", 180, SUPPLIER) for i in range(20)]
    rows[0] = replace(rows[0], distance_km=31)
    rows.extend(
        [
            advert(21, "client budget 800 € HT/day", 0, SUPPLIER),
            advert(22),
            replace(
                advert(23, "supplier rate 800 € HT/day", 0, SUPPLIER), occitanie=False
            ),
        ]
    )
    reports = compare(rows, SUPPLIER, NOW)
    assert [r.usable for r in reports] == [0, 19, 20]
    assert reports[-1].area == "Occitanie"
    assert reports[-1].estimate and reports[-1].estimate.median_high == 50000


def test_employer_gate_and_bad_query():
    rows = [replace(advert(i), employer="one") for i in range(25)]
    assert all(r.estimate is None for r in compare(rows, CDI, NOW))
    with pytest.raises(ValueError):
        compare(rows, CDI, NOW.replace(tzinfo=None))


def test_employer_balancing_in_extended_local_window():
    rows = [replace(advert(i, age=91), employer="major") for i in range(16)]
    rows += [advert(i, "70 k€ brut annuel fixe") for i in range(16, 20)]
    narrow, wider = compare(rows, CDI, NOW)
    assert narrow.usable == 4 and narrow.estimate is None
    assert wider.largest_share == 0.8
    assert wider.estimate and wider.estimate.employer_median == 7000000
    assert wider.estimate.midpoint_quartiles[1] == 5500000


def test_examples_match_vacancies_even_when_sources_repeat():
    included = advert(1)
    outside = replace(included, vacancy="outside", occitanie=False)
    report = compare([outside, included], CDI, NOW)[-1]
    assert report.examples == ("1",)
