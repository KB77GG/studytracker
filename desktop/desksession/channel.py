"""Disposable desktop channel. Business entrypoint and configuration stay unloaded."""

import json
import re
import secrets
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask, redirect, request
from flask_login import LoginManager

ROOT = Path(__file__).resolve().parents[2]
assert "app" not in sys.modules and "config" not in sys.modules
sys.modules["app"] = sys.modules["config"] = None
sys.path.insert(0, str(ROOT))

from api.practice_desktop import HOME, desktop
from models import (
    ExamIntegrityPolicy,
    ExamIntegrityState,
    MockExam,
    MockExamReplacement,
    MockExamSession,
    StudentProfile,
    User,
    db,
    utcnow_naive,
)
from services import desktop_exam_paper, exam_integrity, practice_access, web_session

HOST = "127.0.0.1:54400"
ORIGIN = "http://" + HOST
IDENTITY = "/api/practice/identity"
EXAM = HOME + "exams/71"
VERSION = json.loads((ROOT / "desktop/package.json").read_text())["version"]
CLIENT = {"X-StudyTracker-Client": "desktop/" + VERSION}
DEVICE = {"X-Desktop-Device": "a" * 32}


def make_app():
    app = Flask(__name__, template_folder=str(ROOT / "templates"))
    app.config.update(
        TESTING=True,
        SECRET_KEY=secrets.token_bytes(32),
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        PRACTICE_DESKTOP_ENABLED=True,
        PRACTICE_DESKTOP_HOSTS=HOST,
        PRACTICE_DESKTOP_USER_IDS="1,2",
    )
    db.init_app(app)
    login_manager = LoginManager(app)
    login_manager.user_loader(lambda key: db.session.get(User, int(key)))
    app.register_blueprint(desktop)

    @app.context_processor
    def context():
        profile = practice_access.account_profile()
        return dict(
            practice_install_eligible=lambda: False,
            paper_owner=practice_access.owner_key(),
            paper_name=profile.full_name if profile else "",
            paper_mode="student",
            student_desk=True,
        )

    # Two fixture endpoints stand in for app.py. Only the desktop blueprint,
    # Flask-Login, web_session, account binding and examination handlers are real.
    @app.route("/login", methods=["GET", "POST"])
    def login():
        assert request.desktop_home == HOME
        user = User.query.filter_by(username=request.form["username"]).one()
        assert user.is_active
        web_session.start(user)
        return web_session.finish(redirect(request.desktop_home))

    @app.get(IDENTITY)
    def api_practice_identity():
        assert request.desktop_admitted
        return dict(ok=True, owner_key=practice_access.owner_key())

    with app.app_context():
        db.create_all()
        for i in (1, 2, 3):
            db.session.add(User(id=i, username=f"sample{i}", role="student", password_hash="!"))
            db.session.add(StudentProfile(id=10 + i, user_id=i, full_name=f"Sample {i}"))
        for i in (7, 8):
            db.session.add(
                MockExam(
                    id=i,
                    name="Fixture",
                    pincode="unused",
                    listening_test_id="ielts1_test1",
                    reading_test_id="ielts1_test1_reading",
                )
            )
        db.session.add(
            ExamIntegrityPolicy(exam_kind=exam_integrity.KIND, exam_ref="7", mode="enforce")
        )
        db.session.commit()
    return app


def sitting(sid):
    return MockExamSession(
        id=sid,
        exam_id=7 if sid == 71 else 8,
        student_profile_id=11,
        student_name="Sample 1",
        access_token=secrets.token_hex(24),
    )


def running(app):
    now = utcnow_naive()
    with app.app_context():
        row = sitting(71)
        row.current_section = "reading"
        row.listening_started_at = now - timedelta(minutes=40)
        row.listening_deadline_at = now - timedelta(minutes=8)
        row.listening_submitted_at = now - timedelta(minutes=9)
        row.reading_started_at = now - timedelta(minutes=2)
        row.reading_deadline_at = now + timedelta(minutes=58)
        db.session.add(row)
        db.session.commit()


def replace_sitting(app):
    with app.app_context():
        db.session.get(MockExamSession, 71).status = "replaced"
        db.session.add(sitting(72))
        db.session.add(
            MockExamReplacement(
                old_session_id=71,
                new_session_id=72,
                student_profile_id=11,
                request_id=secrets.token_hex(12),
            )
        )
        db.session.commit()


def signed(app, number=1):
    client = app.test_client()
    response = client.post(
        "/login", base_url=ORIGIN, headers=CLIENT, data={"username": f"sample{number}"}
    )
    assert (response.status_code, response.location) == (302, HOME)
    return client


def mock_paper():
    # No test files. Only supply the presentation object needed on resume/prepare.
    return patch.object(
        desktop_exam_paper, "load", return_value=SimpleNamespace(units=[], durations=[])
    )


def exchange(app, client, packet):
    """One fixed student, exam and test protocol. No arbitrary URL or file access."""
    if packet == "run":
        running(app)
        return True
    if packet == "replace":
        replace_sitting(app)
        return True
    if packet == "counts":
        with app.app_context():
            state = ExamIntegrityState.query.one()
            return [
                state.blur_count,
                state.copy_blocked_count,
                state.paste_blocked_count,
                state.device_conflict_count,
                bool(state.hidden_at),
            ]
    path, method, headers, data = packet
    assert path in {
        HOME,
        HOME + "logout",
        IDENTITY,
        EXAM,
        "/login",
        *(EXAM + "/reading/" + op for op in ("event", "resume", "prepare")),
    }
    assert method in ("GET", "POST")
    options = {}
    if path == "/login":
        options["data"] = {"username": "sample1"}
    elif data is not None:
        options["json"] = data
    response = client.open(path, method=method, base_url=ORIGIN, headers=headers, **options)
    fields = ("X-Desktop-Exam", "X-Desktop-Exam-Scope", "Location")
    body = response.get_json(silent=True)
    if path == EXAM and response.status_code == 200:
        body = json.loads(re.search(r"data-exam='([^']+)'", response.text)[1])
    return dict(
        status=response.status_code,
        body=body,
        login='name="password"' in response.text,
        desk="data-desk-v2" in response.text,
        headers={k: response.headers.getlist(k) for k in fields if k in response.headers},
    )


if __name__ == "__main__":
    with mock_paper():
        app = make_app()
        client = app.test_client()
        for line in sys.stdin:
            print(json.dumps(exchange(app, client, json.loads(line))), flush=True)
