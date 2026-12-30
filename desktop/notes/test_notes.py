"""Test only the closed Flask lab, its own read-only images and local progress."""

import json
import sys
import time
import unittest
from copy import deepcopy
from itertools import product
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contexts import test_contexts as old
from contexts.lab import Lab as ContextLab
from marks.occurrences import spelling
from marks.test_marks import pick
from reader.lab import analysis_row, snapshot
from reader.test_reader import event
from shelf.test_shelf import binding

from notes.alignment import aligned, annotate, tokens
from notes.fixtures import BELL, CLOCK, GAPS
from notes.lab import ISLAND, PASSAGES, Lab
from notes.service import create_app
from services.reading_study_task_resources import _digest

BELL_PID = PASSAGES[1]


def spans(sentence, *phrases):
    result = aligned(tokens(sentence), [{"text": text} for text in phrases])
    return [(item["start"], item["end"]) for item in result]


class AlignmentTest(unittest.TestCase):
    def test_whole_words_with_punctuation_and_gaps(self):
        self.assertEqual(spans("“She,” she said.", "She", "she", "said"), [(0, 1), (1, 2), (2, 3)])
        self.assertEqual(spans("If she came, she left.", "she came", "she"), [(1, 3), (3, 4)])
        self.assertEqual(spans("She came, then she left.", "she", "came"), [(0, 1), (1, 2)])
        self.assertEqual(spans("On his father’s boat.", "father's boat"), [(2, 4)])
        self.assertEqual(spans("her mother-in-law", "mother-in-law"), [(1, 2)])
        for word, part in [
            ("Mina", "in"),
            ("this", "his"),
            ("held", "he"),
            ("boatbuilder", "boat"),
            ("father’s", "father"),
            ("re-open", "open"),
            ("...", "..."),
        ]:
            self.assertEqual(spans(word, part), [])

    def test_ambiguous_expressions_overlap_and_wrong_order(self):
        self.assertEqual(spans("She heard she did.", "she", "did"), [])
        self.assertEqual(spans("Mina went home.", "home", "went"), [])
        self.assertEqual(spans("A white boat.", "A white", "white boat"), [])
        self.assertEqual(spans("He ran.", "He", "ran", "He"), [])
        row = dict(
            sentence="Snow covered every roof except the roof of the greenhouse.",
            structure=[],
            expressions=[{"text": x} for x in ["roof", "house", "else", "the roof"]],
        )
        annotate(row, ())
        self.assertEqual(row["expressions"], [dict(text="the roof", start=5, end=7)])

    def test_unique_alignment_against_exhaustive_oracle(self):
        # All two-symbol sentences of at most five tokens, with up to three
        # spans. The algorithm must return the sole solution or no guess.
        def choices(words, parts, start):
            if not parts:
                yield []
                return
            first, *rest = parts
            for left in range(start, len(words)):
                if words.startswith(first, left):
                    end = left + len(first)
                    for tail in choices(words, rest, end):
                        yield [(left, end), *tail]

        for n in range(1, 6):
            for letters in product("ab", repeat=n):
                words = "".join(letters)
                for parts in product(("a", "b", "aa", "ab", "ba"), repeat=3):
                    solutions = list(choices(words, parts, 0))
                    self.assertEqual(
                        spans(" ".join(words), *(" ".join(p) for p in parts)),
                        solutions[0] if len(solutions) == 1 else [],
                        (words, parts),
                    )


