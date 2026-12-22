"""PWA word history. Use the private runner and isolated vocabulary learning fixture."""

import json
import os
import runpy
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import event

from models import (
    DictationWord,
    Task,
    User,
    VocabularyLearningFlow,
    VocabularyLearningQuestion,
    VocabularyReviewItem,
    VocabularyReviewSession,
    VocabularyReviewSettlement,
    VocabularyTaskSettlement,
    db,
)
from tests.vocabulary_review_web_e2e_support import VocabularyReviewWebSandbox

API = "/api/practice/app/word-history"
REVIEW = "/api/practice/vocabulary/review"
FLAG = "PRACTICE_APP_WORD_HISTORY_V2_ENABLED"
GATES = (
    FLAG,
    "PRACTICE_APP_WORD_STUDY_V2_ENABLED",
    "PRACTICE_APP_WORDS_V2_ENABLED",
    "PRACTICE_APP_LIBRARY_V2_ENABLED",
    "PRACTICE_APP_UI_V2_ENABLED",
    "PRACTICE_VOCABULARY_WEB_ENABLED",
    "PRACTICE_DESK_ENABLED",
    "PRACTICE_INSTALL_ENABLED",
)


class WordHistoryConfigTest(unittest.TestCase):
    def test_literal_opt_in(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.py"
            config.write_bytes((Path(__file__).resolve().parents[1] / "config.py").read_bytes())
            for raw in (None, "", "0", "1", "1 ", "true"):
                with patch.dict(os.environ, {} if raw is None else {FLAG: raw}, clear=True):
                    self.assertIs(getattr(runpy.run_path(str(config))["Config"], FLAG), raw == "1")


class WordHistoryTest(unittest.TestCase):
    def setUp(self):
        self.s = s = VocabularyReviewWebSandbox()
        self.addCleanup(s.close)
        s.app.config.update(dict.fromkeys(GATES, True))
        s.app.config["PRACTICE_DESK_USER_IDS"] = f"{s.users['student']},{s.users['other']}"
        self.detail = {"task_id": s.task_id}

    def get(self, role="student", status=200, headers=None, **params):
        response = self.s.clients[role].get(API, query_string=params, headers=headers or {})
        self.assertEqual(response.status_code, status, list(params))
        self.assertTrue(response.cache_control.private and response.cache_control.no_store)
        body = response.get_json()
        if status == 200:
            self.assertIs(body["ok"], True)
            self.assertTrue(body["owner_key"])
        else:
            self.assertEqual(set(body), {"ok", "error"})
        return body

    def test_only_trial_and_all_required_gates(self):
        for gate in GATES:
            for value in (False, "1", None, 1):
                with (
                    self.subTest(gate=gate, value=value),
                    patch.dict(self.s.app.config, {gate: value}),
                ):
                    self.get(status=403)
        with patch.dict(self.s.app.config, PRACTICE_DESK_USER_IDS=str(self.s.users["other"])):
            self.get(status=403)
        with patch.dict(self.s.app.config, PRACTICE_CLASSROOM_CHECK=lambda: True):
            self.get(status=403)
        self.get(role="assistant", status=403)
        self.get(layout="classic", status=403)
        self.get(headers={"User-Agent": "MicroMessenger/8.0 miniProgram"}, status=403)
        from api.auth_utils import issue_token

        with self.s.app.app_context():
            _, token = issue_token(db.session.get(User, self.s.users["student"]))
        self.get(headers={"Authorization": f"Bearer {token}"}, status=403)
        self.assertEqual(self.s.app.test_client().get(API).status_code, 403)

    def test_invalid_filters_cannot_select_other_people_or_duplicate_parameters(self):
        for args in [
            {"kind": "scores"},
            {"kind": ["tasks", "tasks"]},
            {"page": "00"},
            {"page": "١"},
            {"page": "1.0"},
            {"page": "1000000000"},
            {"page": [1, 1]},
            {"student_id": self.s.users["other"]},
            {"task_id": "0"},
            {"task_id": "-1"},
            {"task_id": str(2**63)},
            {"task_id": [1, 1]},
            {"task_id": self.s.task_id, "kind": "tasks"},
        ]:
            self.get(status=400, **args)
        self.assertEqual(self.s.client.post(API).status_code, 405)
        self.assertEqual(self.get(page=2)["items"], [])
        self.get(status=404, **self.detail)

    def test_actual_task_next_day_review_and_repeat_reads_never_write(self):
        s = self.s
        result = s.complete_normal_task_with_one_error()["settlement"]
        original = s.original_vocabulary_snapshot()
        history = self.get()
        (item,) = history["items"]
        self.assertEqual(
            set(history), {"ok", "owner_key", "kind", "page", "pages", "total", "items", "review"}
        )
        self.assertEqual(
            item,
            dict(
                task_id=s.task_id,
                title="合成网页背词任务",
                at="2026-11-01 22:30",
                correct=result["correct_count"],
                total=result["total_count"],
                accuracy=result["accuracy"],
                retries=result["retry_count"],
                missed=1,
            ),
        )
        self.assertEqual(history["review"], dict(due=0, active=False, optional=False))
        detail = self.get(**self.detail)
        self.assertEqual(
            set(detail), {"ok", "owner_key", "task_id", "page", "pages", "total", "items"}
        )
        (mistake,) = detail["items"]
        self.assertEqual(
            mistake,
            dict(
                word="focus", meaning="集中", forgot=False, retry=True if item["retries"] else None
            ),
        )
        other = self.get("other")
        self.assertNotEqual(other["owner_key"], history["owner_key"])
        self.assertEqual(other["total"], 0)
        self.get("other", status=404, **self.detail)
        s.set_time("2026-11-02T08:00:00+08:00")
        with s.app.app_context():
            engine = db.engine
        sql = []

        def collect(_connection, _cursor, statement, *_):
            sql.append(statement.lstrip().split()[0].upper())

        event.listen(engine, "before_cursor_execute", collect)
        try:
            for kind in ("tasks", "reviews"):
                self.assertEqual(
                    self.get(kind=kind)["review"], dict(due=1, active=False, optional=False)
                )
                self.assertEqual(self.get(**self.detail), detail)
        finally:
            event.remove(engine, "before_cursor_execute", collect)
        self.assertTrue(sql)
        self.assertEqual(set(sql), {"SELECT"})
        with s.app.app_context():
            self.assertEqual(VocabularyReviewSession.query.count(), 0)
        review = s.post(REVIEW + "/review/claim")["review"]
        self.assertTrue(self.get()["review"]["active"])
        self.assertEqual(self.get(kind="reviews")["items"], [])
        payload = {k: review[k] for k in ("session_id", "session_token", "queue_token")}
        for item in review["items"]:
            with s.app.app_context():
                row = db.session.get(VocabularyReviewItem, item["review_item_id"])
                expected = json.loads(row.answer_payload_json)
            fields = {
                k: item[k]
                for k in ("review_item_id", "question_id", "word_id", "sense_id", "dimension")
            }
            s.post(
                REVIEW + "/review/answers",
                {
                    **fields,
                    **payload,
                    "attempt_id": f"web-history-{item['review_item_id']}",
                    "answer": expected.get("answer_option_id") or expected["answer"],
                },
            )
        self.assertTrue(self.get()["review"]["active"])
        s.post(REVIEW + "/review/settle", {**payload, "duration_seconds": 60})
        self.assertEqual(
            self.get(kind="reviews")["items"], [dict(at="2026-11-02 08:00", correct=1, total=1)]
        )
        self.assertEqual(self.get()["items"], history["items"])
        self.assertEqual(self.get("other", kind="reviews")["total"], 0)
        self.assertEqual(s.original_vocabulary_snapshot(), original)
        self.assertFalse(s.outbound_attempts)

    def test_reassignment_name_change_reopened_and_cancelled_tasks_are_absent(self):
        s = self.s
        s.complete_normal_task_with_one_error()
        self.assertEqual(self.get()["total"], 1)
        for field, value in (
            ("practice_student_id", s.other_id),
            ("student_name", "合成隔离学生"),
            ("status", "pending"),
            ("vocabulary_goal", None),
            ("cancelled_at", datetime(2026, 11, 2)),
        ):
            with self.subTest(field=field):
                with s.app.app_context():
                    task = db.session.get(Task, s.task_id)
                    old = getattr(task, field)
                    setattr(task, field, value)
                    db.session.commit()
                for role in ("student", "other"):
                    self.assertEqual(self.get(role)["total"], 0)
                    self.get(role, status=404, **self.detail)
                with s.app.app_context():
                    task = db.session.get(
                        Task, s.task_id, execution_options={"include_cancelled_tasks": True}
                    )
                    setattr(task, field, old)
                    db.session.commit()
        with s.app.app_context():
            VocabularyLearningFlow.query.update({"status": "active"})
            db.session.commit()
        self.assertEqual(self.get()["total"], 0)
        self.get(status=404, **self.detail)

    def test_paged_settlements_old_receipts_and_missing_data(self):
        s = self.s
        stamp = datetime(2026, 10, 1, 22, 30)
        with s.app.app_context():
            for i in range(7):
                task = Task(
                    practice_student_id=s.student_id,
                    student_name="合成验收学生",
                    dictation_book_id=s.book_id,
                    vocabulary_goal="reading",
                    date="2026-10-01",
                    status="done",
                    detail=f"词汇 {i}",
                    accuracy=100,
                )
                db.session.add(task)
                db.session.flush()
                result = {
                    "correct_count": i,
                    "total_count": 7,
                    "accuracy": round(i / 7 * 100, 1),
                    "retry_count": 2,
                }
                db.session.add(
                    VocabularyTaskSettlement(
                        student_id=s.users["student"],
                        task_id=task.id,
                        queue_token="synthetic",
                        result_json="unreadable" if i == 0 else json.dumps(result),
                        settled_at=stamp,
                    )
                )
                session = VocabularyReviewSession(
                    student_id=s.users["other" if i == 0 else "student"],
                    review_date=stamp.date(),
                    session_token=f"synthetic-{i}",
                    queue_token="synthetic",
                    started_at=stamp,
                    status="settled",
                    settled_at=stamp,
                )
                db.session.add(session)
                db.session.flush()
                db.session.add(
                    VocabularyReviewSettlement(
                        student_id=s.users["student"],
                        session_id=session.id,
                        session_token=session.session_token,
                        settled_at=stamp,
                        result_json=json.dumps(result),
                    )
                )
            db.session.commit()
        first = self.get()
        self.assertEqual((first["total"], first["pages"], first["page"]), (7, 2, 1))
        self.assertEqual([item["correct"] for item in first["items"]], [6, 5, 4, 3, 2])
        last = self.get(page=999)
        self.assertEqual(last["page"], 2)
        valid, unknown = last["items"]
        self.assertEqual(valid["accuracy"], 14.3)
        self.assertEqual(valid["title"], "词汇 1")
        self.assertEqual(valid["at"], "2026-10-02 06:30")
        self.assertEqual(self.get(task_id=valid["task_id"])["items"], [])
        for field in ("correct", "total", "accuracy", "retries", "missed"):
            self.assertIsNone(unknown[field])
        self.assertEqual(self.get(kind="reviews")["total"], 6)
        self.assertEqual(
            self.get(kind="reviews", page=2)["items"],
            [{"at": "2026-10-02 06:30", "correct": 1, "total": 7}],
        )
        self.assertEqual(self.get("other", kind="reviews")["total"], 0)

    def test_mistake_paging_filters_guide_unanswered_and_other_students(self):
        s = self.s
        s.complete_normal_task_with_one_error()
        with s.app.app_context():
            flow = VocabularyLearningFlow.query.one()
            word = db.session.get(DictationWord, s.word_id)
            for i in range(14):
                db.session.add(
                    VocabularyLearningQuestion(
                        flow_id=flow.id,
                        student_id=s.users["other" if i == 12 else "student"],
                        book_id=s.book_id,
                        word_id=word.id,
                        sense_id=word.sense_id,
                        task_id=s.task_id,
                        group_index=1,
                        phase="recall",
                        phase_index=i,
                        dimension="form_recall",
                        question_order=100 + i,
                        question_id=f"extra-{i}",
                        score_eligible=i != 10,
                        context_role="guide" if i == 10 else None,
                        first_attempt_id=None if i == 11 else f"first-{i}",
                        first_is_correct=i == 13,
                        first_response_kind="forgot",
                        retry_attempt_id="second" if i == 9 else None,
                        retry_is_correct=False,
                        first_answer="NEVER_RENDER",
                        question_snapshot_json="{}",
                        answer_payload_json="{}",
                    )
                )
            db.session.commit()
        first = self.get(**self.detail)
        self.assertEqual((first["total"], first["pages"], len(first["items"])), (11, 2, 10))
        self.assertEqual(
            first["items"][1], dict(word="focus", meaning="集中", forgot=True, retry=None)
        )
        self.assertEqual(
            self.get(page=2, **self.detail)["items"],
            [dict(word="focus", meaning="集中", forgot=True, retry=False)],
        )
        with s.app.app_context():
            db.session.get(DictationWord, s.word_id).sense_id = None
            db.session.commit()
        self.assertEqual(
            self.get(page=2, **self.detail)["items"],
            [dict(word="", meaning="", forgot=True, retry=False)],
        )

    def test_autonomous_batch_in_progress_is_resumable_without_returning_its_id(self):
        with patch(
            "services.vocabulary_autonomous_review.review_summary",
            return_value={
                "has_active_session": False,
                "optional_active_session_id": 17,
                "optional_active_session_token": "synthetic",
                "optional_available": True,
                "review_due_count": 0,
            },
        ):
            self.assertEqual(self.get()["review"], dict(due=0, active=True, optional=True))

    def test_damaged_or_empty_receipt_does_not_report_a_percentage(self):
        self.s.complete_normal_task_with_one_error()
        for correct, total, accuracy in [
            (0, 0, 0),
            (0, 0, 100),
            (2, 1, 100),
            (1, 4, 90),
            (None, 3, 100),
            (True, 1, 100),
            (1, 1, True),
        ]:
            with self.subTest(correct=correct, total=total, accuracy=accuracy):
                with self.s.app.app_context():
                    row = VocabularyTaskSettlement.query.one()
                    row.result_json = json.dumps(
                        dict(correct_count=correct, total_count=total, accuracy=accuracy)
                    )
                    db.session.commit()
                self.assertIsNone(self.get()["items"][0]["accuracy"])
