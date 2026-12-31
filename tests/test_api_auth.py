"""Real identity store and API authorization tests; no model or business data."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from api.auth.security import AuthError, token_digest, verify_password
from api.auth.settings import AuthSettings, load_settings
from api.auth.store import AuthStore
from api.main import app

BASE = "/api/v1/auth"
OVERVIEW = "/api/v1/analytics/overview?start_date=2017-02-01&end_date=2017-01-01"
QUERY = "/api/v1/analyst/query"
ADMIN_PASS = "fixture-admin-password-123"
TEMP_PASS = "fixture-temporary-password-123"
NEW_PASS = "fixture-new-password-456"
ORIGIN = {"Origin": "http://testserver"}
LOGIN_HEADERS = {**ORIGIN, "X-MetricLoom-Request": "1"}


def login(client, username="owner", password=ADMIN_PASS):
    result = client.post(
        BASE + "/login",
        headers=LOGIN_HEADERS,
        json={"username": username, "password": password},
    )
    if result.status_code == 200:
        client.headers["X-CSRF-Token"] = result.json()["csrf_token"]
        client.headers.update(ORIGIN)
    return result


def create(client, username, role):
    result = client.post(
        BASE + "/users",
        json={
            "username": username,
            "display_name": username.title(),
            "role": role,
            "password": TEMP_PASS,
        },
    )
    assert result.status_code == 201, result.text
    return result.json()


def changed_user(admin, client, username, role):
    user = create(admin, username, role)
    assert login(client, username, TEMP_PASS).status_code == 200
    result = client.post(
        BASE + "/password",
        json={
            "current_password": TEMP_PASS,
            "new_password": NEW_PASS,
        },
    )
    assert result.status_code == 204, result.text
    assert client.get(BASE + "/me").status_code == 401
    assert login(client, username, NEW_PASS).status_code == 200
    return user


def test_anonymous_denied_and_health_public(auth_store):
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        for path in (BASE + "/me", BASE + "/users", OVERVIEW):
            r = client.get(path)
            assert r.status_code == 401
            assert r.headers["Cache-Control"] == "no-store"
        assert client.post(QUERY, json={"question": "Show revenue"}).status_code == 401


def test_cookie_hash_and_private_response(auth_store):
    with TestClient(app) as client:
        result = login(client, "OWNER")
        assert result.status_code == 200
        cookie = result.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie
        assert "domain=" not in cookie and "path=/" in cookie
        assert result.headers["cache-control"] == "no-store"
        raw = client.cookies.get(auth_store.settings.cookie_name)
        assert raw not in result.text and ADMIN_PASS not in result.text
        with auth_store.connection() as conn:
            encoded = conn.execute("SELECT password_hash FROM users").fetchone()[0]
            digest = conn.execute("SELECT token_hash FROM sessions").fetchone()[0]
        assert encoded.startswith("pbkdf2_sha256$600000$")
        assert verify_password(ADMIN_PASS, encoded)
        assert (
            ADMIN_PASS not in encoded and digest == token_digest(raw) and raw != digest
        )
        assert client.get(BASE + "/me").json()["user"]["role"] == "admin"


def test_origin_headers_and_csrf(authenticated_client):
    client = authenticated_client
    for headers in ({"Origin": "https://evil.example"}, {"X-CSRF-Token": "bad"}):
        r = client.post(BASE + "/logout", headers=headers)
        assert r.status_code == 403
    assert (
        client.get(BASE + "/me", headers={"Host": "untrusted.example"}).status_code
        == 403
    )
    with TestClient(app) as other:
        body = {"username": "owner", "password": ADMIN_PASS}
        assert other.post(BASE + "/login", json=body).status_code == 403
        assert other.post(BASE + "/login", headers=ORIGIN, json=body).status_code == 403
    assert client.get(BASE + "/me").status_code == 200


def test_generic_login_and_throttle_persists(auth_store, monkeypatch):
    clock = [10_000]
    monkeypatch.setattr(auth_store, "now", lambda: clock[0])
    with TestClient(app) as client:
        wrong = login(client, password="wrong-password").json()
        unknown = login(client, "missing", "wrong-password").json()
        assert wrong == unknown
        for _ in range(4):
            assert login(client, password="wrong-password").status_code == 401
        replacement = AuthStore(auth_store.settings)
        monkeypatch.setattr(replacement, "now", lambda: clock[0])
        with pytest.raises(AuthError) as error:
            replacement.login("owner", ADMIN_PASS, "different-client")
        assert error.value.status == 429
        r = login(client)
        assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
        clock[0] += auth_store.settings.throttle_seconds
        assert login(client).status_code == 200


def test_logout_and_rotation_revoke_old_cookie(auth_store):
    with TestClient(app) as client:
        assert login(client).status_code == 200
        token = client.cookies.get(auth_store.settings.cookie_name)
        assert login(client).status_code == 200
        assert auth_store.session(token) is None
        current = client.cookies.get(auth_store.settings.cookie_name)
        assert client.post(BASE + "/logout").status_code == 204
        assert auth_store.session(current) is None
        assert client.get(BASE + "/me").status_code == 401


def test_idle_expiry_and_absolute_expiry(auth_store, monkeypatch):
    clock = [100_000]
    monkeypatch.setattr(auth_store, "now", lambda: clock[0])
    with TestClient(app) as client:
        result = login(client)
        expiry = result.json()["idle_expires_at"]
        clock[0] = expiry - 1
        assert client.get(BASE + "/me").status_code == 200
        clock[0] = expiry
        assert client.get(BASE + "/me").status_code == 401
        result = login(client)
        absolute = result.json()["expires_at"]
        token = client.cookies.get(auth_store.settings.cookie_name)
        while clock[0] + 600 < absolute:
            clock[0] += 600
            assert auth_store.session(token) is not None
        clock[0] = absolute
        assert client.get(BASE + "/me").status_code == 401


def test_viewer_temporary_password_and_server_permissions(authenticated_client):
    with TestClient(app) as viewer:
        create(authenticated_client, "viewer1", "viewer")
        assert login(viewer, "viewer1", TEMP_PASS).json()["user"][
            "must_change_password"
        ]
        assert (
            viewer.get(OVERVIEW).json()["detail"]["code"] == "password_change_required"
        )
        assert viewer.get(BASE + "/users").status_code == 403
        assert (
            viewer.post(
                BASE + "/password",
                json={
                    "current_password": TEMP_PASS,
                    "new_password": NEW_PASS,
                },
            ).status_code
            == 204
        )
        assert login(viewer, "viewer1", TEMP_PASS).status_code == 401
        assert login(viewer, "viewer1", NEW_PASS).status_code == 200
        assert viewer.get(OVERVIEW).status_code == 422  # authorized; invalid dates
        assert viewer.post(QUERY, json={"question": "Show revenue"}).status_code == 403
        assert viewer.get(BASE + "/users").status_code == 403


def test_role_change_and_deactivation_revoke(authenticated_client):
    admin = authenticated_client
    with TestClient(app) as analyst:
        user = changed_user(admin, analyst, "analyst1", "analyst")
        assert analyst.post(QUERY, json={"question": ""}).status_code == 422
        assert analyst.get(BASE + "/users").status_code == 403
        assert (
            admin.patch(
                BASE + "/users/" + user["id"],
                json={
                    "role": "viewer",
                    "active": True,
                },
            ).status_code
            == 200
        )
        assert analyst.get(BASE + "/me").status_code == 401
        assert login(analyst, "analyst1", NEW_PASS).status_code == 200
        assert (
            admin.patch(
                BASE + "/users/" + user["id"],
                json={
                    "role": "viewer",
                    "active": False,
                },
            ).status_code
            == 200
        )
        assert analyst.get(BASE + "/me").status_code == 401
        assert login(analyst, "analyst1", NEW_PASS).status_code == 401


def test_admin_reset_and_no_self_demotion(authenticated_client):
    admin = authenticated_client
    owner = admin.get(BASE + "/me").json()["user"]
    assert (
        admin.patch(
            BASE + "/users/" + owner["id"],
            json={
                "role": "viewer",
                "active": True,
            },
        ).status_code
        == 409
    )
    assert (
        admin.post(
            BASE + "/users/" + owner["id"] + "/password",
            json={
                "password": TEMP_PASS,
            },
        ).status_code
        == 409
    )
    with TestClient(app) as analyst:
        user = changed_user(admin, analyst, "analyst2", "analyst")
        assert (
            admin.post(
                BASE + "/users/" + user["id"] + "/password",
                json={
                    "password": TEMP_PASS,
                },
            ).status_code
            == 204
        )
        assert analyst.get(BASE + "/me").status_code == 401
        assert login(analyst, "analyst2", TEMP_PASS).json()["user"][
            "must_change_password"
        ]
        listed = admin.get(BASE + "/users")
        assert listed.status_code == 200
        assert "password_hash" not in listed.text and TEMP_PASS not in listed.text


def test_bootstrap_only_once_and_nonidentity_database(auth_store, tmp_path):
    with pytest.raises(AuthError) as error:
        auth_store.bootstrap("other", "Other", TEMP_PASS)
    assert error.value.code == "already_initialized"
    path = tmp_path / "other.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE unrelated (value TEXT)")
    with pytest.raises(AuthError):
        AuthStore(AuthSettings(path, frozenset({"http://testserver"})))
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT name FROM sqlite_master").fetchall() == [
            ("unrelated",)
        ]


def test_invalid_credentials_not_echoed(auth_store):
    secret = "test-sensitive-value"
    with TestClient(app) as client:
        result = client.post(
            BASE + "/login",
            headers=LOGIN_HEADERS,
            json={
                "username": {"secret": secret},
                "password": secret,
            },
        )
        assert result.status_code == 422 and secret not in result.text


def test_settings_fail_closed(monkeypatch, tmp_path):
    monkeypatch.setenv("METRICLOOM_AUTH_DB", str(tmp_path / "identity.sqlite"))
    monkeypatch.setenv("METRICLOOM_SECURE_COOKIE", "0")
    monkeypatch.setenv("METRICLOOM_AUTH_ORIGINS", "http://example.com")
    with pytest.raises(ValueError):
        load_settings()
    monkeypatch.setenv("METRICLOOM_SECURE_COOKIE", "1")
    monkeypatch.setenv("METRICLOOM_AUTH_ORIGINS", "https://bi.example.com")
    settings = load_settings()
    assert settings.cookie_name.startswith("__Host-") and settings.secure_cookie
