"""Tests for the application API foundation."""

from fastapi.testclient import TestClient

from api.main import app
from config.settings import APP_NAME, APP_VERSION

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "application": APP_NAME,
        "version": APP_VERSION,
    }


def test_openapi_schema() -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]


def test_unknown_endpoint() -> None:
    response = client.get("/api/v1/unknown")

    assert response.status_code == 404
