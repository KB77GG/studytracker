"""The release entrance with synthetic identities only. No app startup or sockets."""

import ast
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask, flash, redirect, render_template, request
from flask_login import LoginManager, current_user

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api import practice_desktop as routes  # noqa: E402
from models import StudentProfile, User, db  # noqa: E402
from services import (  # noqa: E402
    practice_channel,
    practice_materials,
    student_passwords,
    web_login,
    web_session,
)

BASE = "https://desk.studytracker.xin"
HOME = practice_channel.HOME
BASIC = {"X-StudyTracker-Client": "desktop/0.1.0"}
CAPABLE = {**BASIC, "X-StudyTracker-Resume": "1"}
FLAG = "X-Desktop-Resume"


class DesktopRememberTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        app = self.app = Flask(__name__, root_path=str(ROOT), instance_path=folder.name)
        app.config.update(
            TESTING=True,
            SECRET_KEY=secrets.token_bytes(32),
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SESSION_COOKIE_SAMESITE="Lax",
            PRACTICE_APP_UI_V2_ENABLED=True,
            PRACTICE_DESKTOP_HOSTS=BASE,
            PRACTICE_DESKTOP_ENABLED=True,
            PRACTICE_DESKTOP_USER_IDS="1",
        )
        db.init_app(app)
        app.register_blueprint(routes.desktop)
        app.after_request(practice_materials.private)
        app.jinja_env.globals["practice_install_eligible"] = lambda: False
        app.context_processor(
            lambda: (
                dict(paper_name=current_user.username, paper_owner="fixture")
                if current_user.is_authenticated
                else {}
            )
        )
        # Reuse both production sign-in functions without loading the business app.
        code = ast.parse((ROOT / "app.py").read_bytes())
        code.body = [
            fn
            for fn in code.body
            if isinstance(fn, ast.FunctionDef) and fn.name in ("login", "load_user")
        ]
        self.assertEqual(len(code.body), 2)
        scope = dict(
            app=app,
            login_manager=LoginManager(app),
            db=db,
            User=User,
            request=request,
            render_template=render_template,
            flash=flash,
            redirect=redirect,
            web_login=web_login,
            web_session=web_session,
            practice_channel=practice_channel,
            student_passwords=student_passwords,
        )
        exec(compile(code, "app.py", "exec"), scope)
        self.password = secrets.token_urlsafe(20)
        with app.app_context():
            self.assertEqual(db.engine.url.database, ":memory:")
            self.addCleanup(db.engine.dispose)
            db.create_all()
            for i in (1, 2):
                account = User(id=i, username=f"fixture{i}", role="student")
                account.set_password(self.password)
                db.session.add(account)
                db.session.add(StudentProfile(id=i, user_id=i, full_name=f"student{i}"))
            db.session.commit()
        self.client = app.test_client()

    def post(self, choice="1", *, who="student1", headers=CAPABLE):
        form = dict(username=who, password=self.password)
        if choice is not None:
            form["keep_login"] = choice
        return self.client.post("/login", base_url=BASE, headers=headers, data=form)

    def home(self, headers=CAPABLE):
        return self.client.get(HOME, base_url=BASE, headers=headers)

    def test_release_only_explicit_choice_and_normal_transient_cookie(self):
        for headers, offered in ((BASIC, False), (CAPABLE, True)):
            page = self.home(headers)
            self.assertEqual('name="keep_login"' in page.text, offered)
            self.assertNotIn("checked", page.text)
            self.assertNotIn(FLAG, page.headers)
        self.assertIn("共用电脑请勿勾选", page.text)
        self.assertIn("保持登录 7 天", page.text)
        with patch.dict(
            self.app.config, PRACTICE_DESKTOP_HOSTS="https://127.0.0.1:44123"
        ):
            trial = self.client.get(
                HOME, base_url="https://127.0.0.1:44123", headers=CAPABLE
            )
            self.assertNotIn("keep_login", trial.text)
        for headers, choice in (
            (BASIC, "1"),
            (CAPABLE, None),
            (CAPABLE, "0"),
            (CAPABLE, ["1", "1"]),
            (CAPABLE, "1"),
        ):
            self.client = self.app.test_client()
            response = self.post(choice, headers=headers)
            self.assertEqual((response.status_code, response.location), (302, HOME))
            expected = "requested" if headers == CAPABLE and choice == "1" else None
            self.assertEqual(response.headers.get(FLAG), expected)
            (issued,) = [
                s
                for s in response.headers.getlist("Set-Cookie")
                if s.startswith("session=")
            ]
            self.assertIn("HttpOnly", issued)
            self.assertNotIn("Expires", issued)
            self.assertNotIn("Max-Age", issued)
            self.assertNotIn(self.password, issued)
            self.assertNotIn(self.password, response.text)

    def test_normal_reentry_checks_owner_whitelist_and_active_exam_then_logout_and_switch(
        self,
    ):
        self.assertEqual(self.post().headers[FLAG], "requested")
        self.assertEqual(self.home().headers[FLAG], "admitted")
        self.assertIn("fixture1", self.home().text)
        with patch.dict(self.app.config, PRACTICE_DESKTOP_USER_IDS="2"):
            denied = self.home()
            self.assertEqual(denied.status_code, 403)
            self.assertNotIn(FLAG, denied.headers)
            self.assertNotIn("fixture1", denied.text)
        with patch.object(routes, "running", return_value=42):
            exam = self.home()
            self.assertEqual(
                (exam.status_code, exam.location), (302, HOME + "exams/42")
            )
            self.assertNotIn(FLAG, exam.headers)
        logout = self.client.get(HOME + "logout", base_url=BASE, headers=CAPABLE)
        self.assertEqual((logout.status_code, logout.location), (302, HOME))
        self.assertIn('name="password"', self.home().text)
        with patch.dict(self.app.config, PRACTICE_DESKTOP_USER_IDS="2"):
            self.assertNotIn(FLAG, self.post(None, who="student2").headers)
            page = self.home()
            self.assertIn("fixture2", page.text)
            self.assertNotIn("fixture1", page.text)

    def test_no_grant_after_refusal_reset_pause_or_deactivation(self):
        self.assertNotIn(FLAG, self.post(who="student2").headers)
        with patch.dict(self.app.config, PRACTICE_DESKTOP_ADMISSION_PAUSED=True):
            self.assertNotIn("keep_login", self.home().text)
            self.assertNotIn(FLAG, self.post().headers)
        self.assertEqual(self.post().headers[FLAG], "requested")
        replacement = secrets.token_urlsafe(20)
        with self.app.app_context():
            db.session.get(User, 1).set_password(replacement)
            student_passwords.record(1, 2, "reset")
            db.session.commit()
        expired = self.home()
        self.assertIn("密码已变更", expired.text)
        self.assertNotIn(FLAG, expired.headers)
        self.assertNotIn("fixture1", expired.text)
        self.assertNotIn(FLAG, self.post().headers)
        self.password = replacement
        self.assertEqual(self.post().headers[FLAG], "requested")
        with self.app.app_context():
            db.session.get(User, 1).is_active = False
            db.session.commit()
        refused = self.home()
        self.assertEqual(refused.status_code, 403)
        self.assertNotIn(FLAG, refused.headers)
        self.assertNotIn("fixture1", refused.text)


if __name__ == "__main__":
    unittest.main()
