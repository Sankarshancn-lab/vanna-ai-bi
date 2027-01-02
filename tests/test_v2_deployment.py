"""V2 release regressions for private imported datasets and deployment gates."""
from contextlib import closing
import sqlite3
import uuid

import pytest
from fastapi.testclient import TestClient

from api import dataset_library as library, deploy_local, release_check
from api.audit import AuditStore
from api.auth.settings import AuthSettings
from api.main import app


def test_fresh_identity_snapshot_preserves_dataset_and_report_binding(
    authenticated_client, auth_store, business_dataframe, tmp_path
):
    entry = library.create_dataset(
        auth_store.path, "Retail snapshot",
        business_dataframe.to_csv(index=False).encode(), "utf-8-sig"
    )
    report = authenticated_client.post("/api/v1/reports", json={
        "name": "Retail report",
        "definition": {"kind": "overview", "query": {"dataset_id": entry.id}},
    })
    assert report.status_code == 201, report.text
    path = library.safe_path(library.library_root(auth_store.path), entry.id)
    original_bytes = path.read_bytes()
    # Unpublished and unrelated files must never appear in the snapshot.
    (path.parent / ".partial.pending").write_bytes(b"not published")
    (path.parent / "unrelated.sqlite3").write_bytes(b"not a dataset")
    target = tmp_path / "deploy" / "identity"
    target.mkdir(parents=True)
    deploy_local._snapshot_identity(auth_store.settings, target)
    copied = target / "auth.sqlite3"
    copied_path = library.safe_path(library.library_root(copied), entry.id)
    assert [e.id for e in library.catalog(copied)] == ["superstore", entry.id]
    assert library.read_entry(copied_path) == entry
    assert sorted(p.name for p in copied_path.parent.iterdir()) == [path.name]
    assert path.read_bytes() == original_bytes
    with closing(library.read_database(copied_path)) as connection:
        assert connection.execute("SELECT SUM(sales) FROM order_items").fetchone()[0] == 600
        assert connection.execute("PRAGMA query_only").fetchone()[0] == 1
        assert connection.execute("PRAGMA trusted_schema").fetchone()[0] == 0
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("DELETE FROM order_items")

    # Exercise the copied identity and corresponding report store through real login.
    from api.auth.routes import get_auth_store
    from api.auth.store import AuthStore
    previous = app.dependency_overrides[get_auth_store]
    store = AuthStore(AuthSettings(copied, frozenset({"http://testserver"})))
    app.dependency_overrides[get_auth_store] = lambda: store
    try:
        with TestClient(app, headers={"Origin": "http://testserver"}) as deployed:
            assert deployed.get("/api/v1/reports").status_code == 401
            response = deployed.post("/api/v1/auth/login",
                headers={"X-MetricLoom-Request": "1"},
                json={"username": "owner", "password": "fixture-admin-password-123"})
            assert response.status_code == 200, response.text
            saved = deployed.get("/api/v1/reports").json()
            assert any(item["definition"]["query"]["dataset_id"] == entry.id for item in saved)
            dashboard = deployed.get("/api/v1/analytics/overview", params={"dataset_id": entry.id})
            assert dashboard.status_code == 200, dashboard.text
            assert dashboard.json()["kpis"]["revenue"] == 600
    finally:
        app.dependency_overrides[get_auth_store] = previous


def test_bad_snapshot_metadata_fails_closed(auth_store, business_dataframe, tmp_path):
    entry = library.create_dataset(
        auth_store.path, "Invalid snapshot",
        business_dataframe.to_csv(index=False).encode(), "utf-8-sig"
    )
    path = library.safe_path(library.library_root(auth_store.path), entry.id)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("UPDATE dataset_metadata SET rows=999")
    original = path.read_bytes()
    target = tmp_path / "staging"
    target.mkdir()
    with pytest.raises(ValueError, match="metadata or quality"):
        deploy_local._snapshot_dataset_library(auth_store.path, target / "auth.sqlite3")
    assert path.read_bytes() == original


def test_new_regression_routes_protected_and_predictive_denial_audited(auth_store):
    with TestClient(app) as guest:
        for path in (
            "/api/v1/analytics/explorer", "/api/v1/analytics/dataset",
            "/api/v1/analytics/datasets",
            "/api/v1/analytics/datasets/" + str(uuid.uuid4()),
            "/api/v1/analytics/predictive",
        ):
            response = guest.get(path)
            assert response.status_code == 401
            assert response.headers["cache-control"] == "no-store"
            assert response.headers["x-content-type-options"] == "nosniff"
        records = AuditStore(auth_store.path).read(100)["items"]
        assert any(
            item["event"] == "analytics.predictive" and item["status"] == 401
            for item in records
        )


def test_deployment_gates_check_all_routes_and_headers(monkeypatch):
    from api.deployment_app import SPA_ROUTES
    from io import BytesIO
    from email.message import Message

    visited = []
    class Response(BytesIO):
        status = 200
        def __init__(self, path):
            super().__init__(b'<script src="/assets/bundle.js"></script>')
            self.headers = Message()
            self.headers["Content-Type"] = "text/html"
            self.headers["Cache-Control"] = "no-cache"
            self.headers["X-Content-Type-Options"] = "nosniff"
            if path != "/predictive":
                self.headers["X-Frame-Options"] = "DENY"

    class Opener:
        def open(self, req, timeout):
            path = req.full_url.removeprefix(deploy_local.URL)
            visited.append(path)
            return Response(path)

    monkeypatch.setattr(release_check, "smoke_checks", lambda base: [("api", True)])
    monkeypatch.setattr(deploy_local, "build_opener", lambda *args: Opener())
    assert deploy_local._check() == 1
    assert visited == list(SPA_ROUTES)
    assert "/predictive" in visited
