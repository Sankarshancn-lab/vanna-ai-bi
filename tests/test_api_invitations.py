"""Invitation-only registration earns no workspace access before ordinary login."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from fastapi.testclient import TestClient

from api.auth import advanced, invitations
from api.auth.security import AuthError, hash_password, token_digest
from api.auth.settings import AuthSettings
from api.auth.store import _SCHEMA, AuthStore
from api.main import app

BASE = "/api/v1/auth"
HEADER = {"Origin": "http://testserver", "X-MetricLoom-Request": "1"}
PASSWORD = "invited-account-password-123"
IDENTITY = {
    "username": "new_viewer",
    "work_email": "viewer@acme.com",
    "display_name": "New Viewer",
    "role": "viewer",
}


def issue(client, payload=None):
    result = client.post(BASE + "/invitations", json=payload or IDENTITY)
    assert result.status_code == 201, result.text
    return result.json()


def register(client, token, **extra):
    return client.post(
        BASE + "/register",
        json={"invite_code": token, "password": PASSWORD, **extra},
        headers=HEADER,
    )


def test_admin_invite_redeem_and_login(auth_store, authenticated_client):
    result = issue(authenticated_client)
    code = result["invite_code"]
    assert result["role"] == "viewer" and len(code) == 43
    with auth_store.connection() as conn:
        row = conn.execute("SELECT * FROM invitations").fetchone()
        assert row["token_hash"] == token_digest(code)
        assert not conn.execute(
            "SELECT 1 FROM users WHERE username=?", (IDENTITY["username"],)
        ).fetchone()
    listing = authenticated_client.get(BASE + "/invitations")
    assert listing.status_code == 200 and code not in listing.text
    assert listing.json()[0]["status"] == "pending"
    with TestClient(app) as other:
        assert register(other, code, role="admin").status_code == 422
        assert register(other, code).status_code == 201
        assert "set-cookie" not in register(other, code).headers
        assert other.get(BASE + "/me").status_code == 401
        assert (
            other.post(
                BASE + "/login",
                headers=HEADER,
                json={
                    "username": IDENTITY["work_email"],
                    "password": PASSWORD,
                },
            ).json()["user"]["role"]
            == "viewer"
        )
        assert other.get(BASE + "/invitations").status_code == 403
    assert (
        authenticated_client.get(BASE + "/invitations").json()[0]["status"]
        == "redeemed"
    )
    with auth_store.connection() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE username=?", (IDENTITY["username"],)
        ).fetchone()
        assert user["must_change"] == 0 and user["role"] == "viewer"
        assert PASSWORD not in user["password_hash"]


def test_invitation_admin_role_csrf_and_duplicates(authenticated_client):
    with TestClient(app) as other:
        assert (
            other.post(BASE + "/invitations", json=IDENTITY, headers=HEADER).status_code
            == 401
        )
        assert other.get(BASE + "/invitations").status_code == 401
        assert (
            other.post(
                BASE + "/register", json={"invite_code": "a" * 43, "password": PASSWORD}
            ).status_code
            == 403
        )
    assert (
        authenticated_client.post(
            BASE + "/invitations", json=IDENTITY, headers={"X-CSRF-Token": "bad"}
        ).status_code
        == 403
    )
    assert (
        authenticated_client.post(
            BASE + "/invitations", json={**IDENTITY, "role": "admin"}
        ).status_code
        == 422
    )
    invitation = issue(authenticated_client)
    assert (
        authenticated_client.post(BASE + "/invitations", json=IDENTITY).status_code
        == 409
    )
    assert (
        authenticated_client.post(
            BASE + "/invitations/" + invitation["id"] + "/revoke"
        ).status_code
        == 204
    )
    with TestClient(app) as other:
        assert register(other, invitation["invite_code"]).status_code == 400
    assert issue(authenticated_client)["status"] == "pending"


def test_expired_invite_policy_and_no_replay(
    auth_store, authenticated_client, monkeypatch
):
    clock = [auth_store.now()]
    monkeypatch.setattr(auth_store, "now", lambda: clock[0])
    invite = issue(authenticated_client)
    clock[0] += invitations.LIFETIME
    with TestClient(app) as other:
        assert register(other, invite["invite_code"]).status_code == 400
    # Re-establish admin session after expiry and enforce enterprise domain policy.
    signed = authenticated_client.post(
        BASE + "/login",
        headers=HEADER,
        json={"username": "owner", "password": "fixture-admin-password-123"},
    )
    authenticated_client.headers["X-CSRF-Token"] = signed.json()["csrf_token"]
    next_invite = issue(authenticated_client)
    auth_store.settings = replace(
        auth_store.settings, sso_domains=frozenset({"acme.com"})
    )
    with TestClient(app) as other:
        assert register(other, next_invite["invite_code"]).status_code == 403
        assert other.get(BASE + "/me").status_code == 401


def test_concurrent_redemption_consumes_once(auth_store, authenticated_client):
    invite = issue(authenticated_client)

    def attempt():
        try:
            invitations.redeem(auth_store, invite["invite_code"], PASSWORD, "parallel")
            return "created"
        except AuthError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))
    assert sorted(results) == ["created", "invalid_invitation"]


def test_v2_migration_preserves_existing_identity(tmp_path):
    path = tmp_path / "previous.sqlite"
    encoded = hash_password(PASSWORD)
    with sqlite3.connect(path) as conn:
        for statement in _SCHEMA:
            conn.execute(statement)
        conn.execute(
            "INSERT INTO users VALUES (?,?,?,?,?,?,?,?)",
            ("id", "owner", "Existing admin", "admin", encoded, 1, 0, 42),
        )
        for statement in advanced.MIGRATION:
            conn.execute(statement)
        conn.execute("UPDATE users SET work_email='owner@acme.com'")
        conn.execute("UPDATE auth_meta SET version=2")
        conn.execute(
            "INSERT INTO mfa_credentials VALUES (?,?,?)", ("id", "a" * 64, 123)
        )
    store = AuthStore(AuthSettings(path, frozenset({"http://testserver"})))
    with store.connection() as conn:
        assert conn.execute("SELECT version FROM auth_meta").fetchone()[0] == 3
        row = conn.execute("SELECT * FROM users").fetchone()
        assert row["password_hash"] == encoded and row["work_email"] == "owner@acme.com"
        assert (
            conn.execute("SELECT last_step FROM mfa_credentials").fetchone()[0] == 123
        )
        assert conn.execute("SELECT COUNT(*) FROM invitations").fetchone()[0] == 0
    AuthStore(store.settings)
