"""Run with docs/reviews/practice-web-batch1-20261126/run_tests.py and its private database."""

import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from itsdangerous import SignatureExpired
from sqlalchemy.exc import SQLAlchemyError

# Discovery must never initialize the production application or open its database.
_runner = getattr(sys.modules.get("app"), "app", None)
if not (
    _runner
    and _runner.testing
    and "practice-batch1-tests-" in _runner.config.get("SQLALCHEMY_DATABASE_URI", "")
):
    raise unittest.SkipTest("Run with docs/reviews/practice-web-batch1-20261126/run_tests.py")

from app import app
from models import AuditLogEntry, ParentStudentLink, StudentProfile, TeacherStudentLink, User, db
from services import student_passwords

TODAY = "/student/today"
CHANGE = "/student/password"
ROSTER = "/teacher/student-passwords"
NAME = "改密样本甲"
INITIAL = "fixture-original-student"
PERSONAL = " 我的第一本合成样本阅读笔记 2026 "
REVISED = "fixture-second-personal-password"
STAFF = "fixture-teacher-password"


class Form(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.hidden = {}
        self.temporary = ""
        self.showing = False
        self.feed(response.text)

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "input" and fields.get("type") == "hidden" and "name" in fields:
            self.hidden[fields["name"]] = fields.get("value", "")
        if tag == "code" and fields.get("id") == "temporary-password":
            self.showing = True

    def handle_data(self, data):
        if self.showing:
            self.temporary += data.strip()

    def handle_endtag(self, tag):
        if tag == "code":
            self.showing = False


class StudentPasswordTests(unittest.TestCase):
    def setUp(self):
        attempts = patch.dict("services.web_login._attempts", clear=True)
        attempts.start()
        self.addCleanup(attempts.stop)
        with app.app_context():
            self.assertTrue(app.testing)
            self.assertTrue(Path(db.engine.url.database).parent.name.startswith("practice-batch1-"))
            users = {}
            for key in ("student", "parent", "teacher", "coach", "reviewer", "admin", "assistant"):
                role = "teacher" if key in ("coach", "reviewer") else key
                user = User(username="demo-" + key, role=role, wechat_openid="fixture-" + key)
                user.set_password(INITIAL if key == "student" else STAFF)
                db.session.add(user)
                users[key] = user
            db.session.flush()
            self.ids = {key: user.id for key, user in users.items()}
            student = StudentProfile(
                full_name=NAME,
                user_id=self.ids["student"],
                primary_parent_id=self.ids["parent"],
                primary_teacher_id=self.ids["teacher"],
                wechat_openid="fixture-student",
            )
            db.session.add(student)
            db.session.flush()
            self.sid = student.id
            self.reset = f"{ROSTER}/{self.sid}/reset"
            for key in ("coach", "reviewer"):
                db.session.add(
                    TeacherStudentLink(student_id=self.sid, teacher_id=self.ids[key], role=key)
                )
            db.session.add(ParentStudentLink(parent_id=self.ids["parent"], student_name=NAME))
            db.session.commit()

    def tearDown(self):
        with app.app_context():
            ids = list(self.ids.values())
            AuditLogEntry.query.filter(AuditLogEntry.actor_id.in_(ids)).delete()
            TeacherStudentLink.query.filter_by(student_id=self.sid).delete()
            ParentStudentLink.query.filter_by(parent_id=self.ids["parent"]).delete()
            StudentProfile.query.filter_by(id=self.sid).delete()
            User.query.filter(User.id.in_(ids)).delete()
            db.session.commit()

    def login(self, who="student", password=None, *, by_name=False, accepted=True):
        client = app.test_client()
        data = {"student_name": NAME} if by_name else {"username": "demo-" + who}
        data["password"] = password or (INITIAL if who == "student" else STAFF)
        res = client.post("/login?mode=student" if by_name else "/login", data=data)
        self.assertEqual(res.status_code, 302 if accepted else 200)
        with client.session_transaction() as session:
            self.assertEqual(session.get("_user_id"), str(self.ids[who]) if accepted else None)
        return client

    def fields(self, client, path):
        page = client.get(path)
        self.assertEqual(page.status_code, 200)
        hidden = Form(page).hidden
        self.assertTrue(hidden.get("csrf_token"))
        return hidden

    def change(self, client, **values):
        fields = self.fields(client, CHANGE)
        fields.update(current_password=INITIAL, new_password=PERSONAL, confirm_password=PERSONAL)
        fields.update(values)
        return client.post(CHANGE, data=fields)

    def test_first_change_keeps_this_browser_and_both_login_methods(self):
        original = self.login()
        current = self.login(by_name=True)
        self.assertIn("初始密码", current.get(TODAY).text)
        changed = self.change(current)
        self.assertEqual(changed.location, TODAY)
        page = current.get(TODAY)
        self.assertEqual(page.status_code, 200)
        self.assertIn("修改网页密码", page.text)
        self.assertNotIn("初始密码", page.text)
        self.assertNotIn("临时密码", page.text)
        self.assertEqual(original.get(TODAY).status_code, 302)
        self.login(accepted=False)
        self.login(password=PERSONAL.strip(), accepted=False)
        self.login(password=PERSONAL, by_name=True)
        again = self.login(password=PERSONAL)
        self.assertNotIn("初始密码", again.get(TODAY).text)
        result = self.change(
            again, current_password=PERSONAL, new_password=REVISED, confirm_password=REVISED
        )
        self.assertEqual(result.location, TODAY)
        self.login(password=REVISED, by_name=True)

    def test_practice_link_returns_to_practice_without_blocking_entry(self):
        client = app.test_client()
        self.assertNotIn("修改网页密码", client.get("/practice").text)
        signed_in = client.post(
            "/login?mode=student",
            data={"student_name": NAME, "password": INITIAL, "next": "/practice"},
        )
        self.assertEqual(signed_in.location, "/practice")
        path = CHANGE + "?source=practice"
        page = client.get(signed_in.location)
        self.assertIn("初始密码", page.text)
        self.assertIn(path, page.text)
        self.assertIn("返回练习中心", client.get(path).text)
        data = dict(
            self.fields(client, path),
            current_password=INITIAL,
            new_password=PERSONAL,
            confirm_password=PERSONAL,
        )
        self.assertEqual(client.post(path, data=data).location, "/practice")
        page = client.get("/practice")
        self.assertNotIn("初始密码", page.text)
        self.assertIn("修改网页密码", page.text)
        self.assertNotIn("初始密码", client.get(TODAY).text)

    def test_student_change_expires_an_already_open_teacher_form(self):
        teacher = self.login("teacher")
        data = dict(self.fields(teacher, self.reset), current_password=STAFF)
        self.assertEqual(self.change(self.login()).location, TODAY)
        result = teacher.post(self.reset, data=data)
        self.assertEqual(result.status_code, 409)
        self.assertNotIn("<form", result.text)
        self.assertFalse(Form(result).temporary)
        self.login(password=PERSONAL)

    def test_confirmation_failure_and_expired_forms_do_not_write(self):
        teacher = self.login("coach")
        data = dict(self.fields(teacher, self.reset), current_password=STAFF)
        with patch("api.student_passwords.web_login.authenticate", return_value=(None, 9)):
            limited = teacher.post(self.reset, data=data)
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(limited.headers["Retry-After"], "9")
            self.assertFalse(Form(limited).temporary)
        with patch("api.student_passwords.URLSafeTimedSerializer") as signer:
            signer.return_value.loads.side_effect = SignatureExpired("expired")
            self.assert_stale_reset(teacher, data)
        self.login()

    def test_permission_change_during_confirmation_aborts_the_write(self):
        teacher = self.login("teacher")
        data = dict(self.fields(teacher, self.reset), current_password=STAFF)
        replace = student_passwords.replace_password

        def revoke_and_replace(actor, profile, new):
            User.query.filter_by(id=actor.id).update(
                {"is_active": False}, synchronize_session=False
            )
            return replace(actor, profile, new)

        with patch.object(student_passwords, "replace_password", side_effect=revoke_and_replace):
            self.assert_stale_reset(teacher, data)
        self.login()

    def test_web_forms_keep_the_existing_action_across_rollout_and_rollback(self):
        from itsdangerous import URLSafeTimedSerializer

        signer = URLSafeTimedSerializer(app.secret_key, salt="student-password-form")
        for role, path, reset in (("student", CHANGE, False), ("teacher", self.reset, True)):
            form = self.fields(self.login(role), path)
            proof = signer.loads(form["csrf_token"], max_age=900)
            self.assertEqual(len(proof), 7)
            self.assertIs(proof[5], reset)

    def test_recreated_account_does_not_reuse_old_reminders_or_web_sessions(self):
        from datetime import timedelta

        with app.app_context():
            user = db.session.get(User, self.ids["student"])
            created = user.created_at
            user.created_at = created - timedelta(days=2)
            db.session.commit()
        old = self.login()
        with app.app_context():
            db.session.get(User, self.ids["student"]).created_at = created
            db.session.commit()
        self.assertEqual(old.get(TODAY).status_code, 302)
        with app.app_context():
            event = student_passwords.record(self.ids["student"], self.ids["teacher"], "reset")
            event.created_at = created - timedelta(days=1)
            db.session.commit()
            self.assertEqual(student_passwords.latest(self.ids["student"]), (0, None))
            self.assertEqual(AuditLogEntry.query.filter_by(
                entity_type="student_web_password", entity_id=self.ids["student"]
            ).count(), 1)
        page = self.login().get(TODAY)
        self.assertIn("初始密码", page.text)
        self.assertNotIn("临时密码", page.text)

    def test_change_requires_current_password_and_consistent_new_value(self):
        client = self.login()
        for invalid in (
            {"current_password": STAFF},
            {"confirm_password": "not-the-same"},
            {"new_password": "a" * 14, "confirm_password": "a" * 14},
            {"new_password": "a" * 129, "confirm_password": "a" * 129},
            {"new_password": " " * 16, "confirm_password": " " * 16},
            {"new_password": INITIAL, "confirm_password": INITIAL},
            {"csrf_token": ""},
        ):
            response = self.change(client, **invalid)
            self.assertIn(response.status_code, (400, 403, 409, 429))
            for value in (INITIAL, STAFF, PERSONAL.strip()):
                self.assertFalse(value in response.text)
        self.login()

    def test_teacher_reset_is_one_time_and_preserves_existing_relationships(self):
        student = self.login()
        self.assertEqual(self.change(student).location, TODAY)
        teacher = self.login("teacher")
        self.assertIn(NAME, teacher.get(ROSTER).text)
        fields = self.fields(teacher, self.reset)
        response = teacher.post(self.reset, data={**fields, "current_password": INITIAL})
        self.assertIn(response.status_code, (400, 403))
        self.login(password=PERSONAL)
        form = dict(self.fields(teacher, self.reset), current_password=STAFF)
        result = teacher.post(self.reset, data=form)
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result.headers.get("Cache-Control", ""))
        temporary = Form(result).temporary
        self.assertGreaterEqual(len(temporary), 15)
        self.assertFalse(temporary in teacher.get(self.reset).text)
        self.assertIn(teacher.post(self.reset, data=form).status_code, (400, 403, 409))
        self.assertEqual(student.get(TODAY).status_code, 302)
        self.login(password=PERSONAL, accepted=False)
        renewed = self.login(password=temporary, by_name=True)
        reminder = renewed.get(TODAY).text
        self.assertIn("临时密码", reminder)
        self.assertNotIn("初始密码", reminder)
        with app.app_context():
            profile = db.session.get(StudentProfile, self.sid)
            account = profile.user
            self.assertEqual(account.id, self.ids["student"])
            self.assertEqual(account.wechat_openid, profile.wechat_openid)
            self.assertEqual(profile.wechat_openid, "fixture-student")
            self.assertEqual(profile.primary_parent_id, self.ids["parent"])
            link = ParentStudentLink.query.filter_by(parent_id=self.ids["parent"]).one()
            self.assertTrue(link.is_active and link.student_name == NAME)
            events = AuditLogEntry.query.filter_by(
                entity_type="student_web_password", entity_id=account.id
            )
            logs = events.order_by(AuditLogEntry.id).all()
            self.assertEqual(
                [(row.actor_id, row.action) for row in logs],
                [(account.id, "change"), (self.ids["teacher"], "reset")],
            )
            for value in (STAFF, INITIAL, PERSONAL.strip(), temporary, account.password_hash):
                self.assertFalse(any(value in str(row.__dict__) for row in logs))

    def test_existing_admin_reset_expires_sessions_and_restarts_the_reminder(self):
        first = self.login()
        self.assertEqual(self.change(first).location, TODAY)
        second = self.login(by_name=True, password=PERSONAL)
        path = f"/api/users/{self.ids['student']}/password"
        denied = self.login("teacher").post(path, json={"new_password": STAFF})
        self.assertEqual(denied.status_code, 302)
        self.login(password=PERSONAL)
        result = self.login("admin").post(path, json={"new_password": REVISED})
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.get_json()["ok"])
        for client in (first, second):
            self.assertEqual(client.get(TODAY).status_code, 302)
        self.login(password=PERSONAL, accepted=False)
        renewed = self.login(by_name=True, password=REVISED)
        self.assertIn("临时密码", renewed.get(TODAY).text)
        self.assertEqual(self.change(renewed, current_password=REVISED).location, TODAY)
        page = renewed.get(TODAY).text
        self.assertNotIn("临时密码", page)
        self.assertNotIn("初始密码", page)

    def test_failed_commit_rolls_back_password_and_audit_together(self):
        student, teacher = self.login(), self.login("teacher")
        reset_form = dict(self.fields(teacher, self.reset), current_password=STAFF)
        with patch.object(db.session, "commit", side_effect=SQLAlchemyError("fixture failure")):
            self.assertEqual(self.change(student).status_code, 503)
            result = teacher.post(self.reset, data=reset_form)
            self.assertEqual(result.status_code, 503)
            self.assertFalse(Form(result).temporary)
        self.assertEqual(student.get(TODAY).status_code, 200)
        self.login(by_name=True)
        with app.app_context():
            self.assertFalse(student_passwords.latest(self.ids["student"])[0])

    def test_receipt_retains_the_name_and_username_confirmed_before_commit(self):
        teacher = self.login("teacher")
        data = dict(self.fields(teacher, self.reset), current_password=STAFF)
        replace = student_passwords.replace_password

        def replace_then_rename(*args, **kwargs):
            saved = replace(*args, **kwargs)
            self.assertTrue(saved)
            profile = db.session.get(StudentProfile, self.sid)
            profile.full_name = "改密样本新姓名"
            profile.user.username = "renamed-fixture"
            db.session.commit()
            return saved

        with patch.object(student_passwords, "replace_password", side_effect=replace_then_rename):
            result = teacher.post(self.reset, data=data)
        self.assertEqual(result.status_code, 200)
        self.assertTrue(Form(result).temporary)
        self.assertIn(NAME, result.text)
        self.assertIn("demo-student", result.text)
        self.assertNotIn("改密样本新姓名", result.text)
        self.assertNotIn("renamed-fixture", result.text)

    def test_only_authorized_roles_and_current_assignments(self):
        for path in (ROSTER, CHANGE, self.reset):
            self.assertEqual(app.test_client().get(path).status_code, 302)
        for role in ("parent", "assistant", "student", "reviewer"):
            client = self.login(role)
            self.assertNotIn(NAME, client.get(ROSTER).text)
            self.assertIn(client.get(self.reset).status_code, (403, 404))
            if role != "student":
                self.assertIn(client.get(CHANGE).status_code, (403, 404))
        for role in ("admin", "coach"):
            client = self.login(role)
            self.assertIn(NAME, client.get(ROSTER).text)
            self.fields(client, self.reset)

    def assert_stale_reset(self, teacher, data):
        response = teacher.post(self.reset, data=data)
        self.assertEqual(response.status_code, 409)
        for text in (NAME, "demo-student", "demo-replacement", "<form", "temporary-password"):
            self.assertNotIn(text, response.text)
        with app.app_context():
            self.assertFalse(student_passwords.latest(self.ids["student"])[0])

    def test_transfer_invalidates_pending_reset_without_displaying_student_details(self):
        teacher = self.login("teacher")
        data = dict(self.fields(teacher, self.reset), current_password=STAFF)
        with app.app_context():
            db.session.get(StudentProfile, self.sid).primary_teacher_id = None
            db.session.commit()
        self.assertNotIn(NAME, teacher.get(ROSTER).text)
        self.assert_stale_reset(teacher, data)
        self.login()

    def test_rebinding_invalidates_pending_reset_even_when_teacher_still_owns_profile(self):
        teacher = self.login("teacher")
        data = dict(self.fields(teacher, self.reset), current_password=STAFF)
        with app.app_context():
            replacement = User(username="demo-replacement", role=User.ROLE_STUDENT)
            replacement.set_password(REVISED)
            db.session.add(replacement)
            db.session.flush()
            self.ids["replacement"] = replacement.id
            db.session.get(StudentProfile, self.sid).user_id = replacement.id
            db.session.commit()
        self.assert_stale_reset(teacher, data)
        with app.app_context():
            self.assertTrue(db.session.get(User, self.ids["student"]).check_password(INITIAL))
            self.assertTrue(db.session.get(User, self.ids["replacement"]).check_password(REVISED))
            self.assertFalse(student_passwords.latest(self.ids["replacement"])[0])

    def test_inactive_wrong_role_deleted_or_unbound_student_is_not_a_reset_target(self):
        client = self.login("admin")
        for active, role, deleted, bound in (
            (False, "student", False, True),
            (True, "teacher", False, True),
            (True, "student", True, True),
            (True, "student", False, False),
        ):
            with app.app_context():
                user = db.session.get(User, self.ids["student"])
                user.is_active, user.role = active, role
                profile = db.session.get(StudentProfile, self.sid)
                profile.is_deleted, profile.user_id = deleted, user.id if bound else None
                db.session.commit()
            self.assertNotIn(NAME, client.get(ROSTER).text)
            self.assertIn(client.get(self.reset).status_code, (403, 404))
