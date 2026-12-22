"""No mutation or paper credentials on the desktop home page. Private runner only."""

import json
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import event

from tests.test_practice_channel_isolation_app import (
    DESK_READS,
    DESKTOP_ENTRY,
    DESKTOP_MARKERS,
    _DesktopCase,
)


class DesktopReadOnlyTest(_DesktopCase):
    def setUp(self):
        super().setUp()
        from models import (
            ListeningSegmentResult,
            MockExam,
            MockExamSession,
            PracticeSubmissionAttempt,
            StudentProfile,
            Task,
            db,
        )
        from services.task_date_gate import beijing_today

        with self.app.app_context():
            owner = StudentProfile.query.filter_by(user_id=self.ids["both"]).one()
            other = StudentProfile.query.filter_by(user_id=self.ids["plain"]).one()

            def task(profile, **fields):
                item = Task(
                    student_name=profile.full_name,
                    practice_student_id=profile.id,
                    category="练习",
                    detail="合成练习",
                    date=beijing_today().isoformat(),
                    created_by=self.ids["teacher"],
                    status="pending",
                    **fields,
                )
                db.session.add(item)
                db.session.flush()
                self.task_ids.append(item.id)
                return item.id

            self.reading = task(
                owner, reading_test_id="ielts10_test1_reading", reading_passage_number=1
            )
            self.listening = task(
                owner,
                listening_exercise_id="ielts10_test1",
                listening_resource_type="cambridge_test",
            )
            self.existing = task(
                owner,
                listening_exercise_id="synthetic",
                listening_resource_type="intensive",
                listening_access_token=uuid4().hex,
            )
            task(other, reading_test_id="ielts10_test1_reading")
            db.session.add(
                ListeningSegmentResult(
                    task_id=self.existing,
                    student_name=owner.full_name,
                    segment_index=1,
                    is_completed=True,
                    correct_words=3,
                    total_words=4,
                )
            )
            db.session.add(
                PracticeSubmissionAttempt(
                    task_id=self.reading,
                    student_name=owner.full_name,
                    kind="reading",
                    test_id="ielts10_test1_reading",
                    test_title="合成历史",
                    total_count=2,
                    correct_count=1,
                    results_json="[]",
                )
            )
            exam = MockExam(
                name="合成模考",
                listening_test_id="ielts10_test1",
                reading_test_id="ielts10_test1_reading",
                pincode=uuid4().hex[:6],
            )
            active = MockExam(
                name="合成进行中",
                listening_test_id="ielts10_test1",
                reading_test_id="ielts10_test1_reading",
                pincode=uuid4().hex[:6],
            )
            db.session.add_all([exam, active])
            db.session.flush()
            self.exams = [exam.id, active.id]

            def exam_session(profile, status):
                row = MockExamSession(
                    exam_id=exam.id if status == "submitted" else active.id,
                    student_name=profile.full_name,
                    student_profile_id=profile.id,
                    access_token=uuid4().hex,
                    status=status,
                )
                db.session.add(row)
                db.session.flush()
                return row.id

            self.submitted = exam_session(owner, "submitted")
            self.running = exam_session(owner, "in_progress")
            exam_session(other, "submitted")
            db.session.commit()
            self.engine = db.engine
        self.addCleanup(self.remove_fixtures)

    def remove_fixtures(self):
        from models import (
            ListeningSegmentResult,
            MockExam,
            MockExamReview,
            MockExamSession,
            PracticeSubmissionAttempt,
            db,
        )

        with self.app.app_context():
            MockExamReview.query.filter_by(session_id=self.submitted).delete()
            MockExamSession.query.filter(MockExamSession.exam_id.in_(self.exams)).delete()
            MockExam.query.filter(MockExam.id.in_(self.exams)).delete()
            PracticeSubmissionAttempt.query.filter_by(task_id=self.reading).delete()
            ListeningSegmentResult.query.filter_by(task_id=self.existing).delete()
            db.session.commit()

    def state(self):
        from models import MockExamReview, Task, db

        with self.app.app_context():
            return (
                bool(db.session.get(Task, self.reading).reading_access_token),
                bool(db.session.get(Task, self.listening).listening_access_token),
                MockExamReview.query.filter_by(session_id=self.submitted).count(),
            )

    def snapshot(self, client):
        self.read(client, DESKTOP_ENTRY)
        data = {path.split("/")[-1]: self.read(client, path).json for path in DESK_READS}
        tasks = {item["id"]: item for group in data["tasks"]["groups"].values() for item in group}
        self.assertEqual(set(tasks), {self.reading, self.listening, self.existing})
        self.assertIn("Passage 1", tasks[self.reading]["title"])
        self.assertEqual(tasks[self.listening]["source_label"], "剑雅听力")
        self.assertEqual(data["recent"]["records"][0]["task"], self.reading)
        self.assertEqual(
            {row["kind"] for row in data["history"]["records"]}, {"reading", "intensive"}
        )
        sessions = {row["id"]: row for row in data["mock-exams"]["sessions"]}
        self.assertEqual(set(sessions), {self.running, self.submitted})
        self.assertEqual(sessions[self.running]["status"], "in_progress")
        self.assertEqual(sessions[self.submitted]["status_label"], "已交卷")
        serialized = json.dumps(data)
        for key in (
            "token",
            '"url"',
            "continue_url",
            "detail_url",
            "/practice/",
            "/reading/",
            "/listening/",
            "/exam/",
        ):
            self.assertFalse(key in serialized, key)
        return data

    def test_home_does_not_issue_credentials_or_create_review_drafts(self):
        client = self.signed_in("both")
        statements = []

        def observe(conn, cursor, statement, *args):
            statements.append(statement.lstrip().split()[0].upper())

        with patch.dict(self.app.config, self.config("desktop_keys")):
            self.assertEqual(self.state(), (False, False, 0))
            event.listen(self.engine, "before_cursor_execute", observe)
            try:
                initial = self.snapshot(client)
                self.assertIsNone(
                    next(
                        row
                        for row in initial["mock-exams"]["sessions"]
                        if row["id"] == self.submitted
                    )["review_status"]
                )
                self.assertEqual(self.snapshot(client), initial)
            finally:
                event.remove(self.engine, "before_cursor_execute", observe)
            self.assertIn("SELECT", statements)
            self.assertFalse(set(statements) & {"INSERT", "UPDATE", "DELETE", "REPLACE"})
            self.assertEqual(self.state(), (False, False, 0))
            # Same account, ordinary host. Keep lazy token creation and review workflow.
            web = self.signed_in("both", base="http://localhost")
            for markers in ({}, DESKTOP_MARKERS):
                groups = web.get("/api/practice/tasks", headers=markers).json["groups"]
                urls = {row["id"]: row["url"] for group in groups.values() for row in group}
                for task_id in (self.reading, self.listening, self.existing):
                    self.assertTrue("token=" in urls[task_id])
                rows = web.get("/api/practice/mock-exams", headers=markers).json["sessions"]
                exams = {row["id"]: row for row in rows}
                self.assertTrue(exams[self.running]["continue_url"])
                self.assertTrue(exams[self.submitted]["detail_url"])
                self.assertEqual(self.state(), (True, True, 1))
            self.snapshot(client)
            self.assertEqual(self.state(), (True, True, 1))
