"""Assigned Reading Study on isolated SQLite, never importing the production app."""

from __future__ import annotations

import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier
from unittest.mock import patch
from zoneinfo import ZoneInfo

from flask import g
from sqlalchemy import event
from sqlalchemy.dialects import sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

from models import (
    PlanItem,
    ReadingPassageAnalysis,
    ReadingStudySentenceAttempt,
    StudentSavedExpression,
    StudyPlan,
    Task,
    TeacherStudentLink,
    db,
)
from models_reading_study_tasks import ReadingStudyTaskAttempt
from scripts import create_reading_study_task_table as migration
from services.reading_study_task_resources import build_snapshot
from services.reading_study_tasks import task_completion
from tests.test_reading_study_practice import PASSAGE_ID, PERFECT_A01, TEST_ID, _Base

NOW = datetime(2026, 12, 10, 10, 0, tzinfo=ZoneInfo("Asia/Shanghai"))


class TaskFixture(_Base):
    def setUp(self):
        super().setUp()
        self.clock = patch("services.task_date_gate._local_now", return_value=NOW)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.task = self.make_task()
        self.task_id, self.sid = self.task.id, self.student.id

    def make_task(self, *, day=NOW.date(), token="test-task-token"):
        plan = StudyPlan.query.filter_by(student_id=self.student.id, plan_date=day).first()
        if not plan:
            plan = StudyPlan(
                student_id=self.student.id,
                plan_date=day,
                status="published",
                created_by=self.teacher.id,
            )
            db.session.add(plan)
        snap = build_snapshot(PASSAGE_ID)
        item = PlanItem(
            plan=plan,
            exam_system="雅思",
            module="阅读",
            task_name="精读",
            resource_type="reading_study",
            resource_id=PASSAGE_ID,
            access_token=token,
        )
        task = Task(
            student_name=self.student.full_name,
            date=day.isoformat(),
            category="雅思-阅读-精读",
            detail="合成精读任务",
            grading_mode="reading_study",
            question_ids=json.dumps(snap),
            plan_item=item,
            reading_access_token=token,
        )
        db.session.add(task)
        db.session.commit()
        return task

    def task_submit(
        self,
        sentence_id="A-01",
        *,
        action="submit",
        marks=None,
        task=None,
        token="test-task-token",
        **kwargs,
    ):
        task_id = task or self.task_id
        body = {
            "task_id": task_id,
            "token": token,
            "passage_id": PASSAGE_ID,
            "sentence_id": sentence_id,
            "action": action,
            "marks": PERFECT_A01 if marks is None else marks,
        }
        return self.client.post("/api/reading-study/attempts", json=body, **kwargs)

    def task_get(self, task_id=None, token="test-task-token"):
        return self.client.get(
            "/api/reading-study/attempts",
            query_string={
                "task_id": task_id or self.task_id,
                "token": token,
                "passage_id": PASSAGE_ID,
            },
        )


