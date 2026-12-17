"""The desk's recent list reads each attempt's task from its own join, not per row."""

import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from flask import Flask
from sqlalchemy import event

from api.study_desk import desk
from models import PracticeSubmissionAttempt, StudentProfile, Task, User, db


class StudyDeskRecentTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            PRACTICE_DESK_ENABLED=True,
            TESTING=True,
        )
        db.init_app(self.app)
        self.app.register_blueprint(desk)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        # (profile id, name) pairs: the session is emptied before each request.
        self.owner, owner_user = self.student("desk-owner", "桌面合成学生")
        self.other, _ = self.student("desk-other", "桌面合成同学")
        self.app.config["PRACTICE_DESK_USER_IDS"] = str(owner_user)
        identity = patch(
            "services.practice_access.account_profile",
            side_effect=lambda: db.session.get(StudentProfile, self.owner[0]),
        )
        identity.start()
        self.addCleanup(identity.stop)
        self.now = datetime.utcnow()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()

    @staticmethod
    def student(username, name):
        user = User(username=username, password_hash="x", role="student")
        db.session.add(user)
        db.session.flush()
        profile = StudentProfile(full_name=name, user_id=user.id)
        db.session.add(profile)
        db.session.flush()
        return (profile.id, name), user.id

    def attempt(
        self, minutes, kind, test_id, *, owner=None, resource=None, scope=None, cancelled=False
    ):
        owner_id, name = owner or self.owner
        task = Task(
            date="2026-12-17",
            student_name=name,
            category="听力" if kind == "listening" else "阅读",
            practice_student_id=owner_id,
            listening_resource_type=resource,
            cancelled_at=self.now if cancelled else None,
        )
        db.session.add(task)
        db.session.flush()
        row = PracticeSubmissionAttempt(
            task_id=task.id,
            student_name=name,
            kind=kind,
            test_id=test_id,
            scope_number=scope,
            results_json="[]",
            submitted_at=self.now - timedelta(minutes=minutes),
        )
        db.session.add(row)
        db.session.flush()
        return row.id

    def recent(self):
        db.session.commit()
        db.session.expunge_all()  # every task must come from the request's own queries
        statements = []

        def record(conn, cursor, statement, *args):
            statements.append(statement)

        event.listen(db.engine, "before_cursor_execute", record)
        try:
            response = self.app.test_client().get("/api/practice/recent")
        finally:
            event.remove(db.engine, "before_cursor_execute", record)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response.get_json()["records"], statements

    def test_records_keep_their_review_urls_in_a_fixed_number_of_queries(self):
        jijing = self.attempt(1, "listening", "jijing_part_1", resource="jijing")
        section = self.attempt(2, "listening", "cam_18_test_1", scope=2)
        reading = self.attempt(3, "reading", "reading_jijing_10_test_78", scope=1)
        self.attempt(4, "listening", "jijing_part_2", owner=self.other, resource="jijing")
        self.attempt(5, "listening", "jijing_part_3", resource="jijing", cancelled=True)
        records, statements = self.recent()

        self.assertEqual([row["id"] for row in records], [jijing, section, reading])
        self.assertEqual(
            [row["url"] for row in records],
            [
                # W4.3-6: a jijing attempt opens on its own, read-only, like the papers.
                f"/listening/jijing/jijing_part_1?history_attempt={jijing}",
                f"/listening/test/cam_18_test_1?history_attempt={section}&section=2",
                f"/reading/jijing/reading_jijing_10_test_78?history_attempt={reading}&passage=1",
            ],
        )
        baseline = len(statements)

        for minutes in range(10, 40):
            self.attempt(minutes, "listening", f"jijing_extra_{minutes}", resource="jijing")
        records, statements = self.recent()
        self.assertEqual(len(records), 33)
        self.assertEqual(len(statements), baseline, "queries grew with the number of records")


if __name__ == "__main__":
    unittest.main()
