"""Verify real HTTP audit outcomes, access restrictions and private metadata."""

import json
import sqlite3
import uuid

from fastapi.testclient import TestClient

from api import audit
from api.audit import AuditStore
from api.main import app

BASE = "/api/v1/auth"
HEADERS = {"Origin": "http://testserver", "X-MetricLoom-Request": "1"}
PASSWORD = "fixture-admin-password-123"


def test_audit_records_http_outcomes_without_secrets(auth_store):
    with TestClient(app, headers=HEADERS) as guest:
        bad = guest.post(
            BASE + "/login",
            json={"username": "secret-attempted-user", "password": "private-bad-pass"},
        )
        assert bad.status_code == 401
        assert bad.headers["x-content-type-options"] == "nosniff"
        assert bad.headers["x-request-id"]
        assert guest.get(BASE + "/audit").status_code == 401

    with TestClient(app, headers=HEADERS) as admin:
        result = admin.post(
            BASE + "/login", json={"username": "owner", "password": PASSWORD}
        )
        assert result.status_code == 200
        actor = result.json()["user"]["id"]
        admin.headers["X-CSRF-Token"] = result.json()["csrf_token"]
        key = admin.cookies.get(auth_store.settings.cookie_name)
        invite = admin.post(
            BASE + "/invitations",
            json={
                "username": "secret-new-user",
                "display_name": "Secret new user",
                "work_email": "secret@example.org",
                "role": "viewer",
            },
        )
        assert invite.status_code == 201, invite.text
        response = admin.get(BASE + "/audit", params={"limit": 100})
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        records = response.json()["items"]
        assert any(
            row["event"] == "auth.login"
            and row["status"] == 401
            and row["actor_id"] is None
            and row["request_id"] == bad.headers["x-request-id"]
            for row in records
        )
        assert any(
            row["event"] == "auth.login"
            and row["status"] == 200
            and row["actor_id"] == actor
            for row in records
        )
        assert any(
            row["event"] == "admin.invite_create" and row["actor_id"] == actor
            for row in records
        )
        assert any(
            row["event"] == "admin.audit_read" and row["outcome"] == "denied"
            for row in records
        )
        for secret in (
            "private-bad-pass",
            "secret-attempted-user",
            PASSWORD,
            "secret@example.org",
            "secret-new-user",
            invite.json()["invite_code"],
            key,
            result.json()["csrf_token"],
        ):
            assert secret not in response.text
        path = AuditStore(auth_store.path).path
        with sqlite3.connect(path) as conn:
            raw = json.dumps(conn.execute("SELECT * FROM audit_events").fetchall())
        assert invite.json()["invite_code"] not in raw
        assert PASSWORD not in raw


def test_pagination_filter_and_role_restriction(auth_store, authenticated_client):
    client = authenticated_client
    user = client.post(
        BASE + "/users",
        json={
            "username": "auditviewer",
            "display_name": "Audit viewer",
            "role": "viewer",
            "password": "fixture-temporary-password",
        },
    )
    assert user.status_code == 201
    with TestClient(app, headers=HEADERS) as viewer:
        login = viewer.post(
            BASE + "/login",
            json={"username": "auditviewer", "password": "fixture-temporary-password"},
        )
        assert login.status_code == 200
        viewer.headers["X-CSRF-Token"] = login.json()["csrf_token"]
        assert (
            viewer.post(
                BASE + "/password",
                json={
                    "current_password": "fixture-temporary-password",
                    "new_password": "fixture-updated-password",
                },
            ).status_code
            == 204
        )
        assert (
            viewer.post(
                BASE + "/login",
                json={
                    "username": "auditviewer",
                    "password": "fixture-updated-password",
                },
            ).status_code
            == 200
        )
        assert viewer.get(BASE + "/audit").status_code == 403
        assert (
            viewer.post(
                "/api/v1/analyst/query", json={"question": "private business question"}
            ).status_code
            == 403
        )
    for value in (0, 101):
        assert client.get(BASE + "/audit", params={"limit": value}).status_code == 422
    assert client.get(BASE + "/audit", params={"event": "unknown"}).status_code == 422
    first = client.get(BASE + "/audit", params={"limit": 2}).json()
    second = client.get(
        BASE + "/audit", params={"limit": 2, "before": first["next_before"]}
    ).json()
    assert min(r["id"] for r in first["items"]) > max(r["id"] for r in second["items"])
    filtered = client.get(BASE + "/audit", params={"event": "analyst.query"}).json()[
        "items"
    ]
    assert len(filtered) == 1 and filtered[0]["outcome"] == "denied"
    assert filtered[0]["actor_id"] == user.json()["id"]
    assert "private business question" not in json.dumps(filtered)


def test_caps_retention_and_unknown_metadata(auth_store, monkeypatch):
    store = AuditStore(auth_store.path)
    monkeypatch.setattr(audit, "MAX_EVENTS", 3)
    for _ in range(5):
        store.record("auth.login", str(uuid.uuid4()), "raw-secret", 429, 25)
    page = store.read(100)
    assert len(page["items"]) == 3
    assert all(r["actor_id"] is None for r in page["items"])
    assert all(r["outcome"] == "throttled" for r in page["items"])
    with sqlite3.connect(store.path) as conn:
        conn.execute("UPDATE audit_events SET occurred_at=0")
    assert store.read(100)["items"] == []
    store.record("auth.login", str(uuid.uuid4()), None, 202, 0)
    assert store.read(100)["items"][0]["outcome"] == "pending"
    with sqlite3.connect(store.path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0] == 1


def test_failed_journal_does_not_fabricate_or_mask_http_outcome(
    auth_store, monkeypatch, caplog
):
    def failed(*_args, **_kwargs):
        raise sqlite3.OperationalError("private storage detail")

    monkeypatch.setattr(AuditStore, "record", failed)
    with TestClient(app, headers=HEADERS) as client:
        response = client.post(
            BASE + "/login", json={"username": "owner", "password": PASSWORD}
        )
        assert response.status_code == 200
        assert client.get(BASE + "/me").status_code == 200
    assert "Audit persistence unavailable" in caplog.text
    assert "private storage detail" not in caplog.text
    assert PASSWORD not in caplog.text


def test_unknown_existing_database_refused(auth_store):
    store = AuditStore(auth_store.path)
    with sqlite3.connect(store.path) as conn:
        conn.execute("CREATE TABLE unrelated (value TEXT)")
        conn.execute("INSERT INTO unrelated VALUES ('preserve')")
    with TestClient(app, headers=HEADERS) as client:
        assert (
            client.post(
                BASE + "/login", json={"username": "owner", "password": PASSWORD}
            ).status_code
            == 200
        )
        assert client.get(BASE + "/audit").status_code == 503
    with sqlite3.connect(store.path) as conn:
        assert conn.execute("SELECT value FROM unrelated").fetchone()[0] == "preserve"
