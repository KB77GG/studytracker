"""PWA-1 child process: runs the exported app on loopback with synthetic data only.

Started by ``pwa1_env.Run.spawn`` with an emptied environment (PATH, a temporary HOME and
TMPDIR, the run secret). Order, enforced here:

1. the network guard of the D0 runner (every non-loopback connect / getaddrinfo refused);
2. the injected ``config`` module (temporary SQLite, uploads, synthetic WeChat app), then the
   app import, then the WeChat mock (only ``jscode2session`` and the access-token fetch are
   replaced; every login state change still goes through the real routes);
3. isolation assertions (database, uploads, home, temp, config module, environment keys);
4. only then: seeding, probing or serving, and the ``READY`` line, which carries the port and
   the database path but no account, password, token or code.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import secrets
import signal
import socketserver
import sys
import threading
import time
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

HERE = Path(__file__).resolve().parent
# The supervisor, read once and as early as possible: a supervisor that dies while the app is still
# loading is noticed too (after that the process belongs to another parent).
PARENT = os.getppid()
D0 = HERE.parent / "student-practice-w6-20261218" / "d0"
sys.path.insert(0, str(D0))
import isolated_env  # noqa: E402

ALLOWED_ENV = {
    "PATH",
    "HOME",
    "TMPDIR",
    "PYTHONUTF8",
    "PYTHONDONTWRITEBYTECODE",
    "PYTHONHASHSEED",
    "EXAM_SPRINT_STATE_DIR",
    "W6_D0_SECRET",
    "LC_CTYPE",  # PEP 538 locale coercion in an empty environment
}
BENIGN_PREFIXES = ("__CF_", "__PYVENV_LAUNCHER__")  # set by macOS / framework Python
PAPERS = isolated_env.PAPERS


def assert_isolated(app, data: Path, db: Path) -> None:
    from models import db as database

    root = data.parent.resolve()
    with app.app_context():
        assert Path(database.engine.url.database).resolve() == db.resolve(), "database"
    assert str(db.resolve()).startswith(str(data.resolve())), "database outside data"
    assert str(Path(app.config["UPLOAD_FOLDER"]).resolve()).startswith(str(data.resolve()))
    assert getattr(sys.modules["config"], "__file__", None) is None, "repository config imported"
    assert app.config["WECHAT_APPID"].startswith("wx-synthetic"), "wechat app id"
    assert app.config["SCHEDULER_BASE_URL"].startswith("http://127.0.0.1"), "scheduler"
    assert app.secret_key == os.environ["W6_D0_SECRET"], "secret"
    for key in ("HOME", "TMPDIR"):
        assert str(Path(os.environ[key]).resolve()).startswith(str(root)), key
    extra = {k for k in set(os.environ) - ALLOWED_ENV if not k.startswith(BENIGN_PREFIXES)}
    assert not extra, f"unexpected environment keys: {sorted(extra)}"


def seed(app, values) -> dict:
    """D0 rows (legacy-shaped, used by the D0 probes) plus the PWA-1 accounts."""
    manifest = isolated_env.seed(app, values)
    manifest["pwa1"] = seed_pwa1(app, manifest)
    return manifest


def seed_pwa1(app, manifest) -> dict:
    from models import StudentProfile, Task, User, db
    from services.task_date_gate import beijing_today

    today = beijing_today().isoformat()
    teacher = manifest["users"]["teacher"]["id"]
    out = {"users": {}, "tasks": {}}
    names = {"a": "甲", "b": "乙", "c": "丙"}
    with app.app_context():

        def account(key, *, active=True, openid=True, profile=True, deleted=False):
            user = User(
                username=f"pwa1_{key}",
                display_name=f"PWA合成{key}",
                role=User.ROLE_STUDENT,
                is_active=active,
                password_hash="x",
                wechat_openid=f"synthetic-openid-pwa1_{key}" if openid else None,
            )
            user.set_password(manifest["password"])
            db.session.add(user)
            db.session.flush()
            entry = {"id": user.id, "username": user.username}
            if profile:
                row = StudentProfile(
                    full_name=f"PWA合成学生{names.get(key, key)}",
                    user_id=user.id,
                    primary_teacher_id=teacher,
                    is_deleted=deleted,
                )
                db.session.add(row)
                db.session.flush()
                entry.update(profile=row.id, name=row.full_name)
            out["users"][key] = entry
            return entry

        for key in ("a", "b", "c"):
            entry = account(key)
            tasks = {}

            def task(name, entry=entry, tasks=tasks, **fields):
                row = Task(
                    student_name=entry["name"],
                    date=today,
                    status="pending",
                    created_by=teacher,
                    planned_minutes=30,
                    **fields,
                )
                db.session.add(row)
                db.session.flush()
                tasks[name] = {"id": row.id, **{k: v for k, v in fields.items() if "token" in k}}

            task(
                "reading",
                category="雅思-阅读-整套",
                detail="PWA合成阅读作业",
                reading_test_id=PAPERS["reading"],
                reading_passage_number=2,
                reading_access_token=secrets.token_urlsafe(16),
                grading_mode="reading_test",
            )
            for scope in (1, 3):  # separate assignments for the two-window and retry cases
                task(
                    f"reading_p{scope}",
                    category="雅思-阅读-整套",
                    detail=f"PWA合成阅读作业 P{scope}",
                    reading_test_id=PAPERS["reading"],
                    reading_passage_number=scope,
                    reading_access_token=secrets.token_urlsafe(16),
                    grading_mode="reading_test",
                )
            task(
                "listening",
                category="雅思-听力-整套",
                detail="PWA合成听力作业",
                listening_resource_type="cambridge_test",
                listening_exercise_id=PAPERS["listening"],
                listening_access_token=secrets.token_urlsafe(16),
                question_ids=json.dumps({"listening_section_number": 2}),
            )
            task(
                "jijing",
                category="听力",
                detail="PWA合成机经",
                listening_resource_type="jijing",
                listening_exercise_id=isolated_env.JIJING_PART,
                listening_access_token=secrets.token_urlsafe(16),
            )
            task(
                "vocabulary",
                category="单词",
                detail="PWA合成背词",
                dictation_book_id=manifest["vocabulary_book"],
                vocabulary_goal="reading",
                dictation_word_start=1,
                dictation_word_end=4,
            )
            task("plain", category="写作", detail="PWA合成普通任务")
            out["tasks"][key] = tasks
        account("unbound", openid=False)
        account("disabled", active=False)
        account("noprofile", profile=False)
        account("deleted", deleted=True)
        db.session.commit()
    return out


class _Server(socketserver.ThreadingMixIn, WSGIServer):
    """Loopback only and no name lookup (wsgiref's server_bind asks for the host name)."""

    daemon_threads = True
    allow_reuse_address = True

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]
        self.setup_environ()


