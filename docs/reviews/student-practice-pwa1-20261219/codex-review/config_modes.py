"""Debug-only negative control for the HTTPS preflight on a clean, trusted checkout.

Use an empty object as config. Never supply a real HTTPS config or start a device run.
The two partial invocations below must never produce an acceptance verdict.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path.cwd().resolve()
entry = root / "docs/reviews/student-practice-pwa1-20261219/pwa1.py"
skip = (
    "pwa1_selfcheck",
    "d0_acceptance",
    "pwa1_server_tests",
    "browser_chromium",
    "browser_webkit",
    "compare_clean",
    "counterexample_install_flag_leaks",
    "counterexample_old_link_wrong_passage",
    "counterexample_today_value_changed",
    "counterexample_c1_error_only_when_on",
    "legacy_cdn_hosts",
    "https_contract",
    "devices",
)
if subprocess.check_output(["git", "status", "--porcelain"]).strip():
    raise SystemExit("Use a separate, clean checkout")
sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
with tempfile.TemporaryDirectory(prefix="mode-") as tmp:
    base = Path(tmp).resolve()
    if base.is_relative_to(root):
        raise SystemExit("Temporary files must remain outside the repository")
    bad = base / "invalid.json"
    bad.write_text("{}")
    outcomes = []
    for mode in ("worktree", "ref"):
        out = base / mode
        cmd = [sys.executable, "-B", str(entry), "check", "--" + mode]
        if mode == "ref":
            cmd.append(sha)
        cmd.extend(["--out", str(out)] + ["--skip=" + name for name in skip])
        proc = subprocess.run(
            cmd,
            env=dict(os.environ, PRACTICE_PWA1_HTTPS_CONFIG=str(bad)),
            capture_output=True,
            text=True,
        )
        summary_path = (out / "ref-run" if mode == "ref" else out) / "summary.json"
        if not summary_path.is_file():
            raise SystemExit("No check summary. Check test dependencies.")
        summary = json.loads(summary_path.read_text())
        found = [row["status"] for row in summary["steps"] if row["name"] == "https_site"]
        print(mode, "invalid config:", found, "partial check exit:", proc.returncode, flush=True)
        clean = summary.get("cleanup", {}).get("problems") == []
        if mode == "ref":
            clean &= json.loads((out / "ref_summary.json").read_text())["cleanup_problems"] == []
        outcomes.append(proc.returncode != 0 and found == ["blocked"] and clean)
    sys.exit(0 if all(outcomes) else 1)
