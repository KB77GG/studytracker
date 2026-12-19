"""Synthetic runner tests. No app launch, production environment, HTTP or real HTTPS site."""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

root = Path.cwd().resolve()
sys.path.insert(0, str(root / "docs/reviews/student-practice-pwa1-20261219"))
import pwa1_check as check
import pwa1_env as env


def fail_closed(folder):
    class ReachedNextStep(Exception):
        pass

    def failed(runner, *_args):
        runner.record("pwa1_selfcheck", "fail", "synthetic isolation failure")

    with (
        patch.object(check, "preflight_env", return_value=[]),
        patch.object(check, "step_selfcheck", side_effect=failed),
        patch.object(check, "step_d0", side_effect=ReachedNextStep),
        patch.object(check.Runner, "run", side_effect=AssertionError("unexpected launch")),
    ):
        try:
            rc = check.run_worktree(SimpleNamespace(skip=[], require_webkit=False), folder)
        except ReachedNextStep:
            print("FAIL  D0 was reached after a simulated isolation failure")
            return False
    print("Isolation failure exit", rc)
    return rc != 0


def late_ready(folder):
    class StandIn:
        data = folder

        def use_preset(self, _name):
            pass

        def collect(self, *_args):
            pass

        def spawn(self, *_args, port):
            reply = "READY " + json.dumps({"port": port, "database": str(folder / "dummy.sqlite")})
            return subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    "-c",
                    "import time; time.sleep(.5); print(" + repr(reply) + ")",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )

    server = env.Server(StandIn(), port=43123)
    with patch.object(env.isolated_env, "port_open", return_value=False):
        start = time.monotonic()
        try:
            server.start("F5", timeout=0.05)
        except env.IsolationError:
            elapsed = time.monotonic() - start
            print("Late reply rejected in", round(elapsed, 3), "s")
            return elapsed < 0.45
        finally:
            if server.child:
                if server.child.poll() is None:
                    server.child.kill()
                server.child.communicate(timeout=3)
    print("FAIL  50 ms timeout accepted READY after", round(time.monotonic() - start, 3), "s")
    return False


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="probe-runner-") as tmp:
        directory = Path(tmp).resolve()
        if directory.is_relative_to(root):
            raise SystemExit("Run with TMPDIR outside the repository")
        results = [fail_closed(directory), late_ready(directory)]
        sys.exit(0 if all(results) else 1)
