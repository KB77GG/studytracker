"""PWA-1.1 runner, comparator and parser tests. Synthetic only.

No StudyTracker app, browser, network request or HTTPS site: children are one-line Python stand-ins
(BackendStops runs the real serve loop with a one-line WSGI app), ports are local test sockets, and
every temporary file stays under TMPDIR (outside the checkout).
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


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2).result
    total, bad = result.testsRun, len(result.failures) + len(result.errors)
    print(f"pwa1_unit: {total - bad}/{total} passed, skipped {len(result.skipped)}")
    print("PWA1_UNIT_OK" if result.wasSuccessful() and not result.skipped else "PWA1_UNIT_FAILED")
    sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
