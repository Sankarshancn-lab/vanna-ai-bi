"""Real API tests for portal discovery, SQLite migration and MFA boundaries."""

import base64
import sqlite3
from dataclasses import replace

from fastapi.testclient import TestClient

from api.auth import advanced
from api.auth.enterprise import hotp
from api.auth.security import hash_password, token_digest
from api.auth.settings import AuthSettings
from api.auth.store import _SCHEMA, AuthStore
from api.main import app

BASE = "/api/v1/auth"
HEADER = {"Origin": "http://testserver", "X-MetricLoom-Request": "1"}
PASSWORD = "fixture-admin-password-123"


def login(client, username="owner", password=PASSWORD):
    return client.post(
        BASE + "/login",
        headers=HEADER,
        json={"username": username, "password": password},
    )


def post(client, path, body):
    return client.post(BASE + path, json=body, headers=HEADER)


def enroll(store, client, monkeypatch):
    clock = [1_800_000_000]
    monkeypatch.setattr(store, "now", lambda: clock[0])
    store.settings.key_path.write_bytes(b"f" * 32)
    signed = login(client)
    client.headers.update(
        {"Origin": HEADER["Origin"], "X-CSRF-Token": signed.json()["csrf_token"]}
    )
    result = post(client, "/mfa/enroll", {"password": PASSWORD})
    assert result.status_code == 200, result.text
    secret = base64.b32decode(result.json()["secret"])
    assert (
        post(client, "/mfa/confirm", {"code": hotp(secret, clock[0] // 30)}).status_code
        == 200
    )
    clock[0] += 30
    return clock, secret


def test_rfc_hotp_and_v1_migration(tmp_path):
    assert hotp(b"12345678901234567890", 1, 8) == "94287082"
    path = tmp_path / "old.sqlite"
    encoded = hash_password(PASSWORD)
    with sqlite3.connect(path) as conn:
        for statement in _SCHEMA:
            conn.execute(statement)
        conn.execute(
            "INSERT INTO users VALUES (?,?,?,?,?,?,?,?)",
            ("id", "owner", "Old admin", "admin", encoded, 1, 0, 42),
        )
    store = AuthStore(AuthSettings(path, frozenset({"http://testserver"})))
    with store.connection() as conn:
        assert conn.execute("SELECT version FROM auth_meta").fetchone()[0] == 3
        row = conn.execute("SELECT * FROM users").fetchone()
        assert (
            row["id"] == "id"
            and row["password_hash"] == encoded
            and row["work_email"] is None
        )
    assert store.login("owner", PASSWORD, "fixture")[1].user.id == "id"
    AuthStore(store.settings)


def test_email_discovery_private_and_mapping(auth_store, authenticated_client):
    client = authenticated_client
    owner = client.get(BASE + "/me").json()["user"]
    result = client.put(
        BASE + "/users/" + owner["id"] + "/email", json={"work_email": "Owner@acme.com"}
    )
    assert result.status_code == 200 and result.json()["work_email"] == "owner@acme.com"
    assert client.get(BASE + "/me").status_code == 401
    with TestClient(app) as other:
        assert (
            post(other, "/discover", {"email": "owner@acme.com"}).json()
            == post(other, "/discover", {"email": "missing@acme.com"}).json()
        )
        assert (
            other.post(BASE + "/discover", json={"email": "owner@acme.com"}).status_code
            == 403
        )
        assert login(other, "OWNER@acme.com").status_code == 200
        assert login(other, "owner").status_code == 200


def test_enterprise_sso_and_personal_domain_fail_closed(auth_store):
    with auth_store.connection(write=True) as conn:
        conn.execute("UPDATE users SET work_email='owner@acme.com'")
    auth_store.settings = replace(
        auth_store.settings, enterprise_only=True, sso_domains=frozenset({"acme.com"})
    )
    with TestClient(app) as client:
        assert client.get(BASE + "/methods").json()["username_allowed"] is False
        assert (
            post(client, "/discover", {"email": "x@gmail.com"}).json()["mode"]
            == "personal_blocked"
        )
        assert (
            post(client, "/discover", {"email": "x@acme.com"}).json()["mode"]
            == "sso_required"
        )
        assert login(client, "owner").status_code == 403
        assert login(client, "owner@acme.com").status_code == 403
        assert login(client, "x@gmail.com").status_code == 403
        assert client.get(BASE + "/me").status_code == 401
    # Username alias cannot bypass SSO even in mixed-mode installations.
    auth_store.settings = replace(auth_store.settings, enterprise_only=False)
    with TestClient(app) as client:
        assert login(client, "owner").status_code == 403


def test_mfa_real_challenge_and_replay(auth_store, monkeypatch):
    with TestClient(app) as client:
        clock, secret = enroll(auth_store, client, monkeypatch)
        assert client.get(BASE + "/mfa/status").json()["enabled"]
        with auth_store.connection() as conn:
            assert secret not in auth_store.path.read_bytes()
            assert conn.execute("SELECT COUNT(*) FROM mfa_recovery").fetchone()[0] == 8
        assert client.post(BASE + "/logout").status_code == 204
        response = login(client)
        assert (
            response.status_code == 202 and "metricloom_session" not in client.cookies
        )
        challenge = response.json()["challenge_id"]
        assert client.get(BASE + "/me").status_code == 401
        assert client.get("/api/v1/analytics/overview").status_code == 401
        assert (
            post(
                client, "/mfa/verify", {"challenge_id": challenge, "code": "wrong!"}
            ).status_code
            == 401
        )
        code = hotp(secret, clock[0] // 30)
        assert (
            post(
                client, "/mfa/verify", {"challenge_id": challenge, "code": code}
            ).status_code
            == 200
        )
        assert client.get(BASE + "/me").status_code == 200
        assert (
            post(
                client, "/mfa/verify", {"challenge_id": challenge, "code": code}
            ).status_code
            == 401
        )
        next_challenge = login(client).json()["challenge_id"]
        assert (
            post(
                client, "/mfa/verify", {"challenge_id": next_challenge, "code": code}
            ).status_code
            == 401
        )
        assert client.get(BASE + "/me").status_code == 401


def test_recovery_expiry_and_revocation(auth_store, monkeypatch):
    with TestClient(app) as client:
        clock, secret = enroll(auth_store, client, monkeypatch)
        recovery = "a" * 20
        from api.auth.enterprise import recovery_digest

        with auth_store.connection(write=True) as conn:
            user_id = conn.execute("SELECT id FROM users").fetchone()[0]
            conn.execute(
                "INSERT INTO mfa_recovery VALUES (?,?)",
                (recovery_digest(recovery), user_id),
            )
        first = login(client).json()["challenge_id"]
        clock[0] += 301
        assert (
            post(
                client,
                "/mfa/verify",
                {"challenge_id": first, "code": hotp(secret, clock[0] // 30)},
            ).status_code
            == 401
        )
        second = login(client).json()["challenge_id"]
        result = post(
            client,
            "/mfa/verify",
            {
                "challenge_id": second,
                "code": recovery,
                "recovery": True,
                "trust_device": True,
            },
        )
        assert result.status_code == 200
        assert auth_store.settings.trust_cookie_name not in client.cookies
        third = login(client).json()["challenge_id"]
        assert (
            post(
                client,
                "/mfa/verify",
                {"challenge_id": third, "code": recovery, "recovery": True},
            ).status_code
            == 401
        )
        with auth_store.connection(write=True) as conn:
            advanced.revoke_security(conn, user_id)
        assert (
            post(
                client,
                "/mfa/verify",
                {"challenge_id": third, "code": hotp(secret, clock[0] // 30)},
            ).status_code
            == 401
        )


def test_throttle_challenge_and_missing_key(auth_store, monkeypatch):
    with TestClient(app) as client:
        clock, secret = enroll(auth_store, client, monkeypatch)
        auth_store.settings.key_path.unlink()
        response = login(client)
        assert response.status_code == 202
        challenge = response.json()["challenge_id"]
        assert (
            post(
                client,
                "/mfa/verify",
                {"challenge_id": challenge, "code": hotp(secret, clock[0] // 30)},
            ).status_code
            == 503
        )
        auth_store.settings.key_path.write_bytes(b"f" * 32)
        for _ in range(3):
            assert (
                post(
                    client, "/mfa/verify", {"challenge_id": challenge, "code": "wrong!"}
                ).status_code
                == 401
            )
        response = post(
            client,
            "/mfa/verify",
            {"challenge_id": challenge, "code": hotp(secret, clock[0] // 30)},
        )
        assert response.status_code == 429 and int(response.headers["Retry-After"]) > 0


def test_secure_trusted_device_and_password_change(tmp_path):
    settings = AuthSettings(
        tmp_path / "secure.sqlite",
        frozenset({"https://testserver"}),
        secure_cookie=True,
    )
    store = AuthStore(settings)
    user = store.bootstrap("owner", "Admin", PASSWORD)
    settings.key_path.write_bytes(b"k" * 32)
    token, session = store.login("owner", PASSWORD, "fixture")
    started = advanced.start_enrollment(store, session, PASSWORD, "fixture")
    secret = base64.b32decode(started["secret"])
    advanced.confirm_enrollment(
        store, session, hotp(secret, store.now() // 30), "fixture"
    )
    from unittest.mock import patch

    with patch.object(store, "now", return_value=store.now() + 30):
        challenge = store.login("owner", PASSWORD, "fixture", token)
        assert isinstance(challenge, advanced.Challenge)
        _, verified, trust = advanced.verify_challenge(
            store,
            challenge.challenge_id,
            hotp(secret, store.now() // 30),
            False,
            True,
            "fixture",
            None,
        )
        assert (
            trust
            and store.login("owner", PASSWORD, "fixture", trusted=trust)[1].user.id
            == user.id
        )
        with store.connection() as conn:
            assert conn.execute("SELECT token_hash FROM trusted_devices").fetchone()[
                0
            ] == token_digest(trust)
        advanced.revoke_devices(store, verified)
        assert isinstance(
            store.login("owner", PASSWORD, "fixture", trusted=trust), advanced.Challenge
        )


def test_mfa_disable_requires_password_and_second_factor(auth_store, monkeypatch):
    with TestClient(app) as client:
        clock, secret = enroll(auth_store, client, monkeypatch)
        result = post(client, "/mfa/disable", {"password": PASSWORD, "code": "wrong!"})
        assert result.status_code == 422
        assert client.get(BASE + "/me").status_code == 200
        assert (
            post(
                client,
                "/mfa/disable",
                {"password": PASSWORD, "code": hotp(secret, clock[0] // 30)},
            ).status_code
            == 204
        )
        assert not client.get(BASE + "/mfa/status").json()["enabled"]
        assert login(client).status_code == 200


def test_enrollment_requires_origin_csrf_and_operator_key(
    auth_store, authenticated_client
):
    client = authenticated_client
    assert not client.get(BASE + "/mfa/status").json()["configured"]
    assert post(client, "/mfa/enroll", {"password": PASSWORD}).status_code == 503
    assert (
        client.post(
            BASE + "/mfa/enroll",
            json={"password": PASSWORD},
            headers={"X-CSRF-Token": "bad"},
        ).status_code
        == 403
    )
    auth_store.settings.key_path.write_bytes(b"k" * 32)
    assert post(client, "/mfa/enroll", {"password": "wrong"}).status_code == 422
    assert not client.get(BASE + "/mfa/status").json()["enabled"]