class ReadingStudyTaskTest(TaskFixture):
    def test_token_only_is_bound_to_task_student_and_gets_are_zero_write(self):
        statements = []

        def record(_conn, _cursor, statement, _params, _context, _many):
            statements.append(statement.strip().split()[0].upper())

        event.listen(db.engine, "before_cursor_execute", record)
        try:
            response = self.task_get()
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["student"]["id"], self.sid)
            self.assertEqual(response.json["attempts"], [])
            for path in (f"/reading/study/{TEST_ID}", f"/api/reading-study/passage/{PASSAGE_ID}"):
                response = self.client.get(
                    path, query_string={"task_id": self.task_id, "token": "test-task-token"}
                )
                self.assertEqual(response.status_code, 200)
                self.assertIn("no-store", response.headers["Cache-Control"])
        finally:
            event.remove(db.engine, "before_cursor_execute", record)
        self.assertFalse(set(statements) & {"INSERT", "UPDATE", "DELETE"})
        self.assertEqual(db.session.get(Task, self.task_id).status, "pending")

    def test_completion_is_submission_not_score_and_updates_plan(self):
        a = self.task_submit(marks=[{"label": "object", "start": 0, "end": 0}])
        self.assertEqual(a.status_code, 200)
        self.assertEqual(a.json["task"]["submitted_count"], 1)
        self.assertEqual(a.json["task"]["completion_rate"], 50)
        self.assertFalse(a.json["task"]["completed"])
        b = self.task_submit("A-02", marks=[{"label": "subject", "start": 0, "end": 0}])
        self.assertEqual(b.status_code, 200)
        self.assertTrue(b.json["task"]["completed"])
        self.assertFalse(b.json["task"]["can_write"])
        task = db.session.get(Task, self.task_id)
        self.assertEqual(task.status, "done")
        self.assertEqual(task.completion_rate, 100)
        self.assertTrue(task.student_submitted)
        self.assertEqual(task.plan_item.student_status, "submitted")
        self.assertEqual(task.plan_item.review_status, "approved")
        self.assertEqual(ReadingStudySentenceAttempt.query.count(), 2)

    def test_skip_then_real_submit_counts_without_erasing_peek_evidence(self):
        skipped = self.task_submit(action="skip").json
        self.assertEqual(skipped["task"]["submitted_count"], 0)
        self.assertEqual(skipped["task"]["skipped_count"], 1)
        self.assertFalse(skipped["task"]["completed"])
        submitted = self.task_submit().json
        self.assertTrue(submitted["attempt"]["skipped_before_submit"])
        self.assertEqual(submitted["task"]["submitted_count"], 1)
        self.assertEqual(submitted["task"]["skipped_count"], 0)

    def test_late_skip_never_erases_submission(self):
        self.task_submit()
        late = self.task_submit(action="skip").json
        self.assertEqual(late["attempt"]["status"], "submitted")
        self.assertFalse(late["attempt"]["skipped_before_submit"])
        self.assertEqual(late["task"]["submitted_count"], 1)

    def test_empty_or_invalid_marks_do_not_complete_a_sentence(self):
        for marks in (
            [],
            [{"label": "unknown", "start": 0, "end": 2}],
            [{"label": "subject", "start": 9999, "end": 9999}],
        ):
            self.assertEqual(self.task_submit(marks=marks).status_code, 400)
        self.assertEqual(ReadingStudyTaskAttempt.query.count(), 0)
        self.assertEqual(ReadingStudySentenceAttempt.query.count(), 0)
        self.assertEqual(db.session.get(Task, self.task_id).status, "pending")

    def test_task_and_lifetime_first_scores_are_preserved_on_redo(self):
        first = self.task_submit(marks=[{"label": "subject", "start": 0, "end": 1}]).json
        latest = self.task_submit().json
        self.assertEqual(latest["attempt"]["first_score"], first["attempt"]["score"])
        self.assertEqual(latest["attempt"]["score"], 100)
        self.assertEqual(latest["attempt"]["attempt_count"], 2)
        self.assertEqual(
            ReadingStudySentenceAttempt.query.one().first_score, first["attempt"]["score"]
        )

    def test_completion_helper_ignores_manual_done_and_other_identity(self):
        task = db.session.get(Task, self.task_id)
        task.status = "done"
        task.completion_rate = 100
        db.session.commit()
        self.assertFalse(task_completion(task, self.student)["completed"])
        self.assertEqual(task_completion(task)["submitted_count"], 0)
        with self.assertRaises(ValueError):
            task_completion(task, self.other)
        self.assertTrue(self.task_get().json["task"]["can_write"])
        self.assertEqual(self.task_submit().status_code, 200)
        self.assertEqual(task_completion(task)["submitted_count"], 1)

    def test_invalid_snapshot_or_assignment_fails_closed(self):
        task = db.session.get(Task, self.task_id)
        task.plan_item.resource_id = "another-passage"
        db.session.commit()
        self.assertEqual(self.task_submit().status_code, 409)
        with self.assertRaises(ValueError):
            task_completion(task)
        task.plan_item.resource_id = PASSAGE_ID
        snap = json.loads(task.question_ids)
        snap["payload"]["sentences"][0]["sentence"] = "tampered"
        task.question_ids = json.dumps(snap)
        db.session.commit()
        self.assertEqual(self.task_get().status_code, 409)
        self.assertEqual(ReadingStudyTaskAttempt.query.count(), 0)

    def test_new_task_starts_empty_without_reusing_self_study_or_previous_task(self):
        self._as_student()
        self._submit()
        self.assertEqual(self.task_get().json["attempts"], [])
        self.task_submit()
        other = self.make_task(token="second-task-token")
        self.assertEqual(self.task_get(other.id, "second-task-token").json["attempts"], [])
        self.task_submit(task=other.id, token="second-task-token", action="skip")
        self.assertEqual(self.task_get().json["task"]["submitted_count"], 1)
        self.assertEqual(
            self.task_get(other.id, "second-task-token").json["task"]["submitted_count"], 0
        )
        self.assertEqual(ReadingStudySentenceAttempt.query.one().first_score, 100)

    def test_frozen_reference_remains_valid_when_catalog_is_changed_or_hidden(self):
        source = ReadingPassageAnalysis.query.one()
        source.payload_json = json.dumps({"sentences": []})
        source.status = "hidden"
        db.session.commit()
        self.assertEqual(self.task_submit().json["result"]["summary"]["score"], 100)
        response = self.client.get(
            f"/api/reading-study/passage/{PASSAGE_ID}",
            query_string={"task_id": self.task_id, "token": "test-task-token"},
        )
        self.assertEqual(len(response.json["sentences"]), 2)

    def test_wrong_tokens_and_known_student_identity_are_rejected(self):
        self.assertEqual(self.task_get(token="wrong").status_code, 403)
        self.assertEqual(self.task_submit(token="wrong").status_code, 403)
        self._as_student("Other Student")
        self.assertEqual(self.task_get().status_code, 403)
        self.assertEqual(self.task_submit().status_code, 403)
        self.assertEqual(ReadingStudyTaskAttempt.query.count(), 0)

    def test_logged_student_must_match_task_profile(self):
        self._login(self.student_user)
        self.assertEqual(self.task_submit().status_code, 403)
        self.student.user_id = self.student_user.id
        db.session.commit()
        self.assertEqual(self.task_submit().status_code, 200)

    def test_staff_and_classroom_cannot_submit_with_student_token(self):
        from flask import session
        from services.practice_materials import open_room, room_active

        self._login(self.teacher)
        self.assertEqual(self.task_submit().status_code, 403)
        self.app.config["PRACTICE_CLASSROOM_CHECK"] = room_active
        with self.app.test_request_context():
            open_room()
            self.assertTrue(room_active())
            room = session["practice_room"]
        with self.client.session_transaction() as sess:
            sess.clear()
            sess["practice_room"] = room
        g.pop("_login_user", None)
        self.assertEqual(self.task_submit().status_code, 403)

    def test_legacy_classroom_marker_cannot_submit_with_student_token(self):
        # Shared computers unlocked before classroom rooms keep the old marker.
        with self.client.session_transaction() as sess:
            sess["classroom_unlocked"] = True
        self.assertEqual(self.task_submit().status_code, 403)
        with self.client.session_transaction() as sess:
            sess.clear()
        self.client.set_cookie("classroom_unlocked", "1")
        self.assertEqual(self.task_submit().status_code, 403)
        self.assertEqual(ReadingStudyTaskAttempt.query.count(), 0)
        self.client = self.app.test_client()
        self.assertEqual(self.task_submit().status_code, 200)

    def test_invalid_task_context_never_falls_back_to_anonymous_mode(self):
        for value in ("", "bad", "0", True, "999999"):
            response = self.client.post(
                "/api/reading-study/attempts",
                json={
                    "task_id": value,
                    "passage_id": PASSAGE_ID,
                    "sentence_id": "A-01",
                    "marks": PERFECT_A01,
                },
            )
            self.assertIn(response.status_code, (400, 404))
            self.assertNotIn("saved", response.json)
        self.assertEqual(ReadingStudyTaskAttempt.query.count(), 0)

    def test_wrong_article_sentence_or_query_body_identity_fails(self):
        query = {"task_id": self.task_id, "token": "test-task-token"}
        self.assertEqual(
            self.client.get("/reading/study/wrong_test", query_string=query).status_code, 403
        )
        self.assertEqual(
            self.client.get("/api/reading-study/passage/wrong", query_string=query).status_code, 403
        )
        self.assertEqual(self.task_submit("unknown-sentence").status_code, 400)
        response = self.client.post(
            "/api/reading-study/attempts?task_id=999",
            json={**query, "passage_id": PASSAGE_ID, "sentence_id": "A-01", "marks": PERFECT_A01},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.task_submit(headers={"Origin": "https://foreign.invalid"}).status_code, 403
        )

    def test_future_expired_and_completed_are_read_only(self):
        for day in (NOW.date() + timedelta(days=1), NOW.date() - timedelta(days=1)):
            task = self.make_task(day=day)
            self.assertEqual(self.task_submit(task=task.id).status_code, 409)
            self.assertEqual(self.task_get(task.id).status_code, 200)
        self.task_submit()
        self.task_submit("A-02", marks=[{"label": "subject", "start": 0, "end": 0}])
        self.assertEqual(self.task_submit().status_code, 409)
        self.assertEqual(self.task_get().status_code, 200)

    def test_grace_window_closes_at_three(self):
        task = self.make_task(day=NOW.date() - timedelta(days=1))
        with patch(
            "services.task_date_gate._local_now", return_value=NOW.replace(hour=2, minute=59)
        ):
            self.assertEqual(self.task_submit(task=task.id).status_code, 200)
        with patch(
            "services.task_date_gate._local_now", return_value=NOW.replace(hour=3, minute=0)
        ):
            self.assertEqual(self.task_submit("A-02", task=task.id).status_code, 409)

    def test_cancelled_and_deleted_links_reject(self):
        task = db.session.get(Task, self.task_id)
        task.cancelled_at = datetime.now()
        db.session.commit()
        self.assertEqual(self.task_get().status_code, 404)
        task.cancelled_at = None
        task.plan_item.is_deleted = True
        db.session.commit()
        self.assertEqual(self.task_get().status_code, 404)

    def test_expressions_use_token_student_and_never_cross_identity(self):
        body = {
            "task_id": self.task_id,
            "token": "test-task-token",
            "passage_id": PASSAGE_ID,
            "text": "on the mat",
            "sentence_id": "A-01",
            "meaning_zh": "垫子上",
        }
        self.assertEqual(
            self.client.post("/api/reading-study/expressions", json=body).status_code, 200
        )
        self.assertEqual(StudentSavedExpression.query.one().student_id, self.sid)
        response = self.client.get(
            "/api/reading-study/expressions",
            query_string={k: body[k] for k in ("task_id", "token", "passage_id")},
        )
        self.assertEqual(len(response.json["items"]), 1)
        self._as_student("Other Student")
        self.assertEqual(
            self.client.delete("/api/reading-study/expressions", json=body).status_code, 403
        )
        self._as_student()
        self.assertEqual(
            self.client.delete("/api/reading-study/expressions", json=body).status_code, 200
        )
        self.assertEqual(StudentSavedExpression.query.count(), 0)

    def test_completed_task_can_save_expressions_but_bad_body_cannot_write(self):
        query = {"task_id": self.task_id, "token": "test-task-token"}
        for method in (self.client.post, self.client.delete):
            response = method("/api/reading-study/expressions", query_string=query, json=["bad"])
            self.assertEqual(response.status_code, 400)
        self.assertEqual(StudentSavedExpression.query.count(), 0)
        self.task_submit()
        self.task_submit("A-02", marks=[{"label": "subject", "start": 0, "end": 0}])
        response = self.client.post(
            "/api/reading-study/expressions",
            json={
                **query,
                "passage_id": PASSAGE_ID,
                "text": "the mat",
                "sentence_id": "A-01",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(StudentSavedExpression.query.one().student_id, self.sid)
        self.assertEqual(ReadingStudyTaskAttempt.query.count(), 2)

    def test_teacher_task_review_is_scoped_and_uses_frozen_content(self):
        self.task_submit()
        self._login(self.teacher)
        response = self.client.get(f"/api/reading-study/review/students/{self.sid}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["tasks"][0]["id"], self.task_id)
        response = self.client.get(
            f"/api/reading-study/review/students/{self.sid}/tasks/{self.task_id}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["task"]["submitted_count"], 1)
        self.assertNotIn("test-task-token", response.get_data(as_text=True))
        self._login(self.outsider)
        self.assertEqual(
            self.client.get(
                f"/api/reading-study/review/students/{self.sid}/tasks/{self.task_id}"
            ).status_code,
            403,
        )

    def test_teacher_can_find_unstarted_assigned_student(self):
        self._login(self.teacher)
        response = self.client.get("/api/reading-study/review/students")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.json["students"]], [self.sid])
        self.assertEqual(response.json["students"][0]["sentence_count"], 0)
        self._login(self.outsider)
        self.assertEqual(self.client.get("/api/reading-study/review/students").json["students"], [])

    def test_unlinked_author_can_review_only_own_task_without_global_history_or_saved_words(self):
        task = db.session.get(Task, self.task_id)
        task.created_by = self.outsider.id
        self.outsider.role = "assistant"
        self.student.primary_teacher_id = self.outsider.id
        TeacherStudentLink.query.filter_by(student_id=self.sid).delete()
        db.session.add(
            StudentSavedExpression(
                student_id=self.sid,
                text="PRIVATE_SAVED_WORD",
                normalized_text="private_saved_word",
                passage_id=PASSAGE_ID,
                sentence_id="A-01",
            )
        )
        db.session.commit()
        other_task = self.make_task(token="another-task")
        other_task.created_by = self.admin.id
        db.session.commit()
        self.task_submit()
        self._login(self.outsider)
        directory = self.client.get("/api/reading-study/review/students")
        self.assertEqual([row["id"] for row in directory.json["students"]], [self.sid])
        self.assertEqual(directory.json["students"][0]["sentence_count"], 0)
        base = f"/api/reading-study/review/students/{self.sid}"
        summary = self.client.get(base)
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json["passages"], [])
        self.assertEqual([row["id"] for row in summary.json["tasks"]], [self.task_id])
        detail = self.client.get(base + f"/tasks/{self.task_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json["task"]["submitted_count"], 1)
        self.assertEqual(detail.json["saved"], [])
        self.assertNotIn("PRIVATE_SAVED_WORD", detail.get_data(as_text=True))
        self.assertEqual(self.client.get(base + f"/tasks/{other_task.id}").status_code, 403)
        self.assertEqual(self.client.get(base + f"/passages/{PASSAGE_ID}").status_code, 403)
        wrong_student = f"/api/reading-study/review/students/{self.other.id}/tasks/{self.task_id}"
        self.assertEqual(self.client.get(wrong_student).status_code, 404)
        self._login(self.teacher)
        self.assertEqual(self.client.get("/api/reading-study/review/students").json["students"], [])
        self.assertEqual(self.client.get(base).status_code, 403)
        self.assertEqual(self.client.get(base + f"/tasks/{self.task_id}").status_code, 403)
        self._login(self.admin)
        detail = self.client.get(base + f"/tasks/{self.task_id}")
        self.assertEqual(detail.json["saved"][0]["text"], "PRIVATE_SAVED_WORD")

    def test_global_failure_rolls_back_task_attempt_and_progress(self):
        with patch("api.reading_study_practice._record_attempt", side_effect=RuntimeError("fault")):
            with self.assertRaises(RuntimeError):
                self.task_submit()
        self.assertEqual(ReadingStudyTaskAttempt.query.count(), 0)
        self.assertEqual(db.session.get(Task, self.task_id).status, "pending")

    def test_parallel_distinct_submissions_settle_once_without_lost_progress(self):
        task_id = self.task_id
        barrier = Barrier(2)

        def run(sid):
            with self.app.test_client() as client:
                barrier.wait(timeout=10)
                response = client.post(
                    "/api/reading-study/attempts",
                    json={
                        "task_id": task_id,
                        "token": "test-task-token",
                        "passage_id": PASSAGE_ID,
                        "sentence_id": sid,
                        "marks": [{"label": "subject", "start": 0, "end": 0}],
                    },
                )
                return response.status_code

        db.session.remove()
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(run, ("A-01", "A-02"))), [200, 200])
        self.assertEqual(ReadingStudyTaskAttempt.query.count(), 2)
        self.assertEqual(db.session.get(Task, task_id).status, "done")
        self.assertEqual(db.session.get(Task, task_id).completion_rate, 100)


