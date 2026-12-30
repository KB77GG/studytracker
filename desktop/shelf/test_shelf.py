"""Exercise only the isolated command-line host and its two Flask clients."""

import itertools
import json
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reader.test_reader import event, source_functions

from shelf.lab import HERE, ISLAND, PASSAGES, Lab
from shelf.positions import ShelfProgress
from shelf.service import create_app

_, BELL, FERRY, MAP, GARDEN, SNOW = PASSAGES


def binding(view):
    return {"scope": view["scope"], "ticket": view["ticket"]}


def select(view, pid):
    return binding(view) | {"passage": pid}


class ShelfTest(unittest.TestCase):
    def setUp(self):
        self.lab = self.enterContext(Lab())
        self.lib = self.lab.library
        self.zh, self.en = (self.lab.client(lang) for lang in ("zh", "en"))

    def tearDown(self):
        for db, image in self.lab.images:
            self.assertEqual(db.execute("PRAGMA query_only").fetchone()[0], 1)
            self.assertEqual(db.total_changes, 0)
            self.assertEqual(db.serialize(), image)
        self.assertNotIn("app", sys.modules)
        self.assertNotIn("config", sys.modules)

    def ok(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.no_store and response.cache_control.private)
        self.assertNotIn("Set-Cookie", response.headers)
        self.assertNotIn("PRIVATE_SENTINEL", response.get_data(as_text=True))
        return response.json

    def denied(self, response):
        self.assertIn(response.status_code, (400, 403, 404, 405, 409, 413))
        self.assertEqual(response.json, {"error": "unavailable"})
        self.assertTrue(response.cache_control.no_store)

    def catalog(self, client, scope="free"):
        data = self.ok(client.get("/catalog?scope=" + scope))
        self.assertEqual(set(data), {"lang", "scope", "ticket", "items", "resume"})
        self.assertEqual(data["scope"], scope)
        for item in data["items"]:
            self.assertEqual(
                set(item), set("book bookTitle test title passage position total".split())
            )
        return data

    def open(self, client, pid, scope="free"):
        menu = self.catalog(client, scope)
        view = self.ok(client.post("/study", json=select(menu, pid)))
        self.assertEqual(view["passage"], pid)
        return view

    def edit(self, client, view, action, **extra):
        after = self.ok(client.post("/change", json=event(view, action, **extra)))
        self.assertEqual(after["revision"], view["revision"] + 1)
        view.update(after)

    def test_samples_match_original_format(self):
        funcs = source_functions()
        articles = json.loads((HERE / "stories.json").read_text())
        self.assertEqual(tuple(row["passage_id"] for row in articles), PASSAGES[1:])
        self.assertEqual(len({r["content_hash"] for r in self.lab.rows.values()}), len(PASSAGES))
        with tempfile.TemporaryDirectory() as temp:
            for article in articles:
                pid = article["passage_id"]
                paragraph = " ".join(row["sentence"] for row in article["sentences"])
                for row in article["sentences"]:
                    for span in row["expressions"]:
                        self.assertIn(span["text"].lower(), row["sentence"].lower())
                source = {
                    "content": {
                        "title": article["passage_title"],
                        "paragraphs": [dict(label="A", text=paragraph)],
                    }
                }
                meta = {
                    pid: dict(
                        passage=source,
                        source_kind=article["source_kind"],
                        test_id=article["test_id"],
                    )
                }
                file = Path(temp) / "article.json"
                file.write_text(json.dumps(article))
                self.assertEqual(funcs["validate_sample"](file, meta), [])
                record = self.lab.rows[pid]
                self.assertEqual(funcs["compute_content_hash"](source), record["content_hash"])
                self.assertEqual(
                    funcs["normalize_payload"](article), json.loads(record["payload_json"])
                )

    def test_default_closed_and_only_lab_assets(self):
        for mode in (1, False, None):
            default = create_app(self.lib, "zh", testing=mode).test_client()
            for path in ("/", "/reader.js", "/shelf.js", "/catalog?scope=free"):
                self.denied(default.get(path))
        for path in ("/", "/reader.js", "/reader.css", "/shelf.css", "/shelf.js"):
            response = self.zh.get(path)
            with response:
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.cache_control.no_store)
                self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])
        for path in (
            "/login",
            "/api/reading-study",
            "/stories.json",
            "/notes.json",
            "/static/shelf.js",
            "/study?scope=task",
            "/shelf.html",
        ):
            self.denied(self.zh.get(path))
        self.lab.apps["zh"].testing = False
        self.denied(self.zh.get("/catalog?scope=free"))
        self.assertTrue(self.catalog(self.en)["items"])

    def test_projection_has_only_authorized_metadata(self):
        for pid in PASSAGES[1:]:
            self.lab.permit("a", "en", "free", pid, False)
        menu = self.catalog(self.en)
        self.assertEqual(len(menu["items"]), 1)
        self.assertEqual(menu["items"][0]["passage"], ISLAND)
        self.assertIsNone(menu["resume"])
        for pid in PASSAGES[1:]:
            self.assertNotIn(self.lab.rows[pid]["passage_title"], str(menu))
            self.assertNotIn(pid, str(menu))
            self.denied(self.en.post("/study", json=select(menu, pid)))
        for token in ("hills", "https:", "payload", "student", "low tide", "skip", "task_id"):
            self.assertNotIn(token, str(menu))
        self.assertEqual(len(self.catalog(self.zh)["items"]), 6)
        self.lab.permit("a", "en", "free", ISLAND, False)
        empty = self.catalog(self.en)
        self.assertEqual(empty["items"], [])
        self.assertIsNone(empty["resume"])
        self.ok(self.en.post("/check", json=binding(empty)))
        self.assertEqual(len(self.catalog(self.en, "task")["items"]), 1)

    def test_scope_task_is_a_separate_single_assignment(self):
        task = self.catalog(self.zh, "task")
        self.assertEqual([i["passage"] for i in task["items"]], [ISLAND])
        for pid in PASSAGES[1:]:
            self.denied(self.zh.post("/study", json=select(task, pid)))
        self.denied(self.zh.post("/study", json=select(task, ISLAND) | {"scope": "free"}))
        view = self.ok(self.zh.post("/study", json=select(task, ISLAND)))
        self.edit(self.zh, view, "select", id="A4")
        self.lab.grant("a", "zh", "task", ISLAND, task=102)
        self.assertIsNone(self.catalog(self.zh, "task")["resume"])
        self.assertEqual(self.open(self.zh, ISLAND, "task")["revision"], 0)
        self.lab.grant("a", "zh", "task", ISLAND, task=201)
        self.assertFalse(self.catalog(self.zh, "task")["items"])
        self.lab.grant("a", "zh", "task", ISLAND, task=101)
        self.assertEqual(self.open(self.zh, ISLAND, "task")["state"], view["state"])
        self.lab.tasks[0]["cancelled_at"] = self.lab.until - 300
        self.lab.refresh()
        self.assertFalse(self.catalog(self.zh, "task")["items"])
        self.assertIsNone(self.catalog(self.zh)["resume"])

    def test_reject_forgery_duplicate_fields_and_cross_endpoint(self):
        for query in (
            "",
            "?scope=free&scope=task",
            "?scope=free&lang=en",
            "?scope=free&account=a",
            "?scope=free&passage=x",
            "?scope=exam",
        ):
            self.denied(self.zh.get("/catalog" + query))
        menu = self.catalog(self.zh)
        command = select(menu, BELL)
        for forged in (
            dict(ticket=None),
            dict(account="b"),
            dict(language="en"),
            dict(passage=[]),
            dict(scope="task"),
            dict(passage="unknown"),
            dict(client="reader-cn"),
            dict(version="changed"),
            dict(task=101),
        ):
            self.denied(self.zh.post("/study", json=command | forged))
        self.denied(self.en.post("/study", json=command))
        for raw in ("", "[]", "{" + '"scope":"task",' + json.dumps(command)[1:], "x" * 2049):
            self.denied(self.zh.post("/study", data=raw, content_type="application/json"))
        self.denied(self.zh.post("/change", json=command))
        view = self.ok(self.zh.post("/study", json=command))
        self.denied(self.zh.post("/study", json=command))
        self.denied(self.zh.post("/study", json=select(view, FERRY)))
        self.denied(self.en.post("/change", json=event(view)))
        self.denied(self.zh.post("/change", json=event(view, passage=FERRY)))
        self.denied(self.zh.post("/check", json=select(view, BELL)))
        self.assertIsNone(self.catalog(self.zh)["resume"])

    def test_all_positions_annotations_and_accounts_reopen_independently(self):
        records = {}
        for order, (account, lang, scope) in enumerate(
            itertools.product(("a", "b"), ("zh", "en"), ("task", "free"))
        ):
            self.lab.login(lang, account)
            client = self.lab.client(lang)
            for offset, pid in enumerate(PASSAGES if scope == "free" else [ISLAND]):
                book = self.open(client, pid, scope)
                self.assertEqual(book["revision"], 0)
                self.assertEqual([s["id"] for s in book["sentences"]], ["A1", "A2", "A3", "A4"])
                self.edit(client, book, "mark", word=offset)
                for index, action in enumerate(("saved", "analysis", "translation")):
                    if order & (1 << index):
                        self.edit(client, book, action)
                self.edit(client, book, "select", id=f"A{(order + offset) % 4 + 1}")
                records[account, lang, scope, pid] = book["state"]
        self.assertEqual(len({json.dumps(r) for r in records.values()}), 28)
        self.lib.progress = ShelfProgress(self.lab.path)
        for account, lang, scope, pid in reversed(records):
            self.lab.login(lang, account)
            read = self.open(self.lab.client(lang), pid, scope)
            self.assertEqual(read["state"], records[account, lang, scope, pid])
        with closing(sqlite3.connect(self.lab.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM reading").fetchone()[0], 28)
            self.assertEqual(db.execute("SELECT count(*) FROM recent").fetchone()[0], 28)
            dump = "\n".join(db.iterdump())
            for token in (read["ticket"], "low tide", "The Last Ferry", "A Map of the Night"):
                self.assertNotIn(token, dump)

    def test_resume_revisit_then_revoke_latest_and_change_version(self):
        for pid in (ISLAND, BELL, GARDEN, ISLAND):
            book = self.open(self.zh, pid)
            self.edit(self.zh, book, "select", id="A3")
            self.assertEqual(self.catalog(self.zh)["resume"], pid)
        self.open(self.zh, SNOW)
        self.assertEqual(self.catalog(self.zh)["resume"], ISLAND)
        self.lab.publish("points")
        menu = self.catalog(self.zh)
        self.assertEqual(menu["items"][0]["position"], 0)
        self.assertEqual(menu["resume"], GARDEN)
        self.lab.withdraw(GARDEN, True)
        self.assertEqual(self.catalog(self.zh)["resume"], BELL)
        self.lab.permit("a", "zh", "free", BELL, False)
        self.assertIsNone(self.catalog(self.zh)["resume"])
        self.lab.publish("original")
        self.assertEqual(self.catalog(self.zh)["resume"], ISLAND)
        self.assertEqual(self.open(self.zh, ISLAND)["state"]["current"], "A3")

    def test_pinned_snapshot_english_notes_and_live_withdrawal(self):
        for i, pid in enumerate(PASSAGES):
            view = self.open(self.en, pid)
            for row in view["sentences"]:
                self.assertEqual(len(row["points"]), 2 if i < 2 else 0)
                self.assertEqual(bool(row["expressions"][0]["meaning"]), i < 2)
                self.assertNotRegex(str(row["points"]), r"[\u4e00-\u9fff]")
        task = self.open(self.en, ISLAND, "task")
        self.edit(self.en, task, "mark", word=1)
        versions = {task["version"]}
        for edition in ("translation", "points"):
            self.lab.publish(edition)
            self.ok(self.en.post("/check", json=binding(task)))
            free = self.open(self.zh, ISLAND)
            versions.add(free["version"])
            newer = self.open(self.en, ISLAND)
            self.assertFalse(newer["sentences"][0]["points"])
            restored = self.open(self.en, ISLAND, "task")
            self.assertEqual(restored["state"], task["state"])
            self.assertEqual(restored["sentences"], task["sentences"])
            task = restored
        self.assertEqual(len(versions), 3)
        self.lab.withdraw(ISLAND, True)
        self.denied(self.en.post("/check", json=binding(task)))
        self.assertEqual(self.catalog(self.en, "task")["items"], [])
        self.assertEqual(len(self.catalog(self.zh)["items"]), 5)

    def test_eligibility_revoked_while_open(self):
        for disable, enable in (
            (lambda: self.lab.login("zh", "b"), lambda: self.lab.login("zh", "a")),
            (lambda: self.lab.login("zh", None), lambda: self.lab.login("zh", "a")),
            (lambda: self.lab.exam("a", True), lambda: self.lab.exam("a", False)),
            (lambda: self.lab.allow("zh", False), lambda: self.lab.allow("zh", True)),
            (lambda: self.lab.withdraw(BELL, True), lambda: self.lab.withdraw(BELL, False)),
            (
                lambda: self.lab.permit("a", "zh", "free", BELL, False),
                lambda: self.lab.permit("a", "zh", "free", BELL, True),
            ),
        ):
            view = self.open(self.zh, BELL)
            disable()
            self.denied(self.zh.post("/check", json=binding(view)))
            self.denied(self.zh.post("/change", json=event(view)))
            enable()
            self.denied(self.zh.post("/change", json=event(view)))
        self.assertEqual(self.open(self.zh, BELL)["revision"], 0)
        self.lab.exam("a", True)
        for client in (self.zh, self.en):
            for scope in ("task", "free"):
                self.denied(client.get("/catalog?scope=" + scope))

    def test_warm_metadata_never_bypasses_grants_or_login(self):
        menu = self.catalog(self.zh)
        login = self.lib.sessions["zh"]
        for invalid in (
            dict(account="absent"),
            dict(language="en"),
            dict(client="reader-en"),
            dict(expires=0),
        ):
            self.lib.sessions["zh"] = replace(login, **invalid)
            self.denied(self.zh.get("/catalog?scope=free"))
        self.lib.sessions["zh"] = login
        key = ("a", "zh", "free", ISLAND)
        grant = self.lib.grants[key]
        for invalid in (
            dict(active=False),
            dict(client="reader-en"),
            dict(scope="task"),
            dict(account="b"),
            dict(version="old"),
            dict(expires=0),
            dict(task=101),
            dict(language="en"),
            dict(passage=FERRY),
        ):
            self.lib.grants[key] = replace(grant, **invalid)
            self.denied(self.zh.post("/check", json=binding(menu)))
            self.denied(self.zh.post("/study", json=select(menu, ISLAND)))
        self.lib.grants[key] = grant
        view = self.open(self.zh, ISLAND)
        self.lib.grants[key] = replace(grant, active=False)
        self.denied(self.zh.post("/change", json=event(view)))
        self.assertNotIn(ISLAND, [i["passage"] for i in self.catalog(self.zh)["items"]])

    def test_only_free_metadata_is_cached_and_invalidated_by_source(self):
        sql = []
        self.lib.source.db.set_trace_callback(sql.append)

        def reads():
            count = sum("FROM reading_passage_analysis" in command for command in sql)
            sql.clear()
            return count

        menu = self.catalog(self.zh)
        self.assertEqual(reads(), len(PASSAGES))
        self.ok(self.zh.post("/check", json=binding(menu)))
        self.catalog(self.zh)
        self.assertEqual(reads(), 0)
        self.catalog(self.en)
        self.assertEqual(reads(), len(PASSAGES))
        view = self.open(self.zh, ISLAND)
        self.assertGreaterEqual(reads(), 2)
        self.edit(self.zh, view, "saved")
        self.assertGreaterEqual(reads(), 2)
        task = self.catalog(self.zh, "task")
        self.ok(self.zh.post("/check", json=binding(task)))
        self.assertGreaterEqual(reads(), 3)
        self.assertNotIn("low tide", str(self.lib._metadata))
        stale = self.catalog(self.zh)
        self.lab.rows[BELL]["status"] = "paused"
        self.lab.rows[MAP]["payload_json"] = "{}"
        self.lab.refresh()
        self.denied(self.zh.post("/check", json=binding(stale)))
        self.denied(self.zh.post("/study", json=select(stale, BELL)))
        self.assertEqual(
            [i["passage"] for i in self.catalog(self.zh)["items"]], [ISLAND, FERRY, GARDEN, SNOW]
        )

    def test_late_catalog_and_article_are_inert(self):
        menu = self.catalog(self.en)
        newer = self.catalog(self.en)
        self.denied(self.en.post("/study", json=select(menu, ISLAND)))
        old = self.ok(self.en.post("/study", json=select(newer, BELL)))
        active = self.open(self.en, ISLAND)
        self.denied(self.en.post("/change", json=event(old)))
        self.edit(self.en, active, "saved")
        self.assertEqual(self.open(self.en, BELL)["revision"], 0)
        self.assertEqual(self.catalog(self.en)["resume"], ISLAND)

    def test_atomic_selection_edit_and_expiration_rollback(self):
        menu = self.catalog(self.zh)

        def send(pid):
            return self.lab.client("zh").post("/study", json=select(menu, pid))

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(send, PASSAGES[:3]))
        self.assertEqual(sum(r.status_code == 200 for r in results), 1)
        winner = next(r.json for r in results if r.status_code == 200)
        self.edit(self.zh, winner, "saved")
        clock = self.lib.now
        for path in ("/catalog", "/study", "/change"):
            current = self.catalog(self.zh) if path == "/study" else self.open(self.zh, SNOW)
            self.lib.now = Mock(side_effect=[self.lab.until - 1, self.lab.until])
            if path == "/catalog":
                self.denied(self.zh.get("/catalog?scope=free"))
            elif path == "/study":
                self.denied(self.zh.post(path, json=select(current, SNOW)))
            else:
                self.denied(self.zh.post(path, json=event(current)))
            self.lib.now = clock
            self.assertEqual(self.catalog(self.zh)["resume"], winner["passage"])
            self.assertEqual(self.open(self.zh, SNOW)["revision"], 0)
