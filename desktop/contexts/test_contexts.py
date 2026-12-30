"""Exercise the opt-in Flask surface against real temporary progress transactions."""

import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from marks import test_marks as old
from marks.lab import Lab as MarksLab
from reader.test_reader import event
from shelf.test_shelf import binding

from contexts.lab import ISLAND, PASSAGES, Lab
from contexts.service import create_app

_, BELL, FERRY, MAP, GARDEN, ROOF, SNOW, RADIO = PASSAGES
BOATS = [("s10", 8), ("s16", 38), ("s18", 1), ("s19", 8), ("s22", 1), ("s31", 10)]


class ContextTest(unittest.TestCase):
    # Reuse the original public API helpers without running its whole-word
    # contract against the new host. D31 is separately verified unchanged.
    ok, reject, post = old.MarkTest.ok, old.MarkTest.reject, old.MarkTest.post
    catalog, locate = old.MarkTest.catalog, old.MarkTest.locate
    write, seed = old.MarkTest.write, old.MarkTest.seed
    dump, tamper, tearDown = old.MarkTest.dump, old.MarkTest.tamper, old.MarkTest.tearDown

    def setUp(self):
        self.lab = self.enterContext(Lab())
        self.lib = self.lab.library
        self.client = self.lab.client("zh")

    def boats(self):
        for sid, index in BOATS:
            book = self.seed([index], sid)
        self.write(book, "saved")
        self.write(book, "select", id="s33")
        self.seed([9], "A2", BELL)
        self.seed([2], "A3", FERRY)

    def search(self, query="", start=None, page=1, **opts):
        response = self.post("/marks", start or self.catalog(), query=query, page=page, **opts)
        self.assertLessEqual(len(response["items"]), 6)
        return response

    def step(self, view, direction=1):
        result = self.post("/context", view, direction=direction)
        self.assertNotEqual(view["ticket"], result["ticket"])
        before, now = view["context"], result["context"]
        expected = before["next" if direction == 1 else "previous"]
        self.assertEqual(now["index"], before["index"] + direction)
        self.assertEqual(now["total"], before["total"])
        self.assertEqual(result["source"]["position"], expected["position"])
        self.assertEqual(result["state"]["current"], expected["id"])
        for key in ("word", "passage", "revision", "version"):
            self.assertEqual(result[key], expected[key])
        return result

    def test_closed_and_legacy_hosts(self):
        with MarksLab() as lab:
            self.assertEqual(self.lab.rows, lab.rows)
            self.assertEqual(len(self.catalog()["items"]), 8)
            for client in (create_app(self.lib, "zh").test_client(), lab.client("zh")):
                self.reject(client.post("/context", json={}))
                self.reject(client.get("/contexts.js"))
            legacy = lab.client("zh")
            menu = self.ok(legacy.get("/catalog?scope=free"))
            payload = binding(menu) | dict(page=1, query="oat", exact=False)
            self.reject(legacy.post("/marks", json=payload))
            self.assertNotIn(b"contexts.js", legacy.get("/").data)
            self.assertIn(b"contexts.js", self.client.get("/").data)

    def test_exact_first_partial_middle_suffix_and_no_unmarked_words(self):
        self.seed([4], "s09")
        self.seed([9], "s28")
        self.seed([7], "s23")
        self.seed([7], "s10")
        self.seed([6], "s11")
        self.seed([1, 9], "A1", ROOF)
        self.boats()
        before = self.dump()
        for term, count in [
            ("boa", 9),
            ("oat", 10),
            ("bour", 2),
            ("roof", 1),
            ("father", 2),
            ("father’s", 1),
            ("water", 0),
            ("clock", 0),
            ("hand", 0),
            ("o.t", 0),
            ("o%a", 0),
            ("PRIVATE_QUERY", 0),
        ]:
            page = self.search(term)
            total = sum(
                len(self.search(term, page=i)["items"]) for i in range(1, page["pages"] + 1)
            )
            self.assertEqual(total, count, term)
        for exact in (True, False):
            term = "  “ＢoＡＴ.”  "
            first = self.search(term, exact=exact)
            second = self.search(term, first, 2, exact=exact)
            items = first["items"] + second["items"]
            self.assertEqual([row["exact"] for row in items], [True] * 8 + [False] * (not exact))
            self.assertEqual([r["id"] for r in items[:6]], [sid for sid, _ in BOATS])
            self.assertEqual(items[-1]["id"], "A3" if exact else "s09")
        self.assertEqual(self.search("boa", exact=True)["items"], [])
        self.assertEqual(self.search("father", exact=True)["items"][0]["id"], "s11")
        self.assertNotIn("PRIVATE_QUERY", str(self.dump()))
        self.assertEqual(before, self.dump())

    def test_cross_page_both_directions_stable_resume_no_partial_neighbor(self):
        self.seed([4], "s09")
        self.seed([9], "s28")
        self.boats()
        before = self.dump()
        start = self.search("oat")
        self.assertEqual(self.locate(start)["context"]["total"], 1)
        view = self.locate(self.search("oat"), 1)
        self.assertIsNone(view["context"]["previous"])
        for pid, sid, word in [
            *((ISLAND, sid, word) for sid, word in BOATS[1:]),
            (BELL, "A2", 9),
            (FERRY, "A3", 2),
        ]:
            view = self.step(view)
            self.assertEqual(
                (view["passage"], view["state"]["current"], view["word"]), (pid, sid, word)
            )
        self.assertIsNone(view["context"]["next"])
        self.reject(self.client.post("/context", json=binding(view) | {"direction": 1}))
        for _ in range(7):
            view = self.step(view, -1)
        self.assertEqual(view["context"]["index"], 1)
        returned = self.search("oat", view)
        self.assertEqual(start["items"], returned["items"])
        self.assertEqual(before, self.dump())

    def test_same_sentence_same_id_different_passage_and_edits(self):
        self.seed([6, 3], "A1", GARDEN)
        self.seed([9], "A1", ROOF)
        view = self.locate(self.search("oo"))
        self.write(view, "translation")
        view = self.step(view)
        self.assertEqual((view["word"], view["context"]["index"]), (6, 2))
        self.write(view, "saved")
        view = self.step(view)
        self.assertEqual(view["passage"], ROOF)
        view = self.step(view, -1)
        self.assertTrue(view["state"]["pages"]["A1"]["saved"])
        self.write(view, "mark", word=6)
        self.assertIsNone(view["context"])
        self.reject(self.client.post("/context", json=binding(view) | {"direction": 1}))
        self.write(view, "mark", word=6)
        self.assertEqual(self.step(view, -1)["word"], 3)

    def test_relocated_entry_row_and_last_page_after_removal(self):
        self.boats()
        view = self.locate(self.search("boa", page=2))
        earlier = self.step(view, -1)
        self.write(earlier, "mark", word=10)
        page = self.search("boa", earlier, 2)
        self.assertEqual((page["page"], page["items"][5]["passage"]), (1, BELL))
        last = self.locate(self.search("boa", page, 2))
        self.write(last, "clear")
        back = self.search("boa", last, 2)
        self.assertEqual((back["page"], back["pages"], len(back["items"])), (1, 1, 6))

    def test_invalid_parameters_and_foreign_tickets(self):
        self.boats()
        menu = self.catalog()
        for invalid in (None, 0, 1, "true", {}, []):
            self.reject(
                self.client.post(
                    "/marks", json=binding(menu) | dict(exact=invalid, page=1, query="oat")
                )
            )
        for source in (menu, self.search("boa")):
            self.reject(self.client.post("/context", json=binding(source) | {"direction": 1}))
        view = self.locate(self.search("boa"))
        body = binding(view) | {"direction": 1}
        self.reject(self.client.get("/context"))
        self.reject(self.client.post("/context?query=x", json=body))
        self.reject(self.lab.client("en").post("/context", json=body))
        for value in (-1, True, False, 1.0, 0, 2, "1", [], {}):
            self.reject(self.client.post("/context", json=body | {"direction": value}))
        for key in (
            "passage",
            "id",
            "word",
            "query",
            "version",
            "revision",
            "scope",
            "position",
            "account",
        ):
            self.reject(self.client.post("/context", json=body | {key: "task"}))
        self.step(view)
        self.reject(self.client.post("/context", json=body))
        self.reject(self.client.post("/change", json=event(view)))

    def test_atomic_corrupt_neighbor_on_first_and_following_edits(self):
        self.boats()
        view = self.locate(self.search("boat"), 5)
        for action in ("translation", "analysis", "saved"):
            self.tamper("UPDATE page SET marks='[999]' WHERE sentence='A2'")
            before = self.dump()
            ticket = self.lib.tickets["zh"]
            self.reject(self.client.post("/change", json=event(view, action)))
            self.assertEqual(before, self.dump())
            self.assertIs(ticket, self.lib.tickets["zh"])
            self.tamper("UPDATE page SET marks='[9]' WHERE sentence='A2'")
            self.write(view, action)
        self.assertEqual(self.step(view)["passage"], BELL)

    def test_expiry_after_window_reverts_change_and_step(self):
        self.boats()
        view = self.locate(self.search("boat"), 5)
        window = self.lib._window

        def expire(*args, **kwargs):
            result = window(*args, **kwargs)
            self.lib.now = lambda: self.lab.until
            return result

        old_clock = self.lib.now
        for action in ("saved", "translation"):
            before, ticket = self.dump(), self.lib.tickets["zh"]
            with patch.object(self.lib, "_window", expire):
                self.reject(self.client.post("/change", json=event(view, action)))
            self.lib.now = old_clock
            self.assertEqual(before, self.dump())
            self.assertIs(ticket, self.lib.tickets["zh"])
            self.write(view, action)
        ticket = self.lib.tickets["zh"]
        with patch.object(self.lib, "_window", expire):
            self.reject(self.client.post("/context", json=binding(view) | {"direction": 1}))
        self.lib.now = old_clock
        self.assertIs(ticket, self.lib.tickets["zh"])
        self.step(view)

        page = self.search("boat")
        ticket = self.lib.tickets["zh"]
        with patch.object(self.lib, "_window", expire):
            self.reject(self.client.post("/locate", json=old.pick(page)))
        self.lib.now = old_clock
        self.assertIs(ticket, self.lib.tickets["zh"])
        self.locate(page)

    def test_recheck_both_target_and_neighbor(self):
        self.boats()
        view = self.locate(self.search("boat"), 5)
        for sid, original in [("s31", "[10]"), ("A2", "[9]")]:
            self.tamper("UPDATE page SET marks='[]' WHERE sentence=?", sid)
            self.reject(self.client.post("/context", json=binding(view) | {"direction": 1}))
            self.tamper("UPDATE page SET marks=? WHERE sentence=?", original, sid)
        self.tamper("UPDATE reading SET revision=revision+1 WHERE passage=?", BELL)
        self.reject(self.client.post("/context", json=binding(view) | {"direction": 1}))

    def test_only_one_step_per_ticket(self):
        self.boats()
        view = self.locate(self.search("boat"))

        def invoke(_):
            return self.lab.client("zh").post("/context", json=binding(view) | {"direction": 1})

        with ThreadPoolExecutor(max_workers=3) as pool:
            self.assertEqual(
                sorted(r.status_code for r in pool.map(invoke, range(3))), [200, 409, 409]
            )

    def test_host_changes_do_not_follow_old_tickets(self):
        self.boats()
        for change, args, restore in [
            ("permit", ("a", "zh", "free", BELL, False), ("a", "zh", "free", BELL, True)),
            ("publish", ("translation",), ("original",)),
            ("login", ("zh", "b"), ("zh", "a")),
            ("exam", ("a", True), ("a", False)),
            ("allow", ("zh", False), ("zh", True)),
        ]:
            view = self.locate(self.search("boat"), 5)
            getattr(self.lab, change)(*args)
            self.reject(self.client.post("/context", json=binding(view) | {"direction": 1}))
            self.reject(self.client.post("/check", json=binding(view)))
            getattr(self.lab, change)(*restore)

    def test_scoped_task_and_spelling_isolation(self):
        self.boats()
        for account in ("a", "b"):
            for lang in ("en", "zh"):
                self.client = self.lab.client(lang)
                self.lab.login(lang, account)
                self.assertEqual(self.search("boa", self.catalog("task"))["items"], [])
                for sid, index in BOATS[:2]:
                    self.seed([index], sid, scope="task")
                page = self.search("oat", self.catalog("task"))
                view = self.step(self.locate(page))
                self.assertEqual(view["context"]["total"], 2)
                if (account, lang) != ("a", "zh"):
                    self.assertEqual(self.search("oat")["items"], [])
        self.lab.login("zh", "a")
        view = self.locate(self.search("boa", self.catalog("task")))
        self.lab.grant("a", "zh", "task", ISLAND, task=102)
        self.reject(self.client.post("/context", json=binding(view) | {"direction": 1}))
        self.assertEqual(self.search("boa", self.catalog("task"))["items"], [])

    def test_batch_read_and_idle_no_source_reads(self):
        self.boats()
        menu = self.catalog()
        statements = []
        db = self.lib.source.db
        db.set_trace_callback(statements.append)
        page = self.search("oa", menu)
        self.assertEqual(len(statements), 3 + 6)
        for source in (page, None):
            source = source or self.locate(page)
            statements.clear()
            for _ in range(3):
                self.assertTrue(self.post("/check", source)["ok"])
            self.assertEqual(statements, [])
