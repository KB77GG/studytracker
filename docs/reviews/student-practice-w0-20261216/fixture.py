"""W0 only. Each invocation owns its process, database, secrets and static overlay."""

import json
import logging
import os
import secrets
import sys
import types
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
AUDIO = Path(os.environ.get("PRACTICE_AUDIO_DIR", ROOT / "static/listening")).resolve() / "ielts10_test1_s1.mp3"
NAMES = {
    "a": "合成甲",
    "b": "合成乙",
    "t": "合成教师",
    "p": "合成家长",
    "d1": "合成同名",
    "d2": "合成同名",
    "off": "合成停用",
}
READ = "ielts10_test1_reading"
LISTEN = "ielts10_test1"


def isolate(tmp, missing):
    database = tmp / "w0.sqlite"
    assert not database.exists() and not database.is_relative_to(ROOT)

    def guard(event, args):
        if event == "sqlite3.connect" and args[0] != ":memory:":
            if Path(args[0]).resolve() != database:
                raise RuntimeError("W0 refuses any other SQLite file")
        if event in ("socket.connect", "socket.getaddrinfo", "socket.bind"):
            host = args[0] if event == "socket.getaddrinfo" else args[1][0]
            if host not in ("127.0.0.1", "localhost", "::1"):
                raise RuntimeError("W0 is loopback only")

    sys.addaudithook(guard)
    sys.path.insert(0, str(ROOT))
    os.chdir(tmp)
    static = tmp / "static"
    (static / "listening").mkdir(parents=True)
    for path in (ROOT / "static").iterdir():
        if path.name != "listening":
            (static / path.name).symlink_to(path)
    for path in (ROOT / "static/listening").glob("*.json"):
        (static / "listening" / path.name).symlink_to(path)
    if not missing:
        if not AUDIO.is_file():
            raise FileNotFoundError("missing W0 S1 audio")
        (static / "listening" / AUDIO.name).symlink_to(AUDIO)
    config = types.ModuleType("config")
    config.Config = type(
        "W0Config",
        (),
        dict(
            SQLALCHEMY_DATABASE_URI=f"sqlite:///{database}",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            UPLOAD_FOLDER=str(tmp / "uploads"),
            SECRET_KEY=secrets.token_urlsafe(32),
            CLASSROOM_PASSCODE=secrets.token_urlsafe(8),
            SESSION_COOKIE_NAME="w0_" + secrets.token_hex(6),
            SESSION_COOKIE_SECURE=False,
            TESTING=False,
            PRACTICE_DESK_ENABLED=True,
            PRACTICE_DESK_USER_IDS="1,2,5,6",  # local synthetic students only

        ),
    )
    sys.modules["config"] = config
    logging.disable(logging.WARNING)
    import app as site

    site.app.static_folder = str(static)
    site.CLASSROOM_COOKIE_NAME = "room_" + secrets.token_hex(6)
    with site.app.app_context():
        assert Path(site.db.engine.url.database).resolve() == database
        site.db.create_all()
    return site


