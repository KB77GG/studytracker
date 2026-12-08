"""Normal web learning to next-morning review through the real Flask app."""

import json
import unittest

from models import VocabularyReviewItem, VocabularyReviewSession, db
from tests.vocabulary_review_web_e2e_support import VocabularyReviewWebSandbox

API = "/api/practice/vocabulary/review"


class VocabularyReviewWebJourneyTest(unittest.TestCase):
    def setUp(self):
        self.s = VocabularyReviewWebSandbox()
        self.addCleanup(self.s.close)

    def test_normal_learning_mistake_is_first_next_morning_and_old_results_stay_unchanged(self):
        s = self.s
        result = s.complete_normal_task_with_one_error()
        self.assertEqual(result["stage"], "result")
        yesterday = s.client.get(API + "/summary").get_json()["summary"]
        self.assertEqual(yesterday["due_count"], 0)
        original = s.original_vocabulary_snapshot()
        s.seed_old_backlog()
        s.set_time("2026-11-02T08:00:00+08:00")

        boot = s.boot(
            f"/practice/vocabulary/review?return_to=/practice/vocabulary/tasks/{s.task_id}"
        )
        self.assertTrue(boot["review_only"])
        self.assertEqual(boot["return_url"], f"/practice/vocabulary/tasks/{s.task_id}")
        state = s.client.get(API + "/state").get_json()
        self.assertEqual(state["stage"], "review_home")
        self.assertGreater(state["summary"]["due_count"], 20)
        with s.app.app_context():
            self.assertEqual(VocabularyReviewSession.query.count(), 0)

        review = s.post(API + "/review/claim")["review"]
        self.assertEqual(len(review["items"]), 20)
        self.assertEqual(review["items"][0]["word_id"], s.word_id)
        self.assertEqual(review["items"][0]["dimension"], "form_recall")
        self.assertEqual(s.original_vocabulary_snapshot(), original)
        for item in review["items"]:
            self.assertNotIn("revealed_answer", item)
            with s.app.app_context():
                stored = db.session.get(VocabularyReviewItem, item["review_item_id"])
                expected = json.loads(stored.answer_payload_json)
            response = s.post(
                API + "/review/answers",
                {
                    **{
                        key: item[key]
                        for key in (
                            "review_item_id",
                            "question_id",
                            "word_id",
                            "sense_id",
                            "dimension",
                        )
                    },
                    "session_id": review["session_id"],
                    "session_token": review["session_token"],
                    "queue_token": review["queue_token"],
                    "attempt_id": f"web-e2e-review-{item['review_item_id']}",
                    "answer": expected.get("answer_option_id") or expected["answer"],
                },
            )
            self.assertTrue(response["feedback"]["is_correct"])

        payload = {
            "session_id": review["session_id"],
            "session_token": review["session_token"],
            "queue_token": review["queue_token"],
            "duration_seconds": 90,
        }
        settled = s.post(API + "/review/settle", payload)
        self.assertEqual(settled["stage"], "review_done")
        self.assertEqual(
            s.post(API + "/review/settle", payload)["settlement"], settled["settlement"]
        )
        self.assertEqual(s.original_vocabulary_snapshot(), original)
        self.assertEqual(s.client.get(API + "/state").get_json()["stage"], "review_home")
        with s.app.app_context():
            self.assertEqual(VocabularyReviewSession.query.count(), 1)
        next_review = s.post(API + "/review/claim")["review"]
        self.assertNotEqual(next_review["session_id"], review["session_id"])
        self.assertNotIn(s.word_id, [item["word_id"] for item in next_review["items"]])
        self.assertEqual(s.original_vocabulary_snapshot(), original)
        self.assertFalse(s.outbound_attempts)

    def test_review_entry_survives_completed_task_and_no_current_assignment(self):
        s = self.s
        s.prepare_review_day()
        task = s.client.get(f"/practice/vocabulary/tasks/{s.task_id}")
        self.assertEqual(task.status_code, 200)
        self.assertIn("今日错词复习", task.get_data(as_text=True))
        self.assertTrue(s.task_boot["csrf_token"])
        practice = s.client.get("/practice")
        self.assertEqual(practice.status_code, 200)
        self.assertIn("/practice/vocabulary/review", practice.get_data(as_text=True))
        tasks = s.client.get("/api/practice/tasks").get_json()
        self.assertTrue(tasks["ok"])
        self.assertEqual(s.boot("/practice/vocabulary/review")["stage"], "booting")
        other = s.clients["other"].get(API + "/summary")
        self.assertEqual(other.status_code, 200)
        self.assertEqual(other.get_json()["summary"]["due_count"], 0)
        self.assertFalse(s.outbound_attempts)


if __name__ == "__main__":
    unittest.main()
