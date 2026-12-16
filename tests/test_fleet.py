from threading import Barrier, Lock
from unittest.mock import Mock
from uuid import UUID

import httpx2 as http
import pytest

from backend.collection import worker

LIMIT = worker.Pressure(100, 10, 1)
OK = worker.Pressure(1, 0, 0)


def fleet():
    return {
        kind: {UUID(int=2 * i + n): http.MockTransport(Mock()) for n in (1, 2)}
        for i, kind in enumerate(tuple(worker.PAGE_LIMITS)[:3])
    }


def run(boards, slots=2):
    return worker.dispatch_fleet(
        Mock(), boards, limits=LIMIT, concurrency=slots, enable_fixtures=True
    )


def test_validate_entire_fleet_before_work(monkeypatch):
    measure = Mock()
    monkeypatch.setattr(worker, "measure_pressure", measure)
    boards = fleet()
    with pytest.raises(PermissionError):
        worker.dispatch_fleet(Mock(), boards, limits=LIMIT, concurrency=2)
    for n in (True, 0, 6):
        with pytest.raises(ValueError):
            run(boards, n)
    boards["ashby"][UUID(int=6)] = boards["lever"][UUID(int=1)]
    with pytest.raises(ValueError):
        run(boards)
    measure.assert_not_called()


def test_db_pressure_prevents_even_prepared_claims(monkeypatch):
    monkeypatch.setattr(
        worker, "measure_pressure", Mock(side_effect=[OK, worker.Pressure(101, 0, 0)])
    )
    claim = Mock()
    monkeypatch.setattr(worker, "run_batch", claim)
    assert [r.stopped for r in run(fleet()).values()] == ["pressure"] * 3
    claim.assert_not_called()


def test_round_robin_bounded_overlap(monkeypatch):
    gate = Barrier(2, timeout=5)
    lock = Lock()
    calls = []

    def batch(engine, boards, *, provider, slots, enable_fixtures):
        assert slots == 1 and enable_fixtures
        with lock:
            calls.append(provider)
        gate.wait()
        return {next(iter(boards)): "succeeded"}

    monkeypatch.setattr(worker, "measure_pressure", Mock(return_value=OK))
    monkeypatch.setattr(worker, "run_batch", batch)
    reports = run(fleet())
    assert all(r.waves == 2 and r.stopped == "drained" for r in reports.values())
    assert [set(calls[i : i + 2]) for i in range(0, 6, 2)] == [
        {"lever", "greenhouse"},
        {"ashby", "lever"},
        {"greenhouse", "ashby"},
    ]


def test_local_pressure_and_rejection_leave_sibling_running(monkeypatch):
    def measure(engine, *, provider):
        return worker.Pressure(1, 11, 0) if provider == "lever" else OK

    def batch(engine, boards, *, provider, **kwargs):
        return {next(iter(boards)): "rejected" if provider == "ashby" else "succeeded"}

    monkeypatch.setattr(worker, "measure_pressure", measure)
    monkeypatch.setattr(worker, "run_batch", batch)
    reports = run(fleet(), 1)
    assert reports["lever"].stopped == "pressure"
    assert reports["ashby"].stopped == "reservation_rejected"
    assert reports["greenhouse"].waves == 2


def test_unknown_commit_stops_next_wave_without_losing_sibling(monkeypatch):
    calls = []

    def batch(engine, boards, *, provider, **kwargs):
        calls.append(provider)
        if provider == "ashby":
            raise RuntimeError("private transport detail")
        return {next(iter(boards)): "succeeded"}

    monkeypatch.setattr(worker, "measure_pressure", Mock(return_value=OK))
    monkeypatch.setattr(worker, "run_batch", batch)
    with pytest.raises(worker.FleetInterrupted) as caught:
        run(fleet())
    reports = caught.value.reports
    assert "private" not in repr(caught.value)
    assert len(calls) == 4
    assert reports["ashby"].stopped == "outcome_unknown"
    assert reports["lever"].waves == 2 and reports["lever"].stopped == "drained"
    assert (
        reports["greenhouse"].waves == 1
        and reports["greenhouse"].stopped == "interrupted"
    )


def test_pressure_failure_preserves_previous_wave(monkeypatch):
    import sqlalchemy as sa

    monkeypatch.setattr(
        worker,
        "measure_pressure",
        Mock(side_effect=[OK, sa.exc.TimeoutError("private")]),
    )
    claim = Mock(return_value={UUID(int=1): "succeeded"})
    monkeypatch.setattr(worker, "run_batch", claim)
    with pytest.raises(worker.FleetInterrupted) as caught:
        run(fleet(), 1)
    assert claim.call_count == 1
    assert caught.value.reports["lever"].outcomes == {UUID(int=1): "succeeded"}
    assert caught.value.reports["greenhouse"].stopped == "pressure_unavailable"
    assert caught.value.reports["ashby"].stopped == "interrupted"
    assert caught.value.__suppress_context__
