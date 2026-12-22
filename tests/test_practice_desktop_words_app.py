"""D1.5 dedicated word operations. Run only in the private application harness."""

import json
import re
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from sqlalchemy import event

from models import (
    DictationBook,
    DictationRecord,
    DictationWord,
    StudentVocabularyMastery,
    Task,
    User,
    VocabularyLearningFlow,
    VocabularyLearningQuestion,
    VocabularyReviewAttempt,
    VocabularyReviewItem,
    VocabularyReviewSession,
    VocabularyReviewSettlement,
    VocabularyTaskSettlement,
    db,
)
from services import vocabulary_autonomous_review as review
from services.task_date_gate import beijing_today
from services.vocabulary_mastery import ensure_mastery, ensure_word_sense
from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS as HEADERS
from tests.test_practice_channel_isolation_app import LAB, _DesktopCase

HOME = "/practice/desktop/"
TASK = HOME + "words/tasks/"
DAILY = HOME + "words/review"
WEB = "/practice/vocabulary/tasks/"


def fields(mapping, keys):
    return {key: mapping[key] for key in keys.split()}


class DesktopWordsTest(_DesktopCase):
    def setUp(self):
        super().setUp()
        self.enterContext(
            patch.dict(
                self.app.config, self.config("desktop_only"), PRACTICE_VOCABULARY_WEB_ENABLED=True
            )
        )
        self.uid = self.ids["desktop"]
        self.id = self.tasks["desktop"]
        self.page = TASK + str(self.id)
        self.client = self.signed_in("desktop")
        with self.app.app_context():
            self.engine = db.engine
            assert "practice-batch1-tests-" in self.engine.url.database
            book = DictationBook(title="合成词汇", word_count=4, created_by=self.ids["teacher"])
            db.session.add(book)
            db.session.flush()
            self.book = book.id
            for i, (word, meaning) in enumerate(
                [
                    ("lunar", "月球的"),
                    ("sunny", "晴朗的"),
                    ("windy", "有风的"),
                    ("solar", "太阳的"),
                ],
                1,
            ):
                db.session.add(
                    DictationWord(book_id=book.id, sequence=i, word=word, translation=meaning)
                )
            for name in ("desktop", "both", "w5"):
                task = db.session.get(Task, self.tasks[name])
                self.assertEqual(task.listening_resource_type, "intensive")
                task.category = "词汇"
                task.dictation_book_id = book.id
                task.vocabulary_goal = "reading"
                task.dictation_word_start = 1
                task.dictation_word_end = 2
            db.session.commit()
        self.addCleanup(self.clear)
        self.auth = self.headers(self.client, self.page)

    def clear(self):
        with self.app.app_context():
            for model in (
                VocabularyReviewSettlement,
                VocabularyReviewAttempt,
                VocabularyReviewItem,
                VocabularyReviewSession,
                VocabularyTaskSettlement,
                DictationRecord,
                VocabularyLearningQuestion,
                VocabularyLearningFlow,
                StudentVocabularyMastery,
            ):
                model.query.filter(model.student_id.in_(self.user_ids)).delete()
            Task.query.filter_by(dictation_book_id=self.book).update({"dictation_book_id": None})
            DictationWord.query.filter_by(book_id=self.book).delete()
            DictationBook.query.filter_by(id=self.book).delete()
            db.session.commit()

    def headers(self, client, path, web=False):
        page = client.get(path) if web else self.read(client, path)
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        boot = json.loads(re.search(r'<script id="pv-boot"[^>]*>(.*?)</script>', html)[1])
        if not web:
            self.assertNotIn("/practice/vocabulary/", html)
            self.assertNotIn("/practice/app/", html)
            self.assertEqual(boot["return_url"], HOME)
            self.assertEqual(boot["api_base"], path)
            self.assertTrue(boot["study_v2"])
        return {
            "X-CSRF-Token": boot["csrf_token"],
            "X-Practice-Identity": boot["identity_key"],
            **({} if web else {**HEADERS, "Origin": LAB}),
        }

    def change(self, **values):
        with self.app.app_context():
            Task.query.filter_by(id=self.id).update(values)
            db.session.commit()

    def due(self, dimension="meaning_recall"):
        with self.app.app_context():
            user = db.session.get(User, self.uid)
            word = DictationWord.query.filter_by(book_id=self.book, sequence=4).one()
            mastery = ensure_mastery(user, word, ensure_word_sense(word))
            setattr(mastery, dimension + "_stage", 0)
            setattr(
                mastery, dimension + "_last_answered_at", review.utc_naive() - timedelta(days=3)
            )
            setattr(mastery, dimension + "_next_due_at", review.utc_naive() - timedelta(days=2))
            db.session.commit()

    @contextmanager
    def no_writes(self):
        writes = []

        def check(_con, _cur, sql, *args):
            op = sql.lstrip().split()[0].upper()
            if op in ("INSERT", "UPDATE", "DELETE", "REPLACE"):
                writes.append(op)

        event.listen(self.engine, "before_cursor_execute", check)
        try:
            yield
        finally:
            event.remove(self.engine, "before_cursor_execute", check)
        self.assertFalse(writes)

    def call(self, route, body=None, *, status=200, base=None, auth=None, client=None):
        client = client or self.client
        path = (base or self.page) + "/" + route
        response = client.open(
            path,
            base_url=LAB,
            headers=self.auth if auth is None else auth,
            method="GET" if body is None else "POST",
            json=body,
        )
        self.assertEqual(
            response.status_code,
            status,
            (route, response.status_code, (response.get_json(silent=True) or {}).get("error")),
        )
        self.assertIn("no-store", response.headers.get("Cache-Control", ""))
        self.assertNotIn(b"/dictation/", response.data)
        return response.get_json(silent=True)

    def test_disabled_anonymous_expired_session_and_closed_page(self):
        anonymous = self.app.test_client()
        for path in (self.page, DAILY):
            self.assertEqual(self.read(anonymous, path, 302).location, HOME)
            self.call("state", base=path, status=401, client=anonymous)
            self.read(self.client, path, 404, headers={})
            for flag in (False, 1, "1"):
                with patch.dict(self.app.config, PRACTICE_VOCABULARY_WEB_ENABLED=flag):
                    self.assertIn(HOME.encode(), self.read(self.client, path, 404).data)
                    self.call("state", base=path, status=404)
        with patch.dict(self.app.config, PRACTICE_DESKTOP_ENABLED=False):
            self.read(self.client, self.page, 404)
            self.call("sync", {}, status=404)

    def test_origin_identity_owner_and_exact_fields(self):
        self.due()
        with self.no_writes():
            for extra, code in [
                ({"X-CSRF-Token": ""}, 403),
                ({"X-Practice-Identity": ""}, 409),
                ({"Origin": ""}, 403),
                ({"Origin": LAB.replace("http:", "https:")}, 403),
                ({"X-Practice-Owner": "other"}, 403),
                ({"Authorization": "invalid"}, 403),
            ]:
                self.call("sync", {}, auth={**self.auth, **extra}, status=code)
                self.call("review/claim", {}, base=DAILY, auth={**self.auth, **extra}, status=code)
            self.call(
                "sync", {}, auth={k: v for k, v in self.auth.items() if k != "Origin"}, status=403
            )
            for field in (
                "task_id",
                "student_id",
                "owner_key",
                "token",
                "score",
                "accuracy",
                "correct_count",
                "mode",
                "independent_review",
            ):
                self.call("sync", {field: 1}, status=400)
                self.call("review/claim", {field: 1}, base=DAILY, status=400)
            self.call("state?token=x", status=400)
            self.call("sync?task_id=1", {}, status=400)
            self.call("state", auth=HEADERS, status=409)
            self.read(self.client, self.page + "?practice_return=/practice", 400)
            self.read(self.client, TASK + "0" + str(self.id), 400)
            self.read(self.client, self.page + "/sync", 404)
            self.read(self.client, WEB + str(self.id), 404)
            self.read(self.client, "/api/practice/vocabulary/review/state", 404)
            self.read(self.client, "/dictation/words/1/tts", 404)
            self.assertEqual(
                self.client.head(DAILY, headers=HEADERS, base_url=LAB).status_code, 405
            )

    def test_revocation_and_account_change_mid_session(self):
        self.due()
        batch = self.call("review/claim", {}, base=DAILY)["review"]
        other = self.signed_in("both")
        headers = self.headers(other, DAILY)
        with self.no_writes():
            self.call("state", client=other, status=409, base=DAILY)
            self.call("state", client=other, auth=headers, status=404)
            self.call(
                "review/settle",
                self.finish(batch),
                base=DAILY,
                client=other,
                auth=headers,
                status=404,
            )
            self.call("state", status=404, base=TASK + str(self.tasks["both"]))
            with patch.dict(self.app.config, PRACTICE_DESKTOP_USER_IDS=""):
                self.assertEqual(self.read(self.client, DAILY, 302).location, HOME)
                self.call("state", status=403)
                self.call("review/settle", self.finish(batch), base=DAILY, status=403)
        with self.app.app_context():
            db.session.get(User, self.uid).is_active = False
            db.session.commit()
        self.call("state", base=DAILY, status=403)
        self.call("sync", {}, status=403)

    def test_ownership_assignment_source_kind_and_date_rechecked(self):
        for values in (
            dict(practice_student_id=self.profile_ids[-1]),
            dict(homework_role="self"),
            dict(listening_resource_type="cambridge_test"),
            dict(listening_exercise_id="example"),
            dict(reading_test_id="example"),
            dict(grading_mode="writing_practice"),
            dict(status="submitted"),
            dict(status="done"),
            dict(date=""),
            dict(date=(beijing_today() + timedelta(days=1)).isoformat()),
            dict(date=(beijing_today() - timedelta(days=10)).isoformat()),
            dict(cancelled_at=review.utc_naive()),
            dict(vocabulary_goal=None),
        ):
            with self.subTest(key=next(iter(values))):
                with self.app.app_context():
                    task = db.session.get(Task, self.id)
                    previous = {k: getattr(task, k) for k in values}
                self.change(**values)
                status = (
                    404 if "cancelled_at" in values else 409 if "vocabulary_goal" in values else 403
                )
                with self.no_writes():
                    self.assertIn(HOME.encode(), self.read(self.client, self.page, status).data)
                    self.call("state", status=status)
                    self.call("sync", {}, status=status)
                self.change(**previous)

    def test_audio_and_numeric_words_are_unavailable_without_claiming(self):
        for goal in ("listening", "comprehensive"):
            self.change(vocabulary_goal=goal)
            self.call("sync", {}, status=403)
        with self.app.app_context():
            DictationWord.query.filter_by(book_id=self.book, sequence=1).one().word = "13500"
            db.session.commit()
        for goal in ("reading", "writing"):
            self.change(vocabulary_goal=goal)
            self.assertIn("听音", self.read(self.client, self.page, 403).get_data(as_text=True))
            self.call("sync", {}, status=403)
        self.due("audio_form_recall")
        self.assertEqual(
            self.call("review/claim", {}, base=DAILY, status=403)["error"], "desktop_audio_required"
        )
        with self.app.app_context():
            self.assertFalse(VocabularyReviewSession.query.filter_by(student_id=self.uid).count())
            self.assertFalse(VocabularyLearningFlow.query.filter_by(student_id=self.uid).count())

    def test_desk_state_and_restored_queue_are_read_only_even_when_review_becomes_due(self):
        with self.no_writes():
            for _ in range(2):
                self.read(self.client, HOME)
                rows = self.read(self.client, "/api/practice/tasks").json["groups"]
                row = next(row for row in rows["teacher"] if row["id"] == self.id)
                self.assertTrue(row["desktop_words"])
                self.assertNotIn("url", row)
                self.read(self.client, self.page)
                self.read(self.client, DAILY)
                self.assertEqual(self.call("state")["stage"], "not_started")
                self.assertEqual(self.call("state", base=DAILY)["summary"]["review_due_count"], 0)
        flow = self.call("sync", {})["flow"]
        self.due()
        with self.no_writes():
            self.assertEqual(self.call("state")["flow"]["queue_token"], flow["queue_token"])
            self.assertEqual(self.call("state", base=DAILY)["summary"]["review_due_count"], 1)
        self.assertEqual(self.call("sync", {})["stage"], "learning")
        self.change(dictation_word_end=3)
        self.call("state", status=403)
        self.call("sync", {}, status=403)

    def finish(self, batch):
        return dict(**fields(batch, "session_id session_token queue_token"), duration_seconds=17)

    def test_preflight_wrong_correction_recovery_unsettled_reentry_and_replay(self):
        self.due()
        with self.no_writes():
            self.assertEqual(self.call("state")["stage"], "review_gate")
            self.assertEqual(self.call("sync", {})["stage"], "review_gate")
        batch = self.call("review/claim", {})["review"]
        item = batch["items"][0]
        self.assertNotIn("revealed_answer", item)
        with self.no_writes():
            for path in (self.page, DAILY):
                self.assertEqual(
                    self.call("state", base=path)["review"]["session_id"], batch["session_id"]
                )
            self.call(
                "review/settle", dict(self.finish(batch), session_token="unmatched"), status=404
            )
            self.call(
                "review/settle", dict(self.finish(batch), queue_token="unmatched"), status=409
            )
        body = {
            **fields(batch, "session_id session_token queue_token"),
            **fields(item, "review_item_id question_id word_id sense_id dimension"),
            "response_kind": "answer",
            "attempt_id": "due-first",
            "answer": "错误",
        }
        self.assertFalse(self.call("review/answers", body)["feedback"]["is_correct"])
        self.assertFalse(self.call("review/answers", body)["feedback"]["is_correct"])
        self.call("review/settle", self.finish(batch), status=409)
        correction = dict(body, attempt_id="due-fix", answer="太阳的")
        self.assertTrue(
            self.call("review/corrections", correction)["feedback"]["correction_is_correct"]
        )
        with self.no_writes():
            saved = self.call(
                "recover",
                dict(
                    kind="review/corrections",
                    **fields(correction, "session_id session_token review_item_id attempt_id"),
                ),
            )
            self.assertTrue(saved["recovered"])
            for path in (self.page, DAILY):
                state = self.call("state", base=path)
                self.assertEqual(state["stage"], "review")
                self.assertEqual(state["review"]["remaining_count"], 0)
        for seconds in (17, 55):
            result = self.call("review/settle", dict(self.finish(batch), duration_seconds=seconds))
            self.assertEqual(result["settlement"]["correct_count"], 0)
        self.assertEqual(self.call("state", base=DAILY)["summary"]["review_due_count"], 0)
        self.assertEqual(self.call("state")["stage"], "not_started")
        with self.app.app_context():
            self.assertEqual(
                VocabularyReviewSession.query.filter_by(student_id=self.uid).one().duration_seconds,
                17,
            )
            self.assertEqual(
                VocabularyReviewAttempt.query.filter_by(student_id=self.uid).count(), 2
            )
            self.assertEqual(
                VocabularyReviewSettlement.query.filter_by(student_id=self.uid).count(), 1
            )
            self.assertFalse(VocabularyLearningFlow.query.filter_by(student_id=self.uid).count())

    def test_stale_session_and_different_task_are_refused(self):
        self.due()
        batch = self.call("review/claim", {}, base=DAILY)["review"]
        self.call("review/settle", self.finish(batch), status=403)
        for days in (-1, 1):
            with self.app.app_context():
                session = db.session.get(VocabularyReviewSession, batch["session_id"])
                session.review_date = beijing_today() + timedelta(days=days)
                db.session.commit()
            self.call("review/settle", self.finish(batch), base=DAILY, status=403)

    def play(self, desktop, goal):
        if desktop:

            def submit(route, body):
                return self.call(route, body)
        else:
            client = self.signed_in("both", base="http://localhost")
            tid = str(self.tasks["both"])
            auth = self.headers(client, WEB + tid, web=True)
            self.assertEqual(client.get(self.page, headers=HEADERS).status_code, 404)

            def submit(route, body):
                response = client.post("/api" + WEB + tid + "/" + route, json=body, headers=auth)
                self.assertEqual(response.status_code, 200, route)
                return response.json

        flow = submit("sync", {})["flow"]
        for item in flow["familiarity"]:
            flow = submit(
                "familiarity", dict(queue_token=flow["queue_token"], word_id=item["word_id"])
            )["flow"]
        answers = {"月球的": "lunar", "晴朗的": "sunny", "lunar": "月球的", "sunny": "晴朗的"}
        for i in range(3):
            item = flow["current_question"]
            prompt = item["question"]["prompt"]
            expected = answers[prompt.get("word") or prompt["meaning"]]
            wrong = i == 1
            payload = dict(
                **fields(
                    item,
                    "question_id word_id sense_id dimension learning_question_id queue_item_id",
                ),
                answer="wrong" if wrong else expected,
                queue_token=flow["queue_token"],
                response_kind="answer",
                attempt_id=f"first-{i}",
                retry=item["retry"],
            )
            if desktop:
                self.call("answers", dict(payload, score=100), status=400)
                self.call("answers", dict(payload, queue_token="wrong"), status=409)
                self.call("answers", dict(payload, word_id=True), status=400)
            first = submit("answers", payload)["feedback"]
            self.assertEqual(first["is_correct"], not wrong)
            self.assertTrue(submit("answers", payload)["feedback"]["idempotent"])
            flow = submit("sync", {})["flow"]
            if flow["correction_required"]:
                self.assertTrue(wrong)
                fix = dict(
                    attempt_id="fix",
                    queue_token=flow["queue_token"],
                    learning_question_id=item["learning_question_id"],
                    answer=expected,
                )
                for _ in range(2):
                    self.assertTrue(submit("corrections", fix)["feedback"]["correction_is_correct"])
                if desktop:
                    with self.no_writes():
                        saved = self.call(
                            "recover",
                            dict(
                                kind="corrections", **fields(fix, "attempt_id learning_question_id")
                            ),
                        )
                        self.assertTrue(saved["recovered"])
                flow = submit("sync", {})["flow"]
        self.assertTrue(flow["completed"])
        finish = dict(queue_token=flow["queue_token"], duration_seconds=19)
        if desktop:
            with self.no_writes():
                self.assertTrue(self.call("state")["flow"]["completed"])
                self.call("settle", dict(finish, accuracy=100), status=400)
                self.call("settle", dict(finish, duration_seconds=-1), status=400)
        receipt = submit("settle", finish)["settlement"]
        # The caller did not receive the POST response. Reopening checks only state.
        if desktop:
            with self.no_writes():
                self.read(self.client, self.page)
                self.assertEqual(self.call("state")["settlement"], receipt)
                self.call("sync", {}, status=403)
                self.call("settle", dict(finish, queue_token="wrong"), status=409)
        again = submit("settle", dict(finish, duration_seconds=90))["settlement"]
        self.assertTrue(again.pop("already_settled"))
        self.assertEqual(again, receipt)
        self.assertEqual(receipt["vocabulary_goal"], goal)
        self.assertEqual(
            (
                receipt["accuracy"],
                receipt["correct_count"],
                receipt["total_count"],
                receipt["retry_count"],
            ),
            (50, 1, 2, 1),
        )
        return fields(
            receipt, "server_scored accuracy correct_count total_count retry_count dimensions"
        )

    def compare(self, goal):
        with self.app.app_context():
            Task.query.filter_by(dictation_book_id=self.book).update({"vocabulary_goal": goal})
            db.session.commit()
        self.assertEqual(self.play(False, goal), self.play(True, goal))
        with self.app.app_context():
            self.assertEqual(db.session.get(Task, self.id).actual_seconds, 19)
            self.assertEqual(
                VocabularyTaskSettlement.query.filter_by(student_id=self.uid).count(), 1
            )
            self.assertEqual(
                DictationRecord.query.filter_by(student_id=self.uid, task_id=self.id).count(), 3
            )

    def test_web_and_desktop_reading_replay_and_first_grade(self):
        self.compare("reading")

    def test_web_and_desktop_writing_replay_and_first_grade(self):
        self.compare("writing")
