import json
import time
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import jwt
from flask import Flask
from sqlalchemy import select

from api.miniprogram import mp_bp
from models import (
    AuditLogEntry,
    ListeningSegmentResult,
    ListeningTestSubmission,
    PracticeSubmissionAttempt,
    ReadingTestSubmission,
    StudentProfile,
    Task,
    User,
    db,
)
from services.task_date_gate import SHANGHAI, beijing_today


class MiniprogramTaskVisibilityApiTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SECRET_KEY="test-secret",
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            TESTING=True,
        )
        db.init_app(self.app)
        self.app.register_blueprint(mp_bp)

        self.today = beijing_today()
        self.d1 = self.today - timedelta(days=1)
        self.d2 = self.today - timedelta(days=2)
        # 首页固定窗口：前两天、今天、后两天。
        self.d3 = self.today - timedelta(days=3)
        self.p1 = self.today + timedelta(days=1)
        self.p2 = self.today + timedelta(days=2)
        self.p3 = self.today + timedelta(days=3)

        with self.app.app_context():
            db.create_all()
            student = User(
                username="visibility_student",
                password_hash="test",
                role=User.ROLE_STUDENT,
                is_active=True,
            )
            teacher = User(
                username="visibility_teacher",
                password_hash="test",
                role=User.ROLE_TEACHER,
                is_active=True,
            )
            other_teacher = User(
                username="other_visibility_teacher",
                password_hash="test",
                role=User.ROLE_TEACHER,
                is_active=True,
            )
            assistant = User(
                username="visibility_assistant",
                password_hash="test",
                role=User.ROLE_ASSISTANT,
                is_active=True,
            )
            db.session.add_all([student, teacher, other_teacher, assistant])
            db.session.flush()
            db.session.add(StudentProfile(user_id=student.id, full_name="可见性学生"))
            completed_listening = self._task(
                self.d1,
                "d1 done",
                "done",
                teacher.id,
                accuracy=88,
                actual_seconds=1200,
            )
            completed_listening.listening_resource_type = "cambridge_test"
            completed_listening.listening_exercise_id = "ielts11_test1"
            random_dictation = self._task(
                self.today,
                "random dictation",
                "pending",
                teacher.id,
            )
            random_dictation.category = "词汇"
            random_dictation.dictation_book_id = 42
            random_dictation.dictation_mode = "audio_to_en"
            random_dictation.dictation_order = "random"
            random_dictation.dictation_word_start = 1
            random_dictation.dictation_word_end = 50
            malformed_listening = self._task(
                self.today,
                "listening with stray vocabulary goal",
                "pending",
                teacher.id,
            )
            malformed_listening.category = "雅思-听力-精听"
            malformed_listening.listening_resource_type = "intensive"
            malformed_listening.listening_exercise_id = "ielts18_test1_s1"
            malformed_listening.listening_access_token = "listening-token"
            malformed_listening.vocabulary_goal = "reading"
            db.session.add_all([
                self._task(self.today, "today", "pending", teacher.id),
                self._task(self.today, "today assistant", "pending", assistant.id),
                random_dictation,
                malformed_listening,
                self._task(self.d1, "d1 pending", "pending", teacher.id),
                completed_listening,
                self._task(self.d1, "d1 other", "pending", other_teacher.id),
                self._task(self.d2, "d2 progress", "progress", teacher.id),
                self._task(self.d3, "d3 pending", "pending", teacher.id),
                self._task(self.p1, "p1 pending", "pending", teacher.id),
                self._task(self.p2, "p2 pending", "pending", teacher.id),
                self._task(self.p3, "p3 pending", "pending", teacher.id),
            ])
            db.session.flush()
            db.session.add(ListeningTestSubmission(
                task_id=completed_listening.id,
                student_name="可见性学生",
                test_id="ielts11_test1",
                test_title="IELTS 11 Test 1 Listening",
                correct_count=8,
                total_count=10,
                accuracy=80,
                completion_rate=100,
                answers_json=json.dumps({"943": "150", "948": ""}),
                results_json=json.dumps([
                    {
                        "ids": ["943"],
                        "numbers": [2],
                        "q": "2",
                        "answer": "115",
                        "value": "150",
                        "marks": 1,
                        "awarded": 0,
                        "correct": False,
                        "section": 0,
                    },
                    {
                        "ids": ["948"],
                        "numbers": [7],
                        "q": "7",
                        "answer": "door",
                        "value": "",
                        "marks": 1,
                        "awarded": 0,
                        "correct": False,
                        "section": 0,
                    },
                ]),
                wrong_numbers_json=json.dumps([2, 7]),
            ))
            db.session.commit()
            self.student_id = student.id
            self.teacher_id = teacher.id
            self.other_teacher_id = other_teacher.id
            self.completed_listening_id = completed_listening.id
            self.random_dictation_id = random_dictation.id
            self.malformed_listening_id = malformed_listening.id

        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    @staticmethod
    def _task(task_date, detail, status, teacher_id, accuracy=None, actual_seconds=0):
        return Task(
            date=task_date.isoformat(),
            student_name="可见性学生",
            category="课后作业",
            detail=detail,
            status=status,
            created_by=teacher_id,
            accuracy=accuracy,
            actual_seconds=actual_seconds,
        )

    @staticmethod
    def _headers(user_id, role):
        now = int(time.time())
        payload = {
            "sub": str(user_id),
            "role": role,
            "iat": now,
            "exp": now + 3600,
        }
        token = jwt.encode(payload, "test-secret", algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    def _today_tasks(self):
        response = self.client.get(
            f"/api/miniprogram/student/tasks/today?date={self.today.isoformat()}",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_today_contains_only_tasks_assigned_to_today(self):
        payload = self._today_tasks()
        details = {task["task_name"]: task for task in payload["tasks"]}
        self.assertIn("课后作业 - today", details)
        self.assertIn("课后作业 - today assistant", details)
        self.assertNotIn("课后作业 - d1 pending", details)
        self.assertNotIn("课后作业 - d1 done", details)
        self.assertNotIn("课后作业 - d2 progress", details)
        self.assertNotIn("课后作业 - p1 pending", details)
        self.assertFalse(details["课后作业 - today"]["is_carryover"])
        self.assertFalse(payload["outside_home_window"])

    def test_today_tasks_expose_assigning_role(self):
        details = {task["task_name"]: task for task in self._today_tasks()["tasks"]}
        self.assertEqual(details["课后作业 - today"]["assigned_by_role"], "teacher")
        self.assertEqual(
            details["课后作业 - today assistant"]["assigned_by_role"], "assistant"
        )

    def test_weekly_homework_stays_reachable_by_original_date_until_last_cutoff(self):
        day = self.today - timedelta(days=7)
        with self.app.app_context():
            active = self._task(day, "weekly", "progress", self.teacher_id)
            active.homework_role = "teacher"
            closed = self._task(day, "daily", "pending", self.teacher_id)
            closed.homework_role = "assistant"
            done = self._task(day, "weekly done", "done", self.teacher_id)
            done.homework_role = "teacher"
            unrelated = self._task(day, "unrelated", "pending", self.teacher_id)
            unrelated.student_name = "other"
            unrelated.homework_role = "teacher"
            db.session.add_all([active, closed, done, unrelated])
            db.session.commit()
            task_id = active.id
        headers = self._headers(self.student_id, User.ROLE_STUDENT)
        url = "/api/miniprogram/student/tasks"
        cutoff = datetime.combine(self.today, datetime.min.time(), tzinfo=SHANGHAI).replace(hour=3)
        for now, available in [(cutoff - timedelta(seconds=1), True), (cutoff, False)]:
            with patch("api.miniprogram.beijing_now", return_value=now), patch(
                "services.task_date_gate._local_now", return_value=now
            ):
                today = self._today_tasks()
                self.assertNotIn(task_id, [t["id"] for t in today["tasks"]])
                self.assertEqual([d["date"] for d in today["teacher_days"]],
                                 [day.isoformat()] if available else [])
                if available:
                    self.assertEqual(today["teacher_days"][0]["pending_count"], 1)
                rows = self.client.get(f"{url}/today?date={day}", headers=headers).json["tasks"]
                self.assertEqual(len(rows), 2)
                row = next(t for t in rows if t["id"] == task_id)
                self.assertEqual(row["can_write"], available)
                self.assertEqual(row["is_grace_period"], available)
                self.assertEqual(row["task_cutoff_at"], cutoff.isoformat())
                detail = self.client.get(f"{url}/{task_id}", headers=headers).json["task"]
                self.assertIn("老师布置 · 7 天有效", detail["assignment_note"])
                self.assertEqual(detail["can_write"], available)
                if not available:
                    result = self.client.post(f"{url}/{task_id}/submit", json={}, headers=headers)
                    self.assertEqual(result.status_code, 403)
                    self.assertEqual(result.json["error"], "task_expired")

    def test_home_exposes_yesterday_grace_link_and_keeps_dates_separate(self):
        grace_now = datetime.combine(
            self.today,
            datetime.min.time(),
            tzinfo=SHANGHAI,
        ).replace(hour=2)
        with patch("api.miniprogram.beijing_now", return_value=grace_now):
            today_response = self.client.get(
                f"/api/miniprogram/student/tasks/today?date={self.today.isoformat()}",
                headers=self._headers(self.student_id, User.ROLE_STUDENT),
            )
            yesterday_response = self.client.get(
                f"/api/miniprogram/student/tasks/today?date={self.d1.isoformat()}",
                headers=self._headers(self.student_id, User.ROLE_STUDENT),
            )

        self.assertEqual(today_response.status_code, 200)
        today_payload = today_response.get_json()
        self.assertEqual(today_payload["server_date"], self.today.isoformat())
        self.assertEqual(
            {item["date"] for item in today_payload["tasks"]},
            {self.today.isoformat()},
        )
        self.assertEqual(
            today_payload["grace_period"],
            {
                "active": True,
                "task_date": self.d1.isoformat(),
                "pending_count": 2,
                "cutoff_time": "03:00",
            },
        )

        yesterday_payload = yesterday_response.get_json()
        pending = next(
            item
            for item in yesterday_payload["tasks"]
            if item["task_name"] == "课后作业 - d1 pending"
        )
        self.assertEqual(pending["date"], self.d1.isoformat())
        self.assertEqual(pending["task_date"], self.d1.isoformat())
        self.assertTrue(pending["is_grace_period"])
        self.assertTrue(pending["can_write"])
        self.assertFalse(pending["read_only"])

    def test_home_grace_link_and_yesterday_writes_close_at_three_am(self):
        cutoff = datetime.combine(
            self.today,
            datetime.min.time(),
            tzinfo=SHANGHAI,
        ).replace(hour=3)
        with patch("api.miniprogram.beijing_now", return_value=cutoff):
            response = self.client.get(
                f"/api/miniprogram/student/tasks/today?date={self.d1.isoformat()}",
                headers=self._headers(self.student_id, User.ROLE_STUDENT),
            )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertFalse(payload["grace_period"]["active"])
        pending = next(
            item
            for item in payload["tasks"]
            if item["task_name"] == "课后作业 - d1 pending"
        )
        self.assertFalse(pending["is_grace_period"])
        self.assertFalse(pending["can_write"])
        self.assertTrue(pending["read_only"])
        self.assertEqual(pending["status_label"], "未完成·已截止")

    def test_completed_ielts_test_remains_retryable_only_on_assignment_day(self):
        with self.app.app_context():
            task = self._task(
                self.today,
                "today completed Cambridge",
                "done",
                self.teacher_id,
                accuracy=70,
            )
            task.listening_resource_type = "cambridge_test"
            task.listening_exercise_id = "ielts11_test2"
            task.listening_access_token = "same-day-token"
            db.session.add(task)
            db.session.commit()
            task_id = task.id

        today = next(
            item
            for item in self._today_tasks()["tasks"]
            if item["id"] == task_id
        )
        self.assertEqual(today["status"], "completed")
        self.assertEqual(today["status_label"], "已完成")
        self.assertTrue(today["can_write"])
        self.assertFalse(today["read_only"])

        detail = self.client.get(
            f"/api/miniprogram/student/tasks/{task_id}",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )
        self.assertEqual(detail.status_code, 200)
        self.assertTrue(detail.get_json()["task"]["can_write"])
        self.assertFalse(detail.get_json()["task"]["read_only"])

        with self.app.app_context():  # yesterday's work stays open until 03:00
            db.session.get(Task, self.completed_listening_id).date = self.d2.isoformat()
            db.session.commit()
        history = self.client.get(
            f"/api/miniprogram/student/tasks/today?date={self.d2.isoformat()}",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )
        historical = next(
            item
            for item in history.get_json()["tasks"]
            if item["id"] == self.completed_listening_id
        )
        self.assertFalse(historical["can_write"])
        self.assertTrue(historical["read_only"])

    def test_completed_cambridge_reading_remains_retryable_on_assignment_day(self):
        with self.app.app_context():
            task = self._task(
                self.today,
                "today completed Cambridge reading",
                "done",
                self.teacher_id,
                accuracy=70,
            )
            task.reading_test_id = "ielts11_test2_reading"
            task.reading_access_token = "reading-token"
            db.session.add(task)
            db.session.commit()
            task_id = task.id

        today = next(
            item
            for item in self._today_tasks()["tasks"]
            if item["id"] == task_id
        )
        self.assertEqual(today["status"], "completed")
        self.assertTrue(today["can_write"])
        self.assertFalse(today["read_only"])

    def test_completed_reading_jijing_keeps_attempt_retaining_retry_access(self):
        with self.app.app_context():
            task = self._task(
                self.today,
                "today completed reading jijing",
                "done",
                self.teacher_id,
                accuracy=70,
            )
            task.reading_test_id = "reading_jijing_5_test_59"
            task.reading_access_token = "jijing-token"
            db.session.add(task)
            db.session.commit()
            task_id = task.id

        today = next(
            item
            for item in self._today_tasks()["tasks"]
            if item["id"] == task_id
        )
        self.assertTrue(today["can_write"])
        self.assertFalse(today["read_only"])

    def test_teacher_delete_soft_cancels_fresh_task_and_hides_it_from_students(self):
        with self.app.app_context():
            task = self._task(
                self.today,
                "mistaken assignment",
                "pending",
                self.teacher_id,
            )
            db.session.add(task)
            db.session.commit()
            task_id = task.id
        response = self.client.delete(
            f"/api/miniprogram/teacher/homework/{task_id}",
            headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertTrue(response.get_json()["ok"])
        with self.app.app_context():
            self.assertIsNone(db.session.get(Task, task_id))
            tombstone = db.session.execute(
                select(Task)
                .where(Task.id == task_id)
                .execution_options(include_cancelled_tasks=True)
            ).scalar_one()
            self.assertEqual(tombstone.status, Task.STATUS_CANCELLED)
            self.assertIsNotNone(tombstone.cancelled_at)
        task_names = {item["task_name"] for item in self._today_tasks()["tasks"]}
        self.assertNotIn("课后作业 - mistaken assignment", task_names)

    def test_teacher_delete_preserves_completed_task_history(self):
        response = self.client.delete(
            f"/api/miniprogram/teacher/homework/{self.completed_listening_id}",
            headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
        )
        self.assertEqual(response.status_code, 409, response.get_data(as_text=True))
        self.assertEqual(response.get_json()["error"], "task_has_activity")
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Task, self.completed_listening_id))

    def test_dictation_task_exposes_order_in_list_and_detail(self):
        details = {task["task_name"]: task for task in self._today_tasks()["tasks"]}
        summary = details["词汇 - random dictation"]
        self.assertEqual(summary["dictation_order"], "random")

        response = self.client.get(
            f"/api/miniprogram/student/tasks/{self.random_dictation_id}",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )

        self.assertEqual(response.status_code, 200)
        task = response.get_json()["task"]
        self.assertEqual(task["dictation_order"], "random")

    def test_listening_task_hides_stray_vocabulary_goal_in_list_and_detail(self):
        details = {task["task_name"]: task for task in self._today_tasks()["tasks"]}
        summary = details[
            "雅思-听力-精听 - listening with stray vocabulary goal"
        ]
        self.assertIsNone(summary["vocabulary_goal"])
        self.assertIsNone(summary["learning_goal"])
        self.assertEqual(summary["listening_exercise_id"], "ielts18_test1_s1")

        response = self.client.get(
            f"/api/miniprogram/student/tasks/{self.malformed_listening_id}",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )
        self.assertEqual(response.status_code, 200)
        task = response.get_json()["task"]
        self.assertIsNone(task["vocabulary_goal"])
        self.assertIsNone(task["learning_goal"])
        self.assertEqual(task["listening_exercise_id"], "ielts18_test1_s1")

    def test_each_visible_date_is_an_exact_date_view(self):
        history = self.client.get(
            f"/api/miniprogram/student/tasks/today?date={self.d1.isoformat()}",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )
        history_details = [task["task_name"] for task in history.get_json()["tasks"]]
        self.assertIn("课后作业 - d1 pending", history_details)
        self.assertIn("课后作业 - d1 done", history_details)
        self.assertNotIn("课后作业 - today", history_details)
        self.assertNotIn("课后作业 - d2 progress", history_details)

        future = self.client.get(
            f"/api/miniprogram/student/tasks/today?date={self.p2.isoformat()}",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )
        future_details = [task["task_name"] for task in future.get_json()["tasks"]]
        self.assertEqual(future_details, ["课后作业 - p2 pending"])

    def test_dates_outside_five_day_window_require_reassignment(self):
        for task_date in (self.d3, self.p3):
            response = self.client.get(
                f"/api/miniprogram/student/tasks/today?date={task_date.isoformat()}",
                headers=self._headers(self.student_id, User.ROLE_STUDENT),
            )
            self.assertEqual(response.status_code, 200)
            payload = response.get_json()
            self.assertEqual(payload["tasks"], [])
            self.assertTrue(payload["outside_home_window"])
            self.assertIn("重新布置", payload["message"])

    def test_outstanding_summary_endpoint_has_been_removed(self):
        response = self.client.get(
            "/api/miniprogram/student/tasks/outstanding",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )
        self.assertEqual(response.status_code, 404)

    def test_historical_date_remains_an_exact_date_view(self):
        response = self.client.get(
            f"/api/miniprogram/student/tasks/today?date={self.d1.isoformat()}",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )

        self.assertEqual(response.status_code, 200)
        details = [task["task_name"] for task in response.get_json()["tasks"]]
        self.assertIn("课后作业 - d1 pending", details)
        self.assertIn("课后作业 - d1 done", details)
        self.assertNotIn("课后作业 - d2 progress", details)

    def test_teacher_recent_scope_is_not_limited_to_selected_task_date(self):
        response = self.client.get(
            "/api/miniprogram/teacher/homework",
            query_string={
                "student_name": "可见性学生",
                "date": self.today.isoformat(),
                "scope": "recent",
            },
            headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        details = [task["detail"] for task in payload["tasks"]]
        self.assertEqual(payload["scope"], "recent")
        self.assertIn("today", details)
        self.assertIn("d1 pending", details)
        self.assertIn("d2 progress", details)
        self.assertNotIn("d1 other", details)  # 其他老师布置的不属于当前老师
        completed = next(task for task in payload["tasks"] if task["detail"] == "d1 done")
        self.assertEqual(completed["practice_result"]["kind"], "listening")
        self.assertEqual(completed["practice_result"]["correct_count"], 8)
        self.assertEqual(completed["practice_result"]["wrong_numbers"], [2, 7])

    def _teacher_items(self, day=None):
        query = {"student_name": "可见性学生", "scope": "recent"}
        if day:
            query.update(date=day.isoformat(), scope="date")
        response = self.client.get(
            "/api/miniprogram/teacher/homework",
            query_string=query,
            headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
        )
        self.assertEqual(response.status_code, 200)
        return {item["id"]: item for item in response.get_json()["tasks"]}

    def _listening_task(self, day, *, source=None, section=1, status="pending"):
        creator = self.other_teacher_id if source else self.teacher_id
        task = self._task(day, "Section 1" if source else "Part 1", status, creator)
        task.listening_resource_type = "cambridge_test"
        task.listening_exercise_id = "ielts17_test4"
        task.question_ids = json.dumps({"listening_section_number": section}) if section else None
        if source:
            task.assignment_idempotency_key = f"daily:makeup:{source.id}:{task.date}"
        db.session.add(task)
        db.session.flush()
        return task

    def _listening_result(self, task):
        result = ListeningTestSubmission(
            task_id=task.id,
            student_name=task.student_name,
            test_id=task.listening_exercise_id,
            correct_count=8,
            total_count=10,
            submitted_at=datetime(2026, 1, 2, 16, 8),
        )
        db.session.add(result)
        return result

    def test_makeup_displays_only_verified_completion_and_exact_expired_duplicate(self):
        with self.app.app_context():
            old = self._listening_task(self.d3)
            whole = self._listening_task(self.d3, section=None)
            unrelated = self._listening_task(self.d3)
            source = self._listening_task(self.d2)
            child = self._listening_task(self.d1, source=source, status="done")
            self._listening_result(child)
            db.session.add(
                AuditLogEntry(
                    entity_type="task",
                    entity_id=child.id,
                    field="daily_desk",
                    action="create",
                    metadata_payload={
                        "fingerprint": "a" * 64,
                        "request_hash": "b" * 64,
                        "expired_unfinished_overlap_task_ids": [old.id, whole.id],
                    },
                )
            )
            db.session.commit()
            items = self._teacher_items()
            self.assertNotIn(child.id, items)
            self.assertEqual(items[source.id]["status_label"], "已补做 1月3日 · 8/10")
            self.assertIsNone(items[source.id]["practice_result"])
            self.assertEqual(items[old.id]["status_label"], "同题已完成")
            self.assertEqual(items[whole.id]["status_label"], "待完成")
            self.assertEqual(items[unrelated.id]["status_label"], "待完成")
            self.assertEqual(self._teacher_items(self.d3)[old.id]["status_label"], "同题已完成")
            self.assertEqual(source.status, "pending")
            self.assertIsNone(source.listening_test_submission)
            detail = self.client.get(
                f"/api/miniprogram/teacher/homework/{child.id}/result",
                headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
            )
            self.assertEqual(detail.status_code, 403)

    def test_chain_requires_a_real_submission_and_an_unbroken_same_student_scope(self):
        with self.app.app_context():
            source = self._listening_task(self.d3)
            middle = self._listening_task(self.d2, source=source)
            child = self._listening_task(self.d1, source=middle, status="done")
            db.session.commit()
            self.assertEqual(self._teacher_items()[source.id]["status_label"], "待完成")
            result = self._listening_result(child)
            db.session.commit()
            self.assertIn("已补做", self._teacher_items()[source.id]["status_label"])
            for obj, attr, value in (
                (middle, "student_name", "另一学生"),
                (middle, "question_ids", '{"listening_section_number":2}'),
                (child, "listening_resource_type", "intensive"),
                (child, "cancelled_at", datetime(2026, 1, 4)),
                (child, "status", "submitted"),
                (child, "status", "progress"),
                (result, "completion_rate", 50),
                (result, "student_name", "另一学生"),
                (result, "test_id", "ielts19_test4"),
                (child, "assignment_idempotency_key", None),
            ):
                with self.subTest(attr=attr, value=value):
                    previous = getattr(obj, attr)
                    setattr(obj, attr, value)
                    db.session.commit()
                    self.assertEqual(self._teacher_items()[source.id]["status_label"], "待完成")
                    setattr(obj, attr, previous)
                    db.session.commit()

    def test_intensive_makeup_checks_selected_sentences_and_mode(self):
        with self.app.app_context():
            source = self._listening_task(self.d2)
            child = self._listening_task(self.d1, source=source, status="done")
            for task in (source, child):
                task.listening_resource_type = "intensive"
                task.listening_exercise_id = "ielts17_test4_s1"
                task.listening_training_mode = "system"
                task.question_ids = "[0,1]"
            child.completion_rate = 100
            for index, label in [(1, "待完成"), (0, "已补做")]:
                db.session.add(
                    ListeningSegmentResult(
                        task_id=child.id,
                        student_name=child.student_name,
                        segment_index=index,
                        is_completed=True,
                    )
                )
                db.session.commit()
                self.assertEqual(self._teacher_items()[source.id]["status_label"], label)
            child.question_ids = "[1]"
            db.session.commit()
            self.assertEqual(self._teacher_items()[source.id]["status_label"], "待完成")
            child.question_ids = "[0,1]"
            child.listening_training_mode = "review"
            db.session.commit()
            self.assertEqual(self._teacher_items()[source.id]["status_label"], "待完成")
            child.listening_training_mode = "system"
            source.question_ids = child.question_ids = None
            db.session.commit()
            with patch(
                "services.teacher_homework_progress.load_registered_intensive_exercise",
                return_value=({"parts": [{"segments": [{}, {}, {}]}]}, None, None),
            ):
                self.assertEqual(self._teacher_items()[source.id]["status_label"], "待完成")
                db.session.add(
                    ListeningSegmentResult(
                        task_id=child.id,
                        student_name=child.student_name,
                        segment_index=2,
                        is_completed=True,
                    )
                )
                db.session.commit()
                self.assertEqual(self._teacher_items()[source.id]["status_label"], "已补做")

    def test_independent_review_is_not_a_makeup(self):
        with self.app.app_context():
            source = self._listening_task(self.d2)
            child = self._listening_task(self.d1, source=source, status="done")
            child.assignment_idempotency_key = "daily:new:1:review"
            self._listening_result(child)
            audit = AuditLogEntry(
                entity_type="task",
                entity_id=child.id,
                field="assignment_repeat",
                action="create",
                metadata_payload={"mode": "daily_review", "source_task_ids": [source.id]},
            )
            db.session.add(audit)
            db.session.commit()
            self.assertEqual(self._teacher_items()[source.id]["status_label"], "待完成")
            child.assignment_idempotency_key = None
            audit.metadata_payload = {"mode": "daily_makeup", "source_task_ids": [source.id]}
            db.session.commit()
            self.assertIn("已补做", self._teacher_items()[source.id]["status_label"])

    def test_student_history_keeps_completed_tasks_available_for_review(self):
        response = self.client.get(
            "/api/miniprogram/student/task-history",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        details = [item["title"] for item in payload["items"]]
        self.assertIn("课后作业 - d1 done", details)
        self.assertNotIn("课后作业 - d1 pending", details)
        self.assertEqual(payload["summary"]["completed"], 1)
        self.assertEqual(payload["summary"]["total_minutes"], 20.0)
        self.assertEqual(payload["summary"]["average_accuracy"], 88.0)
        self.assertEqual(payload["summary"]["wrong_tasks"], 1)
        completed = next(item for item in payload["items"] if item["title"] == "课后作业 - d1 done")
        self.assertEqual(completed["wrong_count"], 2)
        self.assertEqual(completed["wrong_numbers"], [2, 7])

    def test_student_status_label_preserves_submitted_semantics_across_date_gate(self):
        with self.app.app_context():
            historical = self._task(
                self.d2,
                "d2 submitted",
                "submitted",
                self.teacher_id,
            )
            today = self._task(
                self.today,
                "today submitted flag",
                "progress",
                self.teacher_id,
            )
            today.student_submitted = True
            db.session.add_all([historical, today])
            db.session.commit()
            historical_id = historical.id

        history = self.client.get(
            f"/api/miniprogram/student/tasks/today?date={self.d2.isoformat()}",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )
        historical_payload = next(
            item
            for item in history.get_json()["tasks"]
            if item["task_name"].endswith(" - d2 submitted")
        )
        self.assertEqual(historical_payload["status"], "submitted")
        self.assertEqual(historical_payload["status_label"], "已提交，待批改")
        self.assertEqual(historical_payload["task_status_label"], "已提交，待批改")
        self.assertEqual(historical_payload["availability_label"], "已截止")
        self.assertTrue(historical_payload["read_only"])

        today_tasks = self._today_tasks()
        today_payload = next(
            item
            for item in today_tasks["tasks"]
            if item["task_name"].endswith(" - today submitted flag")
        )
        self.assertEqual(today_payload["status"], "submitted")
        self.assertEqual(today_payload["status_label"], "已提交，待批改")
        self.assertEqual(today_payload["task_status_label"], "已提交，待批改")
        self.assertFalse(today_payload["read_only"])

        review_center = self.client.get(
            "/api/miniprogram/student/task-history",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )
        self.assertEqual(review_center.status_code, 200)
        submitted_history = next(
            item
            for item in review_center.get_json()["items"]
            if item["title"] == "课后作业 - d2 submitted"
        )
        self.assertEqual(submitted_history["state_label"], "已提交，待批改")
        self.assertEqual(submitted_history["display_state_label"], "已提交，待批改")

        detail = self.client.get(
            f"/api/miniprogram/student/tasks/{historical_id}",
            headers=self._headers(self.student_id, User.ROLE_STUDENT),
        )
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.get_json()["task"]["status_label"], "已提交，待批改")

    def test_teacher_can_view_each_wrong_answer_and_correct_answer(self):
        response = self.client.get(
            f"/api/miniprogram/teacher/homework/{self.completed_listening_id}/result",
            headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        details = payload["practice_result"]["wrong_details"]
        self.assertEqual(len(details), 2)
        self.assertEqual(details[0]["question_label"], "Q2")
        self.assertEqual(details[0]["student_answer"], "150")
        self.assertEqual(details[0]["correct_answer"], "115")
        self.assertEqual(details[1]["student_answer"], "未作答")

        forbidden = self.client.get(
            f"/api/miniprogram/teacher/homework/{self.completed_listening_id}/result",
            headers=self._headers(self.other_teacher_id, User.ROLE_TEACHER),
        )
        self.assertEqual(forbidden.status_code, 403)

    def test_teacher_sees_first_latest_and_each_retained_attempt(self):
        with self.app.app_context():
            row = ListeningTestSubmission.query.filter_by(task_id=self.completed_listening_id).one()
            row.attempt_count = 3
            row.correct_count = 9
            row.total_count = 10
            row.accuracy = 90
            row.wrong_numbers_json = json.dumps([10])
            row.results_json = json.dumps(
                [
                    {
                        "ids": ["10"],
                        "numbers": [10],
                        "answer": "library",
                        "value": "libary",
                        "marks": 1,
                        "awarded": 0,
                        "correct": False,
                    }
                ]
            )
            row.submitted_at = datetime(2026, 8, 26, 3, 0)
            db.session.add_all(
                [
                    PracticeSubmissionAttempt(
                        task_id=self.completed_listening_id,
                        student_name="可见性学生",
                        kind="listening",
                        test_id="ielts11_test1",
                        attempt_number=1,
                        correct_count=4,
                        total_count=10,
                        accuracy=40,
                        answers_json=json.dumps({"1": "wrong"}),
                        results_json=json.dumps(
                            [
                                {
                                    "ids": ["1"],
                                    "numbers": [1],
                                    "answer": "answer",
                                    "value": "wrong",
                                    "marks": 1,
                                    "awarded": 0,
                                    "correct": False,
                                }
                            ]
                        ),
                        wrong_numbers_json=json.dumps([1]),
                        submitted_at=datetime(2026, 8, 26, 1, 0),
                    ),
                    PracticeSubmissionAttempt(
                        task_id=self.completed_listening_id,
                        student_name="可见性学生",
                        kind="listening",
                        test_id="ielts11_test1",
                        attempt_number=2,
                        correct_count=7,
                        total_count=10,
                        accuracy=70,
                        answers_json=json.dumps({"2": "wrong"}),
                        results_json=json.dumps(
                            [
                                {
                                    "ids": ["2"],
                                    "numbers": [2],
                                    "answer": "answer",
                                    "value": "wrong",
                                    "marks": 1,
                                    "awarded": 0,
                                    "correct": False,
                                }
                            ]
                        ),
                        wrong_numbers_json=json.dumps([2]),
                        submitted_at=datetime(2026, 8, 26, 2, 0),
                    ),
                ]
            )
            db.session.commit()

        listing = self.client.get(
            "/api/miniprogram/teacher/homework",
            query_string={
                "student_name": "可见性学生",
                "date": self.today.isoformat(),
                "scope": "recent",
            },
            headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
        )
        completed = next(
            task
            for task in listing.get_json()["tasks"]
            if task["id"] == self.completed_listening_id
        )
        overview = completed["practice_result"]["attempt_overview"]
        self.assertEqual(overview["attempt_count"], 3)
        self.assertEqual(overview["first_attempt"]["accuracy"], 40.0)
        self.assertEqual(overview["latest_attempt"]["accuracy"], 90.0)
        self.assertEqual(overview["score_delta"], 50.0)
        self.assertEqual(overview["legacy_missing_attempts"], 0)

        detail = self.client.get(
            f"/api/miniprogram/teacher/homework/{self.completed_listening_id}/result",
            headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
        ).get_json()
        attempts = detail["attempt_history"]["attempts"]
        self.assertEqual(
            [attempt["attempt_number"] for attempt in attempts],
            [1, 2, 3],
        )
        self.assertTrue(attempts[0]["is_first"])
        self.assertTrue(attempts[-1]["is_latest"])
        self.assertEqual(attempts[0]["wrong_details"][0]["question_label"], "Q1")

    def test_teacher_discloses_legacy_attempts_that_cannot_be_restored(self):
        with self.app.app_context():
            row = ListeningTestSubmission.query.filter_by(task_id=self.completed_listening_id).one()
            row.attempt_count = 3
            db.session.commit()

        response = self.client.get(
            "/api/miniprogram/teacher/homework",
            query_string={
                "student_name": "可见性学生",
                "date": self.today.isoformat(),
                "scope": "recent",
            },
            headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
        )
        completed = next(
            task
            for task in response.get_json()["tasks"]
            if task["id"] == self.completed_listening_id
        )
        overview = completed["practice_result"]["attempt_overview"]
        self.assertIsNone(overview["first_attempt"])
        self.assertEqual(overview["legacy_missing_attempts"], 2)
        self.assertEqual(
            [attempt["attempt_number"] for attempt in overview["attempts"]],
            [3],
        )

    def test_teacher_attempt_history_also_supports_reading(self):
        with self.app.app_context():
            task = self._task(
                self.today,
                "reading done",
                "done",
                self.teacher_id,
                accuracy=85,
            )
            task.reading_test_id = "ielts11_test1"
            db.session.add(task)
            db.session.flush()
            db.session.add_all([
                ReadingTestSubmission(
                    task_id=task.id,
                    student_name="可见性学生",
                    test_id="ielts11_test1",
                    correct_count=17,
                    total_count=20,
                    accuracy=85,
                    attempt_count=2,
                    results_json=json.dumps([]),
                    wrong_numbers_json=json.dumps([18, 19, 20]),
                    submitted_at=datetime(2026, 8, 26, 4, 0),
                ),
                PracticeSubmissionAttempt(
                    task_id=task.id,
                    student_name="可见性学生",
                    kind="reading",
                    test_id="ielts11_test1",
                    attempt_number=1,
                    correct_count=12,
                    total_count=20,
                    accuracy=60,
                    results_json=json.dumps([]),
                    wrong_numbers_json=json.dumps(list(range(13, 21))),
                    submitted_at=datetime(2026, 8, 26, 3, 0),
                ),
            ])
            db.session.commit()
            reading_task_id = task.id

        response = self.client.get(
            "/api/miniprogram/teacher/homework",
            query_string={
                "student_name": "可见性学生",
                "date": self.today.isoformat(),
                "scope": "recent",
            },
            headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
        )
        reading = next(
            task for task in response.get_json()["tasks"] if task["id"] == reading_task_id
        )
        overview = reading["practice_result"]["attempt_overview"]
        self.assertEqual(reading["practice_result"]["kind"], "reading")
        self.assertEqual(overview["first_attempt"]["accuracy"], 60.0)
        self.assertEqual(overview["latest_attempt"]["accuracy"], 85.0)
        self.assertEqual(overview["score_delta"], 25.0)

    def test_partial_group_uses_score_difference_for_wrong_count_and_detail(self):
        with self.app.app_context():
            row = ListeningTestSubmission.query.filter_by(task_id=self.completed_listening_id).first()
            row.correct_count = 1
            row.total_count = 2
            row.wrong_numbers_json = json.dumps([1, 2])
            row.results_json = json.dumps([{
                "ids": ["1", "2"],
                "numbers": [1, 2],
                "q": "1,2",
                "answer": "B,C",
                "value": "B,D",
                "marks": 2,
                "awarded": 1,
                "correct": False,
                "status": "partial",
                "status_label": "部分正确 1/2",
            }], ensure_ascii=False)
            db.session.commit()

        response = self.client.get(
            f"/api/miniprogram/teacher/homework/{self.completed_listening_id}/result",
            headers=self._headers(self.teacher_id, User.ROLE_TEACHER),
        )
        self.assertEqual(response.status_code, 200)
        result = response.get_json()["practice_result"]
        self.assertEqual(result["wrong_count"], 1)
        self.assertEqual(result["wrong_details"][0]["awarded"], 1)
        self.assertEqual(result["wrong_details"][0]["marks"], 2)
        self.assertEqual(result["wrong_details"][0]["status"], "partial")


if __name__ == "__main__":
    unittest.main()
