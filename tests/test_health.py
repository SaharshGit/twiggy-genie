from fastapi.testclient import TestClient

from twiggy.main import app


def test_health_says_ok():
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
