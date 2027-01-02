"""Run the Windows/local release gates without sending credentials or editing data.

Usage: python -m api.release_check
       python -m api.release_check --offline
       python -m api.release_check --smoke-only
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
BACKEND = "http://127.0.0.1:8000"
PROXY = "http://127.0.0.1:5173"
MAX_BODY = 64 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def probe(base: str, path: str) -> tuple[int, dict, dict]:
    # Fixed loopback URLs only. Never send cookies, credentials or follow redirects.
    request = Request(base + path, headers={"Accept": "application/json"})
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        response = opener.open(request, timeout=10)
    except HTTPError as err:
        response = err
    with response:
        raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError("Probe returned an oversized response.")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("Unexpected JSON object.")
        headers = {k.lower(): v for k, v in response.headers.items()}
        return response.status, payload, headers


def _npm(*args: str) -> list[str]:
    if os.name == "nt":
        return ["cmd.exe", "/d", "/c", "npm", *args]
    return ["npm", *args]


def command_checks(root: Path = ROOT) -> list[tuple[str, list[str], Path]]:
    frontend = root / "frontend"
    tests = sorted(
        str(p.relative_to(frontend)) for p in (frontend / "tests").glob("*.test.mjs")
    )
    if not tests:
        raise ValueError("No frontend tests found; check the project path.")
    return [
        (
            "Python dependency compatibility",
            [sys.executable, "-m", "pip", "check"],
            root,
        ),
        ("Full Python regression", [sys.executable, "-m", "pytest", "-q"], root),
        ("Frontend regression", ["node", "--test", *tests], frontend),
        ("Production frontend build", _npm("run", "build"), frontend),
        ("Frontend lint", _npm("run", "lint"), frontend),
        ("Unstaged diff whitespace", ["git", "diff", "--check"], root),
        ("Staged diff whitespace", ["git", "diff", "--cached", "--check"], root),
    ]


def run_command(args: list[str], cwd: Path) -> bool:
    if shutil.which(args[0]) is None:
        print("Required executable not found.")
        return False
    try:
        return subprocess.run(args, cwd=cwd, check=False, timeout=900).returncode == 0
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Command did not complete: {type(exc).__name__}")
        return False


def smoke_checks(base: str) -> list[tuple[str, bool]]:
    results: list[tuple[str, bool]] = []
    checks = [
        ("health", "/api/v1/health", 200, "status", "ok"),
        ("readiness", "/api/v1/readiness", 200, "status", "ready"),
        ("authentication methods", "/api/v1/auth/methods", 200, None, None),
        ("anonymous user administration denied", "/api/v1/auth/users", 401, None, None),
        ("anonymous audit denied", "/api/v1/auth/audit", 401, None, None),
        ("anonymous dashboard denied", "/api/v1/analytics/overview", 401, None, None),
        ("anonymous reports denied", "/api/v1/reports", 401, None, None),
        ("anonymous explorer denied", "/api/v1/analytics/explorer", 401, None, None),
        ("anonymous predictive denied", "/api/v1/analytics/predictive", 401, None, None),
        ("anonymous dataset metadata denied", "/api/v1/analytics/dataset", 401, None, None),
        ("anonymous dataset catalog denied", "/api/v1/analytics/datasets", 401, None, None),
        (
            "anonymous dataset preview denied",
            "/api/v1/analytics/datasets/00000000-0000-4000-8000-000000000001",
            401, None, None,
        ),
    ]
    for label, path, status, key, value in checks:
        try:
            actual, payload, headers = probe(base, path)
            ok = actual == status and (key is None or payload.get(key) == value)
            ok = ok and headers.get("x-content-type-options") == "nosniff"
            if path.startswith(
                ("/api/v1/auth", "/api/v1/analytics", "/api/v1/reports")
            ):
                ok = ok and headers.get("cache-control") == "no-store"
            if path.endswith("/methods"):
                ok = ok and isinstance(payload.get("providers"), list)
            if path.endswith("/readiness") and not ok:
                dependencies = payload.get("checks")
                if isinstance(dependencies, dict):
                    for name in ("database", "knowledge_store", "ollama", "model"):
                        state = (
                            "ready" if dependencies.get(name) is True else "not ready"
                        )
                        print(f"  {name}: {state}")
            results.append((label, bool(ok)))
        except (URLError, OSError, ValueError) as exc:
            print(f"  {label}: {type(exc).__name__}")
            results.append((label, False))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--offline", action="store_true", help="Only static and test gates."
    )
    mode.add_argument(
        "--smoke-only", action="store_true", help="Only live service gates."
    )
    options = parser.parse_args()
    results = []
    if not options.smoke_only:
        try:
            commands = command_checks()
        except ValueError as exc:
            print(exc)
            return 1
        for label, args, cwd in commands:
            print(f"\n=== {label} ===", flush=True)
            results.append((label, run_command(args, cwd)))
    if not options.offline:
        for label, base in (("Backend", BACKEND), ("Frontend proxy", PROXY)):
            print(f"\n=== {label} live checks ===", flush=True)
            results.extend((f"{label}: {name}", ok) for name, ok in smoke_checks(base))
    print("\nMETRICLOOM BI RELEASE CHECK")
    for label, passed in results:
        print(f"[{'PASS' if passed else 'FAIL'}] {label}")
    count = sum(ok for _, ok in results)
    print(f"{count}/{len(results)} gates passed.")
    print("Manual acceptance (invitation, MFA, live AI result, exports) is separate.")
    return 0 if count == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
