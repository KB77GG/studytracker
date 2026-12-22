"""Portable synthetic QA service using tracked PWA-1/D0 tools only."""

import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
D = HERE.parents[4]
PWA = D / "docs/reviews/student-practice-pwa1-20261219"
D0 = D / "docs/reviews/student-practice-w6-20261218/d0"
SOURCES = re.compile(
    r"(?:app|models(?:_followup|_reading_study_tasks|_task_planner)?|dictation_answers|"
    r"dictation_numeric|practice_tables|toefl_practice|(?:api|services)/[\w/]+)\.py"
    r"|templates/[\w./-]+\.html|templates/practice/_install\.css|static/(?:css|js|brand|vendor)/[\w./-]+\.(?:css|js|svg|png|woff2)"
)
FLAGS = ("UI", "LIBRARY", "READING", "LISTENING", "REVIEW", "WORDS", "WORD_STUDY", "WORD_HISTORY")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path):
    assert path.resolve() == path and path.is_file(), path
    return path.read_bytes()


def inputs(root):
    assert root == root.resolve() == D == Path.cwd()
    assert not any(os.path.lexists(root / f) for f in (".env", "instance", "app.db"))

    def git(*args):
        return subprocess.check_output(["git", "--no-optional-locks", *args], cwd=root).decode()

    assert Path(git("rev-parse", "--show-toplevel").strip()).resolve() == root
    names = git("ls-files", "--cached", "-z").split("\0")
    allowed = [n for n in names if SOURCES.fullmatch(n)]
    assert not any(".." in Path(n).parts or Path(n).is_absolute() for n in allowed)
    files = {n: sha(checked(root / n)) for n in allowed}
    assert {
        "app.py",
        "models.py",
        "static/js/desktop_desk.js",
        "api/practice_desktop.py",
    } <= files.keys()
    return files


def check_tools(root):
    pins = {
        PWA / "pwa1_env.py": "cdcd322a38780187f44d3b65db5bb27d553df4846c564adc78a9e57ffeaeac9c",
        PWA / "pwa1_child.py": "edc521a128b393a323b0ce3f4aeb4c750f26d8363a527b4adbe1a09d16f37f46",
        D0 / "isolated_env.py": "d103a086545b4acf13ff61d1bd8fa92495d843effd8f25dc3494ce52f2e5a6ba",
        D0
        / "checkout_guard.py": "70e05c649adae52c5a4f5662261e1d244c62bc719ea60ba442032b117caf4732",
        HERE / "pair.py": "469e52848dbb225369ac9a5be7dd230448dea760c5142c6cab803303bd3d2f22",
        HERE
        / "seed_practice.py": "f808fb2fe7098b197c78f8e6592726e821b9812a306a748d9a8d988b271b3536",
        root
        / "tests/desktop_reading_fixture.py": "8b011069da13c31ca668c0cc40a4cd886837a05d8cd08ba755d65417bf86dc8c",
        root
        / "tests/desktop_listening_fixture.py": "471eaf3880747bb63035811ce0ee5c3026ab7a090693a8897f656b3c2efebadc",
        D
        / "tests/desktop_exam_fixture.py": "b5b9eb0955e66c7be32257b965059744ad0d504655f1158230688b31eb993bee",
    }
    for p, h in pins.items():
        assert sha(checked(p)) == h, p


