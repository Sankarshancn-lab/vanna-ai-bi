"""Release orchestration and explicit failure gating without real data."""

from api import release_check


def test_command_checks_discover_all_frontend_tests(tmp_path):
    tests = tmp_path / "frontend" / "tests"
    tests.mkdir(parents=True)
    for name in ("b.test.mjs", "a.test.mjs", "helper.mjs"):
        (tests / name).touch()
    commands = release_check.command_checks(tmp_path)
    assert len(commands) == 7
    assert commands[2][1] == [
        "node",
        "--test",
        "tests/a.test.mjs",
        "tests/b.test.mjs",
    ] or (
        commands[2][1][0:2] == ["node", "--test"]
        and [x.replace("\\", "/") for x in commands[2][1][2:]]
        == ["tests/a.test.mjs", "tests/b.test.mjs"]
    )


def test_smoke_reports_actual_failures(monkeypatch):
    def probe(_base, path):
        private = {
            "x-content-type-options": "nosniff",
            "cache-control": "no-store",
        }
        if path.endswith("/health"):
            return 200, {"status": "ok"}, private
        if path.endswith("/readiness"):
            return 503, {"status": "not_ready", "checks": {"database": True}}, private
        if path.endswith("/methods"):
            return 200, {"providers": []}, private
        if path.endswith("/audit"):
            return 200, {}, private  # Accidental public access must fail the gate.
        return 401, {}, private

    monkeypatch.setattr(release_check, "probe", probe)
    results = dict(release_check.smoke_checks(release_check.BACKEND))
    assert len(results) == 12
    assert results["health"]
    assert not results["readiness"]
    assert not results["anonymous audit denied"]
    assert results["anonymous reports denied"]
    assert results["anonymous explorer denied"]
    assert results["anonymous predictive denied"]
    assert results["anonymous dataset metadata denied"]
    assert results["anonymous dataset catalog denied"]
    assert results["anonymous dataset preview denied"]


def test_smoke_refuses_missing_privacy_headers(monkeypatch):
    def probe(_base, _path):
        return 401, {}, {"x-content-type-options": "nosniff"}

    monkeypatch.setattr(release_check, "probe", probe)
    assert not any(ok for _, ok in release_check.smoke_checks(release_check.PROXY))
