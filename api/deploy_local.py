"""Prepare and manage a separate, loopback-only MetricLoom Docker deployment."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
DEST = Path.home() / "MetricLoom-BI-deployment"
URL = "http://127.0.0.1:8080"
SOURCE_PACKAGES = ("api", "src")
FRONTEND_FILES = (
    "package.json",
    "package-lock.json",
    "index.html",
    "tsconfig.json",
    "tsconfig.app.json",
    "tsconfig.node.json",
    "vite.config.ts",
)
CONFIG_VALUES = (
    "APP_NAME",
    "APP_VERSION",
    "ORDER_ITEMS_TABLE",
    "PROCESSED_COLUMNS",
    "EXPECTED_COLUMNS",
    "COLUMN_MAPPING",
    "DATASET_ENCODING",
    "PROCESSED_DATA_ENCODING",
    "PROCESSED_DATE_FORMAT",
    "SOURCE_DATE_FORMAT",
)
RUNTIME_PATHS = {
    "PROJECT_ROOT": "/app",
    "DATABASE_FILE": "/runtime/data/business.sqlite3",
    "DATABASE_DIR": "/runtime/data",
    "RAW_DATA_FILE": "/runtime/data/not-included-raw.csv",
    "PROCESSED_DATA_FILE": "/runtime/data/not-included-processed.csv",
    "PREPROCESSING_REPORT_FILE": "/runtime/data/not-included-preprocessing.json",
    "FIGURES_DIR": "/runtime/data/not-included-figures",
    "EVALUATION_DIR": "/runtime/data/not-included-evaluation",
}


def _regular_file(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Required regular file missing or redirected: {path.name}")


def _copy_file(source: Path, target: Path) -> None:
    _regular_file(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    if os.name != "nt":
        target.chmod(0o600)


def _check_tree(source: Path) -> None:
    if source.is_symlink() or not source.is_dir():
        raise ValueError(f"Required directory missing or redirected: {source.name}")
    if any(p.is_symlink() for p in source.rglob("*")):
        raise ValueError(f"Unexpected linked file in {source.name}; review locally.")


def _copy_tree(source: Path, target: Path) -> None:
    _check_tree(source)
    # Do not preserve host filesystem ACLs or follow links.
    shutil.copytree(source, target, copy_function=shutil.copyfile)


def _port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as conn:
        conn.settimeout(0.25)
        return conn.connect_ex(("127.0.0.1", port)) == 0


def _require_native_stopped() -> None:
    if any(_port_open(port) for port in (8000, 5173)):
        raise RuntimeError("Stop the native backend and frontend before preparation.")


def _snapshot(source: Path, target: Path) -> None:
    """Online-safe SQLite backup of a closed or quiescent source to a new file."""
    _regular_file(source)
    if target.exists():
        raise ValueError("Refusing to replace an existing snapshot.")
    with (
        closing(
            sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
        ) as old,
        closing(sqlite3.connect(target)) as new,
    ):
        old.backup(new)
        result = new.execute("PRAGMA journal_mode=DELETE").fetchone()
        if result is None or str(result[0]).lower() != "delete":
            raise RuntimeError("Could not finalize a standalone SQLite snapshot.")
        if new.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise RuntimeError("SQLite snapshot failed integrity validation.")
    if os.name != "nt":
        target.chmod(0o600)


def _snapshot_dataset_library(source_identity: Path, target_identity: Path) -> None:
    """Copy only validated published datasets during a fresh preparation.

    Dataset UUIDs are preserved so copied report definitions remain valid.
    The caller stages the entire deployment in a temporary directory.
    Existing deployments are deliberately not synchronized by refresh.
    """
    from api.dataset_library import (
        MAX_DATASETS,
        MAX_ROWS,
        dataset_files,
        library_root,
        read_entry,
    )
    from api.dataset import inspect_dataset

    source = library_root(source_identity)
    if getattr(source, "is_junction", lambda: False)():
        raise ValueError("Linked dataset library is not supported.")
    files = dataset_files(source)
    if len(files) > MAX_DATASETS:
        raise ValueError("Dataset library exceeds the supported capacity.")
    if not files:
        return
    destination = library_root(target_identity)
    destination.mkdir(mode=0o700, exist_ok=False)
    for path in files:
        _regular_file(path)
        # Snapshot from SQLite, rather than copying potentially stale WAL bytes.
        target = destination / path.name
        _snapshot(path, target)
        entry = read_entry(target)
        with closing(sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            conn.execute("PRAGMA query_only = ON")
            conn.execute("PRAGMA trusted_schema = OFF")
            data = inspect_dataset(conn)
            metadata_count = conn.execute("SELECT COUNT(*) FROM dataset_metadata").fetchone()[0]
        if (
            metadata_count != 1
            or data.rows != entry.rows
            or data.first_date != entry.first_date
            or data.last_date != entry.last_date
            or not 1 <= data.rows <= MAX_ROWS
            or not 1 <= len(entry.name.strip()) <= 80
            or not entry.name.isprintable()
            or any((data.null_rows, data.duplicate_row_ids, data.invalid_ship_dates,
                    data.invalid_quantity, data.invalid_discount))
        ):
            raise ValueError("Dataset snapshot failed metadata or quality validation.")


def _snapshot_identity(settings, target: Path) -> None:
    if settings.secure_cookie:
        raise ValueError("This local HTTP deployment cannot downgrade an HTTPS policy.")
    identity = target / "auth.sqlite3"
    _snapshot(settings.database, identity)
    with closing(sqlite3.connect(identity)) as conn, conn:
        versions = conn.execute("SELECT version FROM auth_meta").fetchall()
        if versions != [(3,)]:
            raise ValueError("Identity schema must already be version 3.")
        if not conn.execute(
            "SELECT 1 FROM users WHERE role='admin' AND active=1 LIMIT 1"
        ).fetchone():
            raise ValueError("An active administrator is required before packaging.")
        enrolled = conn.execute("SELECT COUNT(*) FROM mfa_credentials").fetchone()[0]
        # Deployment must require fresh login. Retain credentials and MFA
        # enrollment, but not cross-environment bearer state or pending invites.
        for table in (
            "sessions",
            "trusted_devices",
            "mfa_enrollment",
            "mfa_challenges",
            "login_attempts",
        ):
            conn.execute(f"DELETE FROM {table}")
        conn.execute(
            "UPDATE invitations SET revoked_at=? "
            "WHERE revoked_at IS NULL AND redeemed_at IS NULL",
            (int(time.time()),),
        )
    key = settings.key_path
    if key.exists():
        _regular_file(key)
        if key.stat().st_size != 32:
            raise ValueError("MFA key has unexpected size; restore the correct key.")
        _copy_file(key, target / "auth.sqlite3.mfa-key")
    elif enrolled:
        raise ValueError("Enrolled MFA accounts exist but their key is missing.")
    for suffix in ("reports", "audit"):
        original = settings.database.with_name(
            f"{settings.database.stem}.{suffix}.sqlite3"
        )
        if original.exists():
            _snapshot(original, target / f"auth.{suffix}.sqlite3")
    _snapshot_dataset_library(settings.database, identity)


def _safe_literal(value):
    # Only non-secret schema/name/date/encoding values explicitly listed above.
    if isinstance(value, str):
        return value
    if isinstance(value, (tuple, list)) and all(isinstance(v, str) for v in value):
        return tuple(value) if isinstance(value, tuple) else list(value)
    if isinstance(value, dict) and all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    ):
        return dict(value)
    raise ValueError("Unsupported runtime configuration value.")


def _write_runtime_config(settings, build: Path) -> None:
    directory = build / "config"
    directory.mkdir()
    (directory / "__init__.py").write_text("", encoding="utf-8")
    lines = [
        "# Generated local runtime configuration; never imports host secrets.",
        "from pathlib import Path",
    ]
    for name, path in RUNTIME_PATHS.items():
        lines.append(f"{name} = Path({path!r})")
    for name in CONFIG_VALUES:
        value = _safe_literal(getattr(settings, name))
        lines.append(f"{name} = {value!r}")
    (directory / "settings.py").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_corpus_loader(build: Path) -> None:
    directory = build / "scripts"
    directory.mkdir()
    (directory / "__init__.py").write_text("", encoding="utf-8")
    # Use the exact immutable corpus exported by native load_corpus (not a
    # retraining script). The actual Vanna engine and read-only SQL are unchanged.
    (directory / "train_vanna.py").write_text(
        """import json
