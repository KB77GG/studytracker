"""Local regression check for a stop callback while the main worker enters Event.wait.
No app, database, credentials or real requests. Only the disposable worker receives its own signal.
"""

import faulthandler
import signal
import subprocess
import sys
import threading
from pathlib import Path
from unittest.mock import patch

ENTRY = Path.cwd() / "docs/reviews/student-practice-pwa1-20261219"


def worker(mode):
    sys.path.insert(0, str(ENTRY))
    import pwa1_child

    def app(environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"ok"]

    original = threading.Condition.wait
    sent = False

    def scheduled_wait(self, timeout=None):
        nonlocal sent
        if not sent and threading.current_thread() is threading.main_thread() and timeout == 0.5:
            sent = True
            print("ENTERING_WAIT", flush=True)
            if mode == "interrupt":
                signal.raise_signal(signal.SIGTERM)
        return original(self, timeout)

    faulthandler.dump_traceback_later(2)
    try:
        with patch.object(threading.Condition, "wait", scheduled_wait):
            pwa1_child.serve(app, 0, 0.3, {})
    finally:
        faulthandler.cancel_dump_traceback_later()
    print("WORKER_DONE", flush=True)


def test(mode):
    try:
        child = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), mode],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=4,
        )
        print(
            mode,
            "exit",
            child.returncode,
            "entered wait",
            b"ENTERING_WAIT" in child.stdout,
            "normal stop",
            b"WORKER_DONE" in child.stdout,
        )
        return child.returncode == 0 and b"WORKER_DONE" in child.stdout
    except subprocess.TimeoutExpired as exc:
        err = exc.stderr or b""
        print(
            mode,
            "timed out, worker reaped",
            "entered wait",
            b"ENTERING_WAIT" in (exc.stdout or b""),
            "callback in Event.set",
            b"in set" in err,
            "blocked acquiring lock",
            b"in __enter__" in err,
        )
        return False


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.exit(0 if all([test("control"), test("interrupt")]) else 1)
    worker(sys.argv[1])
