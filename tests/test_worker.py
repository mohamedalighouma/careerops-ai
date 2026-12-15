from unittest.mock import Mock
from uuid import uuid4

import pytest

from backend.collection.worker import run_batch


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
