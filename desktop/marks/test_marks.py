"""Use only the synthetic Flask client, query-only images and temporary progress."""

import json
import sqlite3
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paragraph.lab import Lab as ParagraphLab
from reader.test_reader import event
from shelf.test_shelf import binding, select

from marks.lab import ISLAND, PASSAGES, Lab
from marks.service import create_app

GARDEN, NOTEBOOK = PASSAGES[4:6]
FIELDS = ("passage", "id", "word", "version", "revision")


def pick(page, i=0):
    return binding(page) | {k: page["items"][i][k] for k in FIELDS}


class MarkTest(unittest.TestCase):
    def setUp(self):
        self.lab = self.enterContext(Lab())
        self.lib = self.lab.library
        self.client = self.lab.client("zh")

    def tearDown(self):
        for db, original in self.lab.images:
            self.assertEqual(db.execute("PRAGMA query_only").fetchone()[0], 1)
            self.assertEqual(db.total_changes, 0)
            self.assertEqual(db.serialize(), original)
        self.assertNotIn("app", sys.modules)
        self.assertNotIn("config", sys.modules)

    def ok(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.no_store and response.cache_control.private)
        self.assertNotIn("Set-Cookie", response.headers)
        self.assertNotIn(b"PRIVATE_SENTINEL", response.data)
        return response.json

    def reject(self, response):
        self.assertIn(response.status_code, (400, 403, 404, 405, 409, 413))
        self.assertEqual(response.json, {"error": "unavailable"})

    def post(self, route, record, **extra):
        return self.ok(self.client.post(route, json=binding(record) | extra))

    def catalog(self, scope="free"):
        return self.ok(self.client.get("/catalog?scope=" + scope))

    def write(self, book, action, **fields):
        book.update(self.ok(self.client.post("/change", json=event(book, action, **fields))))

    def seed(self, words, sid="s16", pid=ISLAND, scope="free"):
        book = self.post("/study", self.catalog(scope), passage=pid)
        if book["state"]["current"] != sid:
            self.write(book, "select", id=sid)
        for index in words:
            self.write(book, "mark", word=index)
        return book

    def page(self, start=None, page=1, query="", scope="free"):
        data = self.post("/marks", start or self.catalog(scope), page=page, query=query)
        self.assertEqual(set(data), {"lang", "scope", "ticket", "page", "pages", "items"})
        self.assertLessEqual(len(data["items"]), 6)
        for row in data["items"]:
            self.assertEqual(
                set(row),
                set(FIELDS)
                | set("book bookTitle number test part title position sentence".split()),
            )
        return data

    def locate(self, page, i=0):
        book = self.ok(self.client.post("/locate", json=pick(page, i)))
        item = page["items"][i]
        row = book["sentences"][item["position"] - 1]
        self.assertEqual((row["id"], row["sentence"]), (item["id"], item["sentence"]))
        self.assertEqual(book["state"]["current"], item["id"])
        self.assertIn(item["word"], book["state"]["pages"][item["id"]]["marks"])
        for field in ("passage", "version", "revision", "word", "title"):
            self.assertEqual(book[field], item[field])
        return book

    def dump(self):
        with closing(sqlite3.connect(self.lab.path)) as db:
            return tuple(db.iterdump())

    def tamper(self, sql, *values):
        with closing(sqlite3.connect(self.lab.path)) as db, db:
            db.execute(sql, values)

    def test_opt_in_only_same_eight_stories(self):
        with ParagraphLab() as old:
            previous = old.client("zh")
            for client in [previous, create_app(self.lib, "zh").test_client()]:
                for path in ("/marks", "/locate"):
                    self.reject(client.post(path, json={}))
                self.reject(client.get("/marks.js"))
            self.assertNotIn(b"marks.js", previous.get("/").data)
            self.assertIn(b"marks.js", self.client.get("/").data)
            self.assertEqual(self.lab.rows, old.rows)
            self.assertEqual(tuple(r["passage"] for r in self.catalog()["items"]), PASSAGES)
            self.assertEqual(len(self.catalog("task")["items"]), 1)
            before = self.dump()
            self.assertEqual(self.page()["items"], [])
            self.assertEqual(self.dump(), before)

    def test_exact_search_repeat_same_sentence_cross_source_and_punctuation(self):
        self.seed([9], "A1", NOTEBOOK)
        self.seed([6, 3], "A1", GARDEN)
        self.seed([7], "s10")  # father's
        self.seed([0, 10], "s01")
        expected = [(GARDEN, 3), (GARDEN, 6), (NOTEBOOK, 9)]
        before = self.dump()
        for query in ("  RoOF! ", "roof.", "“ROOF”", "ＲＯＯＦ"):
            page = self.page(query=query)
            self.assertEqual([(r["passage"], r["word"]) for r in page["items"]], expected)
            for i in range(3):
                book = self.locate(page, i)
                self.assertFalse(book["state"]["pages"]["A1"]["saved"])
                page = self.page(book, query=query)
        for miss in ("roo", "roofs", "roof except", "greenhouse", "father", "PRIVATE_QUERY"):
            self.assertEqual(self.page(query=miss)["items"], [])
        self.assertEqual(len(self.page(query="father’s")["items"]), 1)
        self.assertEqual(before, self.dump())
        self.assertNotIn("PRIVATE_QUERY", str(before))
        self.assertNotIn("Snow covered", str(before))
        self.assertNotIn("Glass Garden", str(before))

    def test_full_order_including_identical_ids_no_writes(self):
        for pid in reversed(PASSAGES):
            self.seed([1, 0], "s01" if pid == ISLAND else "A1", pid)
        before = self.dump()
        expected = [(pid, word) for pid in PASSAGES for word in (0, 1)]
        page = self.page()
        actual = []
        for n in range(1, 4):
            page = self.page(page, n)
            self.assertEqual((page["page"], page["pages"]), (n, 3))
            for i, row in enumerate(page["items"]):
                actual.append((row["passage"], row["word"]))
                book = self.locate(page, i)
                self.assertEqual(self.post("/check", book), {"ok": True})
                page = self.page(book, n)
        self.assertEqual(actual, expected)
        self.assertEqual(self.dump(), before)

    def test_resume_and_saved_unchanged_until_real_edit(self):
        book = self.seed([22, 38])
        self.write(book, "saved")
        self.write(book, "select", id="s33")
        before = self.dump()
        view = self.locate(self.page(query="water"))
        self.assertEqual(len(view["paragraphs"]), 8)
        fresh = self.post("/return", self.page(view))
        self.assertEqual(fresh["items"][0]["position"], 33)
        self.assertEqual(before, self.dump())
        view = self.locate(self.page(fresh))
        self.write(view, "mark", word=22)
        self.assertEqual([r["word"] for r in self.page(view)["items"]], [38])
        fresh = self.catalog()
        self.assertEqual(fresh["items"][0]["position"], 16)
        saved = self.post("/saved", fresh, page=1)
        self.assertEqual([row["id"] for row in saved["items"]], ["s16"])
        view = self.locate(self.page())
        self.write(view, "select", id="s17")
        self.assertEqual(self.catalog()["items"][0]["position"], 17)

    def test_remove_last_page_scroll_back_and_clear_unsaved(self):
        self.seed(range(7))
        last = self.page(page=9999)
        self.assertEqual((last["page"], last["pages"]), (2, 2))
        view = self.locate(last)
        self.write(view, "mark", word=6)
        first = self.page(view, 2)
        self.assertEqual((first["page"], first["pages"], len(first["items"])), (1, 1, 6))
        view = self.locate(first)
        self.write(view, "clear")
        self.assertEqual(self.page(view)["items"], [])
        self.assertEqual(self.post("/saved", self.catalog(), page=1)["items"], [])

    def test_grants_account_language_and_scopes(self):
        self.seed([22])
        self.seed([38], scope="task")
        self.seed([3], "A1", GARDEN)
        for who, lang in (("a", "en"), ("b", "en"), ("b", "zh")):
            self.lab.login(lang, who)
            self.client = self.lab.client(lang)
            for scope in ("free", "task"):
                self.assertEqual(self.page(scope=scope)["items"], [])
                self.seed([1], scope=scope)
        self.lab.login("zh", "a")
        self.assertEqual(len(self.page()["items"]), 2)
        self.lab.permit("a", "zh", "free", GARDEN, False)
        self.assertEqual([r["word"] for r in self.page()["items"]], [22])
        self.assertEqual([r["word"] for r in self.page(scope="task")["items"]], [38])
        self.lab.grant("a", "zh", "task", ISLAND, task=102)
        self.assertEqual(self.page(scope="task")["items"], [])
        self.seed([30], scope="task")
        self.lab.grant("a", "zh", "task", ISLAND, task=101)
        self.assertEqual(self.locate(self.page(scope="task", query="boat"))["word"], 38)

    def test_version_replacement_pinned_task_and_loss_of_readiness(self):
        self.seed([22])
        original = self.seed([38], scope="task")
        old = self.page()
        self.lab.publish("translation")
        self.reject(self.client.post("/locate", json=pick(old)))
        self.assertEqual(self.page()["items"], [])
        self.seed([38])
        pinned = self.locate(self.page(scope="task"))
        self.assertEqual(pinned["version"], original["version"])
        self.lab.publish("points")
        self.assertEqual(self.page()["items"], [])
        self.lab.publish("original")
        self.assertEqual(self.locate(self.page())["word"], 22)
        self.lab.withdraw(ISLAND, True)
        for scope in ("free", "task"):
            self.assertEqual(self.page(scope=scope)["items"], [])

    def test_corrupted_source_and_task_visibility(self):
        self.seed([22])
        self.seed([38], scope="task")
        self.seed([3], "A1", GARDEN)
        page = self.page(scope="task")
        self.lab.tasks[0]["cancelled_at"] = 1
        self.lab.refresh()
        self.reject(self.client.post("/locate", json=pick(page)))
        self.assertEqual(self.page(scope="task")["items"], [])
        page = self.page()
        row = self.lab.rows[ISLAND]
        payload = json.loads(row["payload_json"])
        payload["sentences"][15]["id"] = "s17"
        row["payload_json"] = json.dumps(payload)
        self.lab.refresh()
        self.reject(self.client.post("/check", json=binding(page)))
        self.assertEqual([r["passage"] for r in self.page()["items"]], [GARDEN])

    def test_strict_parameters_and_route_substitution(self):
        self.seed(range(7))
        menu = self.catalog()
        for path in ("/marks", "/locate"):
            self.reject(self.client.get(path))
            self.reject(self.client.post(path + "?query=x", json={}))
            self.reject(
                self.client.post(
                    path, data='{"id":"s16","id":"s16"}', content_type="application/json"
                )
            )
        request = binding(menu) | dict(page=1, query="")
        for key, values in (
            ("query", [True, 2, [], None, "x" * 121, "\x00", "\ud800"]),
            ("page", [False, 0, -1, 1.5, None, "1", 2**31]),
            ("scope", ["task", None, []]),
            ("owner", ["a"]),
        ):
            for value in values:
                self.reject(self.client.post("/marks", json=request | {key: value}))
        for key in request:
            self.reject(
                self.client.post("/marks", json={k: v for k, v in request.items() if k != key})
            )
        page = self.page(menu)
        correct = pick(page)
        for key, values in (
            ("word", [True, False, "1", 0.0, None, -1, 6, 45, 2**63]),
            ("revision", [True, 0, 7, 7.0, None, []]),
            ("version", ["", "bad", {}]),
            ("id", ["A1", "s17", None]),
            ("passage", [GARDEN, None]),
            ("scope", ["task"]),
            ("page", [1]),
            ("sentence", ["text"]),
        ):
            for value in values:
                self.reject(self.client.post("/locate", json=correct | {key: value}))
        for key in correct:
            self.reject(
                self.client.post("/locate", json={k: v for k, v in correct.items() if k != key})
            )
        self.reject(self.lab.client("en").post("/locate", json=correct))
        self.reject(self.client.post("/saved", json=binding(page) | {"page": 1}))
        self.reject(self.client.post("/review", json=select(page, ISLAND) | {"id": "s16"}))
        self.reject(self.client.post("/study", json=select(page, ISLAND)))
        self.reject(self.client.post("/check", json=binding(page) | {"index": True}))
        view = self.locate(page)
        self.reject(self.client.post("/saved", json=binding(view) | {"page": 1}))
        saved = self.post("/saved", self.catalog(), page=1)
        self.reject(self.client.post("/locate", json=correct | binding(saved)))

    def test_consumed_page_concurrent_open_and_edit_replay(self):
        self.seed([22])
        page = self.page()
        request = pick(page)

        def attempt(_):
            return self.lab.client("zh").post("/locate", json=request)

        with ThreadPoolExecutor(max_workers=3) as pool:
            responses = list(pool.map(attempt, range(3)))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409, 409])
        book = next(r.json for r in responses if r.status_code == 200)
        action = event(book, "mark", word=22)
        self.ok(self.client.post("/change", json=action))
        self.reject(self.client.post("/change", json=action))
        self.reject(self.client.post("/locate", json=request))
        self.assertEqual(self.page(book)["items"], [])

    def test_revision_word_and_bad_indices_rechecked_inside_transaction(self):
        self.seed([22, 38])
        page = self.page()
        self.tamper("UPDATE reading SET revision=revision+1")
        self.reject(self.client.post("/locate", json=pick(page)))
        view = self.locate(self.page())
        self.tamper("UPDATE page SET marks='[38]'")
        before = self.dump()
        self.reject(self.client.post("/check", json=binding(view)))
        self.reject(self.client.post("/change", json=event(view, "select", id="s10")))
        self.assertEqual(self.dump(), before)
        for raw in ("[true]", "[38,38]", "[38,22]", "[-1]", "[45]", "[null]", "null", "oops"):
            self.tamper("UPDATE page SET marks=?", raw)
            self.reject(
                self.client.post("/marks", json=binding(self.catalog()) | dict(page=1, query=""))
            )
        self.tamper("UPDATE page SET sentence='missing', marks='[3]'")
        self.reject(
            self.client.post("/marks", json=binding(self.catalog()) | dict(page=1, query=""))
        )

    def test_expiry_during_listing_locate_and_write_rolls_back(self):
        self.seed([22])
        before = self.dump()

        def expire_after(method):
            def delayed(*args, **kwargs):
                result = method(*args, **kwargs)
                self.lib.now = lambda: self.lab.until
                return result

            return delayed

        normal = self.lib.now
        progress = self.lib.progress
        menu = self.catalog()
        with patch.object(progress, "word_page", expire_after(progress.word_page)):
            self.reject(self.client.post("/marks", json=binding(menu) | dict(page=1, query="")))
        self.lib.now = normal
        page = self.page()
        with patch.object(progress, "read", expire_after(progress.read)):
            self.reject(self.client.post("/locate", json=pick(page)))
        self.lib.now = normal
        view = self.locate(self.page())
        with patch.object(progress, "_load", expire_after(progress._load)):
            self.reject(self.client.post("/change", json=event(view, "mark", word=22)))
        self.assertEqual(self.dump(), before)

    def test_filter_batches_only_marked_sentences_no_idle_excerpts(self):
        book = self.seed([3, 22, 38])
        for sid in ("s01", "s06", "s33"):
            self.write(book, "select", id=sid)
            self.write(book, "mark", word=0)
        self.seed([6, 3], "A1", GARDEN)
        menu = self.catalog()
        before = self.dump()
        queries = []
        self.lib.source.db.set_trace_callback(queries.append)
        menu = self.catalog()
        self.assertFalse(queries)
        first = self.page(menu)
        self.assertEqual(len(queries), 6)
        queries.clear()
        self.post("/check", first)
        self.assertFalse(queries)
        hits = self.page(first, query="RoOf")
        self.assertEqual(len(hits["items"]), 2)
        self.assertEqual(len(queries), 4)
        self.assertTrue(all("json_extract" in q and "sentences[1]" not in q for q in queries))
        self.assertNotIn("roof", "".join(queries).lower())
        self.assertEqual(before, self.dump())
