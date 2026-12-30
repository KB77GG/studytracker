"""Mac lab regression tests. Real --check, no Electron, no external fixtures."""

import os
import re
import select
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

# Run from source under the candidate's own interpreter to exercise the
# deployed launcher, its real dependencies and its exact service snapshot.
ROOT = Path(sys.executable).parents[2]
LAB = ROOT / "desktop/lab"
COMMAND = ROOT / "Sage Path.command"
if __name__ == "__main__" and (not COMMAND.is_file() or Path(sys.prefix) != ROOT / "python"):
    raise SystemExit('请用已校验目录的 "python/bin/python3.12" -IB 运行本测试。')
sys.path.insert(0, str(LAB))


def wait_for(predicate, timeout=10):
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("cleanup timeout")


def line(child, event):
    deadline = time.monotonic() + 100
    while select.select([child.stdout], [], [], max(0, deadline - time.monotonic()))[0]:
        record = child.stdout.readline()
        if not record:
            break
        if record.split()[0] == event.encode():
            return
    raise AssertionError("missing " + event)


def owned_guard(child):
    # Inspect only the live launcher's direct child. Never use a PID file.
    raw = subprocess.check_output(["/bin/ps", "-ax", "-o", "ppid=,pid="], text=True)
    for row in raw.splitlines():
        ppid, pid = row.split()
        if int(ppid) != child.pid:
            continue
        command = subprocess.check_output(
            ["/bin/ps", "-ww", "-p", pid, "-o", "command="], text=True
        )
        if str(LAB / "guard.py") in command:
            return int(pid), Path(re.search(r"/private/tmp/spd17\.[a-f0-9]+", command)[0])
    raise AssertionError("no private guard")


