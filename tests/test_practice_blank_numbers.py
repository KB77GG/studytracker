"""Blank answers stay in wrong_numbers and are also named in blank_numbers.

Released mini programs, score-record notes and mock exams read wrong_numbers as
"every question that did not score"; an all-blank paper must never look all correct.
"""

import json
import unittest
from pathlib import Path

from services.ielts_practice_scoring import grade_listening_test_answers, grade_reading_test_answers

ROOT = Path(__file__).resolve().parents[1]


def _load(kind, test_id):
    folder = "reading_tests" if kind == "reading" else "listening_tests"
    return json.loads((ROOT / "static" / folder / f"{test_id}.json").read_text(encoding="utf-8"))


class BlankNumbersTest(unittest.TestCase):
    def test_all_blank_reading_paper_lists_every_question_as_wrong_and_blank(self):
        grade = grade_reading_test_answers(_load("reading", "ielts10_test1_reading"), {})
        self.assertEqual((grade["correct"], grade["total"]), (0, 40))
        self.assertEqual(len(grade["wrong_numbers"]), 40)
        self.assertEqual(grade["blank_numbers"], grade["wrong_numbers"])

    def test_answered_mistakes_are_wrong_but_not_blank(self):
        payload = _load("reading", "ielts10_test1_reading")
        first = payload["passages"][0]["groups"][0]["questions"][0]
        number = first["number"]
        key = str(first.get("id") or number)  # Reading answers are keyed by question id.
        grade = grade_reading_test_answers(payload, {key: "definitely-not-the-answer"})
        self.assertIn(number, grade["wrong_numbers"])
        self.assertNotIn(number, grade["blank_numbers"])
        self.assertEqual(len(grade["wrong_numbers"]), 40)
        self.assertEqual(len(grade["blank_numbers"]), 39)

    def test_all_blank_listening_paper_lists_every_question_as_wrong_and_blank(self):
        grade = grade_listening_test_answers(_load("listening", "ielts10_test1"), {})
        self.assertEqual(grade["correct"], 0)
        self.assertTrue(grade["wrong_numbers"])
        self.assertEqual(grade["blank_numbers"], grade["wrong_numbers"])


if __name__ == "__main__":
    unittest.main()
