"""PWA-1.1 runner, comparator and parser tests, with the PWA-1.2 additions. Synthetic only.

No StudyTracker app, browser, network request or HTTPS site: children are one-line Python stand-ins
(BackendStops runs the real serve loop with a one-line WSGI app), ports are local test sockets, and
every temporary file stays under TMPDIR (outside the checkout).
PWA-1.2: StopSignalTiming, StopHandler, ServeExitCodes (stopping and exit codes), HttpsMalformed and
ConfigOwnership (the HTTPS inputs), BrowserCounterexamples (a one-route Flask stand-in, never the app).
``check`` runs this as the static step ``pwa1_unit``; it can also be run alone:

    $P -B docs/reviews/student-practice-pwa1-20261219/pwa1_unit.py
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pwa1_check as check  # noqa: E402
import pwa1_compare as compare  # noqa: E402
import pwa1_env as env  # noqa: E402
import pwa1_https  # noqa: E402
import pwa1_probe as probe  # noqa: E402
import pwa1_serve  # noqa: E402

ROOT = HERE.parents[2]
STEP_SELFCHECK = check.step_selfcheck  # the real judge, kept before any patching


def quiet():
    stack = contextlib.ExitStack()
    stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
    stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
    return stack


def scratch(test: unittest.TestCase) -> Path:
    folder = Path(tempfile.mkdtemp(prefix="pwa1-unit-")).resolve()
    if folder.is_relative_to(ROOT):
        raise RuntimeError("TMPDIR must be outside the checkout")
    test.addCleanup(env.remove_tree, folder)
    return folder


# --------------------------------------------------------------------------- 1. fail closed


class FailClosed(unittest.TestCase):
    """A failed, timed-out or skipped isolation self-check starts nothing that needs isolation."""

    def run_check(self, selfcheck, skip=()):
        out = scratch(self)
        calls = []

        def dependent(name):
            def step(runner, *_args, **_kw):
                calls.append(name)
                runner.record(name, "pass", "synthetic stand-in")

            return step

        def static(name):
            def step(runner, *_args):
                calls.append(name)
                runner.record(name, "pending", "synthetic")

            return step

        patches = [
            mock.patch.object(check, "preflight_env", return_value=[]),
            mock.patch.object(check, "step_selfcheck", side_effect=selfcheck),
            mock.patch.object(check.Runner, "run", side_effect=AssertionError("unexpected launch")),
            mock.patch.object(check, "step_https_contract", side_effect=static("https_contract")),
            mock.patch.object(check, "step_https_site", side_effect=static("https_site")),
            mock.patch.object(check, "step_devices", side_effect=static("devices")),
            mock.patch.object(check, "leftover_processes", return_value=[]),
        ]
        for name in ("step_unit", "step_d0", "step_server_tests", "step_browser", "step_compare",
                     "step_legacy_cdn"):
            patches.append(mock.patch.object(check, name, side_effect=dependent(name)))
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        args = SimpleNamespace(skip=list(skip), require_webkit=False)
        with quiet():
            rc = check.run_worktree(args, out)
        summary = json.loads((out / "summary.json").read_text())
        return rc, summary, calls

    def assert_stopped(self, summary, calls):
        launched = [c for c in calls if c not in ("https_contract", "https_site", "devices")]
        self.assertEqual(launched, [], "steps that need isolation must not run")
        rows = {s["name"]: s for s in summary["steps"]}
        for name in ("pwa1_unit", "d0_acceptance", "pwa1_server_tests", "browser_chromium", "compare_clean"):
            self.assertEqual(rows[name]["status"], "blocked")
            self.assertTrue(rows[name].get("not_run"))
        self.assertEqual(summary["cleanup"]["problems"], [])

    def test_failed_selfcheck_stops_d0_and_later_steps(self):
        rc, summary, calls = self.run_check(lambda r, *_: r.record("pwa1_selfcheck", "fail", "synthetic"))
        self.assertEqual(rc, 1)
        self.assertTrue(summary["verdict"].startswith("PWA1_TEST_FAILED pwa1_selfcheck"))
        self.assert_stopped(summary, calls)

    def test_timed_out_selfcheck_stops_later_steps(self):
        def timed_out(runner, *_):
            with mock.patch.object(check.Runner, "run", return_value=(None, "", 900.0)):
                STEP_SELFCHECK(runner, ROOT, sys.executable)

        rc, summary, calls = self.run_check(timed_out)
        self.assertEqual(rc, 1)
        self.assertIn("pwa1_selfcheck", summary["verdict"])
        self.assert_stopped(summary, calls)

    def test_skipped_selfcheck_cannot_confirm_isolation(self):
        rc, summary, calls = self.run_check(lambda *_: None, skip=["pwa1_selfcheck"])
        self.assertEqual(rc, 2)
        self.assertNotEqual(summary["verdict"], "PWA1_LOCAL_PASS")
        self.assert_stopped(summary, calls)

    def test_passing_selfcheck_lets_the_next_step_run(self):
        rc, summary, calls = self.run_check(lambda r, *_: r.record("pwa1_selfcheck", "pass", "synthetic"))
        self.assertIn("step_unit", calls)
        self.assertIn("step_d0", calls)
        self.assertIn("step_browser", calls)
        self.assertNotIn("not_run", json.dumps(summary["steps"]))


class SelfcheckCounts(unittest.TestCase):
    """The terminal summary and selfcheck.json must list the same checks."""

    def judge(self, printed: list[str], stored: list[str]) -> dict:
        out = scratch(self)
        runner = check.Runner(out, out / "work", {})
        (out / "selfcheck").mkdir()
        (out / "selfcheck" / "selfcheck.json").write_text(json.dumps({"checks": dict.fromkeys(stored, True)}))
        log = "\n".join([f"PASS {n}" for n in printed]
                        + [f"selfcheck: {len(printed)}/{len(printed)} checks, evidence x", "PWA1_SELFCHECK_OK"])
        with mock.patch.object(check.Runner, "run", return_value=(0, log, 1.0)), quiet():
            STEP_SELFCHECK(runner, ROOT, sys.executable)
        return runner.steps[-1]

    def test_terminal_and_json_agree(self):
        names = [f"check_{i}" for i in range(check.SELFCHECK_MIN)]
        self.assertEqual(self.judge(names, names)["status"], "pass")

    def test_terminal_shows_one_more_check_than_the_json(self):
        names = [f"check_{i}" for i in range(check.SELFCHECK_MIN)]
        self.assertEqual(self.judge(names + ["evidence_has_no_login_material"], names)["status"], "fail")


# --------------------------------------------------------------------------- 1. READY deadline


class StandIn:
    """The parts of pwa1_env.Run that Server.start uses, with a one-line child."""

    def __init__(self, folder: Path, script: str):
        self.data, self.script, self.collected = folder, script, []

    def use_preset(self, _name):
        pass

    def collect(self, code, err):
        self.collected.append(code)

    def spawn(self, *_args, port):
        reply = "READY " + json.dumps({"port": port, "database": str(self.data / "app.sqlite")})
        code = self.script.replace("REPLY", repr(reply))
        return subprocess.Popen([sys.executable, "-B", "-c", code], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ReadyDeadline(unittest.TestCase):
    def server(self, script: str, port: int | None = None) -> env.Server:
        server = env.Server(StandIn(scratch(self), script), port=port or free_port())
        self.addCleanup(lambda: server.child and server.child.kill())
        return server

    def assert_refused(self, server, seconds, **kw):
        started = time.monotonic()
        with self.assertRaises(env.IsolationError) as caught:
            server.start("F5", **kw)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, seconds)
        self.assertIsNone(server.child, "the refused child is discarded")
        self.assertTrue(server.run.collected and server.run.collected[-1] is not None, "the child was reaped")
        return str(caught.exception), elapsed

    def test_50ms_deadline_refuses_a_500ms_ready(self):
        server = self.server("import time; time.sleep(.5); print(REPLY, flush=True)")
        message, elapsed = self.assert_refused(server, 0.45, timeout=0.05)
        self.assertIn("deadline", message)

    def test_silent_child_is_refused_at_the_deadline(self):
        server = self.server("import time; time.sleep(30)")
        self.assert_refused(server, 2.0, timeout=0.3)

    def test_child_exiting_before_ready(self):
        server = self.server("print('starting'); raise SystemExit(3)")
        message, _ = self.assert_refused(server, 5.0, timeout=5)
        self.assertIn("exited before READY", message)

    def test_normal_ready_is_accepted_and_stops_cleanly(self):
        server = self.server("import time; print(REPLY, flush=True); time.sleep(30)")
        ready = server.start("F5", timeout=10)
        self.assertEqual(ready["port"], server.port)
        self.assertIsNotNone(server.child)
        server.stop(timeout=5)
        self.assertIsNone(server.child)

    def test_cancel_ends_the_wait_and_stops_only_this_child(self):
        server = self.server("import time; time.sleep(30)")
        at = time.monotonic() + 0.2
        message, _ = self.assert_refused(server, 2.0, timeout=60, cancel=lambda: time.monotonic() > at)
        self.assertIn("cancelled", message)

    def test_interrupt_during_the_wait_reaps_the_child(self):
        server = self.server("import time; time.sleep(30)")
        at = time.monotonic() + 0.2

        def interrupt():
            if time.monotonic() > at:
                raise KeyboardInterrupt("signal 15")
            return False

        with self.assertRaises(KeyboardInterrupt):
            server.start("F5", timeout=60, cancel=interrupt)
        self.assertIsNone(server.child)
        self.assertTrue(server.run.collected)

    def test_port_in_use_is_left_alone(self):
        holder = socket.socket()
        self.addCleanup(holder.close)
        holder.bind(("127.0.0.1", 0))
        holder.listen()
        port = holder.getsockname()[1]
        server = self.server("print(REPLY, flush=True)", port=port)
        with self.assertRaises(env.IsolationError) as caught:
            server.start("F5", timeout=5)
        self.assertIn("nothing was stopped", str(caught.exception))
        self.assertIsNone(server.child, "no child was started")
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            pass  # the other listener still answers


# --------------------------------------------------------------------------- 1. serve lifetime


class ServeLifetime(unittest.TestCase):
    def test_duration_must_be_bounded(self):
        for duration in (0, -5, pwa1_serve.MAX_SECONDS + 1):
            args = SimpleNamespace(duration=duration, out=str(scratch(self) / "new"), port=None, profile="off",
                                   ref=None)
            with quiet():
                self.assertEqual(pwa1_serve.serve(args), 2)
            self.assertFalse(Path(args.out).exists(), "nothing was created")

    def answer(self, out: Path, ok, *, state="ready"):
        def respond():
            for _ in range(100):
                request = out / pwa1_serve.CONTROL
                if request.exists():
                    _, _, nonce = request.read_text().partition(" ")
                    request.unlink()
                    status = {"state": state, "switch": {"nonce": nonce, "ok": ok, "reason": "synthetic"}}
                    (out / pwa1_serve.STATUS).write_text(json.dumps(status))
                    return
                time.sleep(0.05)

        thread = threading.Thread(target=respond, daemon=True)
        thread.start()
        return thread

    def switch(self, out: Path) -> int:
        with quiet():
            return pwa1_serve.switch(SimpleNamespace(out=str(out), profile="desk"))

    def ready_dir(self) -> Path:
        out = scratch(self)
        (out / pwa1_serve.STATUS).write_text(json.dumps({"state": "ready"}))
        return out

    def test_switch_waits_for_confirmation(self):
        out = self.ready_dir()
        self.answer(out, True)
        self.assertEqual(self.switch(out), 0)

    def test_switch_reports_a_refusal(self):
        out = self.ready_dir()
        self.answer(out, False)
        self.assertEqual(self.switch(out), 1)

    def test_switch_request_is_never_written_in_place(self):
        """PWA-1.2: the serve loop polls for switch.request; a request written in place can be read
        empty between truncate and write (seen once in 24 switching drills: 'unknown preset')."""
        out = self.ready_dir()
        written, real = [], Path.write_text

        def spy(path, *a, **k):
            written.append(path.name)
            return real(path, *a, **k)

        with mock.patch.object(Path, "write_text", spy):
            self.answer(out, True)
            self.assertEqual(self.switch(out), 0)
        self.assertNotIn(pwa1_serve.CONTROL, written, "a reader could see it half written")
        self.assertIn(pwa1_serve.CONTROL + ".tmp", written)

    def test_switch_without_answer_withdraws_the_request(self):
        out = self.ready_dir()
        with mock.patch.object(pwa1_serve, "SWITCH_WAIT", 1):
            self.assertEqual(self.switch(out), 2)
        self.assertFalse((out / pwa1_serve.CONTROL).exists())


# The real pwa1_child.serve loop with a one-line WSGI app (no StudyTracker app, no database).
BACKEND = """
import signal, socket, sys, threading, time
sys.path.insert(0, HERE)
import pwa1_child
def app(environ, start_response):
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"ok"]
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
mode, mark = sys.argv[1], sys.argv[2]
if mode == "signal-elsewhere":
    def poke():
        time.sleep(0.5)
        signal.pthread_kill(threading.get_ident(), signal.SIGTERM)  # delivered to this thread, not main
        time.sleep(60)
    threading.Thread(target=poke, daemon=True).start()
