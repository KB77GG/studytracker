"""Independent web review: real HTTP/domain checks on disposable synthetic data."""

import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from jinja2 import DictLoader
from sqlalchemy import event

from api.practice_vocabulary import practice_vocabulary_bp
from api.practice_vocabulary_review import API, practice_vocabulary_review_bp
from models import (
    DictationRecord,
    DictationWord,
    StudentProfile,
    Task,
    User,
    VocabularyReviewAttempt,
    VocabularyReviewItem,
    VocabularyReviewSession,
    VocabularyReviewSettlement,
    db,
)
from services import vocabulary_autonomous_review as review
from services import vocabulary_error_queue as policy
from services.task_date_gate import beijing_today
from services.vocabulary_mastery import ensure_mastery, ensure_word_sense
from tests import test_vocabulary_group_learning_api as fixture


class VocabularyIndependentWebTest(unittest.TestCase):
    tearDown = fixture.VocabularyGroupLearningApiTest.tearDown

    def setUp(self):
        fixture.VocabularyGroupLearningApiTest.setUp(self)
        self.app.config["PRACTICE_VOCABULARY_WEB_ENABLED"] = True
        self.app.jinja_loader = DictLoader(
            {"practice/vocabulary_task.html": "{{ boot_data|tojson }}"}
        )
        self.app.register_blueprint(practice_vocabulary_bp)
        self.app.register_blueprint(practice_vocabulary_review_bp)
        self.network = patch(
            "requests.sessions.Session.request", side_effect=AssertionError("no network")
        )
        self.network.start()
        self.addCleanup(self.network.stop)
        with self.client.session_transaction() as session:
            session["practice_student_name"] = "HTTP 小组学生"
        response = self.client.get("/practice/vocabulary/review")
        self.assertEqual(response.status_code, 200)
        self.boot = json.loads(response.data)
        self.web_headers = {
            "X-CSRF-Token": self.boot["csrf_token"],
            "X-Practice-Identity": self.boot["identity_key"],
        }

    def post(self, path, payload=None, expected=200, headers=None):
        response = self.client.post(
            API + "/" + path,
            json=payload or {},
            headers=self.web_headers if headers is None else headers,
        )
        self.assertEqual(response.status_code, expected, response.get_json())
        return response.get_json()

    def get(self, path):
        response = self.client.get(API + "/" + path)
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertIn("no-store", response.headers["Cache-Control"])
        return response.get_json()

    def seed_due(self):
        with self.app.app_context():
            user = db.session.get(User, self.student_id)
            word = DictationWord.query.order_by(DictationWord.id).first()
            mastery = ensure_mastery(user, word, ensure_word_sense(word))
            mastery.meaning_recall_stage = 0
            mastery.meaning_recall_last_answered_at = datetime.utcnow() - timedelta(days=2)
            mastery.meaning_recall_next_due_at = datetime.utcnow() - timedelta(days=1)
            db.session.commit()

    def claim(self):
        self.seed_due()
        result = self.post("review/claim")
        self.assertEqual(result["stage"], "review", result)
        return result["review"]

    def answer(self, session, *, wrong=False, attempt="independent-answer"):
        item = session["items"][0]
        with self.app.app_context():
            stored = db.session.get(VocabularyReviewItem, item["review_item_id"])
            expected = json.loads(stored.answer_payload_json)
        return {
            **{
                key: item[key]
                for key in ("review_item_id", "question_id", "word_id", "sense_id", "dimension")
            },
            "session_id": session["session_id"],
            "session_token": session["session_token"],
            "queue_token": session["queue_token"],
            "attempt_id": attempt,
            "answer": (
                "明显错误答案" if wrong else expected.get("answer_option_id") or expected["answer"]
            ),
        }

    @staticmethod
    def settlement_payload(session):
        return {key: session[key] for key in ("session_id", "session_token", "queue_token")}

    def test_page_summary_and_state_are_private_zero_write_reads(self):
        self.seed_due()
        with self.app.app_context():
            statements = []

            def capture(_conn, _cursor, sql, *_args):
                if sql.lstrip().split()[0].upper() in {"INSERT", "UPDATE", "DELETE"}:
                    statements.append(sql)

            event.listen(db.engine, "before_cursor_execute", capture)
            try:
                self.client.get("/practice/vocabulary/review")
                self.assertEqual(self.get("summary")["summary"]["review_due_count"], 1)
                self.assertEqual(self.get("state")["stage"], "review_home")
                self.assertEqual(self.post("sync")["stage"], "review_home")
                self.assertEqual(VocabularyReviewSession.query.count(), 0)
            finally:
                event.remove(db.engine, "before_cursor_execute", capture)
            self.assertEqual(statements, [])
        active = self.post("review/claim")["review"]
        with self.app.app_context():
            before = db.session.connection().exec_driver_sql("SELECT total_changes()").scalar()
            resumed = self.get("state")
            self.assertEqual(resumed["review"]["session_id"], active["session_id"])
            self.assertEqual(
                db.session.connection().exec_driver_sql("SELECT total_changes()").scalar(), before
            )
        first = resumed["review"]["items"][0]
        for field in ("revealed_answer", "first_answer", "answer_feedback", "answer_payload_json"):
            self.assertNotIn(field, first)

    def test_anonymous_disabled_and_staff_cannot_use_independent_review(self):
        anonymous = self.app.test_client()
        for path in ("/practice/vocabulary/review", API + "/state", API + "/summary"):
            self.assertEqual(anonymous.get(path).status_code, 401)
        self.assertEqual(anonymous.post(API + "/review/claim", json={}).status_code, 401)
        self.app.config["PRACTICE_VOCABULARY_WEB_ENABLED"] = False
        self.assertEqual(self.client.get(API + "/state").status_code, 403)
        self.app.config["PRACTICE_VOCABULARY_WEB_ENABLED"] = True
        with self.client.session_transaction() as session:
            session["classroom_unlocked"] = True
        self.assertEqual(self.client.get(API + "/state").status_code, 403)

    def test_csrf_origin_identity_and_payload_are_guarded_before_claim(self):
        self.seed_due()
        for headers, error, status in (
            ({}, "csrf", 403),
            ({**self.web_headers, "Origin": "https://other.invalid"}, "csrf", 403),
            ({**self.web_headers, "Origin": "https://localhost@other.invalid"}, "csrf", 403),
            ({**self.web_headers, "X-Practice-Identity": "stale"}, "identity_changed", 409),
        ):
            self.assertEqual(
                self.post("review/claim", expected=status, headers=headers)["error"], error
            )
        self.assertEqual(
            self.post("review/claim", {"mode": []}, expected=400)["error"], "invalid_review_mode"
        )
        oversized = self.client.post(
            API + "/review/claim", json={"padding": "x" * 17000}, headers=self.web_headers
        )
        self.assertEqual(oversized.status_code, 413)
        with self.app.app_context():
            self.assertEqual(VocabularyReviewSession.query.count(), 0)

    def test_identity_switch_and_cross_student_session_cannot_read_or_answer(self):
        active = self.claim()
        payload = self.answer(active)
        with self.app.app_context():
            other = User(
                username="independent-other", password_hash="test", role="student", is_active=True
            )
            db.session.add(other)
            db.session.flush()
            db.session.add(StudentProfile(full_name="合成另一学生", user_id=other.id))
            db.session.commit()
        with self.client.session_transaction() as session:
            session["practice_student_name"] = "合成另一学生"
        for path in ("state", "summary"):
            response = self.client.get(API + "/" + path, headers=self.web_headers)
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.get_json()["error"], "identity_changed")
            self.assertNotIn("review", response.get_json())
            self.assertNotIn("summary", response.get_json())
        self.assertEqual(
            self.post("review/answers", payload, expected=409)["error"], "identity_changed"
        )
        boot = json.loads(self.client.get("/practice/vocabulary/review").data)
        self.web_headers["X-Practice-Identity"] = boot["identity_key"]
        self.assertEqual(self.get("state")["stage"], "review_home")
        self.assertEqual(self.client.get(API + "/state", headers=self.web_headers).status_code, 200)
        self.post("review/answers", payload, expected=404)
        self.post("review/settle", self.settlement_payload(active), expected=404)
        self.post("recover", {**payload, "kind": "review/corrections"}, expected=404)
        with self.app.app_context():
            self.assertEqual(VocabularyReviewAttempt.query.count(), 0)

    def test_pilot_optional_http_resume_settle_and_explicit_mandatory_switch(self):
        now = datetime(2026, 12, 7, 4)
        self.app.config[policy.FEATURE_FLAG] = True
        with self.app.app_context():
            user = db.session.get(User, self.student_id)
            policy.enroll_student(user, starts_at=now - timedelta(days=3), now=now)
            words = DictationWord.query.order_by(DictationWord.id).all()
            for word in words:
                mastery = ensure_mastery(user, word, ensure_word_sense(word))
                mastery.meaning_recall_stage = 1
                mastery.meaning_recall_last_answered_at = now - timedelta(days=2)
                mastery.meaning_recall_next_due_at = now - timedelta(days=1)
            policy.record_learning_answer(
                user,
                sense_id=words[-1].sense_id,
                dimension="meaning_recall",
                correct=False,
                source_key="synthetic-web-pilot-error",
                word_id=words[-1].id,
                now=now - timedelta(days=1),
            )
            db.session.commit()

        def answer_all(active):
            for item in active["items"]:
                payload = self.answer(
                    {**active, "items": [item]}, attempt=f"pilot-web-{item['review_item_id']}"
                )
                self.assertTrue(self.post("review/answers", payload)["feedback"]["is_correct"])

        with patch.object(review, "utc_naive", side_effect=lambda value=None: value or now):
            summary = self.get("state")["summary"]
            self.assertTrue(summary["policy_enabled"])
            self.assertTrue(summary["optional_available"])
            self.assertEqual(summary["review_due_count"], 1)
            active = self.post("review/claim", {"mode": "maintenance"})["review"]
            self.assertEqual(active["session_mode"], "maintenance")
            self.assertEqual(len(active["items"]), 3)
            restored = self.get("state")["review"]
            self.assertEqual(restored["session_id"], active["session_id"])
            self.assertEqual(restored["session_mode"], "maintenance")
            self.assertEqual(restored["items"], active["items"])
            self.assertEqual(
                self.post("review/claim", expected=409)["error"], "review_other_mode_active"
            )
            answer_all(active)
            settled = self.post("review/settle", self.settlement_payload(active))
            self.assertEqual(settled["stage"], "review_done")
            self.assertEqual(settled["review"]["session_mode"], "maintenance")
            self.assertEqual(settled["settlement"]["total_count"], 3)
            self.assertEqual(settled["summary"]["review_due_count"], 1)
            self.assertEqual(
                settled["settlement"],
                self.post("review/settle", self.settlement_payload(active))["settlement"],
            )
            # Continue inherits the old session mode; it must not silently
            # consume the unrelated mandatory queue when optional work is empty.
            continued = self.post("review/continue", self.settlement_payload(active))
            self.assertEqual(continued["stage"], "review_home")
            self.assertEqual(continued["summary"]["review_due_count"], 1)
            mandatory = self.post("review/claim")["review"]
            self.assertEqual(mandatory["session_mode"], "mandatory")
            self.assertNotEqual(mandatory["session_id"], active["session_id"])
            self.assertEqual(len(mandatory["items"]), 1)
            answer_all(mandatory)
            done = self.post("review/settle", self.settlement_payload(mandatory))
            self.assertEqual(done["summary"]["review_due_count"], 0)

    def test_expired_teacher_task_does_not_prevent_independent_review_or_change_records(self):
        with self.app.app_context():
            task = db.session.get(Task, self.task_id)
            task.date = (beijing_today() - timedelta(days=1)).isoformat()
            task.status = "completed"
            task.completion_rate = 75
            word = DictationWord.query.first()
            record = DictationRecord(
                student_id=self.student_id,
                task_id=task.id,
                book_id=word.book_id,
                word_id=word.id,
                student_answer="old answer",
                is_correct=False,
            )
            db.session.add(record)
            db.session.commit()
            before = {
                model.__name__: [
                    {col.name: getattr(row, col.name) for col in model.__table__.columns}
                    for row in model.query.all()
                ]
                for model in (Task, DictationRecord)
            }
        active = self.claim()
        self.assertIsNone(active["origin_task_id"])
        self.post("review/answers", self.answer(active))
        payload = self.settlement_payload(active)
        result = self.post("review/settle", payload)
        again = self.post("review/settle", payload)
        self.assertEqual(result["stage"], "review_done")
        self.assertEqual(result["settlement"], again["settlement"])
        with self.app.app_context():
            self.assertEqual(VocabularyReviewSettlement.query.count(), 1)
            after = {
                model.__name__: [
                    {col.name: getattr(row, col.name) for col in model.__table__.columns}
                    for row in model.query.all()
                ]
                for model in (Task, DictationRecord)
            }
            self.assertEqual(before, after)
        self.assertEqual(self.post("review/continue", payload)["stage"], "review_home")

    def test_existing_origin_is_preserved_and_only_trusted_web_flag_bypasses_task_gate(self):
        self.seed_due()
        with self.app.app_context():
            active = review.claim_today_review(
                db.session.get(User, self.student_id), origin_task_id=self.task_id
            )
            db.session.commit()
            task = db.session.get(Task, self.task_id)
            task.status = "completed"
            db.session.commit()
        payload = self.answer(active)
        legacy = self.client.post(
            f"/api/practice/vocabulary/tasks/{self.task_id}/review/answers",
            json={**payload, "independent_review": True},
            headers=self.web_headers,
        )
        self.assertEqual(legacy.status_code, 403)
        self.assertEqual(self.get("state")["review"]["origin_task_id"], self.task_id)
        self.post("review/answers", payload)
        self.post("review/settle", self.settlement_payload(active))
        with self.app.app_context():
            self.assertEqual(
                db.session.get(VocabularyReviewSession, active["session_id"]).origin_task_id,
                self.task_id,
            )
            self.assertEqual(db.session.get(Task, self.task_id).status, "completed")

    def test_independent_writes_still_reject_previous_day_review_sessions(self):
        active = self.claim()
        payload = self.answer(active)
        with self.app.app_context():
            stored = db.session.get(VocabularyReviewSession, active["session_id"])
            stored.review_date -= timedelta(days=1)
            db.session.commit()
            before = db.session.connection().exec_driver_sql("SELECT total_changes()").scalar()
            self.assertEqual(self.get("state")["stage"], "review_home")
            self.assertEqual(
                db.session.connection().exec_driver_sql("SELECT total_changes()").scalar(), before
            )
            self.assertEqual(stored.status, "active", "GET must not expire an old session")
        for endpoint in (
            "review/answers",
            "review/corrections",
            "review/settle",
            "review/continue",
        ):
            self.assertEqual(self.post(endpoint, payload, expected=403)["error"], "task_expired")
        with self.app.app_context():
            self.assertEqual(VocabularyReviewAttempt.query.count(), 0)

    def test_wrong_answer_correction_and_exact_recovery_keep_first_verdict(self):
        active = self.claim()
        wrong = self.post("review/answers", self.answer(active, wrong=True))
        self.assertFalse(wrong["feedback"]["is_correct"])
        correction = self.answer(active, attempt="independent-correction")
        fixed = self.post("review/corrections", correction)
        self.assertTrue(fixed["feedback"]["correction_is_correct"])
        recovered = self.post("recover", {**correction, "kind": "review/corrections"})
        self.assertTrue(recovered["recovered"])
        self.assertTrue(recovered["feedback"]["correction_is_correct"])
        with self.app.app_context():
            before = db.session.connection().exec_driver_sql("SELECT total_changes()").scalar()
            self.post("recover", {**correction, "kind": "review/corrections"})
            self.assertEqual(
                db.session.connection().exec_driver_sql("SELECT total_changes()").scalar(), before
            )
        self.post("recover", {**correction, "kind": "corrections"}, expected=400)
        result = self.post("review/settle", self.settlement_payload(active))
        self.assertEqual(result["settlement"]["correct_count"], 0)
        with self.app.app_context():
            self.assertFalse(VocabularyReviewItem.query.one().first_is_correct)
            self.assertEqual(VocabularyReviewAttempt.query.count(), 2)

    def test_return_link_is_local_and_owned(self):
        own = f"/practice/vocabulary/tasks/{self.task_id}"
        for raw, wanted in (
            (own, own),
            ("https://other.invalid", "/practice#practiceAssignedTasks"),
            ("//other.invalid", "/practice#practiceAssignedTasks"),
            ("/practice/vocabulary/tasks/9999999", "/practice#practiceAssignedTasks"),
        ):
            response = self.client.get(
                "/practice/vocabulary/review", query_string={"return_to": raw}
            )
            self.assertEqual(json.loads(response.data)["return_url"], wanted)
