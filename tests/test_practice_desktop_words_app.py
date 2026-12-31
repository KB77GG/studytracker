"""D1.6 dedicated word operations. Run only in the private application harness."""

import json
import re
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import event

from api import dictation
from dictation_numeric import classify_numeric_dictation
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
from tests.desktop_receipt_cases import CLOSED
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

    def test_audio_numeric_and_review_entry_are_read_only(self):
        with self.app.app_context():
            DictationWord.query.filter_by(book_id=self.book, sequence=1).one().word = "13500"
            db.session.commit()
        for goal in ("listening", "comprehensive", "reading", "writing"):
            self.change(vocabulary_goal=goal)
            with self.no_writes():
                self.read(self.client, self.page)
                self.assertEqual(self.call("state")["stage"], "not_started")
        self.due("audio_form_recall")
        with self.no_writes():
            self.assertEqual(self.call("state")["stage"], "review_gate")
            self.assertEqual(self.call("state", base=DAILY)["stage"], "review_home")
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

    def batch_is_finished(self, settings, reason, status):
        self.due()
        with patch.dict(self.app.config, settings), self.no_writes():
            for path in (self.page, DAILY):
                self.assertEqual(self.read(self.client, path, 302).location, HOME)
                refused = self.call("review/claim", {}, base=path, status=status)
                self.assertEqual(refused["error"], reason)
            self.assertEqual(self.call("sync", {})["stage"], "review_gate")
            self.assertEqual(self.call("state", base=DAILY)["stage"], "review_home")
        batch = self.call("review/claim", {})["review"]
        with patch.dict(self.app.config, settings):
            self.assertEqual(self.call("state")["stage"], "review")
            self.call(
                "review/answers",
                {
                    **fields(batch, "session_id session_token queue_token"),
                    **fields(
                        batch["items"][0],
                        "review_item_id question_id word_id sense_id dimension",
                    ),
                    "response_kind": "answer",
                    "attempt_id": reason,
                    "answer": "太阳的",
                },
            )
            self.call("review/settle", self.finish(batch))
            self.assertEqual(self.call("state")["stage"], "not_started")
            refused = self.call("sync", {}, status=status)  # the assignment itself
            self.assertEqual(refused["error"], reason)

    def test_open_page_finishes_its_batch_during_a_pause(self):
        self.batch_is_finished(*CLOSED[0])

    def test_open_page_of_an_older_app_finishes_its_batch(self):
        self.batch_is_finished(*CLOSED[1])

    def test_assignment_goes_on_to_its_end_while_nothing_new_begins(self):
        self.call("sync", {})
        with patch.dict(self.app.config, CLOSED[0][0]), patch.object(self, "read"):
            self.assertEqual(self.play(True, "reading")["correct_count"], 1)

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

    def test_parent_sees_first_score_and_latest_meaning_answers_after_retry(self):
        from models import ParentStudentLink

        receipt = self.play(True, "reading")
        with self.app.app_context():
            name = db.session.get(Task, self.id).student_name
            parent = User(username="parent-" + name, password_hash="fixture", role=User.ROLE_PARENT)
            db.session.add(ParentStudentLink(parent=parent, student_name=name))
            db.session.commit()
            self.ids["parent"] = parent.id

        def remove_parent():
            with self.app.app_context():
                ParentStudentLink.query.filter_by(parent_id=self.ids["parent"]).delete()
                User.query.filter_by(id=self.ids["parent"]).delete()
                db.session.commit()

        self.addCleanup(remove_parent)
        visitor = self.app.test_client()
        headers = self.bearer("parent")
        path = f"/api/miniprogram/parent/tasks/{self.id}"

        def detail():
            with self.no_writes():
                response = visitor.get(path, headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("queue_token", response.text)
            self.assertNotIn("attempt_id", response.text)
            return response.json["detail"]

        result = detail()
        self.assertEqual(result["accuracy"], receipt["accuracy"])
        self.assertIn("首答 1/2 题正确", result["summary_text"])
        self.assertIn("最近作答", result["summary_text"])
        self.assertEqual(result["summary"]["correct_total"], 2)
        self.assertEqual(len(result["items"]), 2)
        for item in result["items"]:
            self.assertEqual(item["student_answer"], item["correct_answer"])
            self.assertEqual(item["correct_answer"], item["translation"])

        with self.no_writes():
            stats = visitor.get(
                "/api/miniprogram/parent/stats", query_string={"student_name": name}, headers=headers
            )
        self.assertEqual(stats.status_code, 200)
        summary = next(row for row in stats.json["recent"] if row["id"] == self.id)
        self.assertEqual(summary["result_summary"], result["summary_text"])
        self.assertEqual(summary["accuracy"], result["accuracy"])

        with self.app.app_context():
            row = DictationRecord.query.filter_by(task_id=self.id, is_first_attempt=False).one()
            word_id = row.word_id
            db.session.get(DictationWord, word_id).translation = "更新后的词义"
            db.session.commit()
        items = {item["id"]: item for item in detail()["items"]}
        original = items[f"word-{word_id}"]
        self.assertEqual(original["correct_answer"], original["student_answer"])
        self.assertNotEqual(original["correct_answer"], "更新后的词义")

        with self.app.app_context():
            row = DictationRecord.query.filter_by(task_id=self.id, is_first_attempt=False).one()
            row.attempt_id = "unmatched"
            db.session.commit()
        items = {item["id"]: item for item in detail()["items"]}
        self.assertEqual(items[f"word-{word_id}"]["correct_answer"], "暂无可核对的答案")

    def test_teacher_review_displays_zero_scores_and_leaves_ungraded_fields_empty(self):
        teacher = self.signed_in("teacher", base="http://localhost")
        for accuracy, completion in ((None, None), (0, 0), (0, 100), (50, 100)):
            with self.subTest(accuracy=accuracy, completion=completion):
                self.change(accuracy=accuracy, completion_rate=completion)
                review = teacher.get(f"/tasks/{self.id}/review")
                self.assertEqual(review.status_code, 200)
                for field, expected in (("accuracy", accuracy), ("completionRate", completion)):
                    value = re.search(rf'id="{field}" value="([^"]*)"', review.text)[1]
                    if expected is None:
                        self.assertEqual(value, "")
                    else:
                        self.assertTrue(value, field)
                        self.assertEqual(float(value), expected)

    def test_web_and_desktop_writing_replay_and_first_grade(self):
        self.compare("writing")

    def audio_root(self):
        for name in (
            "_generate_tts_to_cache",
            "_tts_provider_audio",
            "_youdao_tts",
            "_proxy_tts_for_word",
        ):
            self.enterContext(
                patch.object(dictation, name, side_effect=AssertionError("No generation"))
            )
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(self.app.config, UPLOAD_FOLDER=str(root)))
        return root

    def clip(self, url, status=200, method="GET", headers=HEADERS, client=None, **kw):
        with self.no_writes():
            r = (client or self.client).open(
                url, base_url=LAB, headers=headers, method=method, **kw
            )
            self.assertEqual(r.status_code, status)
            if status in (200, 206):
                self.assertIn("no-store", r.headers["Cache-Control"])
                self.assertNotIn("Content-Disposition", r.headers)
                self.assertNotIn("ETag", r.headers)
                self.assertNotIn("Last-Modified", r.headers)
                self.assertNotIn("lunar", str(r.headers))
            return r.get_data()

    def audio_flow(self, text="lunar", goal="listening", **values):
        self.change(vocabulary_goal=goal, dictation_word_end=1)
        with self.app.app_context():
            DictationWord.query.filter_by(book_id=self.book, sequence=1).update(
                dict(word=text, **values)
            )
            db.session.commit()
        return self.call("sync", {})["flow"]

    def viewed(self, flow):
        next_word = next(w for w in flow["familiarity"] if not w["viewed"])
        return self.call(
            "familiarity", dict(queue_token=flow["queue_token"], word_id=next_word["word_id"])
        )["flow"]

    def attempt(self, flow, answer, attempt):
        item = flow["current_question"]
        return dict(
            **fields(
                item, "question_id word_id sense_id dimension learning_question_id queue_item_id"
            ),
            answer=answer,
            queue_token=flow["queue_token"],
            response_kind="answer",
            attempt_id=attempt,
            retry=item["retry"],
        )

    def test_media_scope_headers_range_and_revocation(self):
        root = self.audio_root()
        bound = root / "dictation" / "lunar.mp3"
        bound.parent.mkdir()
        bound.write_bytes(b"ID3x" + bytes(range(128)))
        flow = self.audio_flow(audio_us=str(bound))
        url = flow["familiarity"][0]["audio_tts_url"]
        self.assertRegex(url, "^" + self.page + "/audio/[a-f0-9]{64}$")
        for _ in range(2):
            self.assertEqual(self.clip(url), bound.read_bytes())
            self.assertEqual(self.clip(url, method="HEAD"), b"")
        self.assertEqual(
            self.clip(url, 206, headers={**HEADERS, "Range": "bytes=4-7"}), bytes(range(4))
        )
        self.clip(url, 416, headers={**HEADERS, "Range": "bytes=500-600"})
        self.clip(url, 404, headers={})
        self.clip(url, 409, headers={**HEADERS, "X-Practice-Identity": "other"})
        self.clip(url, 400, data=b"hidden")
        self.clip(url, 400, method="HEAD", data=b"hidden")
        self.clip(url, 404, method="POST")
        self.clip(url, 405, method="OPTIONS")
        self.clip(url + "?word=1", 400)
        self.clip(url[:-1] + "z", 400)
        self.clip(url[:-64] + "0" * 64, 403)
        self.clip(url.replace(self.page, DAILY), 403)
        self.clip(url, 404, client=self.signed_in("both"))
        self.clip(url, 401, client=self.app.test_client())
        self.clip("/api/dictation/words/1/tts", 404)
        self.clip("/api/dictation/tts?word=1", 404)
        self.clip("/uploads/dictation/lunar.mp3", 404)
        self.assertEqual(self.client.get(url, headers=HEADERS).status_code, 404)
        for key, value, status in (
            ("PRACTICE_DESKTOP_USER_IDS", "", 403),
            ("PRACTICE_VOCABULARY_WEB_ENABLED", False, 404),
            ("PRACTICE_DESKTOP_ENABLED", False, 404),
        ):
            with patch.dict(self.app.config, {key: value}):
                self.clip(url, status)
        self.change(date=(beijing_today() + timedelta(days=1)).isoformat())
        self.clip(url, 403)
        self.change(date=beijing_today().isoformat(), dictation_word_end=2)
        self.clip(url, 403)
        self.change(dictation_word_end=1, practice_student_id=self.profile_ids[-1])
        self.clip(url, 403)
        self.change(cancelled_at=review.utc_naive())
        self.clip(url, 404)
        self.assertFalse((root / "tts_cache").exists())

    def test_familiarity_only_viewed_and_next_and_no_foreign_recordings(self):
        root = self.audio_root()
        other = root / "foreign.mp3"
        other.write_bytes(b"ID3-not-a-dictionary-recording")
        folder = root / "dictation"
        folder.mkdir()
        link = folder / "link.mp3"
        link.symlink_to(other)
        with self.app.app_context():
            DictationWord.query.filter_by(book_id=self.book).update(
                {"audio_us": str(link), "audio_uk": str(folder / "../foreign.mp3")}
            )
            db.session.commit()
        flow = self.call("sync", {})["flow"]
        self.assertEqual(set(flow["familiarity"][1]), {"word_id", "viewed"})
        url = flow["familiarity"][0]["audio_tts_url"]
        self.clip(url, 404)
        self.assertFalse((root / "tts_cache").exists())
        second = self.viewed(flow)
        self.clip(url, 403)
        for item in second["familiarity"]:
            self.clip(item["audio_tts_url"], 404)
        self.assertEqual(self.viewed(second)["current_question"]["mode"], "en_to_zh")

    def test_numeric_exact_cache_unavailable_recovery_and_result(self):
        self.audio_root()
        text = "£12.50"
        flow = self.viewed(self.audio_flow(text, "writing", translation=""))
        q = flow["current_question"]
        self.assertEqual(q["question"]["answer_type"], "numeric")
        self.assertEqual(q["mode"], "audio_to_en")
        self.assertNotIn(text, json.dumps(flow, ensure_ascii=False))
        self.assertNotIn("phonetic", q["question"]["prompt"])
        url = q["question"]["prompt"]["audio_tts_url"]
        with self.app.app_context():
            spoken = dictation._dictation_tts_text(classify_numeric_dictation(text)["tts_text"])
            raw = dictation._dictation_tts_cache_path("kokoro", text)
            correct = dictation._dictation_tts_cache_path("kokoro", text, spoken)
            raw.write_bytes(b"ID3-old")
        self.clip(url, 404)
        payload = self.attempt(flow, text, "numeric-first")
        for body in (payload, dict(payload, response_kind="forgot", answer="")):
            with self.no_writes():
                self.assertEqual(
                    self.call("answers", body, status=409)["error"], "audio_unavailable"
                )
        self.assertEqual(self.call("state")["flow"]["current_question"], q)
        correct.write_bytes(b"ID3-current")
        self.assertEqual(self.clip(url), correct.read_bytes())
        data = self.call("answers", payload)["feedback"]
        self.assertTrue(data["is_correct"])
        self.clip(url, 403)
        replay = data["answer_feedback"]["audio_tts_url"]
        self.assertEqual(self.clip(replay), correct.read_bytes())
        correct.unlink()
        self.assertTrue(self.call("answers", payload)["feedback"]["idempotent"])
        finish = dict(queue_token=flow["queue_token"], duration_seconds=7)
        self.assertEqual(self.call("settle", finish)["settlement"]["accuracy"], 100)
        self.clip(replay, 403)
        self.assertTrue(self.call("settle", finish)["already_settled"])
        self.assertEqual(raw.read_bytes(), b"ID3-old")

    def test_legacy_numeric_snapshot_keeps_legacy_cache(self):
        self.audio_root()
        text = "09:30"
        flow = self.viewed(self.audio_flow(text, "reading", translation=""))
        with self.app.app_context():
            q = db.session.get(
                VocabularyLearningQuestion, flow["current_question"]["learning_question_id"]
            )
            q.question_snapshot_json = q.question_snapshot_json.replace("?numeric=1", "")
            db.session.commit()
            path = dictation._dictation_tts_cache_path("dashscope", text)
            path.write_bytes(b"ID3-existing")
        self.clip(flow["current_question"]["question"]["prompt"]["audio_tts_url"], 403)
        prompt = self.call("state")["flow"]["current_question"]["question"]["prompt"]
        self.assertEqual(self.clip(prompt["audio_tts_url"]), path.read_bytes())

    def test_due_audio_only_current_session_no_future_or_cross_user(self):
        root = self.audio_root()
        self.due("audio_form_recall")
        with self.app.app_context():
            user = db.session.get(User, self.uid)
            word = DictationWord.query.filter_by(book_id=self.book, sequence=3).one()
            m = ensure_mastery(user, word, ensure_word_sense(word))
            m.audio_form_recall_stage = 0
            m.audio_form_recall_next_due_at = review.utc_naive() - timedelta(days=1)
            m.audio_form_recall_last_answered_at = review.utc_naive() - timedelta(days=3)
            db.session.commit()
        batch = self.call("review/claim", {})["review"]
        self.assertEqual(batch["total_count"], 2)
        self.assertEqual(len(batch["items"]), 1)
        self.assertEqual(batch["items"], batch["words"])
        item = batch["items"][0]
        self.assertNotIn("solar", json.dumps(item))
        self.assertNotIn("windy", json.dumps(item))
        url = item["question"]["prompt"]["audio_tts_url"]
        self.clip(url, 404)
        self.clip(url.replace(self.page, DAILY), 403)
        daily = self.call("state", base=DAILY)["review"]["items"][0]["question"]["prompt"][
            "audio_tts_url"
        ]
        self.clip(daily, 403, client=self.signed_in("both"))
        body = {
            **fields(batch, "session_id session_token queue_token"),
            **fields(item, "review_item_id question_id word_id sense_id dimension"),
            "response_kind": "answer",
            "attempt_id": "due-audio",
            "answer": "wrong",
        }
        with self.no_writes():
            self.assertEqual(
                self.call("review/answers", body, status=409)["error"], "audio_unavailable"
            )
        with self.app.app_context():
            rows = db.session.get(VocabularyReviewSession, batch["session_id"]).items
            future = rows[1].id
            answer = db.session.get(DictationWord, item["word_id"]).word
            path = dictation._dictation_tts_cache_path("kokoro", answer)
        self.assertTrue(path.is_relative_to(root))
        path.write_bytes(b"ID3-bound")
        self.assertEqual(self.clip(daily), self.clip(url))
        self.call("review/answers", dict(body, review_item_id=future), status=409)
        result = self.call("review/answers", body)
        self.clip(url, 403)
        self.clip(daily, 403)
        self.assertFalse(result["feedback"]["is_correct"])
        self.clip(result["feedback"]["answer_feedback"]["audio_tts_url"])
        correction = result["review"]["items"][0]["question"]["prompt"]["audio_tts_url"]
        self.clip(correction)
        self.assertTrue(
            self.call("review/corrections", dict(body, attempt_id="fix", answer=answer))[
                "feedback"
            ]["correction_is_correct"]
        )
        self.clip(correction, 403)
        latest = self.call("state", base=DAILY)["review"]["items"][-1]
        self.assertEqual(latest["review_item_id"], future)
        with self.app.app_context():
            db.session.get(VocabularyReviewSession, batch["session_id"]).review_date = (
                beijing_today() - timedelta(days=1)
            )
            db.session.commit()
        self.clip(latest["question"]["prompt"]["audio_tts_url"], 403)

    def replace_clip(self, sequence, text, recording):
        with self.app.app_context():
            DictationWord.query.filter_by(book_id=self.book, sequence=sequence).update(
                dict(word=text, audio_us=str(recording))
            )
            db.session.commit()

    def test_changed_catalog_does_not_retarget_a_frozen_number(self):
        root = self.audio_root() / "dictation"
        root.mkdir()
        before, after = root / "old.mp3", root / "new.mp3"
        before.write_bytes(b"ID3-before")
        after.write_bytes(b"ID3-after")
        flow = self.audio_flow("4.30", translation="", audio_us=str(before))
        familiar = flow["familiarity"][0]["audio_tts_url"]
        self.replace_clip(1, "£16.50", after)
        self.clip(familiar, 404)
        self.replace_clip(1, "4.30", before)
        self.assertEqual(self.clip(familiar), before.read_bytes())
        flow = self.viewed(flow)
        url = flow["current_question"]["question"]["prompt"]["audio_tts_url"]
        payload = self.attempt(flow, "4.3", "unchanged")
        self.replace_clip(1, "£16.50", after)
        self.clip(url, 404)
        with self.no_writes():
            self.call("answers", payload, status=409)
        self.replace_clip(1, "4.30", before)
        self.assertEqual(self.clip(url), before.read_bytes())
        saved = self.call("answers", payload)["feedback"]
        self.assertTrue(saved["is_correct"])
        self.replace_clip(1, "£16.50", after)
        self.clip(saved["answer_feedback"]["audio_tts_url"], 404)
        self.assertTrue(self.call("answers", payload)["feedback"]["idempotent"])

    def test_changed_review_word_does_not_misgrade_or_lose_saved_attempt(self):
        root = self.audio_root() / "dictation"
        root.mkdir()
        path = root / "bound.mp3"
        path.write_bytes(b"ID3-bound")
        self.due("audio_form_recall")
        batch = self.call("review/claim", {}, base=DAILY)["review"]
        item = batch["items"][0]
        body = {
            **fields(batch, "session_id session_token queue_token"),
            **fields(item, "review_item_id question_id word_id sense_id dimension"),
            "response_kind": "answer",
            "attempt_id": "review-clip",
            "answer": "solar",
        }
        url = item["question"]["prompt"]["audio_tts_url"]
        self.replace_clip(4, "changed", path)
        self.clip(url, 404)
        with self.no_writes():
            self.call("review/answers", body, base=DAILY, status=409)
        self.replace_clip(4, "solar", path)
        self.clip(url)
        self.assertTrue(self.call("review/answers", body, base=DAILY)["feedback"]["is_correct"])
        self.replace_clip(4, "changed", path)
        self.assertTrue(self.call("review/answers", body, base=DAILY)["feedback"]["idempotent"])

    def compare_audio(self, goal):
        root = self.audio_root() / "dictation_audio"
        root.mkdir()
        with self.app.app_context():
            Task.query.filter_by(dictation_book_id=self.book).update({"vocabulary_goal": goal})
            expected = {}
            for word in (
                DictationWord.query.filter_by(book_id=self.book)
                .order_by(DictationWord.sequence)
                .limit(2)
            ):
                if word.sequence == 2:
                    word.word, word.translation = "09:30", ""
                path = root / f"{word.sequence}.mp3"
                path.write_bytes(b"ID3-recording" + bytes([word.sequence]))
                word.audio_uk = str(path)
                expected[word.id] = word.word, word.translation, path.read_bytes()
            db.session.commit()
        client = self.signed_in("both", base="http://localhost")
        tid = str(self.tasks["both"])
        auth = self.headers(client, WEB + tid, web=True)

        def browser(route, body):
            resp = client.post("/api" + WEB + tid + "/" + route, json=body, headers=auth)
            self.assertEqual(resp.status_code, 200, route)
            return resp.json

        def run(submit, desktop):
            history = []
            flow = submit("sync", {})["flow"]
            for _ in range(2):
                item = next(i for i in flow["familiarity"] if not i["viewed"])
                if desktop:
                    self.assertEqual(self.clip(item["audio_tts_url"]), expected[item["word_id"]][2])
                flow = submit(
                    "familiarity", dict(queue_token=flow["queue_token"], word_id=item["word_id"])
                )["flow"]
            while not flow["completed"]:
                self.assertLess(len(history), 6)
                q = flow["current_question"]
                word, meaning, clip = expected[q["word_id"]]
                if q["mode"].startswith("audio"):
                    self.assertNotIn(word, json.dumps(flow, ensure_ascii=False))
                    url = q["question"]["prompt"]["audio_tts_url"]
                    if desktop:
                        self.assertEqual(self.clip(url), clip)
                    else:
                        self.assertTrue(url.startswith("/dictation/words/"))
                answer = meaning if q["mode"] == "audio_to_zh" else word
                payload = self.attempt(flow, answer, "listen-" + str(len(history)))
                result = submit("answers", payload)["feedback"]
                self.assertTrue(result["is_correct"])
                self.assertTrue(submit("answers", payload)["feedback"]["idempotent"])
                if desktop:
                    self.assertEqual(self.clip(result["answer_feedback"]["audio_tts_url"]), clip)
                history.append((word, q["mode"], q["dimension"], result["revealed_answer"]))
                flow = submit("sync", {})["flow"]
            finish = dict(queue_token=flow["queue_token"], duration_seconds=15)
            score = submit("settle", finish)["settlement"]
            self.assertTrue(submit("settle", finish)["already_settled"])
            self.assertEqual(score["accuracy"], 100)
            self.assertEqual(score["total_count"], 3 if goal == "listening" else 2)
            return history, fields(
                score,
                "server_scored vocabulary_goal dimensions correct_count total_count retry_count accuracy",
            )

        self.assertEqual(run(browser, False), run(self.call, True))

    def test_web_and_desktop_listening_and_number(self):
        self.compare_audio("listening")

    def test_web_and_desktop_comprehensive_and_number(self):
        self.compare_audio("comprehensive")