class Entry(unittest.TestCase):
    def invoke(self, *args):
        result = subprocess.run(
            [COMMAND, *args],
            cwd="/",
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env={"PATH": "/usr/bin:/bin", "NODE_OPTIONS": "--invalid", "HOME": "/nonexistent"},
            timeout=120,
            text=True,
        )
        self.assertEqual(result.stderr, "")
        self.assertNotRegex(
            result.stdout, r"Traceback|pwa1_|/private/|https:|password|cookie|BEGIN "
        )
        return result

    def test_no_interactive_credentials_or_unrecognised_options(self):
        for args in [(), ("--hidden", "--check"), ("--origin", "forbidden"), ("--debug",)]:
            result = self.invoke(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("LAB_ERROR", result.stdout)
            self.assertNotIn("LAB_CLIENT_START", result.stdout)

    def test_real_https_round_trip(self):
        result = self.invoke("--check")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(
            [row.split()[0] for row in result.stdout.splitlines()],
            [
                "LAB_START",
                "LAB_BUILD",
                "LAB_SEED",
                "LAB_SERVICE_READY",
                "LAB_CHECK_OK",
                "LAB_STOPPED",
            ],
        )

    def interrupt(self, how):
        with subprocess.Popen(
            [COMMAND, "--check"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            bufsize=0,
        ) as child:
            self.addCleanup(child.stderr.close)
            try:
                line(child, "LAB_SEED")
                guard, root = owned_guard(child)
                self.assertEqual(root.stat().st_mode & 0o777, 0o700)
                busy = self.invoke("--check")
                self.assertNotEqual(busy.returncode, 0)
                self.assertIn("LAB_BUSY", busy.stdout)
                if how == "disconnect":
                    child.stdout.close()
                elif how == "guard":
                    os.kill(guard, signal.SIGKILL)
                else:
                    child.send_signal(how)
                self.assertNotEqual(child.wait(timeout=10), 0)
                wait_for(lambda: not root.exists())
                self.assertFalse(child.stderr.read())
            finally:
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=12)

    def test_cancel_during_start(self):
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(sig=sig):
                self.interrupt(sig)

    def test_parent_killed(self):
        self.interrupt(signal.SIGKILL)

    def test_guard_killed(self):
        self.interrupt("guard")

    def test_output_pipe_lost(self):
        self.interrupt("disconnect")


class Boundaries(unittest.TestCase):
    def test_exit_observation_keeps_group_leader_until_wait(self):
        import launch

        with subprocess.Popen(["/bin/sleep", "0.1"], start_new_session=True) as child:
            wait_for(lambda: launch.exited(child))
            self.assertTrue(launch.exited(child))
            self.assertIsNone(child.returncode)
            self.assertEqual(os.waitpid(child.pid, 0), (child.pid, 0))
            child.returncode = 0

    def test_no_foreign_directory_cleanup(self):
        import launch

        with tempfile.TemporaryDirectory(dir="/private/tmp") as base:
            root = Path(base) / "owned"
            root.mkdir()
            identity = root.lstat()
            root.rename(root.with_name("old"))
            root.mkdir()
            (root / "other").touch()
            with self.assertRaises(RuntimeError):
                launch.remove_owned(root, identity)
            self.assertTrue((root / "other").is_file())

    def test_hidden_client_uses_only_original_index(self):
        import guard

        root = Path("/private/tmp/spd17.abcdef")
        args = guard.client_command(root, True)
        self.assertEqual(args[-1], str(root / "app"))
        self.assertEqual(
            set(args[1:-1]),
            {
                "--enable-sandbox",
                "--disable-background-networking",
                "--lab-hidden",
                "--mute-audio",
                f"--user-data-dir={root}/home/profile",
            },
        )
        self.assertNotIn("--lab-hidden", guard.client_command(root, False))

    def test_ticket_binds_to_guard_and_appears_only_after_service(self):
        import json
        from types import SimpleNamespace

        import guard

        previous = os.umask(0o077)
        self.addCleanup(os.umask, previous)
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            root = Path(d)
            run = guard.Run(root, "--hidden")
            run.service = SimpleNamespace(origin="https://127.0.0.1:49152")
            run.ca = "public fixture"
            ticket = root / "approved-origin"
            events = []
            with (
                patch.object(guard, "spawn") as spawn,
                patch.object(guard.prepare, "preflight"),
                patch.object(guard.prepare, "build"),
                patch.object(guard, "emit", events.append),
                patch.object(run, "tick"),
                patch.object(run, "monitor"),
                patch.object(run, "prepare_service") as ready,
            ):
                ready.side_effect = RuntimeError
                with self.assertRaises(RuntimeError):
                    run.run()
                self.assertFalse(ticket.exists())
                spawn.assert_not_called()
                ready.side_effect = None
                run.run()
                spawn.assert_called_once()
                self.assertEqual(spawn.call_args.args[0], guard.client_command(root, True))
                self.assertEqual(ticket.stat().st_mode & 0o777, 0o600)
                self.assertEqual(
                    json.loads(ticket.read_bytes()),
                    dict(parent=os.getpid(), origin=run.service.origin, labCaPem=run.ca),
                )
                self.assertEqual(events[-2:], ["LAB_SERVICE_READY", "LAB_CLIENT_START"])

    def test_no_production_config_or_link(self):
        import prepare

        with tempfile.TemporaryDirectory(dir="/private/tmp") as base:
            root = Path(base)
            for name in [".env", "app.db", "instance"]:
                (root / name).symlink_to(root / "missing")
                with self.assertRaises(RuntimeError):
                    prepare.check_private(root)
                (root / name).unlink()

    def test_two_restart_budget_and_manual_retry(self):
        import guard

        events = []
        run = guard.Run(Path("/unused"), "--hidden")
        with (
            patch.object(run, "start_service") as start,
            patch.object(guard, "emit", events.append),
        ):
            run.recover()
            run.recover()
            with self.assertRaises(RuntimeError):
                run.recover()
        self.assertEqual(start.call_count, 2)
        self.assertEqual(events, ["LAB_RESTARTING", "LAB_RECOVERED"] * 2)


class ServiceRecovery(unittest.TestCase):
    def test_speech_never_falls_back_to_test_tone(self):
        import io
        import runpy

        import speech

        sample = runpy.run_path(str(LAB.parents[1] / "tests/desktop_listening_fixture.py"))
        with self.assertRaises(RuntimeError):
            speech.validate(io.BytesIO(sample["tone"]()))
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            dest = Path(d) / "clip.wav"
            with patch.object(speech, "installed", return_value=False):
                with self.assertRaises(RuntimeError):
                    speech.speak(dest, ["one", "two", "three"], self.fail)
            self.assertFalse(dest.exists())

    def test_original_session_and_exercises_survive_two_service_crashes(self):
        import contextlib
        import json
        import socket
        import sqlite3
        import wave

        import guard
        import prepare

        events = []
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        with tempfile.TemporaryDirectory(dir="/private/tmp") as folder:
            root = Path(folder)
            run = guard.Run(root, "--check")
            env = dict(
                PATH="/usr/bin:/bin",
                HOME=folder,
                TMPDIR=folder,
                LC_ALL="en_US.UTF-8",
            )
            with (
                patch.dict(os.environ, env, clear=True),
                contextlib.chdir(prepare.ROOT),
                patch.object(run, "tick", lambda delay=0: time.sleep(delay)),
                patch.object(guard, "emit", events.append),
            ):
                try:
                    run.prepare_service(prepare.preflight())
                    service = run.service
                    manifest = service.data / "seed.json"
                    for file in [manifest, service.db, root / "server.pem"]:
                        self.assertEqual(file.stat().st_mode & 0o077, 0)
                    seed = json.loads(manifest.read_bytes())
                    user = seed["pwa1"]["users"]["b"]
                    self.assertEqual(user["name"], "体验同学")
                    with contextlib.closing(
                        sqlite3.connect(f"file:{service.db}?mode=ro", uri=True)
                    ) as db:
                        account = db.execute(
                            "SELECT u.display_name,p.full_name,p.nickname FROM user u "
                            "JOIN student_profile p ON u.id=p.user_id WHERE u.id=?",
                            (user["id"],),
                        ).fetchone()
                        self.assertEqual(account, ("体验同学",) * 3)
                        self.assertEqual(
                            db.execute(
                                "SELECT count(*) FROM task WHERE student_name=?", (user["name"],)
                            ).fetchone()[0],
                            3,
                        )
                        self.assertFalse(
                            db.execute(
                                "SELECT 1 FROM task WHERE student_name=?", ("PWA合成学生乙",)
                            ).fetchone()
                        )
                    clip = service.tree / "static/listening/desktop-synthetic.wav"
                    with wave.open(str(clip)) as wav:
                        self.assertEqual(wav.getparams()[:3], (1, 2, 16000))
                        self.assertGreater(wav.getnframes(), 4 * wav.getframerate())
                    request = run.probe.request

                    def with_assets(*args, **kwargs):
                        data = request(*args, **kwargs)
                        if b"html" in data[:100].lower():
                            for asset in re.findall(
                                rb"""(?:src|href)=["']/static/([\w.-]+/[\w./-]+)""", data
                            ):
                                self.assertTrue(
                                    (service.tree / "static" / asset.decode()).is_file(), asset
                                )
                        return data

                    run.probe.request = with_assets
                    run.probe.login(service.data)
                    self.assertTrue((root / "entered").exists())
                    for _ in range(2):
                        run.server.kill()
                        run.server.wait(timeout=3)
                        run.recover()
                        self.assertTrue(os.path.samestat(service.identity, service.db.stat()))
                        run.probe.exercises()
                    self.assertEqual(events.count("LAB_RECOVERED"), 2)
                    with self.assertRaises(RuntimeError):
                        run.recover()
                finally:
                    run.close()
                service.audit()
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                    sock.settimeout(1)
                    self.assertNotEqual(sock.connect_ex((prepare.HOST, service.port)), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
