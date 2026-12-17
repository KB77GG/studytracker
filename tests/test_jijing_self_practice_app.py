"""Free jijing practice keeps its own record; private-config runner only.

W4.2-1: a free submission (no task link) picked the student's newest same-day task for the
part, so practising a part on the day it was assigned completed the teacher's assignment:
status, score, timing, the linked plan item and its submission all changed. Free practice
now writes to a task explicitly recorded as the student's own (``homework_role="self"``).
"""

import json
import secrets
import sys
import unittest
import uuid

from models import (
    ListeningTestSubmission,
    PlanItem,
    StudentProfile,
    StudyPlan,
    Task,
    User,
    db,
)
from services.task_date_gate import beijing_today
from tests.practice_records_cleanup import remove_practice_records

PART = "jijing_10_test_22_part_1_1663"
SUBMIT = f"/api/listening/jijing/{PART}/submit"


class JijingSelfPracticeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module = sys.modules.get("app")
        config = sys.modules.get("config")
        uri = str(getattr(getattr(config, "Config", None), "SQLALCHEMY_DATABASE_URI", ""))
        if not module or "practice-batch1-tests-" not in uri:
            raise unittest.SkipTest("Use docs/reviews/practice-web-batch1-20261126/run_tests.py")
        cls.module = module
        cls.app = module.app

    def setUp(self):
        suffix = uuid.uuid4().hex[:10]
        self.user_ids, self.task_ids = [], []
        with self.app.app_context():
            teacher = self._user("teacher", User.ROLE_TEACHER, suffix)
            student = self._user("student", User.ROLE_STUDENT, suffix)
            profile = StudentProfile(full_name=f"自主合成学生{suffix}", user_id=student.id)
            db.session.add(profile)
            db.session.flush()
            self.teacher, self.student, self.profile = teacher.id, student.id, profile.id
            self.name = profile.full_name
            db.session.commit()
        self.addCleanup(self._cleanup)

    def _user(self, name, role, suffix):
        user = User(
            username=f"self_{name}_{suffix}",
            password_hash="synthetic-unused",
            role=role,
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()
        self.user_ids.append(user.id)
        return user

    def assignment(self, *, role="teacher", status="pending", submitted=None, plan=False):
        """A teacher's jijing task for today; ``role=None`` is an assignment from before roles."""
        with self.app.test_request_context("/"):
            task = Task(
                student_name=self.name,
                category="雅思-听力-机经",
                detail="synthetic assignment",
                date=beijing_today().isoformat(),
                status=status,
                homework_role=role,
                planned_minutes=15,
                actual_seconds=120,
                listening_resource_type="jijing",
                listening_exercise_id=PART,
                listening_access_token=secrets.token_urlsafe(16),
                practice_student_id=self.profile,
                created_by=self.teacher,
            )
            db.session.add(task)
            db.session.flush()
            self.task_ids.append(task.id)
            if submitted is not None:
                task.accuracy, task.completion_rate, task.student_submitted = 50.0, 100.0, True
                db.session.add(
                    ListeningTestSubmission(
                        task_id=task.id,
                        student_name=self.name,
                        test_id=PART,
                        attempt_count=1,
                        answers_json=json.dumps(submitted),
                        results_json="[]",
                        correct_count=1,
                        total_count=2,
                        accuracy=50.0,
                    )
                )
            if plan:
                self.module._sync_plan_item_from_task(task)
            db.session.commit()
            return task.id

    def snapshot(self, task_id):
        with self.app.app_context():
            task = db.session.get(Task, task_id)
            item = db.session.get(PlanItem, task.plan_item_id) if task.plan_item_id else None
            rows = ListeningTestSubmission.query.filter_by(task_id=task_id).all()
            return {
                "task": [
                    task.status,
                    task.accuracy,
                    task.completion_rate,
                    task.actual_seconds,
                    task.submitted_at,
                    task.student_submitted,
                    task.student_note,
                    task.plan_item_id,
                ],
                "plan": (
                    [
                        item.student_status,
                        item.submitted_at,
                        item.actual_seconds,
                        item.review_status,
                    ]
                    if item
                    else None
                ),
                "submissions": [
                    (row.attempt_count, row.answers_json, row.accuracy, row.submitted_at)
                    for row in rows
                ],
            }

    def own_tasks(self):
        with self.app.app_context():
            return Task.query.filter(
                Task.practice_student_id == self.profile, Task.id.notin_(self.task_ids)
            ).all()

    def _cleanup(self):
        with self.app.app_context():
            ids = list(remove_practice_records(self.task_ids, [self.profile]))
            items = [
                task.plan_item
                for task in Task.query.filter(Task.id.in_(ids)).all()
                if task.plan_item
            ]
            plans = {item.plan_id for item in items}
            ListeningTestSubmission.query.filter(ListeningTestSubmission.task_id.in_(ids)).delete()
            Task.query.filter(Task.id.in_(ids)).delete()
            PlanItem.query.filter(PlanItem.id.in_([item.id for item in items])).delete()
            StudyPlan.query.filter(StudyPlan.id.in_(plans)).delete()
            StudentProfile.query.filter_by(id=self.profile).delete()
            User.query.filter(User.id.in_(self.user_ids)).delete()
            db.session.commit()

    def client(self):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = str(self.student)
            session["_fresh"] = True
        return client

    def submit(self, client, answer, **link):
        reply = client.post(SUBMIT, json={"answers": {"1": answer}, "duration_seconds": 40, **link})
        self.assertEqual(reply.status_code, 200, reply.get_data(as_text=True)[:200])
        self.assertTrue(reply.json["synced"])
        return reply.json["task"]["id"]

    def test_free_practice_never_completes_a_same_day_assignment(self):
        current = self.assignment(plan=True)
        legacy = self.assignment(role=None)
        before = {task_id: self.snapshot(task_id) for task_id in (current, legacy)}
        self.assertIsNotNone(before[current]["plan"], "the assignment has a linked plan item")
        client = self.client()

        first = self.submit(client, "free one")
        again = self.submit(client, "free two")  # a redo the same day

        for task_id, state in before.items():
            self.assertEqual(self.snapshot(task_id), state, "the assignment must not change")
        self.assertEqual(first, again)
        self.assertNotIn(first, (current, legacy))
        (own,) = self.own_tasks()
        self.assertEqual(own.id, first)
        self.assertEqual(own.homework_role, "self")
        self.assertEqual(own.created_by, self.student)
        self.assertEqual(own.status, "done")
        with self.app.app_context():
            row = ListeningTestSubmission.query.filter_by(task_id=first).one()
            self.assertEqual(row.attempt_count, 2)
            self.assertIn("free two", row.answers_json)

    def test_a_completed_assignment_keeps_its_record_when_practised_again(self):
        done = self.assignment(status="done", submitted={"1": "teacher record"})
        before = self.snapshot(done)
        self.submit(self.client(), "practice again")
        self.assertEqual(self.snapshot(done), before)
        self.assertEqual(len(self.own_tasks()), 1)

    def test_the_assignment_link_still_completes_the_assignment(self):
        task_id = self.assignment()
        with self.app.app_context():
            token = db.session.get(Task, task_id).listening_access_token
        self.assertEqual(
            self.submit(self.client(), "assigned", task_id=task_id, token=token), task_id
        )
        state = self.snapshot(task_id)
        self.assertEqual(state["task"][0], "done")
        self.assertEqual(len(state["submissions"]), 1)
        self.assertEqual(self.own_tasks(), [], "no self-practice record for an assignment")


if __name__ == "__main__":
    unittest.main()
