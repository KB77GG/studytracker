"""The weekly report and the student's page hold the student's work, not a namesake's.

The guardian's copy, the teacher's copy and the comparison with the week before use the same
records. Run with docs/reviews/practice-web-batch1-20261126/run_tests.py.
"""

import re
import sys
import unittest
import uuid
from datetime import timedelta
from html import unescape

from flask import g

from models import (
    PlanItem,
    StudentProfile,
    StudyPlan,
    Task,
    TeacherStudentLink,
    User,
    db,
)
from services.task_date_gate import beijing_today


class ParentReportOwnershipTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module = sys.modules.get("app")
        config = sys.modules.get("config")
        uri = str(getattr(getattr(config, "Config", None), "SQLALCHEMY_DATABASE_URI", ""))
        if not module or "practice-batch1-tests-" not in uri:
            raise unittest.SkipTest("Use docs/reviews/practice-web-batch1-20261126/run_tests.py")
        cls.app = module.app
        cls.build = staticmethod(module._build_parent_report)
        cls.stage = staticmethod(module._build_stage_report_payload)

    def setUp(self):
        context = self.app.app_context()
        context.push()
        self.addCleanup(context.pop)
        self.rows = []
        self.addCleanup(self.clean)
        self.name = "合成" + uuid.uuid4().hex[:8]
        self.teacher = self.add(
            User(username=f"t-{self.name}", password_hash="x", role=User.ROLE_TEACHER)
        )
        self.child = self.profile(self.name)

    def clean(self):
        db.session.rollback()
        for row in reversed(self.rows):
            db.session.delete(row)
            db.session.flush()
        db.session.commit()

    def add(self, row):
        db.session.add(row)
        db.session.commit()
        self.rows.append(row)
        return row

    def profile(self, name, **more):
        token = uuid.uuid4().hex
        row = self.add(StudentProfile(full_name=name, guardian_view_token=token, **more))
        self.add(TeacherStudentLink(teacher_id=self.teacher.id, student_id=row.id))
        return row

    def item(self, profile, title, days=0, **more):
        day = {"student_id": profile.id, "plan_date": beijing_today() - timedelta(days=days)}
        plan = StudyPlan.query.filter_by(**day).first()
        plan = plan or self.add(StudyPlan(created_by=self.teacher.id, **day))
        fields = {"exam_system": "x", "module": "x", "planned_minutes": 25, **more}
        return self.add(PlanItem(plan_id=plan.id, task_name=title, **fields))

    def task(self, title, days=0, profile=None, item=None, **more):
        day = (beijing_today() - timedelta(days=days)).isoformat()
        fields = {"student_name": self.name, "category": "x", "planned_minutes": 25, **more}
        return self.add(
            Task(
                date=day,
                detail=title,
                student_note=f"note on {title}",
                practice_student_id=profile and profile.id,
                plan_item_id=item and item.id,
                **fields,
            )
        )

    def reports(self, profile):
        """The guardian's page and the teacher's page about this student."""
        guest, staff = self.app.test_client(), self.app.test_client()
        with staff.session_transaction() as session:
            session["_user_id"], session["_fresh"] = str(self.teacher.id), True
        pages = []
        for client, path in (
            (guest, f"/parent/report/{profile.guardian_view_token}"),
            (staff, f"/teacher/report/{profile.id}"),
        ):
            g.pop("_login_user", None)  # Flask-Login keeps it in the context of this test
            reply = client.get(path)
            self.assertEqual(reply.status_code, 200)
            pages.append(unescape(reply.get_data(as_text=True)))
        return pages

    def titles(self, page):
        return set(re.findall(r"(?:note on )?(?:own|other|nobody's) [a-z]+", page))

    def week(self, profile, **more):
        today = beijing_today()
        with self.app.test_request_context():
            return self.build(profile, today - timedelta(days=6), today, **more)

    def test_two_students_with_one_name(self):
        namesake = self.profile(self.name)
        for days in (0, 8):
            self.task("own bound", days, profile=self.child)
            self.task("own planned", days, item=self.item(self.child, "own item", days))
            self.task("other bound", days, profile=namesake)
            self.task("other planned", days, item=self.item(namesake, "other item", days))
            self.task("nobody's task", days)
        own = {"own bound", "own planned", "own item", "note on own bound", "note on own planned"}
        for profile, expected in (
            (self.child, own),
            (namesake, {title.replace("own", "other") for title in own}),
        ):
            guardian, teacher = self.reports(profile)
            self.assertEqual(self.titles(guardian), expected)
            self.assertEqual(self.titles(teacher), expected)
            # Somebody has to find out whose the last one is. A guardian cannot.
            self.assertIn("另有 1 份作业只写了姓名", teacher)
            self.assertNotIn("只写了姓名", guardian)
            report = self.week(profile)
            self.assertEqual(report["unclear_tasks"], 0)
            self.assertEqual(report["comparison"]["planned_delta"], 0)
        db.session.delete(self.rows.pop())  # nobody's task of the week before
        db.session.commit()
        self.assertEqual(self.week(self.child, staff_view=True)["unclear_tasks"], 1)
        self.assertEqual(self.week(self.child)["comparison"]["planned_delta"], 0)

    def test_a_deleted_namesake(self):
        self.profile(self.name, is_deleted=True)
        self.task("nobody's task")
        self.task("own bound", profile=self.child)
        guardian, teacher = self.reports(self.child)
        self.assertEqual(self.titles(guardian), {"own bound", "note on own bound"})
        self.assertIn("另有 1 份作业只写了姓名", teacher)

    def test_a_student_whose_name_was_somebody_elses(self):
        before = self.profile(self.name + "2")
        self.task("other bound", profile=before)
        self.task("other planned", item=self.item(before, "other item"))
        paper = self.item(self.child, "other paper")
        self.task("other bound", profile=before, item=paper, reading_test_id="x")
        self.task("own task")  # only the name, and nobody else has it now
        self.task("own renamed", profile=self.child, student_name=self.name + "3")
        expected = {"own task", "own renamed", "note on own task", "note on own renamed"}
        for page in self.reports(self.child):
            self.assertEqual(self.titles(page), expected)
            self.assertNotIn("只写了姓名", page)
        # The report on a longer time, which staff make for the parents, goes by the same rule.
        report = self.stage(self.child, beijing_today() - timedelta(days=59), beijing_today())
        [subject] = report["subject_rows"]
        self.assertEqual(self.titles(str(subject)), {"own task", "own renamed"})
        self.assertEqual(report["total_items"], 2)

    def test_homework_and_its_place_in_the_plan_count_once(self):
        """A task from a teacher has an item in the plan. Both are listed, as one piece of work."""
        for days in (0, 8):
            both = self.item(self.child, "own item", days, module="reading", actual_seconds=600)
            self.task("own task", days, item=both, status="done", actual_seconds=900)
            longer = self.item(self.child, "own longer", days, module="reading")
            longer.actual_seconds, longer.review_status = 1200, PlanItem.REVIEW_PARTIAL
            self.task("own shorter", days, item=longer, actual_seconds=60)
            self.item(self.child, "own plan", days, module="reading", planned_minutes=10)
            self.task("own paper", days, planned_minutes=5, status="done", actual_seconds=60)
        report = self.week(self.child)
        self.assertEqual((report["total_items"], report["reviewed_items"]), (4, 3))
        self.assertEqual(report["completion_rate"], 75)
        self.assertEqual(report["planned_minutes_total"], 25 + 25 + 10 + 5)
        self.assertEqual(report["actual_minutes_total"], 15 + 20 + 1)
        self.assertEqual(
            report["module_breakdown"],
            {"reading": {"planned": 60, "actual": 35}, "x": {"planned": 5, "actual": 1}},
        )
        self.assertEqual(set(report["comparison"].values()), {0})
        listed = {"own item", "own task", "own longer", "own shorter", "own plan", "own paper"}
        for page in self.reports(self.child):
            self.assertLessEqual(listed, self.titles(page))

    def test_the_page_of_the_student(self):
        """Every kind of homework goes by the same rule, on the web as in the mini program."""
        account = self.add(
            User(username=f"s-{self.name}", password_hash="x", role=User.ROLE_STUDENT)
        )
        self.child.user_id = account.id
        db.session.commit()
        namesake = self.profile(self.name)
        for mode in ("question_type_practice", "writing_practice"):
            for owner, profile in (("own", self.child), ("other", namesake)):
                word = mode.split("_")[0]
                item = self.item(profile, "x")
                self.task(f"{owner} {word}", item=item, grading_mode=mode)
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["_user_id"], session["_fresh"] = str(account.id), True
        g.pop("_login_user", None)
        page = client.get("/student/today")
        self.assertEqual(page.status_code, 200)
        titles = self.titles(unescape(page.get_data(as_text=True)))
        self.assertEqual(titles, {"own question", "own writing"})


if __name__ == "__main__":
    unittest.main()
