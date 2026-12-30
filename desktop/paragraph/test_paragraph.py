"""Synthetic source, membership, exact snapshots, and isolation across every reader."""

import json
import sys
import unittest
from copy import deepcopy
from itertools import groupby
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from catalog.lab import Lab as ShortLab
from reader.lab import _encoded, analysis_row, snapshot
from reader.source import Unavailable
from reader.test_reader import event, source_functions
from shelf.service import create_app
from shelf.test_shelf import binding, select

from paragraph.lab import HERE, ISLAND, PASSAGES, Lab
from paragraph.source import group_rows


def rows(labels):
    return [
        dict(paragraph_label=label, sentence_index=i, id=f"Z-{i * 17}")
        for i, label in enumerate(labels, 1)
    ]


class ParagraphsTest(unittest.TestCase):
    def test_nonconsecutive_labels_numeric_order_and_opaque_ids(self):
        for labels in (["B", "D", "D", "Z"], ["1", "9", "9", "10"]):
            self.assertEqual(
                group_rows(rows(labels)),
                [
                    dict(label=labels[0], ids=["Z-17"]),
                    dict(label=labels[1], ids=["Z-34", "Z-51"]),
                    dict(label=labels[3], ids=["Z-68"]),
                ],
            )

    def test_refuse_ambiguous_labels_and_sequences(self):
        for labels in ("", "ABA", "ED", ["2", "1"], ["A", "1"], ["A", "B", "A"]):
            with self.assertRaises(Unavailable):
                group_rows(rows(labels))
        for label in (
            "",
            " ",
            "A ",
            "A\n",
            "aa",
            "0",
            "01",
            "100",
            "pre-A",
            "A1",
            "Ａ",
            "Ａ1",
            "A\u200b",
            "Z\u202e",
            "<i>",
            "3.5",
            1,
            True,
            [],
            None,
        ):
            with self.subTest(label=label), self.assertRaises(Unavailable):
                group_rows(rows([label]))
        for field, values in {
            "id": ["Z-34", "bad/id", "", None],
            "sentence_index": [0, 2, "1", 1.0, True, None],
        }.items():
            for value in values:
                pair = rows("AB")
                pair[0][field] = value
                with self.assertRaises(Unavailable):
                    group_rows(pair)