class NotesTest(unittest.TestCase):
    ok, reject, post = old.ContextTest.ok, old.ContextTest.reject, old.ContextTest.post
    catalog, locate = old.ContextTest.catalog, old.ContextTest.locate
    write, seed, search = old.ContextTest.write, old.ContextTest.seed, old.ContextTest.search
    dump, tearDown = old.ContextTest.dump, old.ContextTest.tearDown

    def setUp(self):
        self.lab = self.enterContext(Lab())
        self.lib = self.lab.library
        self.client = self.lab.client("zh")

    def study(self, passage=ISLAND, scope="free"):
        return self.post("/study", self.catalog(scope), passage=passage)

    def check(self, book):
        self.assertEqual(
            self.post("/check", book),
            dict(ok=True, lang=book["lang"], passage=book["passage"], version=book["version"]),
        )

    def expired(self, book):
        self.reject(self.client.post("/check", json=binding(book)))
        self.reject(self.client.post("/change", json=event(book)))

    def test_closed_original_and_old_host_unchanged(self):
        with ContextLab() as prior:
            self.assertEqual(self.lab.rows, prior.rows)
            for client in [
                create_app(self.lib, "zh").test_client(),
                create_app(testing=True).test_client(),
                prior.client("zh"),
            ]:
                for path in ("/notes.css", "/notes.js"):
                    self.reject(client.get(path))
                self.assertNotIn(b"/notes.js", client.get("/").data)
            with self.assertRaises(ValueError):
                prior.publish("gaps")
        self.assertIn(b"/notes.js", self.client.get("/").data)
        for path in ("/notes.css", "/notes.js"):
            with self.client.get(path) as reply:
                self.assertTrue(reply.cache_control.no_store)
                self.assertIn("default-src 'none'", reply.headers["Content-Security-Policy"])
                self.assertEqual(reply.status_code, 200)
        self.reject(self.client.post("/publish", json={"version": "gaps"}))
        self.reject(
            self.client.post(
                "/study", json=binding(self.catalog()) | dict(passage=ISLAND, version=GAPS)
            )
        )

    def test_all_sentences_in_original_order_and_respective_languages(self):
        before = self.dump()
        for lang in ("zh", "en"):
            self.client = self.lab.client(lang)
            self.assertEqual(tuple(r["passage"] for r in self.catalog()["items"]), PASSAGES)
            count = 0
            for passage in PASSAGES:
                book = self.study(passage)
                self.check(book)
                view = {
                    k: book[k]
                    for k in ("sentences", "title", "lang", "passage", "version", "paragraphs")
                    if k in book
                }
                self.assertEqual(book["notesHash"], _digest(view))
                rows = snapshot(self.lab.rows[passage])["payload"]["sentences"]
                for actual, expected in zip(book["sentences"], rows, strict=True):
                    count += 1
                    for k in ("id", "sentence", "translation"):
                        self.assertEqual(actual[k], expected[k])
                    words = actual["sentence"].split()
                    end = 0
                    for field in ("structure", "expressions"):
                        for span, raw in zip(actual[field], expected[field], strict=True):
                            self.assertEqual(span["text"], raw["text"])
                            text = words[span["start"] : span["end"]]
                            self.assertEqual(
                                list(map(spelling, text)), list(map(spelling, span["text"].split()))
                            )
                            if field == "structure":
                                self.assertEqual(span["label"], raw["label_" + lang])
                                self.assertGreaterEqual(span["start"], end)
                                end = span["end"]
                    if lang == "en":
                        self.assertNotRegex(str(dict(actual, translation="")), r"[一-龥]")
                    else:
                        self.assertEqual(actual["points"], expected["difficult_points"])
            self.assertEqual(count, 60)
        self.assertEqual(before, self.dump())

    def test_first_long_short_and_two_roofs(self):
        for lang in ("zh", "en"):
            self.client = self.lab.client(lang)
            rows = self.study()["sentences"]
            for i, edges in [
                (0, [0, 7, 8, 9, 15]),
                (15, [0, 14, 33, 34, 35, 39, 45]),
                (16, [0, 2, 3, 4]),
            ]:
                self.assertEqual(
                    [(s["start"], s["end"]) for s in rows[i]["structure"]],
                    list(zip(edges[:-1], edges[1:], strict=True)),
                )
            self.assertEqual(rows[15]["structure"][2]["role"], "subject")
            self.assertEqual(len(rows[15]["points"]), 0 if lang == "en" else 4)
            self.assertTrue(self.study(BELL_PID)["sentences"][0]["expressions"][0]["meaning"])
            roof = self.study(PASSAGES[4])["sentences"][0]["expressions"][0]
            self.assertEqual((roof["start"], roof["end"]), (5, 10))
            self.assertEqual(roof["meaning"] is None, lang == "en")

    def test_optional_fields_and_rejected_empty_controls(self):
        self.lab.publish("gaps")
        for lang in ("en", "zh"):
            self.client = self.lab.client(lang)
            book = self.study()
            self.assertEqual(book["version"], GAPS)
            r = book["sentences"]
            self.assertIsNone(r[0]["translation"])
            self.assertTrue(r[0]["structure"])
            self.assertTrue(r[1]["translation"])
            self.assertFalse(r[1]["structure"])
            self.assertEqual(bool(r[1]["points"]), lang == "zh")
            self.assertIsNone(r[2]["translation"])
            self.assertTrue(r[3]["translation"])
            for row in r[2:4]:
                self.assertFalse(any(row[k] for k in ("structure", "points", "expressions")))
            self.assertFalse(r[4]["structure"] or r[4]["expressions"])
            self.assertTrue(r[4]["translation"])
            for sid, action in [
                ("s01", "translation"),
                ("s03", "analysis"),
                ("s03", "translation"),
                ("s04", "analysis"),
            ]:
                if book["state"]["current"] != sid:
                    self.write(book, "select", id=sid)
                before = self.dump()
                self.reject(self.client.post("/change", json=event(book, action)))
                self.assertEqual(before, self.dump())
            self.write(book, "translation")
            self.write(book, "saved")
            self.write(book, "mark", word=2)
            self.assertEqual(
                book["state"]["pages"]["s04"],
                dict(translation=True, analysis=True, saved=True, marks=[2]),
            )

    def test_drafts_and_task_isolation(self):
        self.client = self.lab.client("en")
        original = self.study()
        self.write(original, "saved")
        for name in ("points", "translation", "gaps", "original"):
            self.lab.publish(name)
            self.expired(original)
            book = self.study()
            initial = name == "original"
            self.assertEqual(book["version"] == CLOCK, initial)
            self.assertEqual(bool(book["sentences"][0]["points"]), initial)
            self.assertEqual(book["state"]["pages"]["s01"]["saved"], initial)
            task = self.study(scope="task")
            self.assertEqual(task["version"], CLOCK)
            self.assertEqual(task["notesHash"], original["notesHash"])
            self.assertEqual(task["revision"], 0)

    def test_corrupt_or_missing_required_source_never_downgrades(self):
        menu = self.catalog()
        bad = deepcopy(self.lab.original)
        bad["sentences"][0]["translation"] = bad["sentences"][1]["translation"]
        row = analysis_row(bad)
        version = snapshot(row)["snapshot_hash"]
        # Simulate rehashing the source and replacing the paragraph table.
        self.lab.rows[ISLAND] = row
        self.lab.editions[ISLAND, version] = self.lab.editions[ISLAND, CLOCK]
        self.lib.current[ISLAND] = version
        self.lab.grant("a", "zh", "free", ISLAND, version=version)
        self.lab.refresh()
        self.reject(self.client.post("/study", json=binding(menu) | dict(passage=ISLAND)))
        self.assertNotIn(ISLAND, [i["passage"] for i in self.catalog()["items"]])
        self.assertFalse(self.catalog("task")["items"])
        self.lab.publish("original")
        self.lab.rows[ISLAND]["payload_json"] = self.lab.rows[ISLAND]["payload_json"].replace(
            '{"difficulty":', '{"difficulty":"easy","difficulty":', 1
        )
        self.lab.refresh()
        self.assertNotIn(ISLAND, [i["passage"] for i in self.catalog()["items"]])
        self.lab.publish("original")
        raw = json.loads(self.lab.tasks[0]["question_ids"])
        raw["payload"]["sentences"][0].pop("translation")
        self.lab.tasks[0]["question_ids"] = json.dumps(raw)
        self.lab.refresh()
        self.assertFalse(self.catalog("task")["items"])
        self.assertTrue(self.study()["sentences"][0]["translation"])

    def test_english_companion_integrity_and_chinese_independence(self):
        lab = self.lab
        original = deepcopy(lab.notes[CLOCK])
        other = lab.notes[BELL]
        for bad in [
            None,
            [],
            "broken",
            {},
            False,
            other,
            dict(other, snapshot_hash=CLOCK),
            dict(original, notes={"s01": ["错位"]}),
        ]:
            zh = self.study()
            self.client = lab.client("en")
            en = self.study()
            lab.notes[CLOCK] = bad
            lab.refresh()
            before = self.dump()
            self.expired(en)
            self.assertNotIn(ISLAND, [r["passage"] for r in self.catalog()["items"]])
            self.assertFalse(self.catalog("task")["items"])
            self.assertEqual(before, self.dump())
            self.client = lab.client("zh")
            self.check(zh)
            self.write(zh, "saved")
            self.assertEqual(self.study()["notesHash"], zh["notesHash"])
            lab.notes[CLOCK] = original
            lab.refresh()

    def test_companion_withdrawal_retires_reading_saved_marks_and_context(self):
        self.client = self.lab.client("en")
        book = self.seed([1, 33])
        self.write(book, "saved")
        self.write(book, "select", id="s23")
        before = self.dump()
        for route in ("study", "task", "saved", "review", "marks", "locate", "context"):
            if route in ("study", "task"):
                view = self.study(scope="task" if route == "task" else "free")
            elif route in ("saved", "review"):
                view = self.post("/saved", self.catalog(), page=1)
                if route == "review":
                    view = self.post("/review", view, passage=ISLAND, id="s16")
            else:
                view = self.search("she")
                if route != "marks":
                    view = self.locate(view)
                if route == "context":
                    view = self.post("/context", view, direction=1)
            notes = self.lab.notes.pop(CLOCK)
            self.lab.refresh()
            self.reject(self.client.post("/check", json=binding(view)))
            if route == "saved":
                self.reject(
                    self.client.post("/review", json=binding(view) | dict(passage=ISLAND, id="s16"))
                )
            elif route == "marks":
                self.reject(self.client.post("/locate", json=pick(view)))
            else:
                self.expired(view)
                self.reject(self.client.post("/context", json=binding(view) | dict(direction=1)))
            missing = self.study()
            self.assertFalse(missing["sentences"][0]["points"])
            self.assertTrue(missing["sentences"][0]["structure"])
            self.lab.notes[CLOCK] = notes
            self.lab.refresh()
            self.expired(missing)
            self.reject(self.client.post("/check", json=binding(view)))
            self.assertEqual(before, self.dump())

    def test_companion_removed_during_word_edit_rolls_back(self):
        self.client = self.lab.client("en")
        self.seed([1, 33])
        view = self.locate(self.search("she"))
        before = self.dump()
        window = self.lib._window

        def remove_during_prepare(*args, **kwargs):
            result = window(*args, **kwargs)
            if kwargs.get("transaction") is not None:
                self.lab.notes.pop(CLOCK)
                self.lab.refresh()
            return result

        with patch.object(self.lib, "_window", side_effect=remove_during_prepare):
            self.reject(self.client.post("/change", json=event(view, "translation")))
        self.assertEqual(before, self.dump())
        self.expired(view)
        self.assertFalse(self.study()["sentences"][0]["points"])

    def test_stable_heartbeat_does_not_parse_passage(self):
        self.client = self.lab.client("en")
        book = self.seed([33])
        self.write(book, "saved")
        for route in ("study", "saved", "locate"):
            if route == "study":
                view = self.study()
            elif route == "saved":
                view = self.post(
                    "/review", self.post("/saved", self.catalog(), page=1), passage=ISLAND, id="s16"
                )
            else:
                view = self.locate(self.search("she"))
            with patch.object(self.lib.source, "read", side_effect=AssertionError("heartbeat")):
                self.check(view)
                self.check(view)

    def test_revoked_and_cross_account_changes_do_not_write(self):
        lab = self.lab
        for lang in ("en", "zh"):
            self.client = lab.client(lang)
            book = self.study()
            self.write(book, "select", id="s16")
            before = self.dump()
            lab.login(lang, "b")
            self.expired(book)
            self.assertEqual(self.study()["revision"], 0)
            lab.login(lang, "a")
            book = self.study()
            lab.exam("a", True)
            self.expired(book)
            lab.exam("a", False)
            book = self.study()
            lab.permit("a", lang, "free", ISLAND, False)
            self.expired(book)
            lab.permit("a", lang, "free", ISLAND, True)
            task = self.study(scope="task")
            self.lib.now = lambda: lab.until + 1
            self.expired(task)
            self.lib.now = time.time
            self.assertEqual(before, self.dump())
