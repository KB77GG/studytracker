import json
import unittest
from pathlib import Path

from scripts.build_reading_test_practice import build_tests
from services.ielts_practice_scoring import grade_reading_test_answers

PAPER = Path(__file__).resolve().parents[1] / "static/reading_jijing/reading_jijing_92_test_58.json"


def rebuild(*, book=92, **changes):
    question = {
        "id": 31054,
        "number": 30,
        "title": "Bondi beach area holds many contemporary hotels",
        "display_answer": "C",
        "option": [
            {"title": "T", "content": "TRUE"},
            {"title": "F", "content": "FALSE"},
            {"title": "NG", "content": "NOT GIVEN"},
        ],
        "locating_words": [{"locating_word": "hotels"}, {"locating_word": "contemporary hotels"}],
        **changes,
    }
    part = {
        "content": {
            "G": "Many popular cafes, restaurants, and hotels, with views of the contemporary beach."
        },
        "question": [{"group_id": 7361, "type": 1, "list": [question]}],
    }
    raw = {
        "entries": [{"part_id": 2513, "book": book, "test": 58, "passage": 3}],
        "parts": {"jijing": {"2513": part}},
    }
    payload = build_tests(raw, "jijing")[f"reading_jijing_{book}_test_58"]
    return payload["passages"][0]["groups"][0]["questions"][0]


class ReadingJijingCorrectionsTest(unittest.TestCase):
    def test_rebuild_fixes_only_the_reviewed_source(self):
        item = rebuild()
        self.assertEqual(item["answer"], "NOT GIVEN")
        self.assertEqual(item["answers"], ["NOT GIVEN"])
        self.assertIn("contemporary", item["analysis"])
        self.assertEqual(item["locating_words"], [{"locating_word": "hotels"}])
        for change in ({"book": 91}, {"id": 31055}, {"title": "Changed"}, {"number": 31}):
            with self.subTest(change=change):
                self.assertEqual(rebuild(**change)["answer"], "C")
        self.assertEqual(rebuild(display_answer="TRUE")["answer"], "TRUE")

    def test_published_question_and_choice_grading(self):
        paper = json.loads(PAPER.read_text(encoding="utf-8"))
        group = paper["passages"][2]["groups"][0]
        question = next(q for q in group["questions"] if q["id"] == 31054)
        self.assertEqual(question["number"], 30)
        rebuilt = rebuild()
        for key in ("answer", "answers", "analysis"):
            self.assertEqual(question[key], rebuilt[key])
        for choice, expected in (("T", 0), ("F", 0), ("NG", 1), ("NOT GIVEN", 1), ("C", 0)):
            with self.subTest(choice=choice):
                grade = grade_reading_test_answers(paper, {"31054": choice})
                self.assertEqual(grade["correct"], expected)
