import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def client():
    with TestClient(create_app(Settings(app_env="development"))) as client:
        yield client


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_development_docs(client):
    assert "/openapi.json" in client.get("/docs").text
    schema = client.get("/openapi.json").json()
    assert "200" in schema["paths"]["/api/v1/health"]["get"]["responses"]
    responses = schema["paths"]["/api/v1/ready"]["get"]["responses"]
    assert set(responses) == {"200", "503"}


def test_production_disables_docs(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with TestClient(create_app()) as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert client.get(path).status_code == 404
        assert client.get("/api/v1/health").status_code == 200


def test_api_errors(client):
    missing = client.get("/api/v1/missing")
    assert missing.status_code == 404
    assert missing.json()["code"] == "not_found"
    assert missing.json()["message"]
    assert missing.json()["request_id"]
    invalid = client.post("/api/v1/health")
    assert invalid.status_code == 405
    assert invalid.headers["allow"] == "GET"
    assert invalid.json()["code"] == "method_not_allowed"
    assert invalid.json()["request_id"] != missing.json()["request_id"]