class TaskMigrationTest(unittest.TestCase):
    def test_sql_matches_model_and_repeat_does_not_alter_existing_rows(self):
        import tempfile

        table = ReadingStudyTaskAttempt.__table__
        expected = [
            str(CreateTable(table).compile(dialect=sqlite.dialect()))
            .strip()
            .replace("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ", 1)
        ]
        expected += [
            str(CreateIndex(index).compile(dialect=sqlite.dialect()))
            .strip()
            .replace("CREATE INDEX ", "CREATE INDEX IF NOT EXISTS ", 1)
            for index in sorted(table.indexes, key=lambda i: i.name)
        ]
        self.assertEqual(migration.STATEMENTS, expected)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "db.sqlite"
            self.assertEqual(migration.create_table(path, dry_run=True), expected)
            self.assertFalse(path.exists())
            with self.assertRaises(ValueError):
                migration.create_table(path)
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute("CREATE TABLE sentinel (value INTEGER)")
                conn.execute("INSERT INTO sentinel VALUES (7)")
            migration.create_table(path)
            migration.create_table(path)
            with closing(sqlite3.connect(path)) as conn:
                self.assertEqual(conn.execute("SELECT value FROM sentinel").fetchall(), [(7,)])
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")


if __name__ == "__main__":
    unittest.main()
