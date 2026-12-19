"""Run from a clean 17f419af checkout. Uses only mock data and never starts a site."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path.cwd().resolve()
N = ROOT / "docs/reviews/student-practice-pwa1-20261219"
sys.path.insert(0, str(N))
import pwa1_check as check

CONFIG = "PRACTICE_PWA1_HTTPS_CONFIG"


def inheritance():
    results = []

    def helper(cmd, **kwargs):
        active = kwargs.get("env")
        results.append(CONFIG in (active if active is not None else os.environ))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch.dict(os.environ, {CONFIG: "dummy-only.json"}),
        patch.object(check.pwa1_browser, "environment_ready", return_value=(True, "")),
        patch.object(check.subprocess, "run", side_effect=helper),
    ):
        check.preflight_env(sys.executable)
        ordinary_step = CONFIG in check.step_env(Path.cwd(), sys.executable)
    print(
        "Path passed to ordinary test steps:", ordinary_step, "to dependency helper:", any(results)
    )
    return not ordinary_step and not any(results)


def check_modes(base, path, mode):
    # Same debug-only plan as config_modes.py. Skip real checks. No devices or networking.
    case = base / mode
    skip = [
        "pwa1_selfcheck",
        "pwa1_unit",
        "d0_acceptance",
        "pwa1_server_tests",
        "browser_chromium",
        "browser_webkit",
        "compare_clean",
        "legacy_cdn_hosts",
        "https_contract",
        "devices",
    ]
    skip.extend("counterexample_" + name for name in check.pwa1_mutations.EXPECT)
    cmd = [sys.executable, "-B", str(N / "pwa1.py"), "check", "--" + mode]
    if mode == "ref":
        cmd.append(subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip())
    cmd.extend(["--out", str(case)] + ["--skip=" + step for step in skip])
    proc = subprocess.run(
        cmd, capture_output=True, text=True, env=dict(os.environ, **{CONFIG: str(path)})
    )
    summary = (case if mode == "worktree" else case / "ref-run") / "summary.json"
    statuses = []
    if summary.is_file():
        statuses = [
            step["status"]
            for step in json.loads(summary.read_text())["steps"]
            if step["name"] == "https_site"
        ]
    print(
        mode,
        "exit",
        proc.returncode,
        "step",
        statuses,
        "summary",
        summary.is_file(),
        "unhandled type error",
        "TypeError:" in proc.stderr,
    )
    return statuses == ["blocked"] and proc.returncode == 2


def main():
    if subprocess.check_output(["git", "status", "--porcelain"]).strip():
        raise RuntimeError("Expected a clean isolated checkout")
    passed = [inheritance()]
    with tempfile.TemporaryDirectory(prefix="pwa11-inert-") as tmp:
        base = Path(tmp).resolve()
        assert not base.is_relative_to(ROOT)
        invalid = base / "example.json"
        invalid.write_text("null")
        for mode in ("worktree", "ref"):
            passed.append(check_modes(base, invalid, mode))
        try:
            blocked = check.handed_https_outcome(str(invalid))["status"] == "blocked"
        except (TypeError, AttributeError) as exc:
            print("Non-object internal result:", type(exc).__name__)
            blocked = False
        passed.append(blocked)
    return 0 if all(passed) else 1


if __name__ == "__main__":
    raise SystemExit(main())
