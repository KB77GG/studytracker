"""What a parent sees belongs to their child: decided by profile, plan and binding, not by a name.

A parent is linked to a name. The name can belong to two profiles, one of them deleted; a profile
can have had another name before, which somebody else has now. All names and records are made up.
"""

import time
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import jwt
from flask import Flask

from api.miniprogram import _collect_student_openids, mp_bp
from api.students import api_bp
from models import (
    ClassFeedback,
    ParentStudentLink,
    PlanItem,
    PlanItemSession,
    StudentProfile,
    StudyPlan,
    Task,
    User,
    db,
)
from services.task_date_gate import beijing_today

NAME, OTHER = "合成学生甲", "合成学生乙"
NOT_BOUND = (403, {"ok": False, "error": "student_not_bound"})


class ParentOwnershipTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SECRET_KEY="parent-ownership",
            TESTING=True,
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            WECHAT_FEEDBACK_TEMPLATE_ID="synthetic-template",
        )
        db.init_app(self.app)
        self.app.register_blueprint(mp_bp)
        self.app.register_blueprint(api_bp)
        context = self.app.app_context()
        context.push()
        self.addCleanup(context.pop)
        db.create_all()
        self.addCleanup(db.drop_all)
        self.addCleanup(db.session.remove)
        self.teacher = self.user("teacher", User.ROLE_TEACHER)
        self.parent = self.user("parent", User.ROLE_PARENT)
        self.parent.wechat_openid = "synthetic-openid"
        self.link(self.parent, NAME)
        self.client = self.app.test_client()

    def user(self, name, role):
        user = User(username=name, password_hash="x", role=role, is_active=True)
        db.session.add(user)
        db.session.flush()
        return user

    def link(self, parent, name):
        db.session.add(ParentStudentLink(parent_id=parent.id, student_name=name, is_active=True))
        db.session.commit()

    def profile(self, name, **more):
        number = StudentProfile.query.count()
        profile = StudentProfile(full_name=name, guardian_view_token=f"guardian-{number}", **more)
        db.session.add(profile)
        db.session.commit()
        return profile

    def item(self, profile, title, days=0, plan_deleted=False, **more):
        day = {"student_id": profile.id, "plan_date": beijing_today() + timedelta(days=days)}
        plan = StudyPlan.query.filter_by(**day).first()
        plan = plan or StudyPlan(created_by=self.teacher.id, **day)
        plan.is_deleted = plan_deleted
        fields = {"exam_system": "x", "module": "x", "task_name": title, **more}
        item = PlanItem(plan=plan, **fields)
        db.session.add_all([plan, item])
        db.session.commit()
        return item

    def task(self, title, name=NAME, days=0, profile=None, item=None, **more):
        fields = {"status": "done", "category": title, "detail": title, **more}
        day = (beijing_today() + timedelta(days=days)).isoformat()
        task = Task(student_name=name, date=day, created_by=self.teacher.id, **fields)
        task.practice_student_id = profile and profile.id
        task.plan_item_id = item and item.id
        db.session.add(task)
        db.session.commit()
        return task

    def ask(self, path, user=None, **query):
        user = user or self.parent
        sent = {"sub": str(user.id), "role": user.role, "exp": int(time.time()) + 3600}
        token = jwt.encode(sent, "parent-ownership", algorithm="HS256")
        headers = {"Authorization": f"Bearer {token}"}
        reply = self.client.get(f"/api/{path}", query_string=query, headers=headers)
        return reply.status_code, reply.get_json()

    def stats(self, name=NAME):
        status, said = self.ask("miniprogram/parent/stats", student_name=name)
        self.assertEqual(status, 200, said)
        shown = {task["task_name"] for task in said["today_tasks"]}
        shown |= {task["detail"] for task in said["recent"]}
        shown |= {row["subject"] for row in said["subjects"]}
        weekly = [(day["total"], day["completed"]) for day in said["weekly"]]
        return shown, said["today"]["total"], weekly, said

    def test_a_parent_sees_only_the_student_they_are_linked_to(self):
        child, task, feedback = self.profile(NAME), self.task("own"), self.feedback(NAME)
        stranger, former = (self.user(name, User.ROLE_PARENT) for name in ("stranger", "former"))
        self.link(stranger, OTHER)  # a name without a profile
        self.link(former, NAME)
        ParentStudentLink.query.filter_by(parent_id=former.id).update({"is_active": False})
        db.session.commit()
        for path, query in (
            ("stats", {"student_name": NAME}),
            ("feedback", {"student_name": NAME}),
            ("feedback/detail", {"feedback_id": feedback.id}),
            ("report", {"student_id": child.id}),
            (f"tasks/{task.id}", {}),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.ask(f"miniprogram/parent/{path}", **query)[0], 200)
                for user in (stranger, former):
                    reply = self.ask(f"miniprogram/parent/{path}", user, **query)
                    self.assertEqual(reply, NOT_BOUND)

    # ---- Somebody else had this name before, or has it as well ----

    def test_work_of_a_student_who_had_the_name_before(self):
        """The old homework still carries the name. Its plan and its binding say whose it is."""
        before, child = self.profile(OTHER), self.profile(NAME)
        self.task("own")
        for days in (0, -3):
            self.task("bound to another", days=days, profile=before)
            self.task("in the plan of another", days=days, item=self.item(before, "x", days))
            both = self.item(child, "x", days)
            self.task("bound against its plan", days=days, profile=before, item=both)
        shown, today, weekly, _ = self.stats()
        self.assertEqual(shown, {"own"})
        self.assertEqual(today, 1)
        self.assertEqual(weekly, [(0, 0)] * 6 + [(1, 1)])
        self.task("own by plan", item=self.item(child, "x"))
        self.task("own by binding", name=OTHER, profile=child)
        shown, today, *_ = self.stats()
        self.assertEqual((shown, today), ({"own", "own by plan", "own by binding"}, 3))

    def test_one_piece_of_work(self):
        before, child = self.profile(OTHER), self.profile(NAME)
        path = "miniprogram/parent/tasks/{}".format
        own = [self.task("own"), self.task("own", name=OTHER, profile=child)]
        for task in own:  # what the list shows can be opened
            status, said = self.ask(path(task.id))
            self.assertEqual((status, said.get("detail", {}).get("id")), (200, task.id))
        for task in (
            self.task("x", profile=before),
            self.task("x", item=self.item(before, "x")),
            self.task("x", name=OTHER),
        ):
            self.assertEqual(self.ask(path(task.id)), NOT_BOUND)

    def test_two_profiles_with_the_name(self):
        """Nobody can tell which of the two is the child. An admin has to find out."""
        feedback = self.feedback(NAME)
        first, second = self.profile(NAME), self.profile(NAME)
        self.item(first, "x")
        task = self.task("x", profile=first)
        for deleted in (False, True):
            with self.subTest(deleted=deleted):
                second.is_deleted = deleted
                db.session.commit()
                for path, query in (
                    ("stats", {"student_name": NAME}),
                    ("feedback", {"student_name": NAME}),
                    ("feedback/detail", {"feedback_id": feedback.id}),
                    ("report", {"student_id": first.id}),
                    ("report", {"student_id": second.id}),
                    (f"tasks/{task.id}", {}),
                ):
                    self.assertEqual(self.ask(f"miniprogram/parent/{path}", **query), NOT_BOUND)
                status, said = self.ask("miniprogram/parent/children")
                [child] = said["children"]
                self.assertEqual((child["student_id"], child["has_profile"]), (None, False))
                status, said = self.ask("v1/me")
                self.assertEqual((status, said["data"]["children"]), (200, []))

    def test_a_name_without_a_profile(self):
        """Homework from the time before profiles stays with the name."""
        other = self.profile(OTHER)
        self.task("own")
        self.task("bound", profile=other)
        self.task("planned", item=self.item(other, "x"))
        shown, today, *_ = self.stats()
        self.assertEqual((shown, today), ({"own"}, 1))

    # ---- The old report of the mini program ----

    def test_the_old_daily_report_is_for_the_own_child_only(self):
        child, other = self.profile(NAME), self.profile(OTHER)
        self.item(child, "own")
        self.item(other, "somebody else's")
        status, said = self.ask("miniprogram/parent/report", student_id=child.id)
        self.assertEqual((status, [t["name"] for t in said["report"]["tasks"]]), (200, ["own"]))
        for number in (other.id, 999, "x", f"{child.id} "):
            with self.subTest(number=number):
                reply = self.ask("miniprogram/parent/report", student_id=number)
                self.assertEqual(reply, NOT_BOUND)
        ParentStudentLink.query.update({"is_active": False})
        db.session.commit()
        self.assertEqual(self.ask("miniprogram/parent/report", student_id=child.id), NOT_BOUND)

    def test_the_old_daily_report_leaves_out_what_is_deleted_or_somebody_elses(self):
        child, other = self.profile(NAME), self.profile(OTHER)
        self.item(child, "own")
        self.item(child, "deleted", is_deleted=True)
        paper = self.item(child, "paper of another")
        self.task("x", profile=other, item=paper, reading_test_id="x")
        self.item(child, "in a deleted plan", days=-1, plan_deleted=True)
        yesterday = (beijing_today() - timedelta(days=1)).isoformat()
        for query, names, summary in (
            ({}, ["own"], "今日计划 1 项任务"),
            ({"date": yesterday}, [], "今日无计划"),
        ):
            _, said = self.ask("miniprogram/parent/report", student_id=child.id, **query)
            self.assertEqual([task["name"] for task in said["report"]["tasks"]], names)
            self.assertIn(summary, said["report"]["summary"])

    def test_the_children_of_a_parent(self):
        child = self.profile(NAME)
        _, said = self.ask("miniprogram/parent/children")
        self.assertEqual(said["children"][0]["student_id"], child.id)
        _, said = self.ask("v1/me")
        [mine] = said["data"]["children"]
        self.assertEqual(mine["guardian_token"], child.guardian_view_token)

    # ---- Feedback of the classes ----

    def feedback(self, name, number=None, text="x"):
        row = ClassFeedback(
            schedule_uid=f"{name}-{number}-{text}",
            scheduler_student_id=number,
            student_name=name,
            teacher_id=self.teacher.id,
            feedback_text=text,
        )
        db.session.add(row)
        db.session.commit()
        return row

    def test_feedback_which_the_scheduler_gives_to_another_student(self):
        """It knows its students by number. Two of them can have the same name."""
        self.profile(OTHER, scheduler_student_id=9)
        child = self.profile(NAME)
        self.feedback(OTHER)
        shown = self.feedback(NAME, text="without a number")
        other = self.feedback(NAME, number=9, text="number of another profile")
        unknown = self.feedback(NAME, number=5, text="number nobody has")
        for own, expected in (
            (None, {shown.id, unknown.id}),
            (5, {shown.id, unknown.id}),
            (6, {shown.id}),
        ):
            with self.subTest(own=own):
                child.scheduler_student_id = own
                db.session.commit()
                _, said = self.ask("miniprogram/parent/feedback", student_name=NAME)
                self.assertEqual({row["id"] for row in said["feedback"]}, expected)
                self.assertEqual(said["total"], len(expected))
                *_, said = self.stats()
                self.assertEqual({row["id"] for row in said["feedback"]}, expected)
                self.assertEqual(said["feedback_total"], len(expected))
                for row in (shown, other, unknown):
                    reply = self.ask("miniprogram/parent/feedback/detail", feedback_id=row.id)
                    self.assertEqual(reply[0], 200 if row.id in expected else 403)

    def push(self, **fields):
        """(who gets a message, what the teacher is told)"""
        sent = {"sub": str(self.teacher.id), "role": "teacher", "exp": int(time.time()) + 3600}
        token = jwt.encode(sent, "parent-ownership", algorithm="HS256")
        with patch("api.miniprogram.send_subscribe_message", return_value=True) as send:
            reply = self.client.post(
                "/api/miniprogram/teacher/feedback",
                json={"feedback_text": "x", "schedule_id": ClassFeedback.query.count(), **fields},
                headers={"Authorization": f"Bearer {token}"},
            )
        said = reply.get_json()
        self.assertEqual((reply.status_code, said["ok"]), (200, True), said)
        self.assertEqual(said["push_sent"], send.call_count)
        return [call.args[0] for call in send.call_args_list], said["push_error"]

    def test_a_message_goes_to_the_parents_of_the_student_only(self):
        self.profile(NAME, scheduler_student_id=5)
        parent = ["synthetic-openid"]
        self.link(self.user("other parent", User.ROLE_PARENT), OTHER)
        former = self.user("former parent", User.ROLE_PARENT)
        former.wechat_openid = "former-openid"
        self.link(former, NAME)
        ParentStudentLink.query.filter_by(parent_id=former.id).update({"is_active": False})
        db.session.commit()
        self.assertEqual(self.push(student_name=NAME), (parent, None))
        self.assertEqual(self.push(student_id=5), (parent, None))
        self.assertEqual(self.push(student_name=NAME, student_id=6), ([], "ambiguous_student"))
        self.profile(NAME)
        for fields in ({"student_name": NAME}, {"student_id": 5}):
            self.assertEqual(self.push(**fields), ([], "ambiguous_student"))
        for fields in ({"student_name": OTHER}, {}):
            self.assertEqual(self.push(**fields), ([], "no_parent_openid"))
        self.assertEqual(ClassFeedback.query.count(), 7)  # kept all the same

    def test_two_unclaimed_numbers_need_an_explicit_mapping_for_feedback(self):
        child = self.profile(NAME)
        first = self.feedback(NAME, number=5)
        self.assertEqual(self.push(student_name=NAME, student_id=6), ([], "ambiguous_student"))
        self.assertEqual(self.push(student_name=NAME), ([], "ambiguous_student"))
        self.assertEqual(self.ask("miniprogram/parent/feedback", student_name=NAME)[1]["total"], 0)
        self.assertEqual(
            self.ask("miniprogram/parent/feedback/detail", feedback_id=first.id), NOT_BOUND
        )
        self.assertEqual(self.stats()[-1]["feedback_total"], 0)
        self.assertEqual(_collect_student_openids(5, NAME), [])
        child.scheduler_student_id = 5
        db.session.commit()
        self.assertEqual(
            self.ask("miniprogram/parent/feedback/detail", feedback_id=first.id)[0], 200
        )
        self.assertEqual(self.push(student_name=NAME, student_id=6), ([], "ambiguous_student"))
        self.assertEqual(self.push(student_name=NAME, student_id=5), (["synthetic-openid"], None))

    def test_a_link_does_not_make_a_disabled_or_former_parent_a_recipient(self):
        self.profile(NAME, scheduler_student_id=5)
        for active, role in ((False, User.ROLE_PARENT), (True, User.ROLE_STUDENT)):
            self.parent.is_active, self.parent.role = active, role
            db.session.commit()
            self.assertEqual(self.push(student_name=NAME, student_id=5), ([], "no_parent_openid"))
            self.assertEqual(_collect_student_openids(5, NAME), [])

    def test_a_message_about_a_lesson(self):
        """It goes to the student as well. The number of the scheduler comes before the name."""
        account = self.user("student", User.ROLE_STUDENT)
        account.wechat_openid = "student-openid"
        self.profile(NAME, user_id=account.id, scheduler_student_id=5)
        both, student = ["student-openid", "synthetic-openid"], ["student-openid"]
        for number, name, expected in (
            (5, NAME, both),
            ("5", "another name in the schedule", both),
            (None, NAME, both),
            (6, NAME, []),  # the scheduler means another student with this name
            (6, OTHER, []),
        ):
            with self.subTest(number=number, name=name):
                self.assertEqual(_collect_student_openids(number, name), expected)
        account.is_active = False
        db.session.commit()
        self.assertEqual(_collect_student_openids(5, NAME), ["synthetic-openid"])
        account.is_active = True
        db.session.commit()
        namesake = self.profile(NAME)
        for deleted in (False, True):
            namesake.is_deleted = deleted
            db.session.commit()
            with self.subTest(deleted=deleted):
                self.assertEqual(_collect_student_openids(5, NAME), student)
                self.assertEqual(_collect_student_openids(None, NAME), [])

    # ---- What else is shown ----

    def test_studying_right_now(self):
        self.profile(OTHER)
        child = self.profile(NAME)
        *_, said = self.stats()
        self.assertFalse(said["isStudying"])
        item = self.item(child, "x")
        now = {"started_at": datetime.utcnow(), "created_by": self.teacher.id}
        db.session.add(PlanItemSession(plan_item_id=item.id, **now))
        db.session.commit()
        *_, said = self.stats()
        self.assertTrue(said["isStudying"])


if __name__ == "__main__":
    unittest.main()
