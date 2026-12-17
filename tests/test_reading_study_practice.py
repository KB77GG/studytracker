"""Tests for Reading Study 精读模式 (api/reading_study_practice.py).

Run standalone:
    .venv/bin/python -m unittest tests.test_reading_study_practice -v
"""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for _path in (str(ROOT), str(ROOT / "scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import create_reading_study_attempt_table  # noqa: E402
from flask import Flask, g  # noqa: E402
from flask_login import LoginManager  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlalchemy.dialects import sqlite  # noqa: E402
from sqlalchemy.schema import CreateIndex, CreateTable  # noqa: E402

from api.reading_study import reading_study_bp  # noqa: E402
from api.reading_study_practice import (  # noqa: E402
    _passage_summaries,
    _record_attempt,
    reading_study_practice_bp,
)
from models import (  # noqa: E402
    ReadingPassageAnalysis,
    ReadingStudySentenceAttempt,
    StudentProfile,
    StudentSavedExpression,
    TeacherStudentLink,
    User,
    db,
)

PASSAGE_ID = "mini_test_p1"
TEST_ID = "mini_test_reading"
PAYLOAD = {
    "passage_id": PASSAGE_ID,
    "sentences": [
        {
            "id": "A-01",
            "paragraph_label": "A",
            "sentence": "The cat sat on the mat.",
            "translation": "猫坐在垫子上。",
            "structure": [
                {"text": "The cat", "role": "subject", "concept": "subject", "level": 1},
                {"text": "sat", "role": "verb_phrase", "concept": "verb_phrase", "level": 1},
                {
                    "text": "on the mat",
                    "role": "prepositional_phrase",
                    "concept": "prepositional_phrase",
                    "level": 1,
                },
            ],
        },
        {
            "id": "A-02",
            "paragraph_label": "A",
            "sentence": "The dog ran.",
            "translation": "狗跑了。",
            "structure": [
                {"text": "The dog", "role": "subject", "concept": "subject", "level": 1},
                {"text": "ran", "role": "verb_phrase", "concept": "verb_phrase", "level": 1},
            ],
        },
    ],
}
PERFECT_A01 = [
    {"label": "subject", "start": 0, "end": 1},
    {"label": "predicate", "start": 2, "end": 2},
    {"label": "modifier", "start": 3, "end": 5},
]


class _Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        app = Flask(__name__, template_folder=str(ROOT / "templates"))
        app.config.update(
            TESTING=True,
            SECRET_KEY="test-secret",
            SQLALCHEMY_DATABASE_URI=f"sqlite:///{Path(self._tmp.name) / 'api.db'}",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
        )
        db.init_app(app)
        login_manager = LoginManager()
        login_manager.init_app(app)

        @login_manager.user_loader
        def load_user(user_id):
            return db.session.get(User, int(user_id))

        app.register_blueprint(reading_study_bp)
        app.register_blueprint(reading_study_practice_bp)
        self.app = app
        self.ctx = app.app_context()
        self.ctx.push()
        self.addCleanup(self.ctx.pop)
        self.addCleanup(db.engine.dispose)
        self.addCleanup(db.session.remove)
        db.create_all()
        self._seed()
        self.client = app.test_client()

    def _seed(self):
        self.student = StudentProfile(full_name="Mini Student")
        self.other = StudentProfile(full_name="Other Student")
        self.teacher = User(username="t1", password_hash="x", role=User.ROLE_TEACHER)
        self.outsider = User(username="t2", password_hash="x", role=User.ROLE_TEACHER)
        self.admin = User(username="a1", password_hash="x", role=User.ROLE_ADMIN)
        self.student_user = User(username="s1", password_hash="x", role=User.ROLE_STUDENT)
        db.session.add_all(
            [self.student, self.other, self.teacher, self.outsider, self.admin, self.student_user]
        )
        db.session.add(
            ReadingPassageAnalysis(
                passage_id=PASSAGE_ID,
                test_id=TEST_ID,
                source_kind="reading_test",
                passage_title="Mini Passage",
                difficulty="simple",
                content_hash="deadbeef",
                sentence_count=2,
                status="ready",
                payload_json=json.dumps(PAYLOAD, ensure_ascii=False),
            )
        )
        db.session.commit()
        db.session.add(TeacherStudentLink(teacher_id=self.teacher.id, student_id=self.student.id))
        db.session.commit()

    def _as_student(self, name="Mini Student"):
        with self.client.session_transaction() as sess:
            sess["practice_student_name"] = name

    def _as_linked_student(self):
        self.student.user_id = self.student_user.id
        db.session.commit()
        self._login(self.student_user)

    def _login(self, user):
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(user.id)
            sess["_fresh"] = True
        # The pushed test app context is reused by requests, so Flask-Login's
        # per-request user cache on ``g`` would otherwise keep the old identity.
        g.pop("_login_user", None)

    def _submit(self, sentence_id="A-01", marks=None, action="submit", **kwargs):
        body = {"passage_id": PASSAGE_ID, "sentence_id": sentence_id, "action": action}
        body["marks"] = PERFECT_A01 if marks is None else marks
        return self.client.post("/api/reading-study/attempts", json=body, **kwargs)


class StudentAttemptTest(_Base):
    def test_name_alone_does_not_record_attempts(self):
        with self.client.session_transaction() as sess:
            sess["practice_student_name"] = self.student.full_name
        self.assertFalse(self._submit().get_json()["saved"])
        self.assertEqual(ReadingStudySentenceAttempt.query.count(), 0)

    def test_anonymous_submit_scores_without_saving(self):
        resp = self._submit()
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertFalse(data["saved"])
        self.assertEqual(data["result"]["summary"]["score"], 100)
        self.assertEqual(ReadingStudySentenceAttempt.query.count(), 0)

    def test_student_submit_keeps_first_attempt_and_tracks_latest(self):
        self._as_linked_student()
        first = self._submit(marks=[{"label": "subject", "start": 0, "end": 1}]).get_json()
        self.assertTrue(first["saved"])
        self.assertEqual(first["attempt"]["first_score"], 33)
        second = self._submit().get_json()
        self.assertEqual(second["attempt"]["attempt_count"], 2)
        self.assertEqual(second["attempt"]["first_score"], 33)
        self.assertEqual(second["attempt"]["score"], 100)
        self.assertEqual(second["attempt"]["first_result"], first["result"])
        row = ReadingStudySentenceAttempt.query.one()
        self.assertEqual(row.student_id, self.student.id)
        self.assertEqual(row.test_id, TEST_ID)
        self.assertEqual(json.loads(row.first_result_json)["summary"]["score"], 33)

        listed = self.client.get(f"/api/reading-study/attempts?passage_id={PASSAGE_ID}").get_json()
        self.assertEqual(listed["student"]["name"], "Mini Student")
        self.assertEqual(len(listed["attempts"]), 1)
        self.assertEqual(listed["attempts"][0]["result"]["summary"]["score"], 100)
        self.assertEqual(listed["attempts"][0]["first_result"], first["result"])

    def test_skip_after_submit_preserves_result_and_independence(self):
        self._as_linked_student()
        first = self._submit().get_json()["attempt"]
        skipped = self._submit(action="skip").get_json()["attempt"]
        for field in ("first_result", "result", "score", "first_score", "attempt_count", "status"):
            self.assertEqual(skipped[field], first[field])
        self.assertFalse(skipped["skipped_before_submit"])

    def test_skip_then_submit_is_flagged(self):
        self._as_linked_student()
        skipped = self._submit(action="skip").get_json()
        self.assertIsNone(skipped["result"])
        self.assertEqual(skipped["attempt"]["status"], "skipped")
        submitted = self._submit().get_json()
        self.assertEqual(submitted["attempt"]["status"], "submitted")
        self.assertTrue(submitted["attempt"]["skipped_before_submit"])

    def _concurrent_requests(self, actions):
        self.student.user_id = self.student_user.id
        db.session.commit()
        student_user_id = self.student_user.id
        barrier = Barrier(len(actions), timeout=10)

        def synchronized_record(*args, **kwargs):
            barrier.wait()
            return _record_attempt(*args, **kwargs)

        def send(action):
            payload = (
                action if isinstance(action, dict) else {"action": action, "marks": PERFECT_A01}
            )
            with self.app.test_client() as client:
                with client.session_transaction() as sess:
                    sess["_user_id"] = str(student_user_id)
                    sess["_fresh"] = True
                response = client.post(
                    "/api/reading-study/attempts",
                    json={
                        "passage_id": PASSAGE_ID,
                        "sentence_id": "A-01",
                        **payload,
                    },
                )
                self.assertEqual(response.status_code, 200)
                return response.get_json()["attempt"]

        with patch("api.reading_study_practice._record_attempt", synchronized_record):
            with ThreadPoolExecutor(max_workers=len(actions)) as pool:
                responses = list(pool.map(send, actions))
        db.session.expire_all()
        return responses

    def test_concurrent_insert_and_redo_keep_first_and_every_increment(self):
        # Six simultaneous requests match production's single worker / six threads.
        first_wave = self._concurrent_requests(
            [{"action": "submit", "marks": PERFECT_A01[:count]} for count in (1, 2, 3, 1, 2, 3)]
        )
        self.assertEqual(sorted(row["attempt_count"] for row in first_wave), list(range(1, 7)))
        row = ReadingStudySentenceAttempt.query.one()
        first_json = row.first_result_json
        first_response = next(attempt for attempt in first_wave if attempt["attempt_count"] == 1)
        self.assertEqual(json.loads(first_json), first_response["result"])
        self.assertEqual(row.attempt_count, 6)
        self.assertFalse(row.skipped_before_submit)
        second_wave = self._concurrent_requests(["submit"] * 6)
        self.assertEqual(sorted(row["attempt_count"] for row in second_wave), list(range(7, 13)))
        row = ReadingStudySentenceAttempt.query.one()
        self.assertEqual(row.attempt_count, 12)
        self.assertEqual(row.first_result_json, first_json)
        for attempt in first_wave + second_wave:
            self.assertEqual(attempt["first_result"], json.loads(first_json))

    def test_concurrent_skip_and_submit_do_not_erase_submission(self):
        skipped, submitted = self._concurrent_requests(["skip", "submit"])
        row = ReadingStudySentenceAttempt.query.one()
        self.assertEqual(row.attempt_count, 1)
        self.assertEqual(row.status, "submitted")
        self.assertEqual(row.score, 100)
        self.assertEqual(row.first_score, 100)
        self.assertEqual(row.skipped_before_submit, skipped["attempt_count"] == 0)
        self.assertEqual(json.loads(row.first_result_json), submitted["first_result"])

    def test_list_without_identity_or_passage(self):
        self.assertEqual(self.client.get("/api/reading-study/attempts").status_code, 400)
        data = self.client.get(f"/api/reading-study/attempts?passage_id={PASSAGE_ID}").get_json()
        self.assertEqual(data, {"student": None, "attempts": []})

    def test_bad_requests(self):
        self.assertEqual(self._submit(sentence_id="Z-99").status_code, 404)
        resp = self.client.post(
            "/api/reading-study/attempts",
            json={"passage_id": "nope", "sentence_id": "A-01"},
        )
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(self._submit(action="explode").status_code, 400)
        resp = self.client.post("/api/reading-study/attempts", data="passage_id=x")
        self.assertEqual(resp.status_code, 415)
        resp = self._submit(headers={"Origin": "https://evil.example"})
        self.assertEqual(resp.status_code, 403)

    def test_private_responses_are_never_cached(self):
        self._as_linked_student()
        for response in (
            self._submit(),
            self.client.get(f"/api/reading-study/attempts?passage_id={PASSAGE_ID}"),
            self.client.get("/api/reading-study/review/students"),
        ):
            self.assertEqual(response.headers["Cache-Control"], "private, no-store")
            self.assertIn("Cookie", response.headers["Vary"])

    def test_nonfinite_mark_indices_return_400_without_saving(self):
        self._as_linked_student()
        for field in ("start", "end"):
            for number in ("1e400", "-1e400", "NaN"):
                with self.subTest(field=field, number=number):
                    body = json.dumps(
                        {
                            "passage_id": PASSAGE_ID,
                            "sentence_id": "A-01",
                            "action": "submit",
                            "marks": [
                                {
                                    "label": "subject",
                                    "start": 0,
                                    "end": 1,
                                    field: "NONFINITE_NUMBER",
                                }
                            ],
                        }
                    ).replace('"NONFINITE_NUMBER"', number)
                    response = self.client.post(
                        "/api/reading-study/attempts", data=body, content_type="application/json"
                    )
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.get_json(), {"error": "invalid_marks"})
        self.assertEqual(ReadingStudySentenceAttempt.query.count(), 0)

    def test_boundary_preserves_existing_harmless_mark_cleaning(self):
        response = self._submit(
            marks=[
                None,
                "ignored",
                {"label": "subject", "start": "Infinity", "end": 1},
                {"label": "subject", "start": 0.5, "end": True},
            ]
        )
        self.assertEqual(response.status_code, 200)
        marks = response.get_json()["result"]["marks"]
        self.assertEqual([(mark["start"], mark["end"]) for mark in marks], [(0, 1)])

    def test_study_page_context_carries_marking_labels(self):
        with self.app.test_request_context():
            from api.reading_study_scoring import labels_payload

            labels = labels_payload()
        resp = self.client.get(f"/reading/study/{TEST_ID}")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(labels["labels"][0]["zh"], resp.get_data(as_text=True))


class TeacherReviewTest(_Base):
    def setUp(self):
        super().setUp()
        self._as_linked_student()
        self._submit(marks=[{"label": "subject", "start": 0, "end": 1}])
        db.session.add(
            StudentSavedExpression(
                student_id=self.student.id,
                text="mat",
                normalized_text="mat",
                meaning_zh="垫子",
                passage_id=PASSAGE_ID,
                sentence_id="A-01",
            )
        )
        db.session.commit()
        self.client = self.app.test_client()
        g.pop("_login_user", None)

    def test_anonymous_and_students_are_refused(self):
        self.assertEqual(self.client.get("/api/reading-study/review/students").status_code, 401)
        self._login(self.student_user)
        self.assertEqual(self.client.get("/api/reading-study/review/students").status_code, 403)
        self.assertEqual(self.client.get("/reading/study/review").status_code, 403)

    def test_linked_teacher_sees_records(self):
        self._login(self.teacher)
        students = self.client.get("/api/reading-study/review/students").get_json()["students"]
        self.assertEqual([item["name"] for item in students], ["Mini Student"])
        self.assertEqual(students[0]["sentence_count"], 1)

        detail = self.client.get(f"/api/reading-study/review/students/{self.student.id}").get_json()
        passage = detail["passages"][0]
        self.assertEqual(passage["title"], "Mini Passage")
        self.assertEqual(passage["submitted"], 1)
        self.assertEqual(passage["first_average"], 33)
        self.assertEqual(passage["saved_count"], 1)
        self.assertEqual(passage["groups"]["trunk"]["rate"], 50)

        url = f"/api/reading-study/review/students/{self.student.id}/passages/{PASSAGE_ID}"
        data = self.client.get(url).get_json()
        self.assertEqual(len(data["sentences"]), 2)
        self.assertEqual(data["sentences"][0]["attempt"]["first_result"]["summary"]["score"], 33)
        self.assertIsNone(data["sentences"][1]["attempt"])
        self.assertEqual(
            data["saved"], [{"text": "mat", "meaning_zh": "垫子", "sentence_id": "A-01"}]
        )

        page = self.client.get("/reading/study/review")
        self.assertEqual(page.status_code, 200)
        self.assertIn("精读记录", page.get_data(as_text=True))

    def test_unlinked_teacher_is_scoped_out(self):
        self._login(self.outsider)
        self.assertEqual(
            self.client.get("/api/reading-study/review/students").get_json()["students"], []
        )
        resp = self.client.get(f"/api/reading-study/review/students/{self.student.id}")
        self.assertEqual(resp.status_code, 403)

    def test_admin_sees_everyone(self):
        self._login(self.admin)
        students = self.client.get("/api/reading-study/review/students").get_json()["students"]
        self.assertEqual(len(students), 1)
        resp = self.client.get(f"/api/reading-study/review/students/{self.other.id}")
        self.assertEqual(resp.get_json()["passages"], [])

    def test_assistant_obeys_bindings_and_deleted_students_are_hidden(self):
        self.teacher.role = User.ROLE_ASSISTANT
        db.session.commit()
        self._login(self.teacher)
        self.assertEqual(
            len(self.client.get("/api/reading-study/review/students").get_json()["students"]), 1
        )
        self.assertEqual(
            self.client.get(f"/api/reading-study/review/students/{self.other.id}").status_code, 403
        )
        self.student.is_deleted = True
        db.session.commit()
        self.assertEqual(
            self.client.get("/api/reading-study/review/students").get_json()["students"], []
        )
        self.assertEqual(
            self.client.get(f"/api/reading-study/review/students/{self.student.id}").status_code,
            403,
        )
        self._login(self.admin)
        self.assertEqual(
            self.client.get(f"/api/reading-study/review/students/{self.student.id}").status_code,
            404,
        )

    def test_inactive_staff_cannot_review(self):
        self.teacher.is_active = False
        db.session.commit()
        self._login(self.teacher)
        for url in (
            "/reading/study/review",
            "/api/reading-study/review/students",
            f"/api/reading-study/review/students/{self.student.id}",
            f"/api/reading-study/review/students/{self.student.id}/passages/{PASSAGE_ID}",
        ):
            with self.subTest(url=url):
                # Flask-Login treats inactive users as unauthenticated.
                self.assertEqual(self.client.get(url).status_code, 401)

    def test_passage_summaries_keep_constant_query_count(self):
        template = ReadingStudySentenceAttempt.query.one()
        for index in range(20):
            db.session.add(
                ReadingStudySentenceAttempt(
                    student_id=self.student.id,
                    passage_id=f"bulk_p{index}",
                    test_id=TEST_ID,
                    source_kind="reading_test",
                    sentence_id="A-01",
                    sentence_index=0,
                    status="submitted",
                    attempt_count=1,
                    skipped_before_submit=False,
                    result_json=template.result_json,
                    first_result_json=template.first_result_json,
                    score=template.score,
                    first_score=template.first_score,
                )
            )
        db.session.commit()
        student_id = self.student.id
        statements = []

        def record(_conn, _cursor, statement, _parameters, _context, _executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                statements.append(statement)

        event.listen(db.engine, "before_cursor_execute", record)
        try:
            summaries = _passage_summaries(student_id)
        finally:
            event.remove(db.engine, "before_cursor_execute", record)
        self.assertEqual(len(summaries), 21)
        self.assertEqual(len(statements), 3)


class TableScriptTest(unittest.TestCase):
    def _normalize(self, sql: str) -> str:
        return " ".join(sql.replace("IF NOT EXISTS ", "").split())

    def test_statements_match_model(self):
        table = ReadingStudySentenceAttempt.__table__
        expected = [str(CreateTable(table).compile(dialect=sqlite.dialect()))]
        expected += [
            str(CreateIndex(index).compile(dialect=sqlite.dialect()))
            for index in sorted(table.indexes, key=lambda item: item.name)
        ]
        self.assertEqual(
            [self._normalize(sql) for sql in create_reading_study_attempt_table.STATEMENTS],
            [self._normalize(sql) for sql in expected],
        )

    def test_creates_table_idempotently_and_refuses_missing_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prod.db"
            with self.assertRaises(ValueError):
                create_reading_study_attempt_table.create_table(path)
            sqlite3.connect(str(path)).close()
            create_reading_study_attempt_table.create_table(path)
            create_reading_study_attempt_table.create_table(path)
            with closing(sqlite3.connect(str(path))) as conn:
                names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}
            self.assertIn("reading_study_sentence_attempt", names)


if __name__ == "__main__":
    unittest.main()
