"""Local deployment preparation and single-origin route regression tests."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api import deploy_local
from api.auth.settings import AuthSettings
from api.auth.store import AuthStore
from api.deployment_app import create_app
from api.main import app
from src.vanna_engine import KnowledgeCorpus


def test_sqlite_snapshot_preserves_original(tmp_path):
    source = tmp_path / "original.db"
    target = tmp_path / "copy.db"
    with closing(sqlite3.connect(source)) as conn, conn:
        conn.execute("CREATE TABLE a (value TEXT)")
        conn.execute("INSERT INTO a VALUES ('original')")
    deploy_local._snapshot(source, target)
    with closing(sqlite3.connect(target)) as conn, conn:
        conn.execute("UPDATE a SET value='copy'")
    with closing(sqlite3.connect(source)) as conn:
        assert conn.execute("SELECT value FROM a").fetchone()[0] == "original"
    with pytest.raises(ValueError, match="replace"):
        deploy_local._snapshot(source, target)


def test_identity_snapshot_reauth_and_preserves_reports(tmp_path):
    source = tmp_path / "identity" / "source.sqlite3"
    target = tmp_path / "deploy"
    target.mkdir()
    settings = AuthSettings(source, frozenset({"http://localhost:5173"}))
    store = AuthStore(settings)
    owner = store.bootstrap("owner", "Owner", "fixture-owner-password-long")
    login = store.login("owner", "fixture-owner-password-long", "local")
    assert login
    with store.connection(write=True) as conn:
        conn.execute("INSERT INTO mfa_credentials VALUES (?,?,?)", (owner.id, "n", 0))
        conn.execute(
            "INSERT INTO invitations VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                "a",
                "token",
                "guest",
                "test@example.com",
                "Guest",
                "viewer",
                owner.id,
                1,
                10000000000,
                None,
                None,
            ),
        )
    settings.key_path.write_bytes(b"k" * 32)
    reports = source.with_name(source.stem + ".reports.sqlite3")
    with closing(sqlite3.connect(reports)) as conn, conn:
        conn.execute("CREATE TABLE example (v TEXT)")
        conn.execute("INSERT INTO example VALUES ('saved')")
    deploy_local._snapshot_identity(settings, target)
    with closing(sqlite3.connect(target / "auth.sqlite3")) as conn:
        assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM mfa_credentials").fetchone()[0] == 1
        assert conn.execute("SELECT revoked_at FROM invitations").fetchone()[0]
    with store.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1
        assert conn.execute("SELECT revoked_at FROM invitations").fetchone()[0] is None
    assert (target / "auth.sqlite3.mfa-key").read_bytes() == b"k" * 32
    with closing(sqlite3.connect(target / "auth.reports.sqlite3")) as conn:
        assert conn.execute("SELECT v FROM example").fetchone()[0] == "saved"


def test_identity_missing_mfa_key_fails_closed(tmp_path):
    settings = AuthSettings(
        tmp_path / "auth.sqlite3", frozenset({"http://localhost:5173"})
    )
    store = AuthStore(settings)
    owner = store.bootstrap("owner", "Owner", "fixture-owner-password-long")
    with store.connection(write=True) as conn:
        conn.execute("INSERT INTO mfa_credentials VALUES (?,?,?)", (owner.id, "n", 0))
    target = tmp_path / "copy"
    target.mkdir()
    with pytest.raises(ValueError, match="key is missing"):
        deploy_local._snapshot_identity(settings, target)


def test_runtime_context_excludes_private_storage(tmp_path):
    project = tmp_path / "source"
    project.mkdir()
    for name in (
        "requirements.txt",
        "requirements-api.txt",
        "requirements-lock.txt",
        "Dockerfile.metricloom",
    ):
        (project / name).write_text("test", encoding="utf-8")
    for pkg in ("api", "src"):
        (project / pkg).mkdir()
        (project / pkg / "__init__.py").write_text("", encoding="utf-8")
        (project / pkg / "secret.sqlite3").write_bytes(b"PRIVATE")
    frontend = project / "frontend"
    (frontend / "src").mkdir(parents=True)
    (frontend / "src" / "main.tsx").write_text("test", encoding="utf-8")
    for name in deploy_local.FRONTEND_FILES:
        (frontend / name).write_text("", encoding="utf-8")
    (project / ".env").write_text("SECRET=private", encoding="utf-8")
    values = {name: "fixture" for name in deploy_local.CONFIG_VALUES}
    values.update(
        EXPECTED_COLUMNS=("Order ID",), COLUMN_MAPPING={"Order ID": "order_id"}
    )
    values["UNRELATED_SECRET"] = "private"
    target = tmp_path / "build"
    deploy_local._stage_source(project, target, SimpleNamespace(**values))
    config = (target / "config/settings.py").read_text(encoding="utf-8")
    assert "UNRELATED_SECRET" not in config
    assert "/runtime/data/business.sqlite3" in config
    assert not list(target.rglob("*.sqlite3"))
    assert not (target / ".env").exists()
    assert (target / "frontend/src/main.tsx").is_file()
    assert (target / "scripts/train_vanna.py").is_file()


def test_corpus_loader_verifies_snapshot(tmp_path):
    deploy_local._write_corpus_loader(tmp_path)
    loader = (tmp_path / "scripts/train_vanna.py").read_text(encoding="utf-8")
    corpus = KnowledgeCorpus("DDL", ("doc",), (("question", "sql"),))
    payload = tmp_path / "corpus.json"
    data = {
        "ddl": corpus.ddl,
        "documentation": corpus.documentation,
        "examples": corpus.examples,
        "fingerprint": corpus.fingerprint,
    }
    payload.write_text(json.dumps(data), encoding="utf-8")
    # Redirect only the test harness' generated loader to a temporary snapshot.
    namespace = {}
    exec(loader.replace("/runtime/data/corpus.json", payload.as_posix()), namespace)
    assert namespace["load_corpus"]() == corpus
    data["ddl"] = "changed"
    payload.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(RuntimeError, match="fingerprint"):
        namespace["load_corpus"]()


def test_deployment_serves_spa_and_protects_api(tmp_path, auth_store):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "bundle.js").write_text("test", encoding="utf-8")
    (tmp_path / "index.html").write_text(
        '<html><script src="/assets/bundle.js"></script></html>', encoding="utf-8"
    )
    (tmp_path / "private.txt").write_text("DO NOT SERVE", encoding="utf-8")
    deployed = create_app(app, tmp_path)
    # Use the test identity fixture host on the actual backend but restrict
    # external aliases on the production outer wrapper.
    auth_store.settings = AuthSettings(auth_store.path, frozenset({"http://localhost"}))
    with TestClient(deployed, base_url="http://localhost") as client:
        for path in ("/", "/login", "/reports", "/profile", "/explorer", "/dataset", "/analyst", "/predictive", "/predictive?dataset_id=superstore", "/admin/users"):
            response = client.get(path)
            assert response.status_code == 200 and "/assets/bundle.js" in response.text
            assert response.headers["cache-control"] == "no-cache"
            assert response.headers["x-frame-options"] == "DENY"
        assert client.get("/assets/bundle.js").text == "test"
        assert client.get("/assets/unknown.js").status_code == 404
        assert client.get("/private.txt").status_code == 404
        assert client.get("/api/v1/does-not-exist").status_code == 404
        assert client.get("/api/v1/health").status_code == 200
        denied = client.get("/api/v1/auth/users")
        assert denied.status_code == 401
        assert denied.headers["cache-control"] == "no-store"
        response = client.post(
            "/api/v1/auth/login",
            headers={"Origin": "http://localhost", "X-MetricLoom-Request": "1"},
            json={"username": "owner", "password": "fixture-admin-password-123"},
        )
        assert response.status_code == 200
        assert client.get("/api/v1/auth/users").status_code == 200
        journals = client.get("/api/v1/auth/audit").json()["items"]
        assert any(item["event"] == "auth.login" for item in journals)
        assert (
            client.get("/api/v1/health", headers={"Host": "evil.example"}).status_code
            == 400
        )


def test_deployment_destination_is_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy_local, "DEST", tmp_path)
    monkeypatch.setattr(deploy_local, "_require_native_stopped", lambda: None)
    with pytest.raises(RuntimeError, match="already exists"):
        deploy_local.prepare()


def test_remote_docker_endpoint_refused(monkeypatch):
    monkeypatch.setenv("DOCKER_HOST", "tcp://example.org:2376")
    with pytest.raises(RuntimeError, match="Remote Docker"):
        deploy_local._local_docker()


def test_complete_prepare_build_context_and_state(tmp_path, monkeypatch):
    import scripts.train_vanna as trainer
    from config import settings as config

    import src.vanna_engine as engine
    from api.auth import settings as auth_settings

    project = tmp_path / "project"
    project.mkdir()
    for name in (
        "requirements.txt",
        "requirements-api.txt",
        "requirements-lock.txt",
        "Dockerfile.metricloom",
    ):
        (project / name).write_text("example", encoding="utf-8")
    for package in deploy_local.SOURCE_PACKAGES:
        (project / package).mkdir()
        (project / package / "__init__.py").touch()
    frontend = project / "frontend"
    (frontend / "src").mkdir(parents=True)
    (frontend / "src/main.tsx").touch()
    for name in deploy_local.FRONTEND_FILES:
        (frontend / name).touch()
    database = project / "data.db"
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("CREATE TABLE order_items (row_id INTEGER)")
        conn.execute("INSERT INTO order_items VALUES (1),(2)")
    monkeypatch.setattr(config, "DATABASE_FILE", database)
    for key in deploy_local.CONFIG_VALUES:
        if not hasattr(config, key):
            monkeypatch.setattr(config, key, "fixture", raising=False)
    corpus = KnowledgeCorpus("DDL", ("doc",), (("question", "sql"),))
    vector = project / "chroma_db"
    fingerprint = vector / corpus.fingerprint
    fingerprint.mkdir(parents=True)
    with closing(sqlite3.connect(fingerprint / "chroma.sqlite3")) as conn, conn:
        conn.execute("CREATE TABLE placeholder (value TEXT)")
    monkeypatch.setattr(engine, "VECTOR_ROOT", vector)
    monkeypatch.setattr(trainer, "load_corpus", lambda: corpus)
    settings = AuthSettings(
        tmp_path / "identity.sqlite3", frozenset({"http://localhost:5173"})
    )
    AuthStore(settings).bootstrap("owner", "Owner", "fixture-owner-password-long")
    monkeypatch.setattr(auth_settings, "load_settings", lambda: settings)
    dest = tmp_path / "deployment"
    monkeypatch.setattr(deploy_local, "ROOT", project)
    monkeypatch.setattr(deploy_local, "DEST", dest)
    monkeypatch.setattr(deploy_local, "_require_native_stopped", lambda: None)
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))
    deploy_local.prepare()
    assert (dest / "build/Dockerfile").exists()
    assert not list((dest / "build").rglob("*.sqlite3"))
    assert (dest / "state/data/business.sqlite3").exists()
    assert (dest / "state/identity/auth.sqlite3").exists()
    assert (dest / "state/chroma_db" / corpus.fingerprint / "chroma.sqlite3").exists()
    assert (
        json.loads((dest / "state/data/corpus.json").read_text())["fingerprint"]
        == corpus.fingerprint
    )


def test_refresh_only_replaces_build_and_retains_previous(monkeypatch, tmp_path):
    from api import deploy_local

    dest = tmp_path / "deployment"
    dest.mkdir()
    (dest / "build").mkdir()
    (dest / "build" / "old.py").write_text("old")
    (dest / "policy.json").write_text("policy")
    for part in ("data", "identity", "chroma_db", "cache"):
        directory = dest / "state" / part
        directory.mkdir(parents=True)
        (directory / "private").write_bytes(part.encode())
    monkeypatch.setattr(deploy_local, "DEST", dest)
    monkeypatch.setattr(deploy_local, "_port_open", lambda port: False)

    def stage(project, target, settings):
        target.mkdir()
        (target / "new.py").write_text("new")

    monkeypatch.setattr(deploy_local, "_stage_source", stage)
    deploy_local.refresh()
    assert (dest / "build" / "new.py").read_text() == "new"
    assert next(dest.glob("previous-build-*/build/old.py")).read_text() == "old"
    assert (dest / "policy.json").read_text() == "policy"
    for part in ("data", "identity", "chroma_db", "cache"):
        assert (dest / "state" / part / "private").read_bytes() == part.encode()


def test_refresh_staging_failure_preserves_existing_build(monkeypatch, tmp_path):
    from api import deploy_local

    dest = tmp_path / "deployment"
    dest.mkdir()
    (dest / "build").mkdir()
    (dest / "build" / "old.py").write_text("old")
    (dest / "policy.json").write_text("policy")
    for part in ("data", "identity", "chroma_db", "cache"):
        (dest / "state" / part).mkdir(parents=True)
    monkeypatch.setattr(deploy_local, "DEST", dest)
    monkeypatch.setattr(deploy_local, "_port_open", lambda port: False)

    def fail(*args):
        raise RuntimeError("staging failed")

    monkeypatch.setattr(deploy_local, "_stage_source", fail)
    with pytest.raises(RuntimeError, match="staging failed"):
        deploy_local.refresh()
    assert (dest / "build" / "old.py").read_text() == "old"
    assert not list(dest.glob("previous-build-*"))
