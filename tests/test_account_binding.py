"""Who is a teacher, and whose daily report a parent gets. All names and records are made up."""

import time
import unittest
from unittest.mock import patch

import jwt
from flask import Flask

from api import wechat
from api.miniprogram import mp_bp
from models import ParentStudentLink, PlanItem, StudentProfile, StudyPlan, User, db
from services.task_date_gate import beijing_today

KEY = "synthetic-signing-key-with-enough-bytes"
NOT_BOUND = (403, {"ok": False, "error": "student_not_bound"})


class AccountBinding(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SECRET_KEY=KEY, TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:"
        )
        db.init_app(self.app)
        self.app.register_blueprint(wechat.wechat_bp, url_prefix="/api/wechat")
        self.app.register_blueprint(mp_bp)
        context = self.app.app_context()
        context.push()
        self.addCleanup(context.pop)
        db.create_all()
        self.addCleanup(db.engine.dispose)
        self.addCleanup(db.drop_all)
        self.addCleanup(db.session.remove)
        self.client = self.app.test_client()

    def user(self, name, role="guest", password=None, openid=None):
        user = User(username=name, role=role, password_hash="N/A", wechat_openid=openid)
        if password:
            user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user

    def ask(self, path, user, **more):
        """GET with ``query_string``, POST with ``json``."""
        claims = {"sub": str(user.id), "role": user.role, "exp": int(time.time()) + 600}
        headers = {"Authorization": f"Bearer {jwt.encode(claims, KEY, algorithm='HS256')}"}
        method = self.client.post if "json" in more else self.client.get
        reply = method(f"/api/{path}", headers=headers, **more)
        db.session.expire_all()
        return reply.status_code, reply.get_json()

    def grading(self, user):
        """Something which only teachers may see."""
        return self.ask("miniprogram/teacher/grading", user)

    def test_nobody_becomes_a_teacher_without_the_password_of_an_account(self):
        for role, answer in {
            "teacher": (403, {"ok": False, "error": "teacher_account_required"}),
            "admin": (400, {"ok": False, "error": "invalid_role"}),
            "assistant": (400, {"ok": False, "error": "invalid_role"}),
            "course_planner": (400, {"ok": False, "error": "invalid_role"}),
        }.items():
            with self.subTest(role=role):
                visitor = self.user(f"wx_{role}", openid=role)
                said = self.ask("wechat/bind", visitor, json={"role": role, "name": "合成访客"})
                self.assertEqual(said, answer)
                self.assertEqual((visitor.role, visitor.display_name), ("guest", None))
                self.assertEqual(self.grading(visitor)[0], 403)

    def test_a_student_or_parent_does_not_become_a_teacher_either(self):
        for role in (User.ROLE_STUDENT, User.ROLE_PARENT):
            with self.subTest(role=role):
                user = self.user(f"wx_{role}", role, openid=role)
                self.ask("wechat/bind", user, json={"role": "teacher", "name": "合成访客"})
                self.assertEqual(user.role, role)

    def test_a_teacher_binds_with_the_account_from_the_admin(self):
        teacher = self.user("synthetic-teacher", User.ROLE_TEACHER, password="synthetic-password")
        visitor = self.user("wx_visitor", openid="synthetic-openid")
        account = {"username": "synthetic-teacher", "password": "something else"}
        status, said = self.ask("wechat/bind_existing", visitor, json=account)
        self.assertEqual((status, said["error"]), (400, "invalid_credentials"))
        self.assertIsNone(teacher.wechat_openid)

        account["password"] = "synthetic-password"
        status, said = self.ask("wechat/bind_existing", visitor, json=account)
        self.assertEqual((status, said["user"]["role"]), (200, "teacher"))
        self.assertEqual(teacher.wechat_openid, "synthetic-openid")
        self.assertEqual(self.grading(teacher)[0], 200)

        teacher.is_active = False  # by an admin: it holds at once, whoever is signed in
        db.session.commit()
        self.assertEqual(self.grading(teacher), (403, {"ok": False, "error": "user_inactive"}))

    def sign_in(self, openid):
        with patch.object(wechat, "get_wechat_session", return_value={"openid": openid}):
            said = self.client.post("/api/wechat/login", json={"code": "synthetic"}).get_json()
        return said["user"]

    def test_a_teacher_from_before_who_has_no_password(self):
        teacher = self.user("wx_earlier", User.ROLE_TEACHER, openid="earlier")
        said = self.sign_in("earlier")
        self.assertEqual((said["role"], said["is_new"]), ("teacher", False))
        self.assertTrue(said["has_profile"])

        # After unbinding this is a new visitor, who needs a password from the admin.
        self.assertEqual(self.ask("wechat/unbind", teacher, json={})[0], 200)
        said = self.sign_in("earlier")
        self.assertEqual((said["role"], said["is_new"]), ("guest", True))
        visitor = db.session.get(User, said["id"])
        account = {"username": "wx_earlier", "password": "synthetic-password"}
        for tried in (account, {**account, "password": teacher.password_hash}):
            status, answer = self.ask("wechat/bind_existing", visitor, json=tried)
            self.assertEqual((status, answer["error"]), (400, "invalid_credentials"))
        teacher.set_password("synthetic-password")
        db.session.commit()
        self.assertEqual(self.ask("wechat/bind_existing", visitor, json=account)[0], 200)
        self.assertEqual(self.sign_in("earlier")["id"], teacher.id)

    def test_students_and_parents_bind_as_always(self):
        child = self.child("合成学生甲")
        student, parent = self.user("wx_1", openid="one"), self.user("wx_2", openid="two")
        said = self.ask("wechat/bind", student, json={"role": "student", "name": child.full_name})
        self.assertEqual(said, (200, {"ok": True, "role": "student"}))
        self.assertEqual((student.role, child.user_id), ("student", student.id))
        sent = {"role": "parent", "name": "合成家长", "student_name": child.full_name}
        said = self.ask("wechat/bind", parent, json=sent)
        self.assertEqual(said, (200, {"ok": True, "role": "parent"}))
        self.assertEqual(parent.role, "parent")
        self.assertEqual(self.report(parent, child.id)[0], 200)

    def child(self, name):
        """A student with one thing to do today and what the teacher said about it."""
        number = StudentProfile.query.count()
        child = StudentProfile(full_name=name, guardian_view_token=f"synthetic-{number}")
        db.session.add(child)
        db.session.flush()
        plan = StudyPlan(student_id=child.id, plan_date=beijing_today(), created_by=1)
        text = {"task_name": f"计划 {number}", "review_comment": f"评语 {number}"}
        plan.items.append(PlanItem(exam_system="合成", module="合成", **text))
        db.session.add(plan)
        db.session.commit()
        return child

    def parent_of(self, name):
        parent = self.user(f"wx_parent_{name}", User.ROLE_PARENT)
        link = ParentStudentLink(parent_id=parent.id, student_name=name, is_active=True)
        db.session.add(link)
        db.session.commit()
        return parent, link

    def report(self, parent, number):
        query = {"student_id": number, "date": beijing_today().isoformat()}
        return self.ask("miniprogram/parent/report", parent, query_string=query)

    def test_a_parent_gets_the_report_of_the_own_child_only(self):
        own, other = self.child("合成学生甲"), self.child("合成学生乙")
        (parent, _), (stranger, _) = map(self.parent_of, (own.full_name, other.full_name))
        self.assertEqual(self.report(stranger, other.id)[0], 200)
        status, said = self.report(parent, own.id)
        self.assertEqual((status, said["ok"]), (200, True))
        shown = [(task["name"], task["comment"]) for task in said["report"]["tasks"]]
        self.assertEqual(shown, [("计划 0", "评语 0")])
        for number in (other.id, 99, 0, "x", f"{own.id}x"):
            with self.subTest(number=number):
                self.assertEqual(self.report(parent, number), NOT_BOUND)

    def test_no_report_where_the_binding_does_not_say_whose_it_is(self):
        child = self.child("合成学生甲")
        parent, link = self.parent_of(child.full_name)
        self.assertEqual(self.report(parent, child.id)[0], 200)
        link.is_active = False
        db.session.commit()
        self.assertEqual(self.report(parent, child.id), NOT_BOUND)

        link.is_active = True
        namesake = self.child(child.full_name)  # a parent is linked to a name
        for one in (child, namesake):
            self.assertEqual(self.report(parent, one.id), NOT_BOUND)
        db.session.delete(namesake)
        db.session.commit()
        self.assertEqual(self.report(parent, child.id)[0], 200)
        child.is_deleted = True
        db.session.commit()
        self.assertEqual(self.report(parent, child.id), NOT_BOUND)


if __name__ == "__main__":
    unittest.main()