from pathlib import Path
from src.vanna_engine import KnowledgeCorpus


def load_corpus():
    data = json.loads(Path('/runtime/data/corpus.json').read_text(encoding='utf-8'))
    corpus = KnowledgeCorpus(
        data['ddl'], tuple(data['documentation']),
        tuple(tuple(example) for example in data['examples']),
    )
    if corpus.fingerprint != data['fingerprint']:
        raise RuntimeError('Deployment corpus fingerprint mismatch.')
    return corpus
""",
        encoding="utf-8",
    )


def _stage_source(project: Path, build: Path, settings) -> None:
    build.mkdir()
    for name in ("requirements.txt", "requirements-api.txt", "requirements-lock.txt"):
        _copy_file(project / name, build / name)
    _copy_file(project / "Dockerfile.metricloom", build / "Dockerfile")
    for package in SOURCE_PACKAGES:
        source = project / package
        _check_tree(source)
        for file in sorted(source.rglob("*.py")):
            if "__pycache__" not in file.parts:
                relative = file.relative_to(project)
                _copy_file(file, build / relative)
    for name in FRONTEND_FILES:
        relative = Path("frontend") / name
        _copy_file(project / relative, build / relative)
    source = project / "frontend" / "src"
    _check_tree(source)
    for file in sorted(source.rglob("*")):
        if file.is_file():
            if file.suffix.lower() not in {
                ".ts",
                ".tsx",
                ".css",
                ".png",
                ".webp",
                ".svg",
                ".jpg",
                ".jpeg",
                ".ico",
                ".json",
                ".woff",
                ".woff2",
            }:
                raise ValueError(f"Unexpected frontend source file: {file.name}")
            relative = file.relative_to(project)
            _copy_file(file, build / relative)
    _write_runtime_config(settings, build)
    _write_corpus_loader(build)
    # Defense in depth: runtime data is not under the build context at all.
    (build / ".dockerignore").write_text(
        "**/__pycache__\n**/.env*\n**/*.sqlite*\n**/*.db\n**/*.mfa-key\n",
        encoding="utf-8",
    )


def prepare() -> None:
    from config import settings as project_settings
    from scripts.train_vanna import load_corpus

    from api.auth.settings import load_settings
    from src.vanna_engine import VECTOR_ROOT

    _require_native_stopped()
    if DEST.exists() or DEST.is_symlink():
        raise RuntimeError(
            "Deployment folder already exists. Use start/check/stop; "
            "never overwrite existing deployment identity or reports."
        )
    settings = load_settings()
    corpus = load_corpus()
    vector = VECTOR_ROOT / corpus.fingerprint
    _regular_file(vector / "chroma.sqlite3")
    # Work outside the repository; only completed staging is renamed into DEST.
    with tempfile.TemporaryDirectory(
        prefix="metricloom-prepare-", dir=DEST.parent
    ) as temp:
        staging = Path(temp) / "deployment"
        staging.mkdir(mode=0o700)
        state = staging / "state"
        data = state / "data"
        identity = state / "identity"
        cache = state / "cache"
        for directory in (data, identity, cache, state / "chroma_db"):
            directory.mkdir(parents=True, mode=0o700)
        _stage_source(ROOT, staging / "build", project_settings)
        _snapshot(project_settings.DATABASE_FILE, data / "business.sqlite3")
        with closing(sqlite3.connect(data / "business.sqlite3")) as conn:
            count = conn.execute("SELECT COUNT(*) FROM order_items").fetchone()[0]
            if not count:
                raise RuntimeError("Business dataset is empty.")
        (data / "corpus.json").write_text(
            json.dumps(
                {
                    "ddl": corpus.ddl,
                    "documentation": corpus.documentation,
                    "examples": corpus.examples,
                    "fingerprint": corpus.fingerprint,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        _copy_tree(vector, state / "chroma_db" / corpus.fingerprint)
        _snapshot_identity(settings, identity)
        embedding = Path.home() / ".cache/chroma/onnx_models/all-MiniLM-L6-v2"
        if embedding.is_dir():
            cache_destination = cache / "chroma/onnx_models/all-MiniLM-L6-v2"
            cache_destination.parent.mkdir(parents=True)
            _copy_tree(embedding, cache_destination)
        else:
            print(
                "No matching cached embedding model found; first query may download it."
            )
        policy = {
            "enterprise_only": settings.enterprise_only,
            "allowed_domains": sorted(settings.allowed_domains),
            "sso_domains": sorted(settings.sso_domains),
        }
        (staging / "policy.json").write_text(json.dumps(policy), encoding="utf-8")
        _require_native_stopped()
        if DEST.exists():
            raise RuntimeError("Deployment destination appeared during preparation.")
        staging.rename(DEST)
    print(f"PREPARE PASS — {count:,} business rows in a private database snapshot.")
    print("Source dataset, trained knowledge store and identity files left unchanged.")
    print(f"Private deployment directory (never commit or upload): {DEST}")
    print("Next: python -m api.deploy_local start")


def refresh() -> None:
    """Replace only the prepared build context, retaining the previous build."""
    from config import settings as project_settings

    _require_native_stopped()
    if _port_open(8080):
        raise RuntimeError("Stop the local Docker deployment before refreshing.")
    if DEST.is_symlink() or not DEST.is_dir():
        raise RuntimeError("Existing deployment folder is required.")
    build = DEST / "build"
    _check_tree(build)
    _regular_file(DEST / "policy.json")
    for directory in ("data", "identity", "chroma_db", "cache"):
        path = DEST / "state" / directory
        if path.is_symlink() or not path.is_dir():
            raise RuntimeError("Existing deployment state is incomplete.")
    with tempfile.TemporaryDirectory(prefix="metricloom-refresh-", dir=DEST) as temp:
        staged = Path(temp) / "build"
        _stage_source(ROOT, staged, project_settings)
        _check_tree(staged)
        _require_native_stopped()
        if _port_open(8080):
            raise RuntimeError("Docker started during preparation; stop and retry.")
        backup = Path(tempfile.mkdtemp(prefix="previous-build-", dir=DEST))
        try:
            build.rename(backup / "build")
            try:
                staged.rename(build)
            except BaseException:
                (backup / "build").rename(build)
                raise
        except BaseException:
            # Remove only an empty backup directory; never discard a previous build.
            if not any(backup.iterdir()):
                backup.rmdir()
            raise
    print("REFRESH PASS — application source refreshed; runtime state untouched.")
    print(f"Previous build context retained: {backup / 'build'}")
    print("Next: python -m api.deploy_local start")


def _local_docker() -> None:
    def run(*args: str) -> str:
        result = subprocess.run(
            ["docker", *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        if result.returncode:
            raise RuntimeError("Docker Desktop must be running with Linux containers.")
        return result.stdout.strip()

    def local(endpoint: str) -> bool:
        return endpoint.startswith(("npipe:////./pipe/", "unix:///"))

    override = os.environ.get("DOCKER_HOST")
    if override and not local(override):
        raise RuntimeError(
            "Remote Docker endpoints are not permitted by local deployment."
        )
    context = run("context", "show")
    endpoint = run(
        "context", "inspect", context, "--format", "{{.Endpoints.docker.Host}}"
    )
    if not local(endpoint):
        raise RuntimeError("Select the local Docker Desktop Linux context first.")
    if run("info", "--format", "{{.OSType}}") != "linux":
        raise RuntimeError("Docker Desktop must be in Linux container mode.")


def _compose(args: list[str]) -> int:
    if not DEST.is_dir() or not (DEST / "policy.json").is_file():
        raise RuntimeError("Run python -m api.deploy_local prepare first.")
    if not shutil.which("docker"):
        raise RuntimeError("Docker Desktop CLI is not available.")
    _local_docker()
    policy = json.loads((DEST / "policy.json").read_text(encoding="utf-8"))
    environment = os.environ.copy()
    environment.update(
        {
            "METRICLOOM_DEPLOY_ROOT": DEST.as_posix(),
            "METRICLOOM_DEPLOY_ENTERPRISE_ONLY": "1"
            if policy["enterprise_only"]
            else "0",
            "METRICLOOM_DEPLOY_ALLOWED_DOMAINS": ",".join(policy["allowed_domains"]),
            "METRICLOOM_DEPLOY_SSO_DOMAINS": ",".join(policy["sso_domains"]),
        }
    )
    return subprocess.run(
        [
            "docker",
            "compose",
            "-p",
            "metricloom-bi-local",
            "-f",
            str(ROOT / "compose.metricloom.yaml"),
            *args,
        ],
        cwd=ROOT,
        env=environment,
        check=False,
    ).returncode


def _check() -> int:
    from api.release_check import NoRedirect, smoke_checks

    checks = smoke_checks(URL)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    from api.deployment_app import SPA_ROUTES

    for path in SPA_ROUTES:
        try:
            with opener.open(Request(URL + path), timeout=10) as response:
                body = response.read(100_000)
                passed = (
                    response.status == 200
                    and "text/html" in response.headers.get("Content-Type", "")
                    and b"/assets/" in body
                    and response.headers.get("X-Content-Type-Options") == "nosniff"
                    and response.headers.get("X-Frame-Options") == "DENY"
                    and response.headers.get("Cache-Control") == "no-cache"
                )
        except (URLError, OSError, ValueError):
            passed = False
        checks.append((f"built frontend {path}", passed))
    passed = sum(ok for _, ok in checks)
    for label, ok in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {label}")
    print(f"{passed}/{len(checks)} deployment gates passed.")
    print("Authenticated login, MFA, report and real AI query acceptance are separate.")
    return 0 if passed == len(checks) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["prepare", "refresh", "start", "check", "status", "logs", "stop"],
    )
    options = parser.parse_args()
    try:
        if options.action == "prepare":
            prepare()
            return 0
        if options.action == "refresh":
            refresh()
            return 0
        if options.action == "check":
            return _check()
        if options.action == "start":
            _require_native_stopped()
            if _compose(["config", "--quiet"]) != 0:
                return 1
            result = _compose(["up", "--build", "-d"])
            if result == 0:
                print(f"Deployment started: {URL}")
                print("Wait for startup, then run python -m api.deploy_local check")
            return result
        return _compose(
            {
                "status": ["ps"],
                "logs": ["logs", "--tail", "100"],
                "stop": ["down"],
            }[options.action]
        )
    except (
        OSError,
        RuntimeError,
        ValueError,
        sqlite3.Error,
        AttributeError,
        subprocess.TimeoutExpired,
    ) as error:
        print(f"STOPPED: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
