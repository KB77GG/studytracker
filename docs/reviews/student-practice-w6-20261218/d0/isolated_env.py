"""W6 D0 isolated development / test environment (synthetic data only).

    .venv/bin/python -B docs/reviews/student-practice-w6-20261218/d0/isolated_env.py selfcheck
    .venv/bin/python -B docs/reviews/student-practice-w6-20261218/d0/isolated_env.py serve [--duration 600]
    .venv/bin/python -B .../isolated_env.py serve --ref 675e942 --flag PRACTICE_DESK_ENABLED=1

What it does, every run:

* Exports the code (``--ref`` commit via ``git archive``, or the current working tree with
  ``--worktree``) into a fresh temporary directory and runs the app from there, so nothing is
  imported from, compiled into, or written to the repository checkout. A snapshot that holds
  ``.env`` or any ``*.db`` file is refused.
* Starts the app in a child process with an emptied environment (PATH, a temporary HOME and
  TMPDIR only) and an injected ``config`` module: temporary SQLite, random SECRET_KEY,
  synthetic WeChat app id/secret, closed scheduler URL. The repository ``config.py`` (which
  reads ``.env``) is never imported.
* Seeds synthetic staff, students, Cambridge / jijing / vocabulary / plain tasks, a mock exam,
  a score record and a small vocabulary book. Rows are written with the columns ``main``
  already has, i.e. exactly as an existing production row looks before a W0-W5 upgrade.
* Network: every non-loopback ``connect`` / ``getaddrinfo`` is refused and counted (WeChat,
  9fnnn, scheduler, Aliyun, Tencent, Azure, Qwen, DeepSeek ... all included). WeChat
  ``jscode2session`` is replaced by a mock that maps ``synthetic-<key>`` codes to synthetic
  openids; the WeChat access-token fetch returns nothing, so subscribe messages are never sent.
  Both are counted.
* Serves on 127.0.0.1 only (``serve``/``selfcheck``) or runs an in-process probe (``probe``).
* After the child exits it checks and prints a residue report: temporary directory removed,
  port closed, child gone, no non-loopback attempt, and the repository's HEAD, ``git status``
  (ignored files included) and the ignored ``app.db`` / ``.env`` byte-for-byte unchanged.
  Any residue makes the run exit non-zero.

Synthetic passwords are random per run and printed only to the terminal of ``serve``; never
copy them into a report. Nothing here reads a real account, key, database or domain.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import types
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LOOPBACK = {"127.0.0.1", "::1", "localhost", "0.0.0.0"}
PAPERS = {"listening": "ielts10_test1", "reading": "ielts10_test1_reading"}
JIJING_PART = "jijing_10_test_22_part_1_1663"
STUDENTS = ("plain", "w5", "desktop", "both")


# --------------------------------------------------------------------------- supervisor


def repo_state() -> dict:
    """What must be identical before and after a run."""

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True
        ).stdout

    state = {
        "head": git("rev-parse", "HEAD").strip(),
        "status": git("status", "--porcelain=v1", "--untracked-files=all", "--ignored=matching"),
        "stash": git("stash", "list"),
    }
    for name in ("app.db", ".env", "instance"):
        path = ROOT / name
        if path.is_file():
            data = path.read_bytes()
            stat = path.stat()
            state[name] = {
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
            }
        elif path.is_dir():
            state[name] = sorted(
                (str(p.relative_to(ROOT)), p.stat().st_size, p.stat().st_mtime_ns)
                for p in path.rglob("*")
                if p.is_file()
            )
        else:
            state[name] = None
    return state


def export_tree(dest: Path, ref: str | None, worktree: bool) -> str:
    dest.mkdir(parents=True)
    if worktree:
        listed = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            check=True,
        ).stdout.split(b"\0")
        for raw in filter(None, listed):
            rel = raw.decode()
            source = ROOT / rel
            if not source.is_file():
                continue  # deleted in the working tree
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        label = "worktree@" + subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    else:
        archive = dest.parent / "snapshot.tar"
        with archive.open("wb") as handle:
            subprocess.run(
                ["git", "-C", str(ROOT), "archive", "--format=tar", ref], stdout=handle, check=True
            )
        with tarfile.open(archive) as bundle:
            bundle.extractall(dest, filter="data")
        archive.unlink()
        label = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--short", ref],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    forbidden = [str(p.relative_to(dest)) for p in dest.rglob("*") if p.name == ".env"]
    forbidden += [str(p.relative_to(dest)) for p in dest.rglob("*.db")]
    forbidden += [str(p.relative_to(dest)) for p in dest.rglob("*.sqlite*")]
    if forbidden:
        raise SystemExit(f"refusing snapshot with private files: {forbidden}")
    return label


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def port_open(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def leftover_processes(marker: str) -> list[int]:
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            cmdline = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="ignore")
        except OSError:
            continue
        if marker in cmdline:
            found.append(int(entry.name))
    return found


class Environment:
    """One temporary root: tree/ (code), data/ (DB, uploads, reports), home/, tmp/."""

    def __init__(self, *, ref=None, worktree=False, keep=False, flags=(), secret=None):
        self.before = repo_state()
        self.root = Path(tempfile.mkdtemp(prefix="w6-d0-env-"))
        self.tree, self.data = self.root / "tree", self.root / "data"
        for sub in ("data", "home", "tmp"):
            (self.root / sub).mkdir()
        self.label = export_tree(self.tree, ref or "HEAD", worktree)
        self.keep = keep
        self.flags = list(flags)
        self.secret = secret or secrets.token_urlsafe(32)
        self.reports: list[dict] = []
        self.ports: list[int] = []

    def child_env(self) -> dict:
        return {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.root / "home"),
            "TMPDIR": str(self.root / "tmp"),
            "LANG": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONHASHSEED": "0",
            "EXAM_SPRINT_STATE_DIR": str(self.data / "exam_sprint"),
            "W6_D0_SECRET": self.secret,
        }

    def spawn(self, mode: str, *extra: str, db: Path | None = None, port: int | None = None):
        args = [
            sys.executable,
            "-B",
            str(Path(__file__).resolve()),
            "_child",
            mode,
            "--tree",
            str(self.tree),
            "--data",
            str(self.data),
            "--db",
            str(db or self.data / "app.sqlite"),
        ]
        for flag in self.flags:
            args += ["--flag", flag]
        if port:
            args += ["--port", str(port)]
            self.ports.append(port)
        return subprocess.Popen(
            [*args, *extra],
            cwd=str(self.tree),
            env=self.child_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def run(self, mode: str, *extra: str, db: Path | None = None, timeout=600) -> dict:
        child = self.spawn(mode, *extra, db=db)
        out, err = child.communicate(timeout=timeout)
        report = self.collect(child.returncode, err)
        if child.returncode != 0:
            sys.stderr.write(err[-6000:])
            raise SystemExit(f"child {mode} failed with {child.returncode}")
        return {"stdout": out, **report}

    def collect(self, code: int, stderr: str) -> dict:
        path = self.data / "outbound.json"
        report = json.loads(path.read_text()) if path.exists() else {"missing": True}
        if path.exists():
            path.unlink()
        report["exit"] = code
        self.reports.append(report)
        return report

    def close(self) -> dict:
        """Remove the temporary root and prove that nothing is left behind."""
        marker = str(self.root)
        if not self.keep:
            shutil.rmtree(self.root, ignore_errors=False)
        after = repo_state()
        changed = sorted(k for k in self.before if self.before[k] != after.get(k))
        outbound = sum(len(r.get("blocked", [])) for r in self.reports)
        residue = {
            "snapshot": self.label,
            "temp_root_removed": self.keep or not self.root.exists(),
            "ports_closed": all(not port_open(p) for p in self.ports),
            "leftover_processes": leftover_processes(marker),
            "repo_state_changed": changed,
            "non_loopback_attempts": outbound,
            "wechat_mock_calls": sum(r.get("wechat_mock_calls", 0) for r in self.reports),
            "wechat_token_requests": sum(r.get("wechat_token_requests", 0) for r in self.reports),
            "children": len(self.reports),
            "children_with_missing_report": sum(1 for r in self.reports if r.get("missing")),
        }
        residue["ok"] = (
            residue["temp_root_removed"]
            and residue["ports_closed"]
            and not residue["leftover_processes"]
            and not changed
            and outbound == 0
            and residue["children_with_missing_report"] == 0
        )
        return residue


# --------------------------------------------------------------------------- child side


class Outbound:
    def __init__(self):
        self.blocked: list[str] = []
        self.wechat_mock_calls = 0
        self.wechat_token_requests = 0

    def guard(self):
        real_connect = socket.socket.connect
        real_connect_ex = socket.socket.connect_ex
        real_getaddrinfo = socket.getaddrinfo
        record = self

        def allowed(address) -> bool:
            if isinstance(address, tuple) and address:
                return str(address[0]) in LOOPBACK
            return False

        def connect(sock, address, *args):
            if not allowed(address):
                record.blocked.append(f"connect:{address!r}"[:120])
                raise OSError("network blocked by W6 D0 isolated env")
            return real_connect(sock, address, *args)

        def connect_ex(sock, address, *args):
            if not allowed(address):
                record.blocked.append(f"connect_ex:{address!r}"[:120])
                return 111
            return real_connect_ex(sock, address, *args)

        def getaddrinfo(host, *args, **kwargs):
            if str(host) not in LOOPBACK:
                record.blocked.append(f"getaddrinfo:{host}"[:120])
                raise socket.gaierror("network blocked by W6 D0 isolated env")
            return real_getaddrinfo(host, *args, **kwargs)

        socket.socket.connect = connect
        socket.socket.connect_ex = connect_ex
        socket.getaddrinfo = getaddrinfo

    def mock_wechat(self):
        import api.wechat as wechat

        record = self

        def get_wechat_session(code):
            record.wechat_mock_calls += 1
            if isinstance(code, str) and code.startswith("synthetic-"):
                return {"openid": "synthetic-openid-" + code[len("synthetic-") :]}
            return {"errcode": 40029, "errmsg": "invalid code (W6 D0 mock)"}

        def access_token():
            record.wechat_token_requests += 1
            return None

        wechat.get_wechat_session = get_wechat_session
        wechat._get_access_token = access_token

    def write(self, data: Path):
        (data / "outbound.json").write_text(
            json.dumps(
                {
                    "blocked": self.blocked,
                    "wechat_mock_calls": self.wechat_mock_calls,
                    "wechat_token_requests": self.wechat_token_requests,
                }
            )
        )


def parse_flag(raw: str):
    key, _, value = raw.partition("=")
    if value.lower() in ("1", "true", "yes", "on"):
        return key, True
    if value.lower() in ("0", "false", "no", "off"):
        return key, False
    return key, value


def private_config(data: Path, db: Path, flags: list[str]):
    secret = os.environ.get("W6_D0_SECRET") or secrets.token_urlsafe(32)
    values = {
        "TESTING": True,
        "SECRET_KEY": secret,
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db}",
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "UPLOAD_FOLDER": str(data / "uploads"),
        "SESSION_COOKIE_SECURE": False,
        "CLASSROOM_PASSCODE": "w6-d0-" + hashlib.sha256(secret.encode()).hexdigest()[:12],
        "WECHAT_APPID": "wx-synthetic-w6-d0",
        "WECHAT_SECRET": "synthetic-not-a-secret",
        "SCHEDULER_BASE_URL": "http://127.0.0.1:9",
        "SCHEDULER_PUSH_TOKEN": None,
        "TOEFL_MOCK_RECORDING_FOLDER": str(data / "toefl"),
        "PRACTICE_VOCABULARY_WEB_ENABLED": True,
    }
    values.update(parse_flag(flag) for flag in flags)
    (data / "uploads").mkdir(exist_ok=True)
    config = types.ModuleType("config")
    config.Config = type("W6D0IsolatedConfig", (), values)
    config.BASE_DIR = os.getcwd()
    sys.modules["config"] = config
    return values


def load_app(tree: Path, data: Path, db: Path, flags: list[str]):
    os.chdir(tree)
    sys.path.insert(0, str(tree))
    values = private_config(data, db, flags)
    module = importlib.import_module("app")
    from models import db as database

    with module.app.app_context():
        assert Path(database.engine.url.database).resolve() == db.resolve()
        assert str(db.resolve()).startswith(str(data.resolve()))
        database.create_all()
    return module.app, values


def seed(app, values) -> dict:
    """Synthetic rows written with columns that exist on main (legacy-shaped)."""
    from models import (
        DictationBook,
        DictationWord,
        MockExam,
        ScoreRecord,
        StudentProfile,
        Task,
        User,
        db,
    )
    from services.task_date_gate import beijing_today

    today = beijing_today().isoformat()
    manifest = {"password": secrets.token_urlsafe(12), "users": {}, "tasks": {}}
    with app.app_context():

        def user(key, role, openid=None):
            row = User(
                username=f"w6d0_{key}",
                display_name=f"W6合成{key}",
                role=role,
                is_active=True,
                password_hash="x",
                wechat_openid=openid,
            )
            row.set_password(manifest["password"])
            db.session.add(row)
            db.session.flush()
            return row

        admin = user("admin", User.ROLE_ADMIN)
        teacher = user("teacher", User.ROLE_TEACHER, "synthetic-openid-teacher")
        manifest["users"]["admin"] = {"id": admin.id, "username": admin.username}
        manifest["users"]["teacher"] = {"id": teacher.id, "username": teacher.username}
        book = DictationBook(
            title="W6合成词书",
            word_count=4,
            created_by=teacher.id,
            is_active=True,
            book_type="vocabulary",
        )
        db.session.add(book)
        db.session.flush()
        for sequence, (word, zh) in enumerate(
            (("abandon", "放弃"), ("benefit", "益处"), ("crucial", "关键的"), ("derive", "得到")), 1
        ):
            db.session.add(
                DictationWord(
                    book_id=book.id,
                    sequence=sequence,
                    word=word,
                    translation=zh,
                    vocab_ai_status="none",
                    vocab_report_count=0,
                )
            )
        for key in STUDENTS:
            row = user(key, User.ROLE_STUDENT, f"synthetic-openid-{key}")
            profile = StudentProfile(
                full_name=f"W6合成学生{key}", user_id=row.id, primary_teacher_id=teacher.id
            )
            db.session.add(profile)
            db.session.flush()
            manifest["users"][key] = {
                "id": row.id,
                "username": row.username,
                "profile": profile.id,
                "name": profile.full_name,
            }
            tasks = {}

            def task(name, profile=profile, tasks=tasks, **fields):
                row = Task(
                    student_name=profile.full_name,
                    date=today,
                    status="pending",
                    created_by=teacher.id,
                    planned_minutes=30,
                    **fields,
                )
                db.session.add(row)
                db.session.flush()
                tasks[name] = {"id": row.id, **{k: v for k, v in fields.items() if "token" in k}}

            task(
                "reading",
                category="雅思-阅读-整套",
                detail="W6合成阅读",
                reading_test_id=PAPERS["reading"],
                reading_passage_number=2,
                reading_access_token=secrets.token_urlsafe(16),
                grading_mode="reading_test",
            )
            task(
                "listening",
                category="雅思-听力-整套",
                detail="W6合成听力",
                listening_resource_type="cambridge_test",
                listening_exercise_id=PAPERS["listening"],
                listening_access_token=secrets.token_urlsafe(16),
                question_ids=json.dumps({"listening_section_number": 2}),
            )
            task(
                "jijing",
                category="听力",
                detail="W6合成机经",
                listening_resource_type="jijing",
                listening_exercise_id=JIJING_PART,
                listening_access_token=secrets.token_urlsafe(16),
            )
            task(
                "vocabulary",
                category="单词",
                detail="W6合成背词",
                dictation_book_id=book.id,
                vocabulary_goal="reading",
                dictation_word_start=1,
                dictation_word_end=4,
            )
            task("plain", category="写作", detail="W6合成普通任务")
            manifest["tasks"][key] = tasks
            db.session.add(
                ScoreRecord(
                    student_id=profile.id,
                    exam_system="IELTS",
                    assessment_name="W6合成模考",
                    taken_on=beijing_today(),
                    total_score=6.5,
                    recorded_by=teacher.id,
                )
            )
        exam = MockExam(
            name="W6合成模考",
            listening_test_id=PAPERS["listening"],
            reading_test_id=PAPERS["reading"],
            listening_minutes=30,
            reading_minutes=60,
            writing_minutes=60,
            pincode="".join(secrets.choice("0123456789") for _ in range(6)),
            is_active=True,
            created_by=teacher.id,
        )
        db.session.add(exam)
        db.session.flush()
        manifest["mock_exam"] = {"id": exam.id, "pincode": exam.pincode}
        manifest["classroom_passcode"] = values["CLASSROOM_PASSCODE"]
        manifest["vocabulary_book"] = book.id
        db.session.commit()
    return manifest


def serve(app, port: int, duration: float, ready_note: dict):
    from werkzeug.serving import WSGIRequestHandler, make_server

    class Quiet(WSGIRequestHandler):
        def log(self, *args):
            pass

    server = make_server("127.0.0.1", port, app, threaded=True, request_handler=Quiet)
    stop = threading.Event()

    def shutdown(*_):
        stop.set()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print("READY " + json.dumps({"url": f"http://127.0.0.1:{port}", **ready_note}), flush=True)
    stop.wait(duration if duration > 0 else None)
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def child_main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("seed", "probe", "serve"))
    parser.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--flag", action="append", default=[])
    parser.add_argument("--port", type=int)
    parser.add_argument("--duration", type=float, default=0)
    parser.add_argument("--probe")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--show-credentials", action="store_true")
    args = parser.parse_args(argv)
    outbound = Outbound()
    outbound.guard()
    try:
        app, values = load_app(args.tree, args.data, args.db, args.flag)
        outbound.mock_wechat()
        manifest_path = args.manifest or args.data / "seed.json"
        if args.mode == "seed" or not manifest_path.exists():
            manifest = seed(app, values)
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False))
        manifest = json.loads(manifest_path.read_text())
        if args.mode == "probe":
            spec = importlib.util.spec_from_file_location("w6_d0_probe", args.probe)
            probe = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(probe)
            result = probe.run(app, manifest)
            args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True))
        elif args.mode == "serve":
            note = {"users": sorted(manifest["users"])}
            if args.show_credentials:
                note["synthetic_password"] = manifest["password"]
                note["classroom_passcode"] = manifest["classroom_passcode"]
                note["wechat_mock"] = "POST /api/wechat/login {code: 'synthetic-<student key>'}"
            serve(app, args.port, args.duration, note)
        from models import db

        with app.app_context():
            db.session.remove()
            db.engine.dispose()
    finally:
        outbound.write(args.data)
    return 0


# --------------------------------------------------------------------------- self check


def http_selfcheck(base: str, manifest_users: list[str], password: str) -> dict:
    """Drive the served app over real loopback HTTP: web login, mini program mock login."""
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    raw = urllib.request.build_opener(NoRedirect, urllib.request.HTTPCookieProcessor(jar))

    def call(opener_, method, path, data=None, headers=None):
        body = None
        headers = dict(headers or {})
        if isinstance(data, dict) and headers.get("Content-Type") == "application/json":
            body = json.dumps(data).encode()
        elif isinstance(data, dict):
            body = urllib.parse.urlencode(data).encode()
        request = urllib.request.Request(base + path, data=body, method=method, headers=headers)
        try:
            with opener_.open(request, timeout=20) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    results = {}
    results["login_page"] = call(opener, "GET", "/login")[0]
    status, _ = call(raw, "POST", "/login", {"username": "w6d0_plain", "password": password})
    results["web_login_redirect"] = status
    results["student_today"] = call(opener, "GET", "/student/today")[0]
    status, body = call(
        opener,
        "POST",
        "/api/wechat/login",
        {"code": "synthetic-plain"},
        {"Content-Type": "application/json"},
    )
    token = (json.loads(body or b"{}").get("data") or {}).get("token") or json.loads(
        body or b"{}"
    ).get("token")
    results["wechat_mock_login"] = status
    results["wechat_mock_login_token"] = bool(token)
    status, body = call(
        opener,
        "GET",
        "/api/miniprogram/student/tasks/today",
        headers={"Authorization": f"Bearer {token}"},
    )
    results["mp_tasks_today"] = status
    payload = json.loads(body or b"{}")
    results["mp_tasks_today_count"] = len(
        payload.get("tasks") or (payload.get("data") or {}).get("tasks") or []
    )
    status, _ = call(
        opener, "POST", "/api/wechat/login", {"code": "real-looking-code"}, {"Content-Type": "application/json"}
    )
    results["wechat_non_synthetic_code_rejected"] = status
    results["users"] = manifest_users
    return results


def cmd_selfcheck(args) -> int:
    env = Environment(ref=args.ref, worktree=args.worktree, keep=False, flags=args.flag)
    result = {"snapshot": env.label}
    try:
        env.run("seed")
        manifest = json.loads((env.data / "seed.json").read_text())
        port = free_port()
        child = env.spawn("serve", "--duration", "120", port=port)
        line = child.stdout.readline()
        if not line.startswith("READY "):
            child.kill()
            sys.stderr.write(child.stderr.read()[-4000:])
            raise SystemExit("server did not start")
        ready = json.loads(line[6:])
        result["http"] = http_selfcheck(ready["url"], ready["users"], manifest["password"])
        child.send_signal(signal.SIGTERM)
        child.wait(timeout=30)
        env.collect(child.returncode, "")
        result["server_exit"] = child.returncode
    finally:
        residue = env.close()
    result["residue"] = residue
    http = result.get("http", {})
    checks = {
        "login_page_200": http.get("login_page") == 200,
        "web_login_redirects": http.get("web_login_redirect") == 302,
        "student_today_200": http.get("student_today") == 200,
        "wechat_mock_login_ok": http.get("wechat_mock_login") == 200 and http.get("wechat_mock_login_token"),
        "mp_tasks_today_200": http.get("mp_tasks_today") == 200,
        "mp_tasks_today_sees_seeded_tasks": http.get("mp_tasks_today_count", 0) >= 5,
        "non_synthetic_code_refused": http.get("wechat_non_synthetic_code_rejected") == 400,
        "server_stopped_cleanly": result.get("server_exit") == 0,
        "residue_ok": residue["ok"],
    }
    result["checks"] = checks
    print(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True))
    ok = all(checks.values())
    print("W6_D0_SELFCHECK_OK" if ok else "W6_D0_SELFCHECK_FAILED")
    return 0 if ok else 1


def cmd_serve(args) -> int:
    env = Environment(ref=args.ref, worktree=args.worktree, keep=False, flags=args.flag)
    try:
        env.run("seed")
        port = args.port or free_port()
        child = env.spawn("serve", "--duration", str(args.duration), "--show-credentials", port=port)
        print(child.stdout.readline().strip(), flush=True)
        print("Ctrl-C stops the server and runs the residue check.", flush=True)
        try:
            child.wait()
        except KeyboardInterrupt:
            child.send_signal(signal.SIGTERM)
            child.wait(timeout=30)
        env.collect(child.returncode, "")
    finally:
        residue = env.close()
    print(json.dumps({"residue": residue}, indent=1, sort_keys=True))
    return 0 if residue["ok"] else 1


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "_child":
        return child_main(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("selfcheck", "serve"))
    parser.add_argument("--ref", default="HEAD", help="commit to export (default HEAD)")
    parser.add_argument("--worktree", action="store_true", help="export the working tree instead")
    parser.add_argument("--flag", action="append", default=[], help="config override KEY=VALUE")
    parser.add_argument("--port", type=int)
    parser.add_argument("--duration", type=float, default=0, help="serve seconds (0 = until Ctrl-C)")
    args = parser.parse_args(argv)
    return cmd_selfcheck(args) if args.command == "selfcheck" else cmd_serve(args)


if __name__ == "__main__":
    raise SystemExit(main())