class LabTest(unittest.TestCase):
    def setUp(self):
        self.host = self.enterContext(Lab())
        self.client = self.host.client("zh")

    def tearDown(self):
        for db, initial in self.host.images:
            self.assertEqual(db.total_changes, 0)
            self.assertEqual(db.serialize(), initial)
            self.assertEqual(db.execute("PRAGMA query_only").fetchone()[0], 1)
        self.assertNotIn("app", sys.modules)
        self.assertNotIn("config", sys.modules)

    def ok(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.no_store and response.cache_control.private)
        self.assertNotIn("Set-Cookie", response.headers)
        for internal in (
            b"PRIVATE_SENTINEL",
            b"payload_json",
            b"teacher_note",
            b"paragraph_label",
            b"sentence_index",
            b"snapshot_hash",
            b"difficult_points",
            b"label_zh",
        ):
            self.assertNotIn(internal, response.data)
        return response.json

    def deny(self, path, body):
        response = self.client.post(path, json=body)
        self.assertIn(response.status_code, (400, 403, 409))
        self.assertEqual(response.json, {"error": "unavailable"})

    def post(self, path, body):
        return self.ok(self.client.post(path, json=body))

    def menu(self, scope="free"):
        return self.ok(self.client.get("/catalog?scope=" + scope))

    def book(self, scope="free", pid=ISLAND):
        return self.post("/study", select(self.menu(scope), pid))

    def edit(self, book, action, **fields):
        change = self.post("/change", event(book, action, **fields))
        self.assertEqual(change["revision"], book["revision"] + 1)
        book.update(change)

    def test_legacy_schema_and_exact_story(self):
        functions = source_functions()
        draft = self.host.original
        paragraphs = [
            dict(label=label, text=" ".join(item["sentence"] for item in batch))
            for label, batch in groupby(draft["sentences"], lambda item: item["paragraph_label"])
        ]
        paper = dict(content=dict(title=draft["passage_title"], paragraphs=paragraphs))
        meta = {
            ISLAND: dict(source_kind="reading_test", test_id="ielts12_test5_reading", passage=paper)
        }
        self.assertEqual(functions["validate_sample"](HERE / "clock.json", meta), [])
        source = self.host.rows[ISLAND]
        self.assertEqual(functions["compute_content_hash"](paper), source["content_hash"])
        self.assertEqual(functions["normalize_payload"](draft), json.loads(source["payload_json"]))
        self.assertEqual(len({x["sentence"] for x in draft["sentences"]}), 36)
        self.assertEqual(len(draft["sentences"][15]["sentence"].split()), 45)
        self.assertEqual(draft["sentences"][5]["structure"][-1]["role"], "object_complement")

    def test_opt_in_unchanged_legacy_and_short_views(self):
        self.assertEqual(
            create_app(self.host.library, "zh").test_client().get("/").status_code, 404
        )
        actual = self.menu()
        self.assertEqual(tuple(item["passage"] for item in actual["items"]), PASSAGES)
        self.assertEqual(actual["items"][:1], self.menu("task")["items"])
        self.assertNotIn("paragraphs", str(actual))
        with ShortLab() as old:
            origin = old.client("zh")
            for path in ("/", "/reader.css", "/reader.js", "/shelf.css", "/shelf.js"):
                with self.client.get(path) as new, origin.get(path) as previous:
                    self.assertEqual(new.data, previous.data)
            for pid in PASSAGES:
                menu = origin.get("/catalog?scope=free").json
                short = origin.post("/study", json=select(menu, pid)).json
                self.assertNotIn("paragraphs", short)
                self.assertIn(len(short["sentences"]), (2, 4))
                if pid != ISLAND:
                    book = self.book(pid=pid)
                    short.pop("ticket")
                    book.pop("ticket")
                    self.assertEqual(short, book)

    def test_language_and_display_projection(self):
        zh = self.book()
        self.client = self.host.client("en")
        en = self.book()
        self.assertEqual(zh["paragraphs"], en["paragraphs"])
        self.assertEqual([p["label"] for p in zh["paragraphs"]], list("ABCDEFGH"))
        self.assertEqual([len(p["ids"]) for p in zh["paragraphs"]], [4, 4, 4, 8, 4, 4, 4, 4])
        self.assertEqual(
            [i for p in zh["paragraphs"] for i in p["ids"]], [f"s{i:02}" for i in range(1, 37)]
        )
        self.assertEqual(sum(bool(i["points"]) for i in en["sentences"]), 35)
        self.assertFalse(en["sentences"][15]["points"])
        for chinese, english in zip(zh["sentences"], en["sentences"], strict=True):
            self.assertEqual(english["translation"], chinese["translation"])
            self.assertRegex(english["translation"], r"[一-龥]")
            self.assertEqual(
                set(english),
                {"id", "sentence", "points", "structure", "expressions", "translation"},
            )
            self.assertGreaterEqual(len(chinese["points"]), 2)
            self.assertNotRegex(str(dict(english, translation="")), r"[一-龥]")
            self.assertRegex(str(chinese["structure"]), r"[一-龥]")

    def test_no_write_on_open_and_no_paragraph_event(self):
        b = self.book()
        self.assertEqual(b["revision"], 0)
        self.assertIsNone(self.menu()["resume"])
        b = self.book()
        for bad in (
            event(b, "paragraph"),
            event(b, "select", label="D"),
            event(b, "select", id="D4"),
            event(b, "select", id="s37"),
        ):
            self.deny("/change", bad)
        self.assertIsNone(self.menu()["resume"])

    def test_rehashed_changed_membership_cannot_replace_source_or_task(self):
        for mutation in ("move", "swap", "missing", "duplicate", "index", "material", "bad_label"):
            item = deepcopy(self.host.original)
            data = item["sentences"]
            if mutation == "move":
                data[12]["paragraph_label"] = "C"
            elif mutation == "swap":
                data[14]["id"], data[15]["id"] = data[15]["id"], data[14]["id"]
            elif mutation == "missing":
                data.pop()
            elif mutation == "duplicate":
                data[10]["paragraph_label"] = "A"
            elif mutation == "index":
                data[0]["sentence_index"] = True
            elif mutation == "material":
                data[7]["translation"] = data[9]["translation"]
            else:
                data[0]["paragraph_label"] = "A\u202e"
            row = analysis_row(item)
            bad = snapshot(row)
            with self.subTest(mutation=mutation):
                self.host.tasks[0]["question_ids"] = _encoded(bad)
                self.host.grant("a", "zh", "task", ISLAND, version=bad["snapshot_hash"])
                self.host.refresh()
                self.assertEqual(self.menu("task")["items"], [])
                self.host.rows[ISLAND] = row
                self.host.library.current[ISLAND] = bad["snapshot_hash"]
                self.host.grant("a", "zh", "free", ISLAND, version=bad["snapshot_hash"])
                self.host.refresh()
                menu = self.menu()
                self.assertEqual(len(menu["items"]), 7)
                self.deny("/study", select(menu, ISLAND))
                self.assertEqual(self.menu("task")["items"], [])
                self.host.publish("original")

    def test_absent_or_ambiguous_field_keeps_good_homework_closed(self):
        row = self.host.rows[ISLAND]
        raw = row["payload_json"]
        for malformed in (
            raw.replace('"paragraph_label":"A",', "", 1),
            raw.replace('"paragraph_label":"A"', '"paragraph_label":"B","paragraph_label":"A"', 1),
            raw.replace('"sentence_index":1,', '"sentence_index":2,', 1),
            raw.replace('"id":"s01"', '"id":"s02"', 1),
        ):
            self.assertNotEqual(raw, malformed)
            row["payload_json"] = malformed
            self.host.refresh()
            self.assertEqual(len(self.menu()["items"]), 7)
            self.assertEqual(self.menu("task")["items"], [])

    def test_version_withdrawal_and_companion(self):
        self.client = self.host.client("en")
        first = self.book()
        self.edit(first, "select", id="s20")
        self.edit(first, "saved")
        initial = self.host.rows[ISLAND]["content_hash"]
        for edition in ("points", "translation"):
            self.host.publish(edition)
            self.deny("/check", binding(first))
            free = self.book()
            self.assertEqual(self.host.rows[ISLAND]["content_hash"], initial)
            self.assertNotEqual(free["version"], first["version"])
            self.assertEqual(free["revision"], 0)
            self.assertTrue(all(not row["points"] for row in free["sentences"]))
            task = self.book("task")
            self.assertEqual(task["version"], first["version"])
            self.assertEqual(task["sentences"], first["sentences"])
        self.host.publish("original")
        self.assertEqual(self.book()["state"], first["state"])
        self.host.withdraw(ISLAND, True)
        self.assertEqual(len(self.menu()["items"]), 7)
        self.assertEqual(self.menu("task")["items"], [])

    def test_read_only_review_delete_and_resume(self):
        b = self.book()
        for i in range(1, 8):
            self.edit(b, "select", id=f"s{i:02}")
            self.edit(b, "saved")
        self.edit(b, "select", id="s36")
        for edit in (False, True):
            page = self.post("/saved", binding(self.menu()) | dict(page=2))
            self.assertEqual([row["id"] for row in page["items"]], ["s07"])
            self.deny("/review", select(page, ISLAND) | dict(id="s01"))
            review = self.post("/review", select(page, ISLAND) | dict(id="s07"))
            self.assertEqual(review["paragraphs"], b["paragraphs"])
            self.assertEqual(review["state"]["current"], "s07")
            if edit:
                self.edit(review, "saved")
            saved = self.post("/saved", binding(review) | dict(page=2))
            self.assertEqual(saved["page"], 1 if edit else 2)
            self.assertEqual(self.menu()["items"][0]["position"], 7 if edit else 36)

    def test_different_users_clients_and_assignments(self):
        task = self.book("task")
        self.edit(task, "select", id="s16")
        self.edit(task, "mark", word=44)
        self.edit(task, "saved")
        self.assertEqual(self.book()["revision"], 0)
        self.host.grant("a", "zh", "task", ISLAND, task=102)
        self.assertEqual(self.book("task")["revision"], 0)
        self.host.grant("a", "zh", "task", ISLAND, task=101)
        self.host.login("zh", "b")
        self.assertEqual(self.book("task")["revision"], 0)
        self.client = self.host.client("en")
        self.assertEqual(self.book("task")["revision"], 0)
        self.host.login("zh", "a")
        self.client = self.host.client("zh")
        self.assertEqual(self.book("task")["state"], task["state"])

    def test_cancelled_expired_or_mismatched_task(self):
        initial = self.host.tasks[0].copy()
        for change in [
            dict(owner="b"),
            dict(status="graded"),
            dict(cancelled_at=1),
            dict(expires=0),
            dict(grading_mode="other"),
            dict(question_ids="{}"),
        ]:
            self.host.tasks[0] = initial | change
            self.host.refresh()
            self.assertEqual(self.menu("task")["items"], [])
            self.assertEqual(len(self.menu()["items"]), 8)

    def test_revocation_between_open_and_write(self):
        for mode in ("free", "task"):
            book = self.book(mode)
            self.host.permit("a", "zh", mode, ISLAND, False)
            self.deny("/check", binding(book))
            self.deny("/change", event(book, "select", id="s36"))
            self.host.permit("a", "zh", mode, ISLAND, True)
            self.assertEqual(self.book(mode)["revision"], 0)