started = time.monotonic()
pwa1_child.serve(app, port, 1.0 if mode == "duration" else 0, {})
open(mark, "w").write("%.2f" % (time.monotonic() - started))
"""


class BackendStops(unittest.TestCase):
    """The serving child's own loop: a SIGTERM that the kernel hands to a thread other than the
    main one, the planned duration, and a supervisor that vanishes must each end it promptly, so
    the supervisor never has to kill it and lose its report (seen once in a full browser run)."""

    def start(self, mode: str, folder: Path, *, via_parent: bool = False):
        script, mark = folder / "backend.py", folder / "stopped"
        script.write_text(f"HERE = {str(HERE)!r}\n" + BACKEND)
        cmd = [sys.executable, "-B", str(script), mode, str(mark)]
        if via_parent:  # a parent that starts the backend and dies at once without cleanup
            # It waits for READY (the backend is serving), then exits without any cleanup.
            launcher = ("import subprocess, sys, os; p = subprocess.Popen(sys.argv[1:], stdout=subprocess.PIPE, "
                        "stderr=subprocess.DEVNULL, text=True); print(p.pid, flush=True); "
                        "ready = p.stdout.readline().startswith('READY '); print(ready, flush=True); os._exit(0)")
            done = subprocess.run([sys.executable, "-B", "-c", launcher, *cmd], timeout=30, check=True,
                                  capture_output=True, text=True)
            pid, ready = done.stdout.split()
            pid = int(pid)

            def reap():  # only this test's own backend, and only if it is still there
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, 9)

            self.addCleanup(reap)
            self.assertEqual(ready, "True", "the backend was serving before its supervisor died")
            return None, mark
        child = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (child.poll() is None and child.kill(), child.wait(timeout=10), child.stderr.close()))
        return child, mark

    def wait_for(self, mark: Path, limit: float) -> float | None:
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if mark.exists() and mark.read_text():
                return float(mark.read_text())
            time.sleep(0.05)
        return None

    def test_sigterm_on_another_thread_stops_the_backend(self):
        child, mark = self.start("signal-elsewhere", scratch(self))
        took = self.wait_for(mark, 8)
        self.assertIsNotNone(took, "the backend did not stop after a SIGTERM on a non-main thread")
        self.assertLess(took, 3)
        self.assertEqual(child.wait(timeout=10), 0)

    def test_duration_ends_the_backend(self):
        child, mark = self.start("duration", scratch(self))
        took = self.wait_for(mark, 8)
        self.assertIsNotNone(took)
        self.assertGreaterEqual(took, 0.9)
        self.assertLess(took, 3)
        self.assertEqual(child.wait(timeout=10), 0)

    def test_vanished_supervisor_ends_the_backend(self):
        _, mark = self.start("forever", scratch(self), via_parent=True)
        took = self.wait_for(mark, 8)
        self.assertIsNotNone(took, "the backend outlived its supervisor")
        self.assertLess(took, 3)


# --------------------------------------------------------------------------- 1. PWA-1.2 stop signal exactly at the wait

# The serving loop's only wait is pwa1_child._pause. The worker schedules SIGTERM inside that wait, on
# the main thread, the place where PWA-1.1's handler (Event.set) blocked on the lock the waiting main
# thread already held. "old" runs PWA-1.1's loop verbatim under the same schedule (its wait is
# Condition.wait(0.5)), to prove the schedule really reaches the deadlock that the new loop avoids.
TIMED_WORKER = """
import faulthandler, signal, socket, sys, threading, time
sys.path.insert(0, HERE)
import pwa1_child
mode = sys.argv[1]
def app(environ, start_response):
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"ok"]
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
stop = pwa1_child.StopRequest()
fired = {}
def schedule(real):
    def wait(*args, **kwargs):
        if not fired and threading.current_thread() is threading.main_thread():
            fired["at"] = time.monotonic()
            print("ENTERING_WAIT", flush=True)
            if mode != "control":
                signal.raise_signal(signal.SIGTERM)  # the handler runs here, inside the wait
                print("HANDLER_RETURNED", flush=True)
        return real(*args, **kwargs)
    return wait
