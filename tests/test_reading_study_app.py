"""Real application routing/menu regression; use the existing private-config runner."""

import json
import sys
import unittest

from flask import render_template
from flask_login import login_user

# Never load production configuration merely by discovering this test module.
if "app" not in sys.modules:
    raise unittest.SkipTest("Run with docs/reviews/practice-web-batch1-20261126/run_tests.py")

from app import app
from models import (
    ReadingPassageAnalysis,
    ReadingStudySentenceAttempt,
    StudentProfile,
    TeacherStudentLink,
    User,
    db,
)


class ReadingStudyApplicationTest(unittest.TestCase):
    def setUp(self):
        self.assertTrue(app.config["TESTING"])
        self.assertIn("practice-batch1-tests-", app.config["SQLALCHEMY_DATABASE_URI"])
        self.context = app.app_context()
        self.context.push()
        self.addCleanup(self.context.pop)
        self.addCleanup(db.session.remove)
        self.student = StudentProfile(full_name="Synthetic Reading App Student")
        self.teacher = User(username="synthetic-reading-teacher", password_hash="x", role="teacher")
        db.session.add_all([self.student, self.teacher])
        db.session.flush()
        db.session.add(TeacherStudentLink(teacher_id=self.teacher.id, student_id=self.student.id))
        db.session.add(
            ReadingPassageAnalysis(
                passage_id="reading_app_test_p1",
                test_id="reading_app_test",
                source_kind="reading_test",
                passage_title="Synthetic passage",
                difficulty="simple",
                content_hash="synthetic",
                sentence_count=1,
                payload_json=json.dumps(
                    {
                        "sentences": [
                            {
                                "id": "A-01",
                                "sentence": "Birds sing.",
                                "translation": "鸟儿歌唱。",
                                "structure": [
                                    {"text": "Birds", "concept": "subject", "level": 1},
                                    {"text": "sing", "concept": "verb_phrase", "level": 1},
                                ],
                            }
                        ]
                    }
                ),
            )
        )
        db.session.commit()
        self.client = app.test_client()

    def tearDown(self):
        ReadingStudySentenceAttempt.query.filter_by(passage_id="reading_app_test_p1").delete()
        ReadingPassageAnalysis.query.filter_by(passage_id="reading_app_test_p1").delete()
        TeacherStudentLink.query.filter_by(teacher_id=self.teacher.id).delete()
        db.session.delete(self.student)
        db.session.delete(self.teacher)
        db.session.commit()

    def test_registered_student_routes_score_and_save_with_real_app(self):
        learner = User(username="reading-app-learner", password_hash="x", role="student", is_active=True)
        db.session.add(learner)
        db.session.flush()
        self.student.user_id = learner.id
        db.session.commit()
        self.addCleanup(self._remove_learner, learner.id)
        with self.client.session_transaction() as session:
            session["_user_id"] = str(learner.id)
            session["_fresh"] = True
        page = self.client.get("/reading/study/reading_app_test")
        self.assertEqual(page.status_code, 200)
        for expected in ("主语", "谓语", "reading_study_marking.js", "逐句标注"):
            self.assertIn(expected, page.get_data(as_text=True))
        result = self.client.post(
            "/api/reading-study/attempts",
            json={
                "passage_id": "reading_app_test_p1",
                "sentence_id": "A-01",
                "action": "submit",
                "marks": [
                    {"label": "subject", "start": 0, "end": 0},
                    {"label": "predicate", "start": 1, "end": 1},
                ],
            },
        )
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json["saved"])
        self.assertEqual(result.json["attempt"]["first_result"]["summary"]["score"], 100)
        self.assertEqual(ReadingStudySentenceAttempt.query.count(), 1)

    def _remove_learner(self, user_id):
        User.query.filter_by(id=user_id).delete()
        db.session.commit()

    def test_review_page_is_registered_and_protected(self):
        self.assertEqual(self.client.get("/reading/study/review").status_code, 302)
        with self.client.session_transaction() as session:
            session["_user_id"] = str(self.teacher.id)
            session["_fresh"] = True
        # Let Flask-Login load the changed identity in this reused test app context.
        from flask import g

        g.pop("_login_user", None)
        response = self.client.get("/reading/study/review")
        self.assertEqual(response.status_code, 200)
        self.assertIn("精读记录", response.get_data(as_text=True))
        self.assertEqual(self.client.get("/api/reading-study/review/students").status_code, 200)

    def test_real_base_menu_is_limited_to_staff(self):
        for role in ("teacher", "assistant", "admin", "student", "parent"):
            with self.subTest(role=role), app.test_request_context("/reading/study/review"):
                viewer = User(
                    id=999999,
                    username="synthetic-viewer",
                    password_hash="x",
                    role=role,
                    is_active=True,
                )
                login_user(viewer)
                html = render_template("base.html")
                self.assertEqual(
                    'href="/reading/study/review"' in html,
                    role in {"teacher", "assistant", "admin"},
                )
