"""Isolated synthetic shelf. No site configuration or real learner records."""

import itertools
import json
import sqlite3
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reader.test_reader import event
from shelf.lab import ISLAND, PASSAGES, Lab
from shelf.service import create_app
from shelf.test_shelf import binding, select

_, BELL, FERRY, MAP, GARDEN, SNOW = PASSAGES


def pick(data, pid=ISLAND, sid="A1"):
    return select(data, pid) | {"id": sid}


class FindTest(unittest.TestCase):
    def setUp(self):
        self.lab = self.enterContext(Lab())
        self.lib = self.lab.library
        self.client = self.lab.client("zh")

    def tearDown(self):
        for db, initial in self.lab.images:
            self.assertEqual(db.execute("PRAGMA query_only").fetchone()[0], 1)
            self.assertEqual(db.total_changes, 0)
            self.assertEqual(db.serialize(), initial)
        self.assertNotIn("app", sys.modules)
        self.assertNotIn("config", sys.modules)

    def ok(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.private and response.cache_control.no_store)
        self.assertNotIn("Set-Cookie", response.headers)
        self.assertNotIn(b"PRIVATE_SENTINEL", response.data)
        return response.json

    def reject(self, response):
        self.assertIn(response.status_code, (400, 403, 404, 405, 409, 413))
        self.assertTrue(response.cache_control.no_store)
        self.assertEqual(response.json, {"error": "unavailable"})

    def post(self, path, data):
        return self.ok(self.client.post(path, json=data))

    def catalog(self, scope="free"):
        return self.ok(self.client.get("/catalog?scope=" + scope))

    def book(self, pid=ISLAND, scope="free"):
        return self.post("/study", select(self.catalog(scope), pid))

    def edit(self, book, action, **fields):
        book.update(self.post("/change", event(book, action, **fields)))

    def star(self, pid=ISLAND, sid="A1", scope="free"):
        book = self.book(pid, scope)
        if book["state"]["current"] != sid:
            self.edit(book, "select", id=sid)
        self.edit(book, "saved")
        return book

    def saved(self, current=None, page=1, scope="free"):
        data = self.post("/saved", binding(current or self.catalog(scope)) | {"page": page})
        self.assertEqual(set(data), {"lang", "scope", "ticket", "items", "page", "pages"})
        self.assertLessEqual(len(data["items"]), 6)
        for item in data["items"]:
            self.assertEqual(
                set(item),
                set("book bookTitle number test part passage title position id sentence".split()),
            )
        return data

    def dump(self):
        with closing(sqlite3.connect(self.lab.path)) as db:
            return "\n".join(db.iterdump())

    def test_off_by_default_and_strict_requests(self):
        for path in ("/saved", "/review", "/return"):
            default = create_app(self.lib, "zh").test_client()
            self.reject(default.post(path, json={}))
            self.reject(self.client.get(path))
            self.reject(self.client.post(path + "?page=1", json={}))
            self.reject(
                self.client.post(
                    path, data='{"scope":1,"scope":2}', content_type="application/json"
                )
            )
        cat = self.catalog()
        key = binding(cat)
        for value in (False, 0, -1, 1.5, None, "1", {}, [], 2**31):
            self.reject(self.client.post("/saved", json=key | {"page": value}))
        for fields in (
            dict(scope="task"),
            dict(account="b"),
            dict(query="PRIVATE_QUERY"),
            dict(passage=ISLAND),
            dict(version="x"),
            dict(client="a"),
            dict(task=102),
        ):
            self.reject(self.client.post("/saved", json=key | {"page": 1} | fields))
        self.reject(self.client.post("/check", json=key | dict(index=1)))
        self.reject(self.client.post("/check", json=key | dict(index=True, query="PRIVATE_QUERY")))
        self.reject(self.client.post("/review", json=pick(cat)))
        self.reject(self.client.post("/study", json=pick(cat)))
        self.reject(self.lab.client("en").post("/saved", json=key | {"page": 1}))
        page = self.saved(cat)
        self.assertEqual((page["items"], page["page"], page["pages"]), ([], 1, 1))
        self.reject(self.client.post("/study", json=select(page, ISLAND)))
        self.reject(self.client.post("/review", json=pick(page)))
        self.reject(self.client.post("/check", json=binding(page) | dict(index=True)))
        self.reject(self.client.post("/return", json=binding(page) | dict(query="PRIVATE_QUERY")))
        self.assertNotIn("PRIVATE_QUERY", self.dump())

    def test_index_follows_grants_without_renumbering(self):
        for pid in PASSAGES:
            if pid != GARDEN:
                self.lab.permit("a", "zh", "free", pid, False)
        cat = self.catalog()
        self.assertEqual(set(cat), set("lang scope ticket items resume".split()))
        self.assertEqual(self.post("/check", binding(cat)), {"ok": True})
        index = self.post("/check", binding(cat) | dict(index=True))
        self.assertEqual(
            index,
            dict(
                ok=True,
                index={
                    GARDEN: dict(
                        number=2, part=2, zh="山间夜记", en="Nights in the Hills", alias="玻璃花园"
                    )
                },
            ),
        )
        self.assertNotIn("coast", str(index).lower())
        task = self.catalog("task")
        self.assertEqual(
            set(self.post("/check", binding(task) | dict(index=True))["index"]), {ISLAND}
        )
        self.lab.permit("a", "zh", "task", ISLAND, False)
        self.reject(self.client.post("/check", json=binding(task) | dict(index=True)))
        self.assertEqual(
            self.post("/check", binding(self.catalog("task")) | dict(index=True))["index"], {}
        )

    def test_cross_story_focus_is_not_a_write(self):
        origin = self.star(ISLAND, "A2")
        self.edit(origin, "mark", word=1)
        self.edit(origin, "select", id="A4")
        self.star(SNOW, "A2")
        before = self.dump()
        page = self.saved()
        a, b = page["items"]
        self.assertEqual((a["passage"], b["passage"]), (ISLAND, SNOW))
        self.assertEqual(a["sentence"], origin["sentences"][1]["sentence"])
        self.assertNotEqual(a["sentence"], b["sentence"])
        view = self.post("/review", pick(page, ISLAND, "A2"))
        self.assertEqual(view["state"]["current"], "A2")
        self.assertEqual(view["state"]["pages"]["A2"]["marks"], [1])
        self.assertEqual(self.post("/check", binding(view)), {"ok": True})
        page = self.saved(view)
        cat = self.post("/return", binding(page))
        self.assertEqual(cat["resume"], SNOW)
        self.assertEqual(cat["items"][0]["position"], 4)
        self.assertEqual(self.dump(), before)
        for field in (a["sentence"], b["sentence"], a["title"], a["bookTitle"], page["ticket"]):
            self.assertNotIn(field, before)
        self.assertEqual(self.book()["state"], origin["state"])
        view = self.post("/review", pick(self.saved(), ISLAND, "A2"))
        self.reject(self.client.post("/change", json=event(view, id="A4")))
        self.edit(view, "saved")
        self.edit(view, "translation")
        page = self.saved(view)
        self.assertEqual(page["items"], [b])
        self.assertEqual(self.post("/return", binding(page))["resume"], ISLAND)
        self.assertEqual(self.book()["state"]["current"], "A2")
        self.assertTrue(self.book(SNOW)["state"]["pages"]["A2"]["saved"])

    def test_first_action_commits_only_the_intended_cursor_and_annotation(self):
        for action in ("select", "analysis", "mark", "translation", "clear", "saved"):
            book = self.book()
            self.edit(book, "select", id="A3")
            if not book["state"]["pages"]["A3"]["saved"]:
                self.edit(book, "saved")
            self.edit(book, "select", id="A4")
            view = self.post("/review", pick(self.saved(), ISLAND, "A3"))
            args = {"select": {"id": "A1"}, "mark": {"word": 2}}.get(action, {})
            self.edit(view, action, **args)
            self.assertEqual(view["state"]["current"], "A1" if action == "select" else "A3")
            self.assertEqual(view["state"]["pages"]["A4"], book["state"]["pages"]["A4"])
            self.assertEqual(self.book()["state"], view["state"])

    def test_paged_order_off_page_and_replay_denied(self):
        keys = [(pid, f"A{i}") for pid in PASSAGES for i in (1, 3)]
        keys.append((SNOW, "A4"))
        for pid, sid in reversed(keys):
            self.star(pid, sid)
        first = self.saved()
        self.assertEqual(first["pages"], 3)
        command = pick(first, *keys[0])
        for change in (
            dict(passage=SNOW),
            dict(scope="task"),
            dict(id="A2"),
            dict(id=1),
            dict(id=[]),
            dict(position=1),
            dict(task=101),
            dict(version="guess"),
        ):
            self.reject(self.client.post("/review", json=command | change))
        self.reject(self.lab.client("en").post("/review", json=command))
        second = self.saved(first, 2)
        self.reject(self.client.post("/review", json=command))
        last = self.saved(second, 3)
        rows = first["items"] + second["items"] + last["items"]
        self.assertEqual([(x["passage"], x["id"]) for x in rows], keys)
        self.assertEqual(
            (rows[-1]["number"], rows[-1]["test"], rows[-1]["part"], rows[-1]["position"]),
            (2, 2, 1, 4),
        )
        view = self.post("/review", pick(last, *keys[-1]))
        self.edit(view, "saved")
        fallback = self.saved(view, 3)
        self.assertEqual(
            (fallback["page"], fallback["pages"], fallback["items"]), (2, 2, second["items"])
        )

    def test_accounts_clients_and_assignment_ids_do_not_mix(self):
        expected = {}
        for i, (account, lang, scope) in enumerate(
            itertools.product(("a", "b"), ("zh", "en"), ("free", "task"))
        ):
            self.client = self.lab.client(lang)
            self.lab.login(lang, account)
            self.assertEqual(self.saved(scope=scope)["items"], [])
            sid = "A" + str(i // 2 + 1)
            saved = self.star(ISLAND, sid, scope)
            self.edit(saved, "mark", word=i % 2)
            if scope == "free":
                self.star(SNOW, sid)
            expected[account, lang, scope] = sid, saved["state"]
        for account, lang, scope in reversed(expected):
            self.client = self.lab.client(lang)
            self.lab.login(lang, account)
            sid, state = expected[account, lang, scope]
            page = self.saved(scope=scope)
            self.assertEqual(
                [r["id"] for r in page["items"]], [sid] * (2 if scope == "free" else 1)
            )
            self.assertEqual(self.post("/review", pick(page, ISLAND, sid))["state"], state)
        self.client = self.lab.client("zh")
        self.lab.grant("a", "zh", "task", ISLAND, task=102)
        self.assertFalse(self.saved(scope="task")["items"])
        self.star(ISLAND, "A4", "task")
        page = self.saved(scope="task")
        self.lab.grant("a", "zh", "task", ISLAND, task=101)
        self.reject(self.client.post("/review", json=pick(page, ISLAND, "A4")))
        self.assertEqual(self.saved(scope="task")["items"][0]["id"], "A1")

    def test_changed_version_and_pinned_task(self):
        book = self.star()
        task = self.star(scope="task")
        page = self.saved()
        self.lab.publish("translation")
        self.reject(self.client.post("/review", json=pick(page)))
        self.assertFalse(self.saved()["items"])
        pinned = self.saved(scope="task")
        self.assertEqual(self.post("/review", pick(pinned))["version"], task["version"])
        self.star(ISLAND, "A3")
        self.lab.publish("original")
        page = self.saved()
        self.assertEqual([x["id"] for x in page["items"]], ["A1"])
        self.assertEqual(self.post("/review", pick(page))["version"], book["version"])
        self.lab.withdraw(ISLAND, True)
        for scope in ("task", "free"):
            self.assertFalse(self.saved(scope=scope)["items"])
        self.lab.withdraw(ISLAND, False)
        page = self.saved(scope="task")
        self.lab.tasks[0]["cancelled_at"] = self.lab.until - 10
        self.lab.refresh()
        self.reject(self.client.post("/check", json=binding(page)))
        self.reject(self.client.post("/review", json=pick(page)))
        self.assertFalse(self.saved(scope="task")["items"])

    def test_only_page_excerpts_no_notes_and_no_idle_scans(self):
        for pid in PASSAGES:
            self.star(pid)
            self.star(pid, "A4")
        self.star(scope="task")
        sql = []
        self.lib.source.db.set_trace_callback(sql.append)
        for scope, count in (("free", 6), ("task", 1)):
            cat = self.catalog(scope)
            sql.clear()
            if scope == "free":
                self.post("/check", binding(cat) | dict(index=True))
                self.post("/check", binding(cat))
                self.assertEqual(sql, [])
            page = self.saved(cat)
            projections = [q for q in sql if "json_extract" in q]
            self.assertEqual(len(projections), count)
            for q in sql:
                self.assertTrue("json_extract" in q or "SELECT expires" in q)
                self.assertNotIn("translation", q)
            sql.clear()
            self.post("/check", binding(page))
            self.assertTrue(all("SELECT expires" in q for q in sql))
            sql.clear()
            view = self.post("/review", pick(page))
            self.assertGreaterEqual(sum("FROM reading_passage_analysis" in q for q in sql), 2)
            sql.clear()
            self.saved(view)
            self.assertTrue(all("json_extract" in q or "SELECT expires" in q for q in sql))

    def test_revocation_account_switch_and_exam_invalidate_old_tickets(self):
        self.star()
        for revoke, undo in (
            (lambda: self.lab.login("zh", "b"), lambda: self.lab.login("zh", "a")),
            (lambda: self.lab.exam("a", True), lambda: self.lab.exam("a", False)),
            (
                lambda: self.lab.permit("a", "zh", "free", ISLAND, False),
                lambda: self.lab.permit("a", "zh", "free", ISLAND, True),
            ),
            (lambda: self.lab.allow("zh", False), lambda: self.lab.allow("zh", True)),
        ):
            for review in (False, True):
                page = self.saved()
                target = self.post("/review", pick(page)) if review else page
                revoke()
                self.reject(self.client.post("/return", json=binding(target)))
                self.reject(self.client.post("/saved", json=binding(target) | dict(page=1)))
                self.reject(self.client.post("/check", json=binding(target)))
                self.reject(self.client.post("/review", json=pick(page)))
                undo()
                self.reject(self.client.post("/check", json=binding(target)))
        page = self.saved()
        key = ("a", "zh", "free", ISLAND)
        self.lib.grants[key] = replace(self.lib.grants[key], active=False)
        self.reject(self.client.post("/check", json=binding(page)))
        self.reject(self.client.post("/review", json=pick(page)))
        self.assertFalse(self.saved()["items"])

    def test_task_deadline_checked_even_on_same_image(self):
        deadline = self.lab.until - 120
        self.lab.tasks[0]["expires"] = deadline
        self.lab.refresh()
        self.star(scope="task")
        page = self.saved(scope="task")
        clock = self.lib.now
        self.lib.now = lambda: deadline
        self.reject(self.client.post("/saved", json=binding(page) | dict(page=1)))
        self.reject(self.client.post("/check", json=binding(page)))
        self.reject(self.client.post("/review", json=pick(page)))
        self.assertEqual(self.saved(scope="task")["items"], [])
        self.lib.now = clock

    def test_duplicate_fields_in_source_or_assignment_block_ambiguous_quotes(self):
        self.star()
        self.star(scope="task")
        for scope, row, key in (
            ("free", self.lab.rows[ISLAND], "payload_json"),
            ("task", self.lab.tasks[0], "question_ids"),
        ):
            raw = row[key]
            for field in ("sentence", r"sent\u0065nce"):
                page = self.saved(scope=scope)
                row[key] = raw.replace('"sentence":', f'"{field}":"Another draft.","sentence":', 1)
                self.lab.refresh()
                self.reject(self.client.post("/review", json=pick(page)))
                self.reject(self.client.post("/saved", json=binding(page) | dict(page=1)))
                self.assertNotIn(ISLAND, [x["passage"] for x in self.catalog(scope)["items"]])
                self.assertFalse(self.saved(scope=scope)["items"])
                row[key] = raw
                self.lab.refresh()
                self.assertIn("At low tide", self.saved(scope=scope)["items"][0]["sentence"])

    def test_corrupt_source_and_stale_saved_flags_are_not_tickets(self):
        self.star()
        page = self.saved()
        old = self.lab.rows[ISLAND]["payload_json"]
        payload = json.loads(old)
        payload["sentences"][0]["translation"] += " changed"
        self.lab.rows[ISLAND]["payload_json"] = json.dumps(payload)
        self.lab.refresh()
        self.reject(self.client.post("/review", json=pick(page)))
        self.reject(self.client.post("/check", json=binding(page)))
        self.lab.rows[ISLAND]["payload_json"] = old
        self.lab.refresh()
        for opened in (False, True):
            page = self.saved()
            if opened:
                view = self.post("/review", pick(page))
            with closing(sqlite3.connect(self.lab.path)) as db, db:
                db.execute("UPDATE page SET saved=0")
            if opened:
                self.reject(self.client.post("/change", json=event(view)))
                self.reject(self.client.post("/check", json=binding(view)))
            else:
                self.reject(self.client.post("/review", json=pick(page)))
                self.reject(self.client.post("/check", json=binding(page)))
            self.star()

    def test_atomic_page_consumption_and_expiration_rollback(self):
        book = self.star()
        self.edit(book, "select", id="A4")
        original = self.dump()
        page = self.saved()

        def race(_):
            return self.lab.client("zh").post("/review", json=pick(page))

        with ThreadPoolExecutor(max_workers=3) as pool:
            replies = list(pool.map(race, range(3)))
        self.assertEqual(sorted(r.status_code for r in replies), [200, 409, 409])
        view = next(r.json for r in replies if r.status_code == 200)
        clock = self.lib.now
        for path, payload in (
            ("/change", lambda: event(view)),
            ("/saved", lambda: binding(self.catalog()) | dict(page=1)),
            ("/review", lambda: pick(self.saved())),
        ):
            args = payload()
            self.lib.now = Mock(side_effect=[self.lab.until - 1, self.lab.until])
            self.reject(self.client.post(path, json=args))
            self.lib.now = clock
            self.assertEqual(self.dump(), original)
        self.assertEqual(self.book()["state"], book["state"])
