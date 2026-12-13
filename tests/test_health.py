from fastapi.testclient import TestClient

from backend.main import app


def test_health() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_is_read_only() -> None:
    with TestClient(app) as client:
        assert client.post("/health").status_code == 405
