"""Unit tests for Reading Study 精读判分 (api/reading_study_scoring.py).

Run standalone:
    .venv/bin/python -m unittest tests.test_reading_study_scoring -v
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.reading_study_glossary import resolve_role  # noqa: E402
from api.reading_study_scoring import (  # noqa: E402
    clean_marks,
    labels_payload,
    locate_reference_spans,
    score_sentence,
    tokenize,
)

# Shared with tests/test_reading_study_marking.js so both tokenizers stay in sync.
TOKEN_CASES = {
    "The cutting of huge figures or 'geoglyphs' into the earth has taken place.": [
        "The",
        "cutting",
        "of",
        "huge",
        "figures",
        "or",
        "geoglyphs",
        "into",
        "the",
        "earth",
        "has",
        "taken",
        "place",
    ],
    "It's a well-known fact — 3,000 years’ worth of Māori art.": [
        "It's",
        "a",
        "well-known",
        "fact",
        "3",
        "000",
        "years",
        "worth",
        "of",
        "Māori",
        "art",
    ],
}


def _sentence(text: str, structure: list[tuple[str, str, int]]) -> dict:
    return {
        "id": "A-01",
        "sentence": text,
        "structure": [
            {"text": part, "role": role, "level": level, "concept": resolve_role(role)["concept"]}
            for part, role, level in structure
        ],
    }


HORSE = _sentence(
    "The cutting of huge figures into the earth has taken place for more than 3,000 years.",
    [
        ("The cutting of huge figures into the earth", "subject", 1),
        ("of huge figures", "prepositional_phrase", 2),
        ("into the earth", "prepositional_phrase", 2),
        ("has taken place", "verb_phrase", 1),
        ("for more than 3,000 years", "prepositional_phrase", 1),
    ],
)
# tokens: The0 cutting1 of2 huge3 figures4 into5 the6 earth7 has8 taken9 place10
#         for11 more12 than13 3·14 000·15 years16


def _mark(label: str, start: int, end: int) -> dict:
    return {"label": label, "start": start, "end": end}


def _by_text(result: dict) -> dict:
    return {item["text"]: item for item in result["reference"]}


class TokenizeTest(unittest.TestCase):
    def test_token_cases(self):
        for sentence, expected in TOKEN_CASES.items():
            with self.subTest(sentence=sentence):
                self.assertEqual([sentence[a:b] for a, b in tokenize(sentence)], expected)

    def test_fragment_never_matches_inside_a_word(self):
        text = "Immortality would disturb this system—it needs room."
        spans = locate_reference_spans(text, [{"text": "it"}, {"text": "needs"}])
        tokens = [text[a:b] for a, b in tokenize(text)]
        self.assertEqual(tokens[spans[0][0]], "it")
        self.assertEqual(spans[0][0], 5)

    def test_fragment_tolerates_line_breaks(self):
        text = "Said Henry Porter, a scholar working in\nPsychology."
        spans = locate_reference_spans(text, [{"text": "a scholar working in Psychology"}])
        self.assertEqual(spans[0], (3, 7))

    def test_repeated_fragment_takes_next_occurrence(self):
        text = "It rains and it pours."
        spans = locate_reference_spans(text, [{"text": "it"}, {"text": "it"}])
        # case-sensitive: only the lower-case "it" matches
        self.assertEqual(spans, [(3, 3), (3, 3)])
        text = "it rains and it pours."
        spans = locate_reference_spans(text, [{"text": "it"}, {"text": "it"}])
        self.assertEqual(spans, [(0, 0), (3, 3)])


class CleanMarksTest(unittest.TestCase):
    def test_rejects_bad_marks_and_swaps_reversed_ranges(self):
        cleaned = clean_marks(
            [
                _mark("subject", 0, 1),
                _mark("subject", 0, 1),  # duplicate
                _mark("bogus", 0, 1),  # unknown label
                _mark("object", 3, 99),  # out of range
                {"label": "clause", "start": "x", "end": 2},  # not a number
                _mark("modifier", 4, 2),  # reversed
                "junk",
            ],
            token_count=10,
        )
        self.assertEqual(cleaned, [_mark("subject", 0, 1), _mark("modifier", 2, 4)])

    def test_non_list_input_is_empty(self):
        self.assertEqual(clean_marks(None, 5), [])
        self.assertEqual(clean_marks({"label": "subject"}, 5), [])


class ScoreSentenceTest(unittest.TestCase):
    def test_perfect_marking_scores_100(self):
        result = score_sentence(
            HORSE,
            [
                _mark("subject", 0, 7),
                _mark("modifier", 2, 4),
                _mark("modifier", 5, 7),
                _mark("predicate", 8, 10),
                _mark("modifier", 11, 16),
            ],
        )
        summary = result["summary"]
        self.assertEqual(summary["required"], 5)
        self.assertEqual(summary["matched"], 5)
        self.assertEqual(summary["score"], 100)
        self.assertTrue(summary["trunk_verifiable"])
        self.assertEqual(summary["groups"]["trunk"], {"required": 2, "matched": 2, "partial": 0})
        self.assertTrue(all(mark["status"] == "matched" for mark in result["marks"]))
        self.assertEqual(result["marks"][0]["text"], "The cutting of huge figures into the earth")

    def test_subject_head_only_is_partial(self):
        result = score_sentence(HORSE, [_mark("subject", 0, 1), _mark("predicate", 8, 10)])
        refs = _by_text(result)
        self.assertEqual(refs["The cutting of huge figures into the earth"]["status"], "partial")
        self.assertEqual(result["marks"][0]["status"], "partial")
        summary = result["summary"]
        self.assertEqual((summary["matched"], summary["partial"], summary["missed"]), (1, 1, 3))
        self.assertEqual(summary["score"], 30)  # (1 + 0.5) / 5

    def test_right_span_wrong_label_is_mislabeled(self):
        result = score_sentence(HORSE, [_mark("object", 0, 7)])
        ref = _by_text(result)["The cutting of huge figures into the earth"]
        self.assertEqual(ref["status"], "mislabeled")
        self.assertEqual(ref["student_label"], "object")
        self.assertEqual(result["marks"][0]["status"], "mislabeled")
        self.assertEqual(result["summary"]["score"], 0)

    def test_unrelated_mark_is_extra_and_unmarked_is_missed(self):
        result = score_sentence(HORSE, [_mark("clause", 11, 13)])
        self.assertEqual(result["marks"][0]["status"], "extra")
        self.assertEqual(result["summary"]["extra"], 1)
        self.assertEqual(result["summary"]["missed"], 5)

    def test_noun_clause_accepts_object_label(self):
        sentence = _sentence(
            "Evidence has shown that there are changes.",
            [
                ("Evidence", "subject", 1),
                ("has shown", "verb_phrase", 1),
                ("that there are changes", "object_clause", 2),
            ],
        )
        for label in ("object", "clause"):
            with self.subTest(label=label):
                result = score_sentence(sentence, [_mark(label, 3, 6)])
                self.assertEqual(_by_text(result)["that there are changes"]["status"], "matched")

    def test_main_clause_only_sentence_cannot_verify_trunk(self):
        sentence = _sentence(
            "Ants have structures called mushroom bodies, which are important.",
            [
                ("Ants have structures called mushroom bodies", "main_clause", 1),
                ("called mushroom bodies", "participial_phrase", 2),
                ("which are important", "relative_clause", 2),
            ],
        )
        # tokens: Ants0 have1 structures2 called3 mushroom4 bodies5 which6 are7 important8
        result = score_sentence(
            sentence,
            [
                _mark("subject", 0, 0),
                _mark("predicate", 1, 1),
                _mark("predicate", 7, 7),
                _mark("clause", 6, 8),
            ],
        )
        summary = result["summary"]
        self.assertFalse(summary["trunk_verifiable"])
        statuses = [mark["status"] for mark in result["marks"]]
        # S/V inside the reference main clause: unverified, never counted wrong.
        self.assertEqual(statuses[:2], ["unverified", "unverified"])
        # "are" sits inside the relative clause, not the main clause.
        self.assertEqual(statuses[2], "extra")
        self.assertEqual(statuses[3], "matched")
        self.assertEqual(summary["required"], 2)  # participial + relative clause
        self.assertEqual(summary["score"], 50)
        self.assertEqual(
            _by_text(result)["Ants have structures called mushroom bodies"]["status"], "context"
        )

    def test_deeper_items_are_bonus_not_required(self):
        sentence = _sentence(
            "We know that the man who came left early.",
            [
                ("We", "subject", 1),
                ("know", "verb_phrase", 1),
                ("that the man who came left early", "object_clause", 2),
                ("who came", "relative_clause", 3),
            ],
        )
        # tokens: We0 know1 that2 the3 man4 who5 came6 left7 early8
        result = score_sentence(
            sentence,
            [
                _mark("subject", 0, 0),
                _mark("predicate", 1, 1),
                _mark("clause", 2, 8),
                _mark("clause", 5, 6),
            ],
        )
        summary = result["summary"]
        self.assertEqual(summary["required"], 3)
        self.assertEqual(summary["score"], 100)
        self.assertEqual(summary["bonus"], 1)
        self.assertEqual(_by_text(result)["who came"]["status"], "matched_optional")
        # an unmarked deeper item is "optional", not "missed"
        result = score_sentence(sentence, [_mark("clause", 2, 8)])
        self.assertEqual(_by_text(result)["who came"]["status"], "optional")

    def test_no_required_items_gives_no_score(self):
        sentence = _sentence(
            "Luckily, they'll be fine.", [("Luckily, they'll be fine.", "main_clause", 1)]
        )
        summary = score_sentence(sentence, [])["summary"]
        self.assertEqual(summary["required"], 0)
        self.assertIsNone(summary["score"])

    def test_labels_payload_shape(self):
        payload = labels_payload()
        self.assertEqual(
            [item["key"] for item in payload["labels"]],
            ["subject", "predicate", "object", "clause", "modifier"],
        )
        self.assertEqual(set(payload["groups"]), {"trunk", "clause", "modifier"})


class GoldPassageTest(unittest.TestCase):
    """Marking exactly the required reference items always scores 100."""

    def test_reference_marking_scores_full_on_gold_passages(self):
        for name in ("ielts16_test2_p1", "ielts16_test2_p2", "ielts16_test2_p3"):
            data = json.loads((ROOT / "data" / "reading_study" / f"{name}.json").read_text("utf-8"))
            for sentence in data["sentences"]:
                for part in sentence["structure"]:
                    part["concept"] = resolve_role(part["role"])["concept"]
                blank = score_sentence(sentence, [])
                marks = [
                    _mark(item["label"], item["start"], item["end"])
                    for item in blank["reference"]
                    if item["required"]
                ]
                summary = score_sentence(sentence, marks)["summary"]
                with self.subTest(passage=name, sentence=sentence["id"]):
                    self.assertIn(summary["score"], (100, None))
                    self.assertIn(blank["summary"]["score"], (0, None))


if __name__ == "__main__":
    unittest.main()