faulthandler.dump_traceback_later(2.5)
started = time.monotonic()
if mode == "old":
    original = threading.Condition.wait
    def condition_wait(self, timeout=None):
        if timeout == 0.5:
            return schedule(original)(self, timeout)
        return original(self, timeout)
    threading.Condition.wait = condition_wait
    event = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: event.set())
    while not event.wait(0.5):
        if time.monotonic() - started > 1.5:
            break
    delivered = event.is_set()
else:
    stop.install()
    pwa1_child._pause = schedule(pwa1_child._pause)
    pwa1_child.serve(app, port, 0.6 if mode == "control" else 0, {}, stop)
    delivered = stop.signum == signal.SIGTERM
faulthandler.cancel_dump_traceback_later()
done = time.monotonic()
print("SIGNAL_DELIVERED" if delivered else "NO_SIGNAL", flush=True)
print("WORKER_DONE %.3f %.3f" % (done - started, done - fired.get("at", done)), flush=True)
"""


class StopSignalTiming(unittest.TestCase):
    """Control and scheduled-signal groups for the serving loop (replaces stop_timing.py, whose
    Condition.wait(0.5) the new loop no longer has: a run that never reaches its trigger proves
    nothing, so every group here asserts that the trigger was reached)."""

    def worker(self, mode: str, limit: float = 6) -> dict:
        folder = scratch(self)
        script = folder / "worker.py"
        script.write_text(f"HERE = {str(HERE)!r}\n" + TIMED_WORKER)
        try:
            done = subprocess.run([sys.executable, "-B", str(script), mode], capture_output=True, text=True,
                                  timeout=limit, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as error:  # subprocess.run kills and reaps the worker
            out = error.stdout.decode() if isinstance(error.stdout, bytes) else (error.stdout or "")
            err = error.stderr.decode() if isinstance(error.stderr, bytes) else (error.stderr or "")
            return {"rc": None, "out": out, "err": err}
        return {"rc": done.returncode, "out": done.stdout, "err": done.stderr}

    @staticmethod
    def timing(out: str) -> tuple[float, float] | None:
        for line in out.splitlines():
            if line.startswith("WORKER_DONE "):
                total, after = line.split()[1:]
                return float(total), float(after)
        return None

    def test_control_reaches_the_wait_and_ends_by_its_duration(self):
        got = self.worker("control")
        self.assertEqual(got["rc"], 0, got["err"][-400:])
        self.assertIn("ENTERING_WAIT", got["out"], "the control group must reach the scheduled wait")
        self.assertIn("NO_SIGNAL", got["out"])
        total, _ = self.timing(got["out"])
        self.assertGreaterEqual(total, 0.55, "the control ends by its 0.6 s duration, not by a signal")
        self.assertNotIn("Timeout (", got["err"], "no hang dump")

    def test_signal_inside_the_wait_is_delivered_and_the_loop_ends_on_time(self):
        got = self.worker("interrupt")
        self.assertEqual(got["rc"], 0, got["err"][-400:])
        for mark in ("ENTERING_WAIT", "HANDLER_RETURNED", "SIGNAL_DELIVERED"):
            self.assertIn(mark, got["out"], mark)
        _, after = self.timing(got["out"])
        import pwa1_child

        self.assertLess(after, pwa1_child.POLL + 1.0, "stopped within one poll of the signal (plus shutdown)")
        self.assertNotIn("Timeout (", got["err"], "the faulthandler hang dump never fired: no lock wait")

    def test_the_same_schedule_deadlocks_the_pwa11_loop(self):
        got = self.worker("old", limit=4)
        self.assertIn("ENTERING_WAIT", got["out"], "the old loop reached the scheduled wait")
        self.assertNotIn("HANDLER_RETURNED", got["out"], "PWA-1.1's handler never returned")
        self.assertIsNone(got["rc"], "the old loop hung until the harness killed it")
        self.assertIn("in set", got["err"], "the hang dump shows the handler inside Event.set")


class StopBeforeHandler(unittest.TestCase):
    """A stop sent in the first moments of a child, before its interpreter has installed the stop
    handler (seen in the switching drill: SIGTERM 0.00 s after spawn, exit -15, no report). Children
    are started with SIGTERM/SIGINT blocked; StopRequest.install() unblocks them once its handler is
    in place, so such a stop stays pending and is handled, not fatal."""

    # A child whose start-up takes 0.3 s before it installs the real StopRequest; 75 when the stop
    # reached the handler, 0 when it never came. The default action instead ends it with -15.
    STANDIN = (
        "import sys, time; time.sleep(0.3); sys.path.insert(0, {here!r}); import pwa1_child; "
        "s = pwa1_child.StopRequest().install(); time.sleep(0.05); sys.exit(75 if s.requested else 0)"
    )

    def standin(self) -> list[str]:
        return [sys.executable, "-B", "-c", self.STANDIN.format(here=str(HERE))]

    def test_plain_spawn_dies_on_an_early_stop_control(self):
        child = subprocess.Popen(self.standin(), stdin=subprocess.DEVNULL, start_new_session=True)
        result, again = env.stop_child(child, grace=5)
        self.assertIsNone(again)
        self.assertEqual(result["exit"], -15, "the race exists without the blocked start")

    def test_stoppable_spawn_keeps_an_early_stop_for_the_handler(self):
        for _ in range(3):
            child = env.spawn_stoppable(self.standin(), stdin=subprocess.DEVNULL, start_new_session=True)
            result, again = env.stop_child(child, grace=5)
            self.assertIsNone(again)
            self.assertEqual((result["exit"], result["forced"]), (75, False), result)
        self.assertEqual(signal_mask(), set(), "the supervisor's own mask is restored")

    def test_run_spawn_starts_every_child_that_way(self):
        seen = []

        def popen(*_a, **_k):
            seen.append(signal_mask())
            return SimpleNamespace(pid=0)

        fake = SimpleNamespace(tree=HERE, data=HERE, flags=[], mutation=None, serve_mutation=None, ports=[],
                               children=[], child_env=lambda: {})
        with mock.patch.object(env.subprocess, "Popen", side_effect=popen):
            env.Run.spawn(fake, "serve", port=1)
        self.assertEqual(seen, [{"SIGINT", "SIGTERM"}])
        self.assertEqual(signal_mask(), set())

    def test_install_unblocks_once_the_handler_is_in_place(self):
        import signal as _signal

        import pwa1_child

        for sig in (_signal.SIGTERM, _signal.SIGINT):
            self.addCleanup(_signal.signal, sig, _signal.getsignal(sig))
        self.addCleanup(_signal.pthread_sigmask, _signal.SIG_SETMASK, _signal.pthread_sigmask(_signal.SIG_BLOCK, []))
        _signal.pthread_sigmask(_signal.SIG_BLOCK, {_signal.SIGTERM, _signal.SIGINT})
        stop = pwa1_child.StopRequest().install()
        self.assertEqual(signal_mask(), set())
        self.assertIs(_signal.getsignal(_signal.SIGTERM).__self__, stop)


def signal_mask() -> set[str]:
    import signal as _signal

    return {s.name for s in _signal.pthread_sigmask(_signal.SIG_BLOCK, []) if s in (_signal.SIGTERM, _signal.SIGINT)}


class StopHandler(unittest.TestCase):
    """What the handler itself does, observed with sys.setprofile: no call into any other function,
    so no lock, no Event, no I/O and nothing that can block or re-enter."""

    @staticmethod
    def calls(handler) -> list[str]:
        seen, inside = [], [False]

        def profile(frame, event, arg):
            if frame.f_code is handler.__code__ and event in ("call", "return"):
                inside[0] = event == "call"
            elif inside[0] and event == "c_call":
                seen.append(getattr(arg, "__qualname__", repr(arg)))
            elif inside[0] and event == "call":
                seen.append(frame.f_code.co_qualname)

        sys.setprofile(profile)
        try:
            handler(15, None)
        finally:
            sys.setprofile(None)
        return seen

    def test_the_stop_handler_calls_nothing(self):
        import pwa1_child

        stop = pwa1_child.StopRequest()
        self.assertEqual(self.calls(stop.handler), [])
        self.assertEqual(stop.signum, 15)
        self.assertEqual(self.calls(stop.handler), [], "a second signal is a no-op too")
        self.assertEqual(stop.signum, 15, "the first signal is kept")

    def test_the_probe_sees_the_pwa11_handler_take_a_lock(self):
        event = threading.Event()

        def old(*_):
            event.set()

        seen = self.calls(old)
        self.assertIn("Event.set", seen)
        self.assertTrue(any("__enter__" in name or "acquire" in name for name in seen), seen)

    def test_serve_supervisor_handler_calls_nothing(self):
        # pwa1_serve installs its own request_stop; it must be just as inert. Read it off a serve()
        # call that returns before starting anything (bad --duration would return before installing,
        # so use a bad --stop-grace after the duration check instead).
        captured = {}
        real = pwa1_serve.signal.signal

        def keep(sig, handler):
            captured[sig] = handler
            return real(sig, signal_default(sig))

        args = SimpleNamespace(duration=5, stop_grace=0.5, out=str(scratch(self) / "new"), port=None, profile="off",
                               ref=None)
        with mock.patch.object(pwa1_serve.signal, "signal", keep), mock.patch.dict(os.environ, {}), quiet():
            self.assertEqual(pwa1_serve.serve(args), 2)
        self.assertEqual(captured, {}, "a refused --stop-grace returns before any handler is installed")
        args.stop_grace = 2
        with mock.patch.object(pwa1_serve.signal, "signal", keep), mock.patch.dict(os.environ, {}), \
                mock.patch.object(pwa1_serve.E, "fresh_output", side_effect=RuntimeError("stop here")), quiet():
            with self.assertRaises(RuntimeError):
                pwa1_serve.serve(args)
        handler = captured[pwa1_serve.signal.SIGTERM]
        self.assertEqual(self.calls(handler), [])


def signal_default(sig):
    import signal as _signal

    return _signal.getsignal(sig)


# --------------------------------------------------------------------------- 1. PWA-1.2 serve: one exit code


class FakeRun:
    """pwa1_env.Run for pwa1_serve.serve without an app: counts children and missing reports the way
    Environment.close does, and records stops the way Run.stops does."""

    def __init__(self, folder: Path, seed_mode: str = "ok"):
        self.root = folder / "root"
        self.root.mkdir()
        self.tree = self.data = folder
        self.secret, self.label, self.seed_mode = "fake-secret", "fake", seed_mode
        self.stops, self.children, self.missing = [], 0, 0

    def seed(self, *, cancel=None, timeout=600, on_spawn=None):
        import signal as _signal

        if self.seed_mode == "cancel_before":
            _signal.raise_signal(_signal.SIGTERM)
            if cancel():
                raise env.Cancelled("preparation cancelled before the seed child was started")
        self.children += 1
        on_spawn(SimpleNamespace(pid=os.getpid()))
        if self.seed_mode == "cancel_during":
            _signal.raise_signal(_signal.SIGTERM)
            self.stops.append({"why": "seed cancelled", "exit": 75, "forced": False, "report": True})
            raise env.Cancelled("preparation cancelled while seeding")
        users = {k: {"username": f"pwa1_{k}"} for k in ("a", "b", "c", "unbound", "disabled")}
        return {"password": "fake-password", "classroom_passcode": "fake-code", "pwa1": {"users": users}}

    def close(self) -> dict:
        return {"children": self.children, "children_with_missing_report": self.missing, "ok": self.missing == 0,
                "temp_root_removed": True, "ports_closed": True, "leftover_processes": [],
                "non_loopback_attempts": 0, "repo_state_changed": []}


class FakeServer:
    plan: list = []  # one entry per start(): ready | cancel | cancel_forced | until_cancel

    def __init__(self, run, port=None):
        self.run, self.port, self.child = run, port or 1, None
        self.origin = f"http://127.0.0.1:{self.port}"
        self.out = None

    def start(self, preset, *, duration=0, timeout=90, cancel=None, on_spawn=None):
        import signal as _signal

        step = FakeServer.plan.pop(0)
        if cancel():
            raise env.Cancelled("start cancelled before the backend was started")
        self.run.children += 1
        child = SimpleNamespace(pid=os.getpid(), poll=lambda: None, returncode=None)
        on_spawn(child)
        if step == "ready":
            self.child = child
            if FakeServer.plan and self.out is not None:
                (self.out / pwa1_serve.CONTROL).write_text("desk 0123")
            return {"port": self.port}
        if step == "until_cancel":
            while not cancel():
                time.sleep(0.05)
        else:
            _signal.raise_signal(_signal.SIGTERM)
        forced = step == "cancel_forced"
        self.run.missing += forced
        self.run.stops.append({"why": "start cancelled", "exit": -9 if forced else 75, "forced": forced,
                               "report": not forced})
        raise env.Cancelled("start cancelled")

    def stop(self, timeout=None):
        if self.child is None:
            return 0
        self.child = None
        self.run.stops.append({"why": "stop", "exit": 0, "forced": False, "report": True})
        return 0


class ServeExitCodes(unittest.TestCase):
    """status.json ``exit`` and the process exit code are one decision, made after the residue check."""

    def setUp(self):
        import signal as _signal

        for sig in (_signal.SIGINT, _signal.SIGTERM):
            self.addCleanup(_signal.signal, sig, _signal.getsignal(sig))
        patcher = mock.patch.dict(os.environ, {})
        patcher.start()
        self.addCleanup(patcher.stop)

    def serve(self, plan, *, seed_mode="ok", duration=30.0, write_ok=True):
        folder = scratch(self)
        out = folder / "out"
        FakeServer.plan = list(plan)
        holder = {}

        def make_run(**_):
            holder["run"] = FakeRun(folder, seed_mode)
            return holder["run"]

        def make_server(run, port=None):
            server = FakeServer(run, port)
            server.out = out
            return server

        real_write = pwa1_serve._write_status

        def write(target, **fields):
            if not write_ok and fields.get("state") == "stopped":
                real_write(target, **{k: v for k, v in fields.items() if k != "exit"})
                return False
            return real_write(target, **fields)

        args = SimpleNamespace(duration=duration, stop_grace=2, out=str(out), port=None, profile="off", ref=None)
        with mock.patch.object(pwa1_serve.E, "Run", side_effect=make_run), \
                mock.patch.object(pwa1_serve.E, "Server", side_effect=make_server), \
                mock.patch.object(pwa1_serve, "_operator_sheet"), \
                mock.patch.object(pwa1_serve, "_write_status", side_effect=write), quiet():
            code = pwa1_serve.serve(args)
        status = json.loads((out / pwa1_serve.STATUS).read_text())
        return code, status

    def assert_one_code(self, code, status, expected):
        self.assertEqual(code, expected)
        self.assertEqual(status.get("exit"), expected, "status.json exit is the process exit code")
        self.assertEqual(status["state"], "stopped")

    def test_cancel_while_starting_with_the_report_is_a_clean_stop(self):
        code, status = self.serve(["cancel"])
        self.assert_one_code(code, status, 0)
        self.assertEqual((status["outcome"], status["phase"], status["signal"]), ("cancelled", "starting", "SIGTERM"))
        self.assertEqual(status["residue"]["children"], 2)
        self.assertEqual(status["residue"]["children_with_missing_report"], 0)
        self.assertEqual([s["exit"] for s in status["stops"]], [75])
        self.assertEqual(status["reasons"], [])

    def test_cancel_while_starting_that_had_to_kill_fails_with_its_reason(self):
        code, status = self.serve(["cancel_forced"])
        self.assert_one_code(code, status, 1)
        self.assertEqual(status["outcome"], "failed")
        self.assertTrue(any("report(s) missing" in r for r in status["reasons"]), status["reasons"])
        self.assertTrue(any("killed after" in r for r in status["reasons"]), status["reasons"])

    def test_cancel_before_any_child_invents_no_report(self):
        code, status = self.serve([], seed_mode="cancel_before")
        self.assert_one_code(code, status, 0)
        self.assertEqual((status["outcome"], status["phase"]), ("cancelled", "preparing"))
        self.assertEqual(status["residue"]["children"], 0)
        self.assertEqual(status["residue"]["children_with_missing_report"], 0)
        self.assertEqual(status["stops"], [])

    def test_cancel_while_seeding_keeps_the_seed_report(self):
        code, status = self.serve([], seed_mode="cancel_during")
        self.assert_one_code(code, status, 0)
        self.assertEqual(status["step"], "done")
        self.assertEqual(status["residue"]["children"], 1)
        self.assertEqual([s["report"] for s in status["stops"]], [True])

    def test_cancel_during_a_switch_is_a_clean_stop_and_answers_the_switch(self):
        code, status = self.serve(["ready", "cancel"])
        self.assert_one_code(code, status, 0)
        self.assertEqual((status["outcome"], status["phase"]), ("cancelled", "switching"))
        self.assertEqual(status["switch"], {"nonce": "0123", "ok": False, "reason": "cancelled"})
        self.assertEqual(status["residue"]["children"], 3)

    def test_duration_ending_before_ready_is_a_failure(self):
        code, status = self.serve(["until_cancel"], duration=0.5)
        self.assert_one_code(code, status, 1)
        self.assertIsNone(status["signal"])
        self.assertTrue(any("--duration ended" in r for r in status["reasons"]), status["reasons"])

    def test_ready_then_duration_is_a_clean_stop(self):
        code, status = self.serve(["ready"], duration=1.0)
        self.assert_one_code(code, status, 0)
        self.assertEqual(status["outcome"], "stopped")

    def test_unwritable_final_status_is_a_failure(self):
        code, status = self.serve(["cancel"], write_ok=False)
        self.assertEqual(code, 1, "a final status that could not be written never passes")
        self.assertNotIn("exit", status, "the outer drill records the real result")


# --------------------------------------------------------------------------- 4. comparator


def paths(base, cand):
    return [d["path"] for d in compare.differences(base, cand, "today")]


class Comparator(unittest.TestCase):
    def test_structure_changes_are_found(self):
        self.assertEqual(paths({"tasks": []}, {}), ["today", "today.tasks"])
        self.assertEqual(paths({"tasks": []}, {"tasks": {}}), ["today.tasks"])
        self.assertIn("today.tasks", paths({"tasks": [1]}, {}))
        self.assertEqual(paths({"tasks": [1, 2]}, {"tasks": [1]}), ["today.tasks", "today.tasks[1]"])
        self.assertEqual(paths({"tasks": [1, 2]}, {"tasks": [2, 1]}), ["today.tasks[0]", "today.tasks[1]"])

    def test_missing_null_and_empty_are_different(self):
        self.assertEqual(paths({"note": None}, {}), ["today", "today.note"])
        self.assertEqual(paths({"note": None}, {"note": ""}), ["today.note"])
        self.assertEqual(paths({"note": "<absent>"}, {}), ["today", "today.note"])
        self.assertEqual(paths({"n": 1}, {"n": 1.0}), ["today.n"])
        self.assertEqual(paths({"n": 1}, {"n": True}), ["today.n"])

    def test_equivalent_values_are_equal(self):
        self.assertEqual(paths({"a": 1, "b": {"x": [1, {"k": None}]}}, {"b": {"x": [1, {"k": None}]}, "a": 1}), [])
        self.assertEqual(paths({"tasks": []}, {"tasks": []}), [])

    def test_one_change_is_located_exactly(self):
        base = {"groups": {"today": [{"id": 7, "status": "pending", "steps": [{"n": 1}, {"n": 2}]}]}}
        cand = json.loads(json.dumps(base))
        cand["groups"]["today"][0]["steps"][1]["n"] = 3
        diffs = compare.differences(base, cand, "today")
        self.assertEqual([(d["path"], d["base"], d["candidate"]) for d in diffs],
                         [("today.groups.today[0].steps[1].n", "2", "3")])


class Addresses(unittest.TestCase):
    def setUp(self):
        self.p = probe.Probe(None, {"pwa1": {"tasks": {"a": {"reading": {"id": 5, "reading_access_token": "tok-123456"}}}}})

    def test_query_order_and_test_origin_are_the_only_normalisation(self):
        self.assertEqual(self.p.canon("/x?b=2&a=1"), self.p.canon("/x?a=1&b=2"))
        self.assertEqual(self.p.canon("http://localhost/practice"), self.p.canon("/practice"))
        self.assertEqual(self.p.canon("/r?token=tok-123456"), "/r?token=<token:a.reading>")

    def test_origin_fragment_and_parameters_stay(self):
        self.assertNotEqual(self.p.canon("/practice/app/#install"), self.p.canon("/practice/app/"))
        self.assertNotEqual(self.p.canon("https://example.invalid/practice"), self.p.canon("/practice"))
        self.assertNotEqual(self.p.canon("http://localhost:8080/practice"), self.p.canon("/practice"))
        self.assertNotEqual(self.p.canon("/r?passage=2"), self.p.canon("/r?passage=3"))
        self.assertNotEqual(self.p.canon("/r?passage=2"), self.p.canon("/r"))

    def responses(self, plan: dict):
        class Response:
            def __init__(self, status, location=""):
                self.status_code, self.headers, self.mimetype = status, {"Location": location}, "text/plain"

            def get_data(self, as_text=False):
                return ""

        requested = []

        class Client:
            def get(self, url):
                requested.append(url)
                status, location = plan[url]
                return Response(status, location)

        return Response, Client(), requested

    def test_follow_walks_each_location(self):
        response, client, requested = self.responses({"/next?b=1": (302, "/final"), "/final": (200, "")})
        walked = self.p.follow(client, response(302, "http://localhost/next?b=1"))
        self.assertEqual(requested, ["/next?b=1", "/final"])
        self.assertEqual([hop["status"] for hop in walked["chain"]], [302, 302, 200])
        self.assertFalse(walked["left_test_origin"])
        self.assertEqual(walked["final_status"], 200)

    def test_follow_never_requests_another_origin(self):
        response, client, requested = self.responses({})
        walked = self.p.follow(client, response(302, "https://evil.invalid/login"))
        self.assertEqual(requested, [])
        self.assertTrue(walked["left_test_origin"])
        self.assertEqual(walked["chain"][-1]["location"], "https://evil.invalid/login")

    def test_follow_stops_a_loop(self):
        response, client, requested = self.responses({"/a": (302, "/a")})
        walked = self.p.follow(client, response(302, "/a"))
        self.assertEqual(len(requested), probe.HOPS)
        self.assertEqual(walked["chain"][-1]["location"], "<more redirects>")


# --------------------------------------------------------------------------- 3. node summary

CLIENT_JS = ["tests/test_practice_qr_login_client.js", "tests/test_practice_center_identity.js",
             "tests/test_jijing_page_drafts.js"]


class NodeSummary(unittest.TestCase):
    """The client JS step accepts Node 22 TAP and Node 23+ spec output, and nothing less."""

    @classmethod
    def setUpClass(cls):
        node = os.environ.get("PRACTICE_NODE") or "node"
        cls.logs = {}
        for reporter in ("tap", "spec"):
            done = subprocess.run([node, "--test", f"--test-reporter={reporter}", *CLIENT_JS], cwd=ROOT,
                                  capture_output=True, text=True, timeout=300)
            cls.logs[reporter] = done.stdout + done.stderr

    def test_real_tap_and_spec_logs_pass(self):
        for reporter, text in self.logs.items():
            self.assertEqual(check.node_test_problems(text, 60), [], reporter)

    def mutated(self, old: str, new: str):
        for reporter, text in self.logs.items():
            mark = "#" if reporter == "tap" else "\u2139"
            changed = text.replace(f"{mark} {old}", f"{mark} {new}")
            self.assertNotEqual(changed, text, f"{reporter}: '{old}' not in the log")
            self.assertNotEqual(check.node_test_problems(changed, 60), [], f"{reporter}: {new} must fail")

    def test_fewer_tests_fail(self):
        for reporter, text in self.logs.items():
            mark = "#" if reporter == "tap" else "\u2139"
            fewer = text.replace(f"{mark} tests 60", f"{mark} tests 59").replace(f"{mark} pass 60", f"{mark} pass 59")
            self.assertNotEqual(check.node_test_problems(fewer, 60), [], reporter)

    def test_failed_test_fails(self):
        self.mutated("fail 0", "fail 1")

    def test_skipped_test_fails(self):
        self.mutated("skipped 0", "skipped 1")

    def test_todo_and_cancelled_fail(self):
        self.mutated("todo 0", "todo 2")
        self.mutated("cancelled 0", "cancelled 1")

    def test_missing_or_doubled_summary_fails(self):
        self.assertNotEqual(check.node_test_problems("", 60), [])
        tap = self.logs["tap"]
        self.assertNotEqual(check.node_test_problems(tap.replace("# pass 60", ""), 60), [])
        self.assertNotEqual(check.node_test_problems(tap + "\n# pass 60\n", 60), [])


# --------------------------------------------------------------------------- 6. HTTPS pre-start, both modes


class HttpsModes(unittest.TestCase):
    """--worktree judges the config itself; --ref judges it in the outer process and hands only the
    result to the inner check. Both must reach the same status and reason for every config."""

    def configs(self) -> dict:
        folder = scratch(self)
        empty = folder / "empty.json"
        empty.write_text("{}")
        production = folder / "production.json"
        production.write_text(json.dumps({"purpose": pwa1_https.PURPOSE, "origin": "https://studytracker.xin",
                                          "test_hosts": ["studytracker.xin"], "certificate": "/none.pem",
                                          "private_key": "/none.key", "trust_anchor": "/none-ca.pem",
                                          "isolated_backend": True}))
        found = {"unset": None, "missing_file": folder / "absent.json", "empty_object": empty,
                 "production_origin": production}
        if shutil.which("openssl"):
            host = "pwa1-device.test"
            check._make_ca(folder, "ca")
            check._make_leaf(folder, "leaf", "ca", host)
            ready = folder / "ready.json"
            ready.write_text(json.dumps({"purpose": pwa1_https.PURPOSE, "origin": f"https://{host}:8443",
                                         "test_hosts": [host], "certificate": str(folder / "leaf.pem"),
                                         "private_key": str(folder / "leaf.key"),
                                         "trust_anchor": str(folder / "ca.pem"), "isolated_backend": True}))
            found["synthetic_ready"] = ready
        return found

    def row(self, environ: dict) -> dict:
        runner = check.Runner(scratch(self), scratch(self), {})
        with mock.patch.dict(os.environ, environ, clear=False), quiet():
            for name in ("PRACTICE_PWA1_HTTPS_CONFIG", check.HTTPS_RESULT_ENV):
                if name not in environ:
                    os.environ.pop(name, None)
            check.step_https_site(runner)
        return runner.steps[-1]

    def test_both_modes_reach_the_same_judgement(self):
        expected = {"unset": "pending", "missing_file": "blocked", "empty_object": "blocked",
                    "production_origin": "blocked", "synthetic_ready": "pass"}
        seen = {}
        for name, path in self.configs().items():
            direct = self.row({"PRACTICE_PWA1_HTTPS_CONFIG": str(path)} if path else {})
            handed_file = scratch(self) / "handed.json"
            handed_file.write_text(json.dumps(check.https_site_outcome(path)))  # what run_ref writes
            text = handed_file.read_text()
            if path is not None:
                self.assertNotIn(str(path.parent), text, "no config path is handed over")
            handed = self.row({check.HTTPS_RESULT_ENV: str(handed_file)})
            self.assertEqual((direct["status"], direct["detail"]), (handed["status"], handed["detail"]), name)
            self.assertEqual(direct["status"], expected[name], name)
            seen[name] = direct["status"]
        self.assertIn("synthetic_ready", seen, "openssl is needed for the READY case")

    def test_unreadable_handed_result_blocks(self):
        bad = scratch(self) / "bad.json"
        bad.write_text(json.dumps({"status": "pass"}))
        self.assertEqual(self.row({check.HTTPS_RESULT_ENV: str(bad)})["status"], "blocked")
        self.assertEqual(self.row({check.HTTPS_RESULT_ENV: str(bad.parent / "none.json")})["status"], "blocked")

    def test_children_never_get_the_config_or_the_result(self):
        with mock.patch.dict(os.environ, {"PRACTICE_PWA1_HTTPS_CONFIG": "/x.json", check.HTTPS_RESULT_ENV: "/y.json"}):
            child = check.step_env(scratch(self), sys.executable)
        self.assertNotIn("PRACTICE_PWA1_HTTPS_CONFIG", child)
        self.assertNotIn(check.HTTPS_RESULT_ENV, child)


# --------------------------------------------------------------------------- 6. PWA-1.2 malformed configs, both modes

MARK = "pwa12-marker-value"  # put into bad configs: must never reach a detail, a reason or a log


def config_cases(folder: Path) -> dict:
    """Every way a named config can be wrong. Values never come from a real configuration."""
    good = {"purpose": pwa1_https.PURPOSE, "origin": "https://pwa1-device.test:8443", "test_hosts": ["pwa1-device.test"],
            "certificate": "/none/leaf.pem", "private_key": "/none/leaf.key", "trust_anchor": "/none/ca.pem",
            "isolated_backend": True}
    texts = {
        "invalid_json": "{" + MARK, "null": "null", "number": "3", "boolean": "true", "array": f'["{MARK}"]',
        "string": json.dumps(MARK), "empty_object": "{}",
        "missing_field": json.dumps({k: v for k, v in good.items() if k != "trust_anchor"}),
    }
    wrong_types = {"purpose": 1, "origin": [MARK], "test_hosts": MARK, "certificate": None, "private_key": {"a": MARK},
                   "trust_anchor": "", "isolated_backend": "yes"}
    for field, value in wrong_types.items():
        texts[f"wrong_type_{field}"] = json.dumps({**good, field: value})
    texts["wrong_type_host_item"] = json.dumps({**good, "test_hosts": [1]})
    cases = {}
    for name, text in texts.items():
        path = folder / f"{name}.json"
        path.write_text(text)
        cases[name] = path
    undecodable = folder / "not_utf8.json"
    undecodable.write_bytes(b"\xff\xfe" + MARK.encode("utf-16-le"))
    cases["not_utf8"] = undecodable
    cases["missing_path"] = folder / "absent.json"
    cases["directory"] = folder
    cases["unreadable"] = folder / "unreadable.json"  # read failure is simulated (not by permission bits)
    cases["unreadable"].write_text(json.dumps(good))
    return cases


class HttpsMalformed(unittest.TestCase):
    """B: a named configuration that is wrong in any way blocks the HTTPS row, with the same status and
    detail whether --worktree judges it or --ref judges it outside and hands the result over."""

    def outcome(self, path: Path) -> dict:
        if path.name == "unreadable.json":
            with mock.patch.object(Path, "read_bytes", side_effect=PermissionError(13, "denied", str(path))):
                return check.https_site_outcome(path)
        return check.https_site_outcome(path)

    def row(self, claimed: dict) -> dict:
        runner = check.Runner(scratch(self), scratch(self), {})
        with quiet():
            check.step_https_site(runner, claimed)
        return runner.steps[-1]

    def test_every_wrong_config_is_blocked_identically_in_both_modes(self):
        folder = scratch(self)
        expected_check = {"missing_path": "config_present", "directory": "config_present",
                          "unreadable": "config_readable", "not_utf8": "config_decodes",
                          "invalid_json": "config_parses", "null": "config_object", "number": "config_object",
                          "boolean": "config_object", "array": "config_object", "string": "config_object",
                          "empty_object": "fields_present", "missing_field": "fields_present"}
        for name, path in config_cases(folder).items():
            with self.subTest(name):
                direct = self.outcome(path)
                handed_file = scratch(self) / "handed.json"
                handed_file.write_text(json.dumps(direct))
                handed = self.row({check.HTTPS_RESULT_ENV: str(handed_file)})
                if name != "unreadable":
                    worktree = self.row({"PRACTICE_PWA1_HTTPS_CONFIG": str(path)})
                    self.assertEqual((worktree["status"], worktree["detail"]), (direct["status"], direct["detail"]))
                self.assertEqual(direct["status"], "blocked")
                self.assertEqual((handed["status"], handed["detail"]), (direct["status"], direct["detail"]))
                failed = sorted(k for k, v in direct["checks"].items() if v is False)
                self.assertEqual(failed, [expected_check.get(name, "field_types")], failed)
                text = json.dumps(direct) + handed_file.read_text()
                self.assertNotIn(str(folder), text, "no input path in the detail or the handed result")
                self.assertNotIn(MARK, text, "no config content in the detail or the handed result")

    def test_unset_stays_pending_and_the_synthetic_ready_config_still_passes(self):
        self.assertEqual(self.row({})["status"], "pending")
        if not shutil.which("openssl"):
            self.fail("openssl is needed for the READY case")
        folder = scratch(self)
        host = "pwa1-device.test"
        check._make_ca(folder, "ca")
        check._make_leaf(folder, "leaf", "ca", host)
        ready = folder / "ready.json"
        ready.write_text(json.dumps({"purpose": pwa1_https.PURPOSE, "origin": f"https://{host}:8443", "test_hosts": [host],
                                     "certificate": str(folder / "leaf.pem"), "private_key": str(folder / "leaf.key"),
                                     "trust_anchor": str(folder / "ca.pem"), "isolated_backend": True}))
        self.assertEqual(self.row({"PRACTICE_PWA1_HTTPS_CONFIG": str(ready)})["status"], "pass")

    def test_a_handed_result_that_is_not_an_object_blocks(self):
        folder = scratch(self)
        bad = ["null", "[]", "3", "true", json.dumps("pass"), json.dumps({"status": "pass", "detail": "x", "checks": []}),
               json.dumps({"status": "pass", "detail": "x", "checks": {"a": {}}}), json.dumps({"status": "pass", "detail": 1})]
        for index, text in enumerate(bad):
            path = folder / f"handed{index}.json"
            path.write_text(text)
            self.assertEqual(self.row({check.HTTPS_RESULT_ENV: str(path)})["status"], "blocked", text)
        odd = folder / "odd.json"
        odd.write_bytes(b"\xff\xfe\x00")
        self.assertEqual(self.row({check.HTTPS_RESULT_ENV: str(odd)})["status"], "blocked")
        fine = folder / "fine.json"
        fine.write_text(json.dumps({"status": "pending", "detail": "待验", "checks": {"config_present": False}}))
        self.assertEqual(self.row({check.HTTPS_RESULT_ENV: str(fine)})["status"], "pending")


# --------------------------------------------------------------------------- 6. PWA-1.2 who may see the HTTPS inputs

SECRETLESS = {"PRACTICE_PWA1_HTTPS_CONFIG": "/pwa12-dummy/config.json", check.HTTPS_RESULT_ENV: "/pwa12-dummy/r.json"}


class ConfigOwnership(unittest.TestCase):
    """Only the dedicated pre-start check reads the config; only --ref's own inner check receives the
    judgement, and passes it on to nobody. Every other process the tools start is recorded here."""

    def setUp(self):
        import signal as _signal

        patcher = mock.patch.dict(os.environ, SECRETLESS)
        patcher.start()
        self.addCleanup(patcher.stop)
        for sig in (_signal.SIGTERM, _signal.SIGHUP, _signal.SIGINT):  # check.run installs its own
            self.addCleanup(_signal.signal, sig, _signal.getsignal(sig))

    def record(self):
        """Every Popen (subprocess.run included): its command, whether either input reached it, and
        whether the D0 helpers (checkout_guard, isolated_env, not changed in this round) started it.
        ``pwa1.py`` children are replaced by a no-op; everything else really runs."""
        import traceback

        seen, real = [], subprocess.Popen

        def popen(args, *rest, **kwargs):
            active = kwargs.get("env")
            active = dict(os.environ) if active is None else active
            command = [str(a) for a in (args if isinstance(args, (list, tuple)) else [args])]
            stack = traceback.extract_stack()
            seen.append({"cmd": " ".join(Path(c).name if c.startswith("/") else c for c in command[:4]),
                         "config": "PRACTICE_PWA1_HTTPS_CONFIG" in active, "result": check.HTTPS_RESULT_ENV in active,
                         "d0": any(Path(f.filename).name in ("checkout_guard.py", "isolated_env.py") for f in stack)})
            if any(c.endswith("pwa1.py") for c in command):
                args = [sys.executable, "-B", "-c", "pass"]
            return real(args, *rest, **kwargs)

        patcher = mock.patch.object(subprocess, "Popen", side_effect=popen)
        patcher.start()
        self.addCleanup(patcher.stop)
        return seen

    SKIP_ALL_BUT_HTTPS = [f"--skip={name}" for name in (
        "pwa1_selfcheck", "pwa1_unit", "d0_acceptance", "pwa1_server_tests", "browser_chromium", "browser_webkit",
        "compare_clean", "legacy_cdn_hosts", "https_contract", "devices",
        *(f"counterexample_{m}" for m in check.pwa1_mutations.EXPECT))]

    def entry(self, argv: list[str]) -> tuple[int, list[dict]]:
        import pwa1

        seen = self.record()
        with mock.patch.object(check.pwa1_browser, "environment_ready", return_value=(True, "")), \
                mock.patch.object(check, "leftover_processes", side_effect=lambda *a, **k: []), quiet():
            code = pwa1.main(argv)
        return code, seen

    def test_every_entry_takes_the_inputs_out_of_the_environment_first(self):
        """selfcheck, serve, switch and browser never need the inputs; check gets them as an argument.
        Each command body is replaced by a probe of os.environ at the moment it would start."""
        import pwa1
        import pwa1_browser
        import pwa1_selfcheck

        def probe(*_a, **_k):
            seen.append(sorted(set(SECRETLESS) & set(os.environ)))
            return 0

        out = str(scratch(self) / "out")
        for argv, target, attr in (
            (["selfcheck", "--out", out], pwa1_selfcheck, "run"),
            (["serve", "--profile", "off", "--duration", "5", "--out", out], pwa1_serve, "serve"),
            (["switch", "--out", out, "--profile", "off"], pwa1_serve, "switch"),
            (["browser", "--out", out], pwa1_browser, "standalone"),
        ):
            seen = []
            os.environ.update(SECRETLESS)
            with mock.patch.object(target, attr, side_effect=probe):
                self.assertEqual(pwa1.main(argv), 0)
            self.assertEqual(seen, [[]], argv[0])
        handed = {}
        os.environ.update(SECRETLESS)
        with mock.patch.object(check, "run", side_effect=lambda args, claimed=None: handed.update(
                claimed=claimed, left=sorted(set(SECRETLESS) & set(os.environ))) or 0):
            self.assertEqual(pwa1.main(["check", "--worktree", "--out", out]), 0)
        self.assertEqual(handed, {"claimed": SECRETLESS, "left": []}, "check gets them as an argument only")
        # A direct caller of check.run (no pwa1.py in front) gets the same: claimed before anything starts.
        os.environ.update(SECRETLESS)
        with mock.patch.object(env, "fresh_output", side_effect=env.IsolationError("probe")), \
                mock.patch.object(env, "interrupt_on_signals"), quiet():
            self.assertEqual(check.run(SimpleNamespace(out=Path(out))), 2)
        self.assertEqual(sorted(set(SECRETLESS) & set(os.environ)), [])

    def test_worktree_entry_starts_nothing_that_sees_an_input(self):
        out = scratch(self) / "out"
        code, seen = self.entry(["check", "--worktree", "--out", str(out), *self.SKIP_ALL_BUT_HTTPS])
        self.assertEqual(code, 2, "debug skips never pass")
        kinds = {s["cmd"].split()[0] for s in seen}
        self.assertIn("git", kinds)
        self.assertTrue(any(s["d0"] for s in seen), "the D0 checkout guard ran under the entry too")
        self.assertTrue(any("import flask" in s["cmd"] for s in seen), "the dependency probe ran")
        self.assertEqual([s["cmd"] for s in seen if s["config"] or s["result"]], [])
        summary = json.loads((out / "summary.json").read_text())
        row = next(r for r in summary["steps"] if r["name"] == "https_site")
        self.assertEqual(row["status"], "blocked", "the claimed (missing) config is still judged by its own step")
        self.assertNotIn("pwa12-dummy", (out / "summary.json").read_text())

    def test_ref_entry_hands_the_judgement_to_its_inner_check_only(self):
        out = scratch(self) / "out"
        code, seen = self.entry(["check", "--ref", "HEAD", "--out", str(out), *self.SKIP_ALL_BUT_HTTPS])
        inner = [s for s in seen if s["result"]]
        self.assertEqual(len(inner), 1, "exactly one process, the inner check, got the judgement")
        self.assertIn("pwa1.py check", inner[0]["cmd"])
        self.assertFalse(any(s["config"] for s in seen), "no process ever gets the config path")
        self.assertTrue((out / "ref_summary.json").is_file())
        self.assertNotIn("pwa12-dummy", (out / "ref_summary.json").read_text())

    def test_tool_call_sites_pass_a_clean_environment_themselves(self):
        """Defence in depth: each call site in these tools drops the inputs even if they were still in
        the environment (a direct import, as check_preflight.py does)."""
        import pwa1_browser
        import pwa1_selfcheck

        seen = self.record()
        folder = scratch(self)
        with mock.patch.object(check.pwa1_browser, "environment_ready", return_value=(True, "")), quiet():
            check.preflight_env(sys.executable)
            env.input_manifest(ROOT, ref=None, worktree=True, required=[])
            env.input_manifest(ROOT, ref="HEAD", worktree=False, required=["pwa1-none"])
            check.declared_cases(HERE / "pwa1_browser.cjs")
            check.ancestors()
            check._openssl("version", cwd=folder)
            runner = check.Runner(scratch(self), scratch(self), check.step_env(folder, sys.executable))
            with mock.patch.object(check.Runner, "run", return_value=(0, "Ran 5 tests in 1s\nOK\nPRIVATE_CONFIG_OK", 0)):
                check.step_server_tests(runner, ROOT, sys.executable)
            pwa1_selfcheck.serve_ctrl_c(folder)
            pwa1_selfcheck.serve_interrupt(folder, "drill", lambda s: False)
        own = [s for s in seen if not s["d0"]]
        kinds = {s["cmd"].split()[0] for s in own}
        for kind in ("git", "node", "ps", "openssl"):
            self.assertIn(kind, kinds, f"{kind} was exercised")
        self.assertTrue(any("import flask" in s["cmd"] for s in own), "the dependency probe ran")
        self.assertEqual([s["cmd"] for s in own if s["config"] or s["result"]], [])
        fake_run = SimpleNamespace(root=folder, data=folder, secret="x")
        for built in (env.isolated_env.Environment.child_env(fake_run), pwa1_browser._node_env(folder),
                      check.step_env(folder, sys.executable), env.ordinary_env()):
            self.assertFalse(set(SECRETLESS) & set(built))


# --------------------------------------------------------------------------- 7. evidence and cases


class EvidenceAndCases(unittest.TestCase):
    def test_mock_session_tokens_are_found_plain_or_encoded(self):
        folder = scratch(self)
        token = "Zq7" + "x" * 29
        cases = {
            "plain.txt": (f"/exam/1/session/{token}/reading", True),
            "encoded.txt": (f"?practice_return=%2Fexam%2F1%2Fsession%2F{token}", True),
            "redacted.txt": ("/exam/1/session/<redacted> %2Fsession%2F<redacted>", False),
            "route.txt": ("/exam/<int:exam_id>/session/<token>/reading", False),
        }
        for name, (text, _) in cases.items():
            (folder / name).write_text(text)
        findings = env.scan_evidence(folder, [])
        for name, (_, expected) in cases.items():
            self.assertEqual(f"{name}: mock-session-token" in findings, expected, name)
        self.assertNotIn(token, " ".join(findings), "findings never carry the value")

    def test_redactor_covers_the_encoded_session_path(self):
        import pwa1_browser

        token = "Zq7" + "y" * 29
        out = pwa1_browser.Redactor([])(f"/exam/1/session/{token}?practice_return=%2Fexam%2F1%2Fsession%2F{token}")
        self.assertNotIn(token, out)
        self.assertEqual(out.count("<redacted>"), 2)

    def test_original_cases_kept_and_new_ones_avoid_the_review_prefix(self):
        if not shutil.which("node"):
            self.fail("node is required")
        declared = check.declared_cases(HERE / "pwa1_browser.cjs", {**os.environ})
        self.assertEqual(len(check.ORIGINAL_CASES), 53)
        self.assertEqual(sorted(set(check.ORIGINAL_CASES) - set(declared)), [])
        self.assertEqual([c for c in declared if c.startswith("CX")], [], "CX is the reviewer's own prefix")
        self.assertEqual(len(declared), len(set(declared)), "case ids are unique")
        for case in ("I14", "I15", "I16", "I17", "I18", "I19", "S10", "S11", "S12", "S13", "S14"):
            self.assertIn(case, declared)


class BrowserCounterexamples(unittest.TestCase):
    """PWA-1.2: the browser counterexamples, their table and their verdict."""

    def test_tables_line_up_and_leave_the_comparison_alone(self):
        import pwa1_mutations as m

        self.assertEqual(sorted(m.EXPECT), ["c1_error_only_when_on", "install_flag_leaks", "old_link_wrong_passage", "today_value_changed"])
        self.assertEqual(sorted(m.MUTATIONS), sorted(m.EXPECT))
        self.assertEqual(sorted(m.BROWSER_MUTATIONS), sorted(m.BROWSER_EXPECT))
        self.assertFalse(set(m.BROWSER_MUTATIONS) & set(m.MUTATIONS), "kept apart from the comparison's table")
        if not shutil.which("node"):
            self.fail("node is required")
        declared = set(check.declared_cases(HERE / "pwa1_browser.cjs", {**os.environ}))
        for name, (only, expected) in m.BROWSER_EXPECT.items():
            self.assertTrue(expected, name)
            self.assertLessEqual(set(expected), set(only.split(",")), name)
            self.assertLessEqual(set(only.split(",")), declared, name)

    @staticmethod
    def summary(rows, complete=True):
        return {"complete": complete, "cases": [{"id": i, "status": s, "detail": d} for i, s, d in rows]}

    def test_verdict(self):
        import pwa1_browser

        name = "student_wrong_order"
        msg = "AssertionError [ERR_ASSERTION]: student wrong question numbers, in order"
        verdict = pwa1_browser.counterexample_verdict
        rows = [("S3", "pass", ""), ("S9", "fail", msg), ("S10", "pass", ""), ("S11", "fail", msg), ("S12", "fail", msg)]
        code, text = verdict(name, self.summary(rows))
        self.assertEqual(code, 1)
        self.assertTrue(text.startswith("PWA1_BROWSER_COUNTEREXAMPLE_CAUGHT student_wrong_order in S9: "), text)
        missed = [r if r[0] != "S11" else ("S11", "pass", "") for r in rows]
        self.assertEqual(verdict(name, self.summary(missed))[0], 3)
        self.assertIn("_MISSED", verdict(name, self.summary(missed))[1])
        other = [r if r[0] != "S12" else ("S12", "fail", "AssertionError: correct count") for r in rows]
        self.assertIn("_WRONG_REASON", verdict(name, self.summary(other))[1])
        elsewhere = [r if r[0] != "S10" else ("S10", "fail", "TimeoutError") for r in rows]
        self.assertEqual(verdict(name, self.summary(elsewhere))[0], 3)
        self.assertIn("_WRONG_REASON", verdict(name, self.summary(elsewhere))[1])
        self.assertIn("_INCOMPLETE", verdict(name, self.summary(rows[:3]))[1])
        self.assertIn("_INCOMPLETE", verdict(name, self.summary(rows, complete=False))[1])

    @staticmethod
    def app():
        from flask import Flask, jsonify

        app = Flask("pwa1-unit")
        result = {"correct_count": 3, "total_count": 10, "attempt_count": 1, "wrong_numbers": [14, 15, 16]}

        @app.get("/api/miniprogram/student/tasks/<int:task>")
        def student(task):
            return jsonify({"task": {"id": task, "status": "completed", "listening_test_result": dict(result)}})

        @app.get("/api/miniprogram/teacher/homework/<int:task>/result")
        def teacher(task):
            return jsonify({"task_id": task, "practice_result": dict(result)})

        @app.get("/exam/<int:exam>/session/<token>/reading")
        def reading(exam, token):
            return "<!DOCTYPE html><html><head><title>r</title></head><body></body></html>"

        @app.get("/exam/<int:exam>/session/<token>")
        def overview(exam, token):
            return "<!DOCTYPE html><html><head><title>o</title></head><body></body></html>"

        return app

    def test_student_counterexamples_change_the_student_view_only(self):
        import pwa1_mutations as m

        for name, field, expected in (("student_wrong_order", "wrong_numbers", [16, 15, 14]),
                                      ("student_correct_plus_one", "correct_count", 4)):
            app = self.app()
            m.apply(app, name)
            client = app.test_client()
            own = client.get("/api/miniprogram/student/tasks/7").get_json()["task"]["listening_test_result"]
            teacher = client.get("/api/miniprogram/teacher/homework/7/result").get_json()["practice_result"]
            self.assertEqual(own[field], expected, name)
            self.assertEqual(teacher, {"correct_count": 3, "total_count": 10, "attempt_count": 1, "wrong_numbers": [14, 15, 16]}, name)

    def test_reload_counterexample_is_injected_into_the_reading_page_only(self):
        import pwa1_mutations as m

        app = self.app()
        m.apply(app, "exam_reload_loses_answers")
        client = app.test_client()
        reading = client.get("/exam/1/session/tok/reading").get_data(as_text=True)
        self.assertTrue(reading.startswith("<!DOCTYPE html><html><head>" + m.FORGET_ON_RELOAD + "<title>"))
        self.assertIn("n.type!=='reload'", m.FORGET_ON_RELOAD, "a page opened by its link is untouched")
        self.assertNotIn("<script>", client.get("/exam/1/session/tok").get_data(as_text=True))


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2).result
    total, bad = result.testsRun, len(result.failures) + len(result.errors)
    print(f"pwa1_unit: {total - bad}/{total} passed, skipped {len(result.skipped)}")
    print("PWA1_UNIT_OK" if result.wasSuccessful() and not result.skipped else "PWA1_UNIT_FAILED")
    sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
