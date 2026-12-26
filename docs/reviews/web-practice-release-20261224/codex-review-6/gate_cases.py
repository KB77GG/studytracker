"""Run from candidate repo root with project Python -IB. No app, network or site DB."""

import contextlib
import io
import secrets
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from flask import Flask

from models import StudentProfile, Task, User, db
from scripts import check_practice_release as gate


def request(minutes, method, path, source="-"):
    at = now - timedelta(minutes=minutes)
    return (
        f'192.0.2.27 - - [{at:%d/%b/%Y:%H:%M:%S} +0000] "{method} {path} HTTP/2.0" '
        f'200 120 "{source}" "Synthetic Browser"\n'
    )


def run(label, rows, student=False):
    log.write_text("".join(rows), encoding="utf8")
    seen = gate.visits([str(log)])
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        report = gate.first.Report()
        gate.working(report, seen, now, window=True)
        if student:
            with gate.first.site(root, database).app_context():
                gate.entries(report, seen, now)
                gate.homework(report, database)
        code = report.end()
    print(
        label,
        "gate rc",
        code,
        "warnings",
        report.questions,
        "open",
        len(seen.opened),
        "tasks",
        len(seen.tasks),
    )
    for line in out.getvalue().splitlines():
        if any(term in line for term in ["最近 60 天", "都交了", "结论", "两小时内打开过"]):
            print("   ", line.strip())


now = datetime.now(UTC).replace(tzinfo=None)
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    database, log = root / "synthetic.db", root / "nginx.log"
    app = Flask("dummy", root_path=folder)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + str(database)
    db.init_app(app)
    with app.app_context():
        db.create_all()
        grant = secrets.token_urlsafe(16)
        a = User(username="example", role=User.ROLE_STUDENT, password_hash="N/A")
        p = StudentProfile(full_name="Synthetic A", user=a)
        db.session.add_all(
            [
                a,
                p,
                Task(
                    id=7,
                    date=gate.beijing_today().isoformat(),
                    student_name=p.full_name,
                    reading_test_id="example",
                    grading_mode="reading_test",
                    reading_access_token=grant,
                ),
            ]
        )
        db.session.commit()
    before = database.read_bytes()
    path = "/listening/test/example"
    host = "https://example.invalid"
    submit = "/api/listening/test/example/submit"
    get1 = request(45, "GET", path + "?section=1")
    get2 = request(30, "GET", path + "?section=2")
    post2 = request(10, "POST", submit, host + path + "?section=2")
    run("one section pending", [get1, get2, post2])
    run("control: different paper pending", [request(45, "GET", path + "2"), get2, post2])
    run("stale log", [request(72 * 60, "GET", "/")])
    run("no readable requests", [])
    link = "/reading/test/example?task_id=7&token=" + grant
    get = request(240, "GET", link)
    api = "/api/reading/test/example/submit"
    run("homework, browser omitted Referer", [get, request(230, "POST", api)], True)
    run("control: same with Referer", [get, request(230, "POST", api, host + link)], True)
    assert database.read_bytes() == before
    assert "app" not in sys.modules
