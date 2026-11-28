"""Exact saved-correction reads through authenticated HTTP and isolated SQLite."""

import unittest

from sqlalchemy import event

from models import VocabularyLearningQuestion, VocabularyReviewAttempt, db
from tests import test_practice_vocabulary_feedback as fixture


class VocabularyWebCorrectionRecoveryTest(unittest.TestCase):
    setUp = fixture.VocabularyWebFeedbackTest.setUp
    tearDown = fixture.VocabularyWebFeedbackTest.tearDown
    _task = fixture.VocabularyWebFeedbackTest._task
    _post = fixture.VocabularyWebFeedbackTest._post
    _view = fixture.VocabularyWebFeedbackTest._view
    _question_payload = fixture.VocabularyWebFeedbackTest._question_payload
    _browser_correction = fixture.VocabularyWebFeedbackTest._browser_correction
    _group_choice = fixture.VocabularyWebFeedbackTest._group_choice
    _correction_payload = fixture.VocabularyWebFeedbackTest._correction_payload
    _claim_collocation_review = fixture.VocabularyWebFeedbackTest._claim_collocation_review
    _assert_hidden = fixture.VocabularyWebFeedbackTest._assert_hidden
    _review_payload = fixture.VocabularyWebFeedbackTest._review_payload

    def _group_wrong(self):
        task_id, flow = self._group_choice(1, end=4)
        self._post("answers", self._question_payload(flow, task_id, wrong=True), task_id)
        pending = self._post("sync", task_id=task_id)["flow"]
        correction = self._correction_payload(pending, "wrong", 1)
        self._post("corrections", correction, task_id)
        return task_id, correction

    def test_group_exhausted_feedback_recovers_exact_old_question_without_writes(self):
        task_id, correction = self._group_wrong()
        pending = self._post("sync", task_id=task_id)["flow"]
        correction = self._correction_payload(pending, "still-wrong", 2)
        self._post("corrections", correction, task_id)
        statements = []
        with self.app.app_context():
            def capture(_conn, _cursor, statement, *_args):
                statements.append(statement)

            event.listen(db.engine, "before_cursor_execute", capture)
            try:
                result = self._post("recover", dict(correction, kind="corrections"), task_id)
            finally:
                event.remove(db.engine, "before_cursor_execute", capture)
            stored = db.session.get(VocabularyLearningQuestion, correction["learning_question_id"])
            self.assertFalse(stored.first_is_correct)
            self.assertEqual(stored.correction_count, 2)
        self.assertTrue(result["recovered"])
        self.assertEqual(result["stage"], "feedback")
        self.assertEqual(result["question"]["learning_question_id"], correction["learning_question_id"])
        self.assertEqual(result["feedback"]["student_answer"], "still-wrong")
        self.assertTrue(result["feedback"]["correction_exhausted"])
        self.assertFalse(result["feedback"]["correction_is_correct"])
        self.assertEqual(result["feedback"]["revealed_answer"], result["question"]["revealed_answer"])
        self.assertNotIn("flow", result)
        self.assertFalse(any(s.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for s in statements))

    def test_group_unknown_attempt_and_other_task_never_reveal_answer(self):
        task_id, correction = self._group_wrong()
        for payload, destination in (
            (dict(correction, attempt_id="never-saved"), task_id),
            (correction, self._task("comprehensive", start=1, end=4)),
        ):
            result = self._post("recover", dict(payload, kind="corrections"), destination)
            self.assertEqual(result, {"ok": True, "recovered": False})

    def test_recovery_preserves_flag_csrf_and_identity_gates(self):
        task_id, correction = self._group_wrong()
        url = f"/api/practice/vocabulary/tasks/{task_id}/recover"
        payload = dict(correction, kind="corrections")
        for headers, status in (
            ({}, 403),
            ({**self.web_headers, "X-Practice-Identity": "another-student"}, 409),
        ):
            response = self.client.post(url, json=payload, headers=headers)
            self.assertEqual(response.status_code, status)
            self.assertNotIn("question", response.get_json())
        self.app.config["PRACTICE_VOCABULARY_WEB_ENABLED"] = False
        self._post("recover", payload, task_id, expected=403)

    def test_recovery_rejects_unsupported_kind_and_invalid_identifiers(self):
        for payload in (
            {"kind": "answers", "attempt_id": "x"},
            {"kind": "corrections", "attempt_id": "x", "learning_question_id": True},
            {"kind": "corrections", "attempt_id": "x", "learning_question_id": 1.5},
            {"kind": "corrections", "attempt_id": "x", "learning_question_id": 10**30},
            {"kind": "corrections", "attempt_id": "", "learning_question_id": 1},
        ):
            self._post("recover", payload, expected=400)

    def test_review_recovers_each_exact_attempt_even_after_later_correction(self):
        review = self._claim_collocation_review()
        item = review["items"][0]
        payload = self._review_payload(review, item, "wrong", "first-answer")
        self._post("review/answers", payload)
        corrections = []
        for count in (1, 2):
            correction = dict(payload, answer=f"wrong-{count}", attempt_id=f"correction-{count}")
            self._post("review/corrections", correction)
            corrections.append(correction)
        for count, correction in enumerate(corrections, 1):
            result = self._post("recover", dict(correction, kind="review/corrections"))
            feedback = result["feedback"]
            self.assertTrue(result["recovered"])
            self.assertEqual(result["stage"], "review_feedback")
            self.assertEqual(result["question"]["review_item_id"], item["review_item_id"])
            self.assertEqual(feedback["student_answer"], f"wrong-{count}")
            self.assertEqual(feedback["correction_answer"], f"wrong-{count}")
            self.assertEqual(feedback["correction_count"], count)
            self.assertEqual(feedback["correction_exhausted"], count == 2)
        with self.app.app_context():
            self.assertEqual(VocabularyReviewAttempt.query.count(), 3)

    def test_review_missing_attempt_is_private_and_token_is_required(self):
        review = self._claim_collocation_review()
        item = review["items"][0]
        payload = self._review_payload(review, item, "wrong", "never-saved")
        payload["kind"] = "review/corrections"
        self.assertEqual(self._post("recover", payload), {"ok": True, "recovered": False})
        self._post("recover", dict(payload, session_token="wrong-token"), expected=404)


if __name__ == "__main__":
    unittest.main()
