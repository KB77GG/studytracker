"""Shared synthetic fixture for progress and daily-desk tests (no production data)."""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from flask import Flask
from flask_login import LoginManager

from api.task_planner import task_planner_bp
from models import (
    DictationBook,
    DictationWord,
    StudentProfile,
    TeacherStudentLink,
    User,
    db,
)
from services import task_planner_resources as resources
from services.task_date_gate import SHANGHAI

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=SHANGHAI)


class ProgressFixture(unittest.TestCase):
    """Synthetic staff, students, vocabulary books and Cambridge 18 reading files."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name in ("reading_tests", "reading_jijing", "listening_tests", "listening"):
            (self.root / "static" / name).mkdir(parents=True)
        self.app = Flask(__name__)
        self.app.config.update(
            TESTING=True, SECRET_KEY="synthetic-batch", SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SQLALCHEMY_DATABASE_URI=f"sqlite:///{self.tmp.name}/test.db", TASK_PLANNER_ROOT=str(self.root),
        )
        db.init_app(self.app)
        login = LoginManager(self.app)
        login.user_loader(lambda user_id: db.session.get(User, int(user_id)))
        self.app.register_blueprint(task_planner_bp)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        users = [User(username=f"synthetic-{i}", password_hash="test", role=role)
                 for i, role in enumerate(("assistant", "student", "student", "student"))]
        db.session.add_all(users)
        db.session.flush()
        self.staff_id = users[0].id
        self.student_user_id = users[1].id
        users[3].is_active = False
        self.alpha = StudentProfile(full_name="合成学生甲", user_id=users[1].id)
        self.beta = StudentProfile(full_name="合成学生乙", user_id=users[2].id, primary_teacher_id=self.staff_id)
        self.gone = StudentProfile(full_name="停用学生", user_id=users[3].id)
        self.book = DictationBook(title="四级词汇 Day3", created_by=self.staff_id, word_count=40, is_active=True)
        self.next_book = DictationBook(title="四级词汇 Day4", created_by=self.staff_id, word_count=20, is_active=True)
        self.other_book = DictationBook(title="雅思词汇 List1", created_by=self.staff_id, word_count=20, is_active=True)
        db.session.add_all([self.alpha, self.beta, self.gone, self.book, self.next_book, self.other_book])
        db.session.flush()
        db.session.add(TeacherStudentLink(teacher_id=self.staff_id, student_id=self.alpha.id))
        for book, total in ((self.book, 40), (self.next_book, 20), (self.other_book, 20)):
            db.session.add_all([DictationWord(book_id=book.id, sequence=i, word=f"w{book.id}-{i}",
                                              translation=f"释义{i}") for i in range(1, total + 1)])
        db.session.commit()
        for test, passages in ((1, (1, 2)), (2, (1, 2, 3)), (3, (1, 2, 3))):
            self.write_reading(f"ielts18_test{test}_reading", f"Cambridge IELTS 18 Test {test} Reading", passages)
        resources._cached_groups.cache_clear()
        self.network = patch("requests.sessions.Session.request",
                             side_effect=AssertionError("External network forbidden"))
        self.network.start()
        self.client = self.app.test_client()

    def tearDown(self):
        self.network.stop()
        db.session.remove()
        db.engine.dispose()
        self.context.pop()
        self.tmp.cleanup()

    def write_reading(self, test_id, title, passages):
        payload = {"id": test_id, "title": title, "passages": [{
            "passage": number,
            "content": {"paragraphs": [{"text": "The tree is green and grows beside a lake."}]},
            "groups": [{"group_id": f"g{number}", "type": 1, "desc": "TRUE FALSE NOT GIVEN", "questions": [{
                "id": f"q{number}", "number": number, "title": "The tree is green.", "answer": "TRUE",
                "options": [{"key": key, "text": key} for key in ("TRUE", "FALSE", "NOT GIVEN")]}]}],
        } for number in passages]}
        path = self.root / "static/reading_tests" / f"{test_id}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")

    def assign(self, profile, kind, selection, day, key):
        prepared = resources.prepare_resource(kind, selection)
        task = resources.create_resource_task(profile, prepared, self.staff_id, day, 20, "", key)
        db.session.commit()
        return task

    def reading(self, test, passage):
        return {"test_id": f"ielts18_test{test}_reading", "passage_number": passage}

    def words(self, book, start, end):
        return {"book_id": book.id, "word_start": start, "word_end": end, "vocabulary_goal": "reading",
                "dictation_mode": "audio_to_en", "dictation_order": "sequence"}
