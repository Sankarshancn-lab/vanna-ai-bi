"""Audit installed predictive dependency closure against the Docker lock.

No installation or package upgrades. Evaluates required (non-extra) metadata
for local and Linux environments, recursively, using locally installed packages.
"""
from importlib.metadata import PackageNotFoundError, requires, version
from pathlib import Path

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    locked = {}
    for line in (ROOT / "requirements-lock.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        requirement = Requirement(line)
        locked[canonicalize_name(requirement.name)] = requirement
    local = default_environment()
    linux = {**local, "os_name": "posix", "sys_platform": "linux", "platform_system": "Linux", "platform_machine": "x86_64"}
    seen = set()
    pending = [Requirement("statsmodels==0.15.0"), Requirement("scikit-learn==1.9.1")]
    errors = []
    while pending:
        requirement = pending.pop()
        name = canonicalize_name(requirement.name)
        try:
            installed = version(name)
        except PackageNotFoundError:
            errors.append(f"{name}: required metadata unavailable locally")
            continue
        if not requirement.specifier.contains(installed, prereleases=True):
            errors.append(f"{name}: installed {installed} does not satisfy {requirement.specifier}")
        pin = locked.get(name)
        if pin is None or str(pin.specifier) != f"=={installed}":
            errors.append(f"{name}=={installed}: missing or mismatched lock pin")
        if name in seen:
            continue
        seen.add(name)
        for raw in requires(name) or []:
            dependency = Requirement(raw)
            if dependency.marker is None or any(dependency.marker.evaluate({**env, "extra": ""}) for env in (local, linux)):
                pending.append(dependency)
    for error in sorted(set(errors)):
        print("[FAIL]", error)
    print(f"Predictive dependency closure: {'FAIL' if errors else 'PASS'} ({len(seen)} installed packages checked)")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
