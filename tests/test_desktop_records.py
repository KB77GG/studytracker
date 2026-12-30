"""Desktop assignment scores, using only two synthetic in-memory tables."""

import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask, request
from sqlalchemy import event

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models import VocabularyLearningFlow as Flow  # noqa: E402
from models import VocabularyTaskSettlement as Settlement  # noqa: E402
from models import db  # noqa: E402
from services import desktop_words as words  # noqa: E402


class DesktopWordScoreTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            PRACTICE_VOCABULARY_WEB_ENABLED=True, SQLALCHEMY_DATABASE_URI="sqlite://"
        )
        db.init_app(self.app)
        context = self.app.test_request_context("/api/practice/tasks")
        context.push()
        self.addCleanup(context.pop)
        request.desktop_admitted = True
        db.metadata.create_all(db.engine, tables=[Flow.__table__, Settlement.__table__])
        self.task = SimpleNamespace(
            id=11,
            student_name="合成",
            status="done",
            dictation_book_id=73,
            vocabulary_goal="reading",
            grading_mode="dictation",
            reading_test_id=None,
            listening_exercise_id=None,
            listening_resource_type=None,
            listening_access_token=None,
            reading_access_token=None,
            reading_passage_number=None,
            listening_training_mode=None,
            note="答对 99 / 99",
        )
        self.profile = SimpleNamespace(full_name="合成", user_id=41)
        self.gate = SimpleNamespace(completed=True)
        for module, method, value in (
            (words.practice_access, "account_profile", self.profile),
            (words, "task_date_access", self.gate),
            (words, "_assigned_words", [SimpleNamespace(id=5)]),
            (words.desktop_paper, "eligible", True),
        ):
            mock = patch.object(module, method, return_value=value)
            self.addCleanup(mock.stop)
            mock.start()
        self.result = dict(
            ok=True,
            server_scored=True,
            vocabulary_goal="reading",
            queue_token="fixture",
            correct_count=5,
            total_count=7,
            total_word_count=1,
            retry_count=3,
            weak_word_ids=[5],
        )
        self.statements = []
        event.listen(
            db.engine,
            "before_cursor_execute",
            lambda conn, cursor, sql, *args: self.statements.append(sql),
        )

    def seed(self, *, student=41, task=11, queue="fixture", status="completed", raw=None):
        now = datetime(2026, 12, 26)
        db.session.add(
            Flow(
                student_id=student,
                task_id=task,
                book_id=73,
                vocabulary_goal="reading",
                group_size=1,
                total_group_count=1,
                total_word_count=1,
                groups_json='[{"word_ids":[5]}]',
                queue_token="fixture",
                status=status,
                started_at=now,
            )
        )
        db.session.add(
            Settlement(
                student_id=student,
                task_id=task,
                queue_token=queue,
                result_json=raw if raw is not None else json.dumps(self.result),
                settled_at=now,
            )
        )
        db.session.flush()

    def check(self, expected, queries=2):
        self.statements.clear()
        self.assertEqual(words.summary(self.task), expected)
        self.assertEqual(len(self.statements), queries)
        self.assertTrue(all(sql.startswith("SELECT") for sql in self.statements))

    def test_same_flow_only_returns_two_first_pass_numbers_with_no_additional_query(self):
        self.seed(student=54)
        self.seed(task=12)
        self.seed()
        self.assertIsInstance(words.check_task(self.task, self.profile), Flow)
        for n in (0, 5, 7):
            self.replace(dict(correct_count=n))
            self.check(dict(desktop_words=True, desktop_word_score=dict(correct=n, total=7)))
        request.desktop_admitted = False
        self.check(dict(desktop_words=True))
        self.app.config["PRACTICE_VOCABULARY_WEB_ENABLED"] = False
        self.check({}, 0)

    def test_other_student_task_and_queue_do_not_open(self):
        self.seed(student=42)
        self.seed(task=12)
        self.check({})
        self.seed(queue="older")
        self.check({})
        with self.assertRaises(words.Refuse):
            words.check_task(self.task, self.profile)

    def test_missing_permission_and_incomplete_work_do_not_gain_a_score(self):
        self.seed()
        self.gate.completed = False
        self.task.status = "pending"
        self.check(dict(desktop_words=True), 1)
        self.task.student_name = "其他"
        self.check({}, 0)
        self.task.student_name = "合成"
        words.desktop_paper.eligible.return_value = False
        self.check({}, 0)

    def replace(self, value):
        row = Settlement.query.filter_by(student_id=41, task_id=11).one()
        row.result_json = value if isinstance(value, str) else json.dumps(self.result | value)
        db.session.flush()

    def test_invalid_settlements_keep_the_receipt_without_guessing_from_notes(self):
        self.seed()
        for value in [
            "{",
            "[]",
            "{}",
            "[" * 2000,
            dict(server_scored=1),
            dict(ok=False),
            dict(queue_token="older"),
            dict(vocabulary_goal="writing"),
            dict(correct_count=None),
            dict(correct_count=True),
            dict(correct_count="1"),
            dict(correct_count=2.5),
            dict(correct_count=-1),
            dict(correct_count=8),
            dict(total_count=2**53),
            dict(correct_count=0, total_count=False),
            dict(correct_count=0, total_count=0),
        ]:
            with self.subTest(value=value):
                self.replace(value)
                self.check(dict(desktop_words=True))


if __name__ == "__main__":
    unittest.main()
