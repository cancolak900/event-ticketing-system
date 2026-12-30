from fastapi.testclient import TestClient

from app.main import app


def test_health_reports_the_service_name():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"service": "notification", "status": "ok"}
