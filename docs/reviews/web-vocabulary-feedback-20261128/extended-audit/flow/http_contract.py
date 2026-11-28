"""Reproduce the two-tab correction replay contract using isolated SQLite/HTTP."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))

from tests.test_practice_vocabulary_feedback import VocabularyWebFeedbackTest


def group_case(test):
    task_id, flow = test._group_choice(1, end=4)
    test._post("answers", test._question_payload(flow, task_id, wrong=True), task_id)
    pending = test._post("sync", task_id=task_id)["flow"]
    wrong = test._correction_payload(pending, "wrong", 1)
    saved = test._post("corrections", wrong, task_id)["feedback"]
    correct = test._correction_payload(pending, "intensive", 1)
    replay = test._post("corrections", correct, task_id)["feedback"]
    assert correct["attempt_id"] == wrong["attempt_id"]
    assert correct["answer"] != wrong["answer"]
    assert replay["idempotent"] is True
    assert replay["correction_is_correct"] is False
    assert replay["student_answer"] == "wrong"
    assert replay["correction_count"] == saved["correction_count"] == 1
    return {
        "path": "group", "local_text": "intensive", "submitted_correct_option_id": correct["answer"],
        "returned_saved_answer": replay["student_answer"], "idempotent": True,
        "correction_is_correct": False, "correction_count": 1,
    }


def review_case(test):
    review = test._claim_collocation_review()
    item = review["items"][0]
    payload = test._review_payload(review, item, "wrong", "synthetic-review-first")
    test._post("review/answers", payload)
    pending = test._post("review/claim")["review"]
    item = next(x for x in pending["items"] if x["review_item_id"] == item["review_item_id"])
    wrong = test._review_payload(pending, item, "wrong", "synthetic-correction-1")
    saved = test._post("review/corrections", wrong)["feedback"]
    target = item["question"]["prompt"]["target_word"]
    correct = dict(wrong, answer=test._browser_correction(item, target))
    replay = test._post("review/corrections", correct)["feedback"]
    assert correct["answer"] != wrong["answer"]
    assert replay["idempotent"] is True
    assert replay["correction_is_correct"] is False
    assert replay["correction_answer"] == "wrong"
    assert replay["correction_count"] == saved["correction_count"] == 1
    return {
        "path": "review", "local_text": target, "submitted_correct_option_id": correct["answer"],
        "returned_saved_answer": replay["correction_answer"], "idempotent": True,
        "correction_is_correct": False, "correction_count": 1,
    }


result = []
for case in (group_case, review_case):
    fixture = VocabularyWebFeedbackTest()
    fixture.setUp()
    try:
        result.append(case(fixture))
    finally:
        fixture.tearDown()
print(json.dumps({"scope": "Real Flask routes / isolated synthetic SQLite; no production", "cases": result}, indent=2))