class _Quiet(WSGIRequestHandler):
    def log_message(self, *args):
        pass

    def address_string(self):
        return self.client_address[0]


def serve(app, port: int, duration: float, note: dict) -> None:
    server = _Server(("127.0.0.1", port), _Quiet)
    server.set_app(app)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
    thread.start()
    end = time.monotonic() + duration if duration > 0 else None
    print("READY " + json.dumps({"port": port, **note}), flush=True)
    # The main thread never waits without a timeout. Python runs signal handlers only on the main
    # thread, and a SIGTERM the kernel hands to another thread would otherwise sit unhandled until
    # something else woke it (the supervisor then gives up and kills, losing the report). Waking
    # every half second also notices a supervisor killed without cleanup: the backend stops too.
    while not stop.wait(0.5):
        if os.getppid() != PARENT or (end is not None and time.monotonic() >= end):
            break
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def load_mutation(path: Path | None, name: str, app) -> None:
    target = path or D0 / "mutations" / "compat_mutations.py"
    spec = importlib.util.spec_from_file_location("pwa1_mutation_module", target)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.apply(app, name)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("seed", "probe", "serve"))
    parser.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--flag", action="append", default=[])
    parser.add_argument("--port", type=int)
    parser.add_argument("--duration", type=float, default=0)
    parser.add_argument("--probe", action="append", default=[])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--mutation")
    parser.add_argument("--mutation-module", type=Path)
    parser.add_argument("--abort-after-load", action="store_true", help="shutdown drill only")
    args = parser.parse_args(argv)
    outbound = isolated_env.Outbound()
    outbound.guard()
    try:
        app, values = isolated_env.load_app(args.tree, args.data, args.db, args.flag)
        outbound.mock_wechat()
        assert_isolated(app, args.data, args.db)
        if args.abort_after_load:
            raise SystemExit(70)  # a start that fails half way: no seed, no READY
        if args.mutation:
            load_mutation(args.mutation_module, args.mutation, app)
        manifest_path = args.manifest or args.data / "seed.json"
        if args.mode == "seed":
            manifest_path.write_text(json.dumps(seed(app, values), ensure_ascii=False))
        manifest = json.loads(manifest_path.read_text())
        if args.mode == "probe":
            result = {}
            for probe_path in args.probe:
                spec = importlib.util.spec_from_file_location(f"pwa1_probe_{len(result)}", probe_path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                result[Path(probe_path).stem] = module.run(app, manifest)
            args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True))
        elif args.mode == "serve":
            from models import db

            with app.app_context():
                database = str(Path(db.engine.url.database).resolve())
            serve(app, args.port, args.duration, {"database": database, "users": sorted(manifest["pwa1"]["users"])})
        from models import db

        with app.app_context():
            db.session.remove()
            db.engine.dispose()
    finally:
        outbound.write(args.data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
