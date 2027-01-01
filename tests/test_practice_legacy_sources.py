"""Exercise source checks with invented JSON only, no application or database."""

import copy
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from practice_tables import normalize_practice_tables  # noqa: E402
from scripts.build_legacy_review_sources import question_paper  # noqa: E402
from services import practice_legacy_sources as sources  # noqa: E402

SINCE = datetime(2026, 11, 7, 11, 16, 57)
BEFORE = SINCE - timedelta(microseconds=1)
NAME = "example"


def exercise(kind):
    group = {
        "title": "Choose a colour.",
        "table": {"content": [["Row", "Colour"]]},
        "questions": [{"number": 1, "id": "x", "answer": "A", "options": [{"text": "Blue"}]}],
    }
    document = {"id": NAME, "title": "Workshop", "generated_at": "import"}
    if kind == "listening_jijing":
        return {**document, "groups": [group]}
    field = "section" if kind == "listening" else "passage"
    document[field + "s"] = [
        {field: 1, "groups": [group], "content": "Text"},
        {field: 2, "groups": [{"questions": [{"number": 2, "id": "y", "answer": "B"}]}]},
    ]
    return normalize_practice_tables(document)


class LegacySources(unittest.TestCase):
    def setUp(self):
        catalog = {}
        for kind in ("listening", "reading", "listening_jijing"):
            document = exercise(kind)
            scopes = [0] if kind == "listening_jijing" else [0, 1, 2]
            catalog[kind] = {
                NAME: [
                    [
                        (BEFORE if n == 2 else SINCE).isoformat(),
                        sources.fingerprint(kind, NAME, n, document),
                    ]
                    for n in scopes
                ]
            }
        self.enterContext(patch.object(sources, "_catalog", return_value=catalog))

    def test_each_edition_has_its_own_inclusive_utc_boundary(self):
        for kind in ("listening", "reading"):
            paper = exercise(kind)
            self.assertTrue(sources.source_matches(kind, NAME, 2, paper, BEFORE))
            for scope in (0, 1):
                self.assertFalse(sources.source_matches(kind, NAME, scope, paper, BEFORE))
                self.assertTrue(sources.source_matches(kind, NAME, scope, paper, SINCE))

    def test_same_key_and_marks_do_not_pin_stem_options_table_or_context(self):
        for kind, units in (("reading", "passages"), ("listening", "sections")):
            for change in (
                lambda u: u.update(content="Replacement"),
                lambda u: u["groups"][0].update(title="Other instructions"),
                lambda u: u["groups"][0]["questions"][0].update(title="Other question"),
                lambda u: u["groups"][0]["questions"][0]["options"][0].update(text="Red"),
                lambda u: u["groups"][0]["table"]["render"].update(rows=[]),
                lambda u: u.update(audio="another.wav"),
            ):
                paper = exercise(kind)
                change(paper[units][0])
                self.assertNotEqual(question_paper(paper), question_paper(exercise(kind)))
                self.assertFalse(sources.source_matches(kind, NAME, 1, paper, SINCE))
                self.assertFalse(sources.source_matches(kind, NAME, 0, paper, SINCE))
                self.assertTrue(sources.source_matches(kind, NAME, 2, paper, SINCE))

    def test_single_part_accepts_native_or_loaded_tables_and_never_another_scope(self):
        kind = "listening_jijing"
        raw = exercise(kind)
        before = copy.deepcopy(raw)
        loaded = normalize_practice_tables(raw)
        for doc in (raw, loaded):
            self.assertTrue(sources.source_matches(kind, NAME, 0, doc, SINCE))
            self.assertFalse(sources.source_matches(kind, NAME, 1, doc, SINCE))
            self.assertFalse(sources.source_matches(kind, NAME, 0, doc, BEFORE))
        self.assertEqual(raw, before)
        raw["groups"][0]["table"]["content"][0][1] = "Replaced"
        self.assertFalse(sources.source_matches(kind, NAME, 0, raw, SINCE))

    def test_canonicalization_and_bad_inputs(self):
        paper = exercise("reading")
        paper = dict(reversed(paper.items()))
        paper["generated_at"] = "reimport"
        self.assertTrue(sources.source_matches("reading", NAME, 1, paper, SINCE))
        for scope in (None, False, True, 1.0, -1, "1", 3):
            self.assertFalse(sources.source_matches("reading", NAME, scope, paper, SINCE))
        for when in (SINCE.replace(tzinfo=timezone(timedelta(hours=8))), None, "2026-12-30"):
            self.assertFalse(sources.source_matches("reading", NAME, 1, paper, when))
        self.assertFalse(sources.source_matches("reading", "other", 1, paper, SINCE))
        self.assertFalse(sources.source_matches("listening", NAME, 1, paper, SINCE))
        for doc in (None, {}, dict(paper, id="other"), dict(paper, title=float("nan"))):
            self.assertFalse(sources.source_matches("reading", NAME, 1, doc, SINCE))
        paper["passages"][1]["passage"] = 1
        self.assertFalse(sources.source_matches("reading", NAME, 1, paper, SINCE))

    def test_editorial_metadata_does_not_redate_the_question_but_remains_pinned(self):
        for kind, units in (("reading", "passages"), ("listening", "sections")):
            original = exercise(kind)
            question = original[units][0]["groups"][0]["questions"][0]
            question.update(analysis="First", answer_sentences={"start_time": 0, "other": 1})
            revised = copy.deepcopy(original)
            revised[units][0]["groups"][0]["questions"][0].update(
                analysis="Revised",
                start=2,
                end=5,
                answer_sentences={"start_time": 2, "other": 1},
                central_sentences=[{"sentence": 1}],
                locating_words=[],
            )
            self.assertEqual(question_paper(original), question_paper(revised))
            self.assertNotEqual(
                sources.fingerprint(kind, NAME, 1, original),
                sources.fingerprint(kind, NAME, 1, revised),
            )
            question["answer_sentences"]["other"] = 2
            self.assertNotEqual(question_paper(original), question_paper(revised))

    def test_missing_or_damaged_index_never_grants_a_match(self):
        for effect in (FileNotFoundError, ValueError):
            with patch.object(sources, "_catalog", side_effect=effect):
                self.assertFalse(
                    sources.source_matches("reading", NAME, 1, exercise("reading"), SINCE)
                )


if __name__ == "__main__":
    unittest.main()
