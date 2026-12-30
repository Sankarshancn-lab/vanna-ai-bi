"""Tests for API dependency readiness."""

import io

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.readiness import check_ollama
from api.schemas import DependencyChecks
from src.vanna_engine import MODEL

client = TestClient(app)


DEPENDENCIES = (
    "database",
    "knowledge_store",
    "ollama",
    "model",
)


def test_all_dependencies_ready(monkeypatch):
    checks = DependencyChecks(
        database=True,
        knowledge_store=True,
        ollama=True,
        model=True,
    )

    monkeypatch.setattr(
        "api.main.get_dependency_checks",
        lambda: checks,
    )

    response = client.get("/api/v1/readiness")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert all(response.json()["checks"].values())


@pytest.mark.parametrize("dependency", DEPENDENCIES)
def test_dependency_unavailable(monkeypatch, dependency):
    values = dict.fromkeys(DEPENDENCIES, True)
    values[dependency] = False

    checks = DependencyChecks(**values)

    monkeypatch.setattr(
        "api.main.get_dependency_checks",
        lambda: checks,
    )

    response = client.get("/api/v1/readiness")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert response.json()["checks"][dependency] is False


def test_ollama_model_available(monkeypatch):
    payload = f'{{"models": [{{"name": "{MODEL}"}}]}}'

    monkeypatch.setattr(
        "api.readiness.urlopen",
        lambda *args, **kwargs: io.BytesIO(payload.encode()),
    )

    assert check_ollama() == (True, True)


def test_ollama_model_missing(monkeypatch):
    monkeypatch.setattr(
        "api.readiness.urlopen",
        lambda *args, **kwargs: io.BytesIO(b'{"models": []}'),
    )

    assert check_ollama() == (True, False)


def test_ollama_unavailable(monkeypatch):
    def unavailable(*args, **kwargs):
        raise TimeoutError("Connection unavailable")

    monkeypatch.setattr(
        "api.readiness.urlopen",
        unavailable,
    )

    assert check_ollama() == (False, False)
