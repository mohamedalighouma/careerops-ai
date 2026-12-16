from unittest.mock import Mock
from uuid import uuid4

import pytest

from backend.collection.worker import Pressure, dispatch_fixtures, run_batch


def test_worker_rejects_nonfixtures_before_database_access() -> None:
    engine = Mock()
    with pytest.raises(PermissionError):
        run_batch(engine, {}, slots=1)
    with pytest.raises(TypeError):
        run_batch(engine, {uuid4(): object()}, slots=1, enable_fixtures=True)
    for slots in (0, 101, True):
        with pytest.raises(ValueError):
            run_batch(engine, {uuid4(): object()}, slots=slots, enable_fixtures=True)
    engine.begin.assert_not_called()


def test_dispatch_limits_before_claiming() -> None:
    engine = Mock()
    fixtures = {uuid4(): Mock()}
    limits = Pressure(10, 20, 0)

    def run(n: int, reading: Pressure, enabled: bool = True):
        return dispatch_fixtures(
            engine,
            fixtures,
            concurrency=n,
            measure=lambda: reading,
            limits=limits,
            enable_fixtures=enabled,
        )

    with pytest.raises(PermissionError):
        run(1, limits, False)
    for n in (0, -1, True, 9):
        with pytest.raises(ValueError):
            run(n, limits)
    for reading in (Pressure(11, 0, 0), Pressure(0, 21, 0), Pressure(0, 0, 1)):
        report = run(2, reading)
        assert (
            report.stopped == "pressure" and not report.outcomes and report.waves == 0
        )
    with pytest.raises(ValueError):
        Pressure(-1, 0, 0)
    with pytest.raises(TypeError):
        run(1, limits)
    engine.begin.assert_not_called()
