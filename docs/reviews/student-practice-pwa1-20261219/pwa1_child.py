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

Stopping (PWA-1.2). SIGTERM and SIGINT are taken over before anything else is loaded, by a handler
that only records the signal (``StopRequest``): it takes no lock, waits for nothing and raises
nothing, so it is safe in any bytecode of the main thread, inside a lock's own code included. The
main thread reads the record at fixed checkpoints before READY (after the app import, after the
checks, between seeding and probing steps) and every ``POLL`` seconds while serving. A stop asked
for before READY ends the child with ``CANCELLED`` and no READY line; a stop while serving ends it
with 0. Both write the outbound report, so a supervisor that waits for the child never loses it.
The supervisor starts this process with SIGTERM and SIGINT blocked (pwa1_env.spawn_stoppable) and
``StopRequest.install`` unblocks them once its handler is in place: a stop sent while the interpreter
is still starting stays pending and reaches the handler, instead of ending the child with -15 and
no report (seen once in the switching drill before this was added).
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
CANCELLED = 75  # exit code: stopped on request before READY, report written (EX_TEMPFAIL)
POLL = 0.2  # seconds between two looks at the stop record while serving


class StopRequest:
    """The one thing a stop signal changes: ``signum`` (the first signal received).

    ``handler`` is installed for SIGTERM and SIGINT. It assigns one attribute and returns: no lock,
    no Event, no I/O, no exception. A signal handler runs in the main thread between two bytecodes,
    which can be inside ``threading`` code that holds a lock the handler would need (PWA-1.1 set an
    Event there and waited on its own lock); a plain assignment cannot block and may run again while
    it runs. Whoever waits reads ``requested`` instead."""

    __slots__ = ("signum",)

    def __init__(self):
        self.signum = None

    def handler(self, signum, _frame):
        if self.signum is None:
            self.signum = signum

    @property
    def requested(self) -> bool:
        return self.signum is not None

    def install(self) -> StopRequest:
        signal.signal(signal.SIGTERM, self.handler)
        signal.signal(signal.SIGINT, self.handler)
        # Started blocked by the supervisor (pwa1_env.spawn_stoppable): a stop that came during
        # start-up is pending and is delivered to the handler now.
        signal.pthread_sigmask(signal.SIG_UNBLOCK, (signal.SIGTERM, signal.SIGINT))
        return self


def _pause(seconds: float) -> None:
    """The only wait of the serving loop (a test schedules a signal exactly here)."""
    time.sleep(seconds)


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


def serve(app, port: int, duration: float, note: dict, stop: StopRequest | None = None) -> bool:
    """Serve until a stop signal, the end of ``duration`` or the supervisor's disappearance.

    Returns False, without a READY line, when a stop was asked for before serving began."""
    stop = stop or StopRequest().install()
    if stop.requested:
        return False
    server = _Server(("127.0.0.1", port), _Quiet)
    server.set_app(app)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
    thread.start()
    end = time.monotonic() + duration if duration > 0 else None
    print("READY " + json.dumps({"port": port, **note}), flush=True)
    # The main thread only sleeps a short, bounded time and then reads the stop record. Python runs
    # signal handlers only on the main thread; a SIGTERM the kernel hands to another thread is run at
    # the next wake-up at the latest. Waking also notices a supervisor killed without cleanup: the
    # backend stops too. Nothing here waits on a lock the signal handler could need.
    while not stop.requested:
        if os.getppid() != PARENT or (end is not None and time.monotonic() >= end):
            break
        _pause(POLL)
    # shutdown() waits for serve_forever without a time limit; bound it so a stuck request thread
    # cannot keep the child (and its report) waiting past the supervisor's grace.
    closer = threading.Thread(target=server.shutdown, daemon=True, name="shutdown")
    closer.start()
    closer.join(timeout=5)
    server.server_close()
    thread.join(timeout=5)
    return True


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
    stop = StopRequest().install()  # before the app import: a stop during loading is never lost
    outbound = isolated_env.Outbound()
    outbound.guard()
    try:
        return _work(args, stop, outbound)
    finally:
        outbound.write(args.data)


def _work(args, stop: StopRequest, outbound) -> int:
    app, values = isolated_env.load_app(args.tree, args.data, args.db, args.flag)
    outbound.mock_wechat()
    assert_isolated(app, args.data, args.db)
    if args.abort_after_load:
        raise SystemExit(70)  # a start that fails half way: no seed, no READY
    if stop.requested:
        return _close(app, CANCELLED)
    if args.mutation:
        load_mutation(args.mutation_module, args.mutation, app)
    manifest_path = args.manifest or args.data / "seed.json"
    if args.mode == "seed":
        manifest_path.write_text(json.dumps(seed(app, values), ensure_ascii=False))
        return _close(app, CANCELLED if stop.requested else 0)
    manifest = json.loads(manifest_path.read_text())
    if args.mode == "probe":
        result = {}
        for probe_path in args.probe:
            if stop.requested:
                return _close(app, CANCELLED)
            spec = importlib.util.spec_from_file_location(f"pwa1_probe_{len(result)}", probe_path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            result[Path(probe_path).stem] = module.run(app, manifest)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True))
        return _close(app, 0)
    from models import db

    with app.app_context():
        database = str(Path(db.engine.url.database).resolve())
    served = serve(app, args.port, args.duration, {"database": database, "users": sorted(manifest["pwa1"]["users"])},
                   stop)
    return _close(app, 0 if served else CANCELLED)


def _close(app, code: int) -> int:
    from models import db

    with app.app_context():
        db.session.remove()
        db.engine.dispose()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