def seed(site, password):
    from werkzeug.security import generate_password_hash

    from models import PracticeSubmissionAttempt, ScoreRecord, StudentProfile, Task, User, db

    digest = generate_password_hash(password)
    roles = {"t": "teacher", "p": "parent"}
    people = {}
    for key, name in NAMES.items():
        person = User(
            username="w0_" + key,
            role=roles.get(key, "student"),
            display_name=name,
            password_hash=digest,
            is_active=key != "off",
        )
        db.session.add(person)
        db.session.flush()
        people[key] = person.id
    for key in sorted(NAMES.keys() - roles.keys()):
        db.session.add(
            StudentProfile(
                user_id=people[key], full_name=NAMES[key], primary_teacher_id=people["t"]
            )
        )
    today = site.beijing_today()

    def add(key, label, category, day=0, **values):
        task = Task(
            student_name=NAMES[key],
            date=(today + timedelta(days=day)).isoformat(),
            category=category,
            detail=label,
            created_by=people["t"],
            **values,
        )
        db.session.add(task)
        db.session.flush()
        return task

    def reading(key, test=1, passage=1, day=0):
        return add(
            key,
            f"剑雅10 Test {test} 阅读 P{passage}",
            "阅读",
            day,
            reading_access_token=secrets.token_urlsafe(),
            reading_test_id=f"ielts10_test{test}_reading",
            reading_passage_number=passage,
        )

    def listening(key):
        add(
            key,
            "剑雅10 Test 1 普通听力 S1",
            "听力",
            listening_exercise_id=LISTEN,
            listening_resource_type="cambridge_test",
            listening_access_token=secrets.token_urlsafe(),
            question_ids=json.dumps({"listening_section_number": 1}),
        )

    reading("a")
    listening("a")
    reading("a", passage=2, day=1)
    add(
        "a",
        "剑雅10 Test 1 精听",
        "精听",
        listening_exercise_id=LISTEN + "_s1",
        listening_resource_type="intensive",
        listening_access_token=secrets.token_urlsafe(),
    )
    reading("b")
    listening("b")
    reading("d1")
    reading("off")
    old = [reading(key, test) for test, key in enumerate(("a", "b", "d1"), 2)]
    for task, key in zip(old, ("a", "b", "d1"), strict=True):
        task.practice_student_id = StudentProfile.query.filter_by(user_id=people[key]).one().id
    db.session.commit()
    for task, key in zip(old, ("a", "b", "d1"), strict=True):
        client = site.app.test_client()
        with client.session_transaction() as auth:
            auth["_user_id"] = str(people[key])
        path = f"/api/reading/test/{task.reading_test_id}/submit"
        body = {"answers": {}, "task_id": task.id, "token": task.reading_access_token}
        with site.app.app_context():
            response = client.post(path, json=body)
        assert response.status_code == 200 and response.json["synced"]
        db.session.expire_all()
        yesterday = today - timedelta(days=1)
        task.date = yesterday.isoformat()
        task.submitted_at -= timedelta(days=1)
        task.reading_test_submission.submitted_at = task.submitted_at
        PracticeSubmissionAttempt.query.filter_by(task_id=task.id).one().submitted_at = (
            task.submitted_at
        )
        ScoreRecord.query.filter(
            ScoreRecord.assessment_name.endswith(f"（任务 #{task.id}）")
        ).one().taken_on = yesterday
        db.session.commit()


def configure(site, password, manual):
    from flask import abort, render_template_string, request

    app = site.app
    app.config["W0_HOST"] = "localhost"

    @app.before_request
    def local():
        if request.host != app.config["W0_HOST"] or request.remote_addr != "127.0.0.1":
            abort(403)
        if (
            request.host != "localhost"  # Only in-process fixture clients use localhost.
            and request.method not in ("GET", "HEAD")
            and request.path
            not in {
                "/login",
                "/classroom",
                "/api/listening/verify",
                "/api/practice/save-word",
                "/w0/start",
                f"/api/listening/test/{LISTEN}/submit",
                f"/api/reading/test/{READ}/submit",
            }
        ):
            abort(403)
        if request.headers.get("Sec-Fetch-Site") == "cross-site":
            abort(403)

    @app.after_request
    def offline(response):
        response.headers.update(
            {
                "Content-Security-Policy": "default-src 'self' data: blob: 'unsafe-inline'; "
                "form-action 'self'; frame-ancestors 'none'; connect-src 'self'",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
                "X-DNS-Prefetch-Control": "off",
            }
        )
        return response

    if manual:

        @app.get("/w0")
        def welcome():
            return render_template_string(
                """
<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>W0 · 本机听读演示</title>
<style>body{max-width:38rem;margin:8vh auto;padding:1rem;background:#f5f7fa;
color:#18364c;font:17px/1.7 system-ui}a{color:#065ec4}code{background:white;padding:4px}
strong{color:#15735a}</style>
<strong>W0　/　仅合成数据</strong><h1>听读续做与交卷</h1>
<p>本次临时密码 <code>{{ password }}</code>　请勿输入真实账号。</p>
<ol><li><a href="/login?next=/practices">账号登录</a>，输入 <code>w0_a</code>。
登录后直接点击「在练习中心查看任务与记录」。</li>
<li>在任务列表选阅读 P1 或普通听力 S1，答一题，点返回并保存，关闭标签页。</li>
<li>同一浏览器重开<a href="/practice#practiceAssignedTasks">任务列表</a>，检查恢复并交卷。</li>
<li>用独立隐私窗口打开此页，以 <code>w0_t</code> 登录，到<a href="/tasks">任务管理</a>选中相应任务，在「更多操作」中点「查看学习轨迹」。也可核对
<a href="/api/staff/tasks/1/attempt-history">阅读记录</a> 和
<a href="/api/staff/tasks/2/attempt-history">听力记录</a>（交卷前无记录）。</li></ol>
<p>对照账号 <code>w0_b</code>（合成乙）。<a href="/logout">退出账号</a>后，原账号草稿留在本浏览器，仅原账号重开可续。重置请关闭隐私窗口，停止并重启服务。</p></html>
""",
                password=password,
            )

    with app.app_context():
        seed(site, password)
