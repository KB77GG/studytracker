"""Test Ctrl-C on our own synthetic serving process after seeding but before READY."""

import json
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

root = Path.cwd().resolve()
entry = root / "docs/reviews/student-practice-pwa1-20261219/pwa1.py"


def main():
    with tempfile.TemporaryDirectory(prefix="interrupt-") as tmp:
        folder = Path(tmp).resolve() / "serve"
        if folder.is_relative_to(root):
            raise RuntimeError("Use a temporary directory outside the repository")
        status = folder / "status.json"
        cmd = [
            sys.executable,
            "-B",
            str(entry),
            "serve",
            "--profile",
            "off",
            "--duration",
            "60",
            "--out",
            str(folder),
        ]
        child = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True
        )
        sent = False
        try:
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline and child.poll() is None:
                if status.exists():
                    try:
                        started = json.loads(status.read_text()).get("state")
                    except (ValueError, OSError):
                        continue
                    if started == "starting":
                        child.send_signal(signal.SIGINT)
                        sent = True
                        break
                    if started == "ready":
                        break
                time.sleep(0.005)
            if not sent:
                raise RuntimeError("Starting window not observed")
            child.wait(timeout=90)
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=95)
        record = json.loads(status.read_text())
        info = record["residue"]
        print(
            "sent while starting",
            sent,
            "process exit",
            child.returncode,
            "recorded exit",
            record.get("exit"),
            "state",
            record.get("state"),
        )
        print(
            {
                k: info[k]
                for k in (
                    "children_with_missing_report",
                    "ports_closed",
                    "non_loopback_attempts",
                    "temp_root_removed",
                    "ok",
                )
            }
        )
        print("leftover count", len(info["leftover_processes"]))
        return 0 if info["ok"] and child.returncode == 0 and record.get("exit") == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