@contextmanager
def candidate(report):
    """Serve a freshly seeded database on loopback. The caller owns the outer temporary root."""
    root = D
    assert __debug__ and sys.flags.isolated and sys.dont_write_bytecode
    assert os.environ["GIT_OPTIONAL_LOCKS"] == "0" and Path.cwd() == D
    temp = Path(os.environ["TMPDIR"])
    assert temp.resolve() == temp == Path(tempfile.gettempdir())
    assert temp.parent.parent == Path("/tmp").resolve() and temp.parent.name.startswith("sage-qa.")
    assert Path(os.environ["HOME"]) == temp.parent / "home"
    assert not ({"app", "config", "models"} & sys.modules.keys())
    assert report["mode"] in ("reading", "listening", "exam")
    assert 1 <= report["serviceLimit"] <= 600
    check_tools(root)
    with patch.object(sys, "path", [str(PWA), str(HERE), *sys.path]):
        import pwa1_env as env
        import seed_practice
        import pair
    assert env.ROOT == D and env.isolated_env.ROOT == D
    assert Path(seed_practice.__file__) == HERE / "seed_practice.py"
    assert Path(pair.__file__) == HERE / "pair.py"
    env.claim_https_environment()
    files = inputs(root)
    ref_id = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    report["productFiles"] = len(files)
    report["worktreeDigest"] = sha(json.dumps(files, sort_keys=True).encode())

    def export(dest, ref, worktree):
        assert ref == ref_id and not worktree and dest.resolve() == dest
        assert dest.parent.parent == temp and dest.parent.name.startswith("w6-d0-env-")
        dest.mkdir(mode=0o700)
        for n, h in files.items():
            raw = checked(root / n)
            assert sha(raw) == h
            t = dest / n
            t.parent.mkdir(parents=True, exist_ok=True)
            with t.open("xb") as out:
                out.write(raw)
        return "checkout@" + ref_id[:12]

    def state():
        # Use only the exported product allowlist. Ignore concurrent additions to review docs.
        return {"git": {"input": sha(json.dumps(inputs(root), sort_keys=True).encode())}}

    class Desktop(env.Run):
        def use_preset(self, preset):
            assert preset == "F6"
            result = super().use_preset(preset)
            a = self.ids()["a"]
            self.flags = (
                ["PRACTICE_DESK_USER_IDS=", f"PRACTICE_PWA_USER_IDS={a}"]
                + [f for f in self.flags if not f.startswith("PRACTICE_DESK_USER_IDS=")]
                + [f"PRACTICE_APP_{name}_V2_ENABLED=1" for name in FLAGS]
            )
            assert "PRACTICE_QR_LOGIN_ENABLED=0" in self.flags
            return result

        def spawn(self, mode, *extra, db=None, port=None):
            if mode == "serve":
                b = self.ids()["b"]
                assert self.ids()["a"] != b and b > 1 and 1024 <= port <= 65535
                self.flags.extend(
                    [
                        "PRACTICE_DESKTOP_ENABLED=1",
                        f"PRACTICE_DESKTOP_HOSTS=127.0.0.1:{port}",
                        f"PRACTICE_DESKTOP_USER_IDS={b}",
                        *report.get("flags", []),
                    ]
                )
            return super().spawn(mode, *extra, db=db, port=port)

    spawn = env.spawn_stoppable

    def spawn_isolated(cmd, **kw):
        assert cmd[:3] == [sys.executable, "-B", str(env.CHILD)]
        return spawn([cmd[0], "-I", *cmd[1:]], **kw)

    sigs = {s: signal.getsignal(s) for s in [signal.SIGTERM, signal.SIGHUP, signal.SIGINT]}
    env.interrupt_on_signals()
    try:
        with (
            patch.object(env.isolated_env, "export_tree", export),
            patch.object(env.isolated_env, "repo_state", state),
            patch.object(env, "spawn_stoppable", spawn_isolated),
            patch.dict(env.PRESETS, F6=(True, ("a",), True, False)),
        ):
            case = Desktop(ref=ref_id)
            server = None
            try:
                assert all(sha(checked(case.tree / n)) == h for n, h in files.items())
                assert not any(t.is_symlink() for t in case.tree.rglob("*"))
                case.seed(timeout=90)
                if report["mode"] in ("reading", "listening"):
                    seed_practice.seed(case, env, report["mode"], root)
                else:
                    pair.materials(case.tree, report.get("trackSeconds", 4))
                    (case.data / "mode").write_text("desk")
                    result = case.data / "pair.json"
                    case.run(
                        "probe", "--probe", str(HERE / "pair.py"), "--out", str(result), timeout=60
                    )
                    assert json.loads(result.read_bytes())["pair"]["created"]
                server = env.Server(case)
                server.start("F6", duration=report["serviceLimit"])
                report["disjointDesktopAndPwaStudents"] = True
                yield case, server, env
            finally:
                try:
                    if server and server.child:
                        assert server.stop() == 0
                finally:
                    for child in case.children:
                        if child.poll() is None:
                            case._stop_and_collect(child, "abnormal exit")
                    cleanup = case.close()
                    report.setdefault("cleanup", {})["lab"] = cleanup
                    assert (
                        cleanup["ok"]
                        and not cleanup["wechat_mock_calls"]
                        and not cleanup["wechat_token_requests"]
                    )
                    assert all(r["exit"] == 0 for r in case.reports)
                    assert len(case.children) == len(case.reports)
                    assert not any(s["forced"] for s in case.stops)
    finally:
        for sig, handler in sigs.items():
            signal.signal(sig, handler)
