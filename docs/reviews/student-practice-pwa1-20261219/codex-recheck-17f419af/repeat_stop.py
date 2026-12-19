"""Repeat the existing PWA-1.1 Ctrl-C self-test with synthetic data only.
Use a clean checkout after the independent isolation check. No real user session.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path.cwd().resolve()
sys.path.insert(0, str(ROOT / "docs/reviews/student-practice-pwa1-20261219"))
import pwa1_selfcheck as sc


def main(out, tries):
    if out.is_relative_to(ROOT) or out.exists() or not 1 <= tries <= 10:
        raise ValueError("New temporary directory required and up to 10 trials")
    out.mkdir()
    ok = True
    for index in range(tries):
        dest = out / str(index)
        dest.mkdir()
        start = time.monotonic()
        result = sc.serve_ctrl_c(dest)
        data = json.loads((dest / "serve-drill" / "status.json").read_text())["residue"]
        keys = (
            "children_with_missing_report",
            "non_loopback_attempts",
            "ports_closed",
            "temp_root_removed",
            "ok",
        )
        fields = {key: data[key] for key in keys}
        fields.update(
            exit=result["exit_code"],
            left_count=len(data["leftover_processes"]),
            seconds=round(time.monotonic() - start, 2),
        )
        print(index + 1, json.dumps(fields), flush=True)
        ok &= fields["exit"] == 0 and data["ok"] and result["ready_before_signal"]
        if (
            data["non_loopback_attempts"]
            or data["leftover_processes"]
            or not data["ports_closed"]
            or not data["temp_root_removed"]
            or data["repo_state_changed"]
        ):
            return 2
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), int(sys.argv[2])))
