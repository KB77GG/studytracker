"""Run only the reader lab. All content is the four-sentence island fixture."""

import ast
import copy
import hashlib
import itertools
import json
import re
import sqlite3
import subprocess
import sys
import unittest
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reader.lab import HERE, Lab, resolve_role, snapshot
from reader.progress import Progress
from reader.service import create_app
from services.reading_study_task_resources import _encoded, task_snapshot


def source_functions():
    """Only load pure definitions from the local Git object in a sparse worktree."""
    namespace = dict(
        copy=copy,
        hashlib=hashlib,
        json=json,
        re=re,
        defaultdict=defaultdict,
        resolve_role=resolve_role,
        Path=Path,
    )
    for name, names in (
        ("validate", {"TOP_LEVEL_KEYS", "SENTENCE_KEYS", "validate_sample", "normalize_space"}),
        ("import", {"compute_content_hash", "normalize_payload"}),
    ):
        file = f"scripts/{name}_reading_study.py"
        code = subprocess.check_output(["git", "show", "HEAD:" + file], cwd=HERE)
        tree = ast.parse(code)
        tree.body = [
            node
            for node in tree.body
            if (isinstance(node, ast.FunctionDef) and node.name in names)
            or (isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in names)
        ]
        if len(tree.body) != len(names):
            raise AssertionError(file)
        exec(compile(tree, file, "exec"), namespace)
    return namespace


def event(book, action="saved", **extra):
    return {
        "scope": book["scope"],
        "ticket": book["ticket"],
        "revision": book["revision"],
        "id": book["state"]["current"],
        "action": action,
        **extra,
    }


class ReaderTest(unittest.TestCase):
    def setUp(self):
        self.lab = self.enterContext(Lab())
        self.lib = self.lab.library
        self.zh = self.lab.client("zh")
        self.en = self.lab.client("en")
        self.images = {name: source.db.serialize() for name, source in self.lab.images.items()}

    def tearDown(self):
        for name, source in self.lab.images.items():
            self.assertEqual(source.db.total_changes, 0)
            self.assertEqual(source.db.serialize(), self.images[name])
        self.assertNotIn("app", sys.modules)
        self.assertNotIn("config", sys.modules)

    def get(self, client, scope="free"):
        response = client.get("/study?scope=" + scope)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.private and response.cache_control.no_store)
        self.assertNotIn("Set-Cookie", response.headers)
        return response.json

    def denied(self, response):
        self.assertIn(response.status_code, (400, 403, 404, 405, 409, 413))
        self.assertTrue(response.cache_control.no_store)
        self.assertEqual(response.json, {"error": "unavailable"})

    def edit(self, client, book, action, **fields):
        response = client.post("/change", json=event(book, action, **fields))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json), {"revision", "state"})
        self.assertEqual(response.json["revision"], book["revision"] + 1)
        book.update(response.json)

    def test_site_compatibility(self):
        functions = source_functions()
        path = HERE / "island.json"
        raw = json.loads(path.read_text())
        paragraph = " ".join(row["sentence"] for row in raw["sentences"])
        source = {
            "content": {
                "title": raw["passage_title"],
                "paragraphs": [{"label": "A", "text": paragraph}],
            }
        }
        meta = {
            raw["passage_id"]: dict(
                passage=source, source_kind=raw["source_kind"], test_id=raw["test_id"]
            )
        }
        self.assertEqual(functions["validate_sample"](path, meta), [])
        original = self.lab.rows["original"]
        self.assertEqual(functions["normalize_payload"](raw), json.loads(original["payload_json"]))
        self.assertEqual(functions["compute_content_hash"](source), original["content_hash"])
        bound = task_snapshot(SimpleNamespace(**self.lab.tasks[0]))
        self.assertEqual(bound, snapshot(original))
        self.assertEqual(bound["snapshot_hash"], self.lib.source.notes["snapshot_hash"])

    def test_disabled_no_site_and_no_static_escape(self):
        default = create_app(self.lib, "zh").test_client()
        for route in ("/", "/reader.js", "/study?scope=free", "/check", "/change"):
            self.denied(default.get(route))
        for route in (
            "/island.json",
            "/notes.json",
            "/login",
            "/api/reading_study",
            "/static/reader.js",
            "/../lab.py",
        ):
            self.denied(self.zh.get(route))
        self.lab.apps["zh"].testing = False
        self.denied(self.zh.get("/study?scope=task"))
        self.get(self.en)

    def test_readonly_authorizer(self):
        db = self.lib.source.db
        self.assertEqual(db.execute("PRAGMA query_only").fetchone()[0], 1)
        for sql in (
            "PRAGMA query_only=off",
            "SELECT teacher_note FROM task",
            "SELECT * FROM attempts",
            "INSERT INTO favorites VALUES ('A1')",
            "UPDATE task SET status='done'",
            "INSERT INTO attempts VALUES ('answer',1,1)",
            "DELETE FROM reading_passage_analysis",
        ):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.DatabaseError):
                db.execute(sql)

    def test_projection(self):
        for lang in ("zh", "en"):
            book = self.get(self.lab.client(lang), "task")
            self.assertEqual(
                set(book),
                {"lang", "scope", "ticket", "version", "revision", "title", "sentences", "state"},
            )
            self.assertEqual(book["lang"], lang)
            for row in book["sentences"]:
                self.assertEqual(
                    set(row),
                    {"id", "sentence", "translation", "structure", "points", "expressions"},
                )
                self.assertEqual(len(row["points"]), 2)
                for part in row["structure"]:
                    self.assertEqual(set(part), {"text", "role", "label"})
                self.assertEqual(set(row["expressions"][0]), {"text", "meaning"})
                if lang == "en":
                    self.assertNotRegex(
                        _encoded({k: v for k, v in row.items() if k != "translation"}),
                        r"[\u4e00-\u9fff]",
                    )
            self.assertNotIn("PRIVATE_SENTINEL", _encoded(book))

    def test_two_accounts_two_endpoints_two_scopes_reopen(self):
        spaces = list(itertools.product(("a", "b"), ("zh", "en"), ("free", "task")))
        expected = {}
        for i, (account, lang, scope) in enumerate(spaces):
            self.lab.login(lang, account)
            client = self.lab.client(lang)
            book = self.get(client, scope)
            self.assertEqual(book["revision"], 0)
            self.edit(client, book, "select", id=f"A{i % 4 + 1}")
            self.edit(client, book, "mark", word=i)
            for action in ("saved", "translation", "analysis"):
                self.edit(client, book, action)
            expected[account, lang, scope] = book["state"]
        self.lib.progress = Progress(self.lab.path)
        for account, lang, scope in reversed(spaces):
            self.lab.login(lang, account)
            restored = self.get(self.lab.client(lang), scope)
            self.assertEqual(restored["state"], expected[account, lang, scope])
            self.assertEqual(restored["revision"], 5)
        with closing(sqlite3.connect(self.lab.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reading").fetchone()[0], 8)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM page").fetchone()[0], 8)
            self.assertNotIn("library", "\\n".join(db.iterdump()))

    def test_second_assignment_same_version(self):
        book = self.get(self.zh, "task")
        self.edit(self.zh, book, "saved")
        self.lab.grant("a", "zh", "task", task=102)
        self.denied(self.zh.post("/change", json=event(book)))
        other = self.get(self.zh, "task")
        self.assertEqual(other["version"], book["version"])
        self.assertEqual(other["revision"], 0)
        self.lab.grant("a", "zh", "task", task=101)
        self.assertEqual(self.get(self.zh, "task")["state"], book["state"])

    def test_free_tracks_full_version_and_pinned_task_survives(self):
        task = self.get(self.zh, "task")
        self.edit(self.zh, task, "mark", word=2)
        original = self.get(self.en)
        self.edit(self.en, original, "translation")
        versions = {original["version"]}
        old = original
        for name in ("translation", "points"):
            self.lab.publish(name)
            self.denied(self.en.post("/change", json=event(old)))
            old = self.get(self.en)
            versions.add(old["version"])
            self.assertEqual(old["revision"], 0)
            self.assertTrue(all(not row["points"] for row in old["sentences"]))
            self.assertIsNone(old["sentences"][0]["expressions"][0]["meaning"])
            self.edit(self.zh, task, "saved")
        self.assertEqual(len(versions), 3)
        self.assertEqual(len({r["content_hash"] for r in self.lab.rows.values()}), 1)
        pinned = self.get(self.en, "task")
        self.assertEqual(pinned["version"], original["version"])
        self.assertEqual(pinned["sentences"], original["sentences"])
        self.assertEqual(self.get(self.zh, "task")["state"], task["state"])
        self.lab.publish("original")
        self.denied(self.en.post("/change", json=event(original)))
        self.assertEqual(self.get(self.en)["state"], original["state"])

    def test_no_identity_or_scope_steering(self):
        book = self.get(self.zh)
        for suffix in (
            "",
            "?scope=task&scope=free",
            "?scope=free&account=b",
            "?scope=free&lang=en",
            "?scope=101",
        ):
            self.denied(self.zh.get("/study" + suffix))
        for extra in (
            dict(account="b"),
            dict(language="en"),
            dict(task=201),
            dict(scope="task"),
            dict(version=book["version"]),
            dict(passage="other"),
            dict(ticket=None),
        ):
            self.denied(self.zh.post("/change", json=event(book) | extra))
        self.denied(self.en.post("/change", json=event(book)))
        self.denied(self.zh.post("/check", json=event(book)))
        self.assertEqual(self.get(self.zh)["revision"], 0)

    def test_invalid_changes_do_not_write(self):
        book = self.get(self.zh)
        for bad in (False, -1, 1.0, None, "1", 13, [], {}):
            self.denied(self.zh.post("/change", json=event(book, "mark", word=bad)))
        for extra in (
            dict(id="A2"),
            dict(id="B1"),
            dict(action="skip"),
            dict(action="score"),
            dict(action="complete"),
            dict(action=[]),
            dict(revision=False),
            dict(revision=1),
        ):
            self.denied(self.zh.post("/change", json=event(book) | extra))
        for raw in ('{"scope":"free","scope":"task"}', "null", "{", "[]", "x" * 3000):
            self.denied(self.zh.post("/change", data=raw, content_type="application/json"))
        self.assertEqual(self.get(self.zh)["revision"], 0)

    def test_reauthorization_and_stale_requests(self):
        controls = [
            (lambda: self.lab.login("zh", None), lambda: self.lab.login("zh", "a")),
            (lambda: self.lab.allow("zh", False), lambda: self.lab.allow("zh", True)),
            (lambda: self.lab.exam("a", True), lambda: self.lab.exam("a", False)),
            (
                lambda: self.lab.grant("a", "zh", "task", active=False),
                lambda: self.lab.grant("a", "zh", "task", active=True),
            ),
        ]
        for deny, restore in controls:
            book = self.get(self.zh, "task")
            deny()
            self.denied(self.zh.post("/change", json=event(book)))
            self.denied(self.zh.post("/check", json=dict(scope="task", ticket=book["ticket"])))
            self.denied(self.zh.get("/study?scope=task"))
            restore()
            self.denied(self.zh.post("/change", json=event(book)))
        self.assertEqual(self.get(self.zh, "task")["revision"], 0)

    def test_switched_account_wrong_login_and_expiry(self):
        book = self.get(self.zh)
        self.lab.login("zh", "b")
        self.denied(self.zh.post("/change", json=event(book)))
        self.assertEqual(self.get(self.zh)["revision"], 0)
        login = self.lib.sessions["zh"]
        for fields in (
            dict(expires=0),
            dict(client="reader-en"),
            dict(language="en"),
            dict(account="missing"),
        ):
            self.lib.sessions["zh"] = replace(login, **fields)
            self.denied(self.zh.get("/study?scope=task"))
        self.lab.login("zh", "a")
        base = self.lib.grants["a", "zh", "task"]
        for fields in (
            dict(account="b"),
            dict(task=201),
            dict(scope="free"),
            dict(language="en"),
            dict(task=None),
            dict(client="reader-en"),
            dict(expires=0),
            dict(passage="wrong"),
            dict(version="stale"),
        ):
            self.lib.grants["a", "zh", "task"] = replace(base, **fields)
            self.denied(self.zh.get("/study?scope=task"))

    def test_live_resource_invalid_blocks_both_scopes(self):
        row = self.lab.rows["original"]
        for change in (
            dict(status="paused"),
            dict(sentence_count=0),
            dict(payload_json="{"),
            dict(content_hash="bad"),
            dict(test_id="other"),
            dict(schema_version=2),
        ):
            self.lib.source = self.lab.make_source(row | change, self.lab.tasks)
            for scope in ("task", "free"):
                self.denied(self.zh.get("/study?scope=" + scope))
        self.lib.source = self.lab.images["points"]
        self.denied(self.zh.get("/study?scope=free"))

    def test_malformed_snapshot_and_task_withdrawal(self):
        original = self.lab.tasks[0]
        bad = json.loads(original["question_ids"])
        bad["payload"]["sentences"][0]["translation"] += "！"
        for change in (
            dict(status="cancelled"),
            dict(cancelled_at="now"),
            dict(owner="b"),
            dict(grading_mode="reading_test"),
            dict(expires=0),
            dict(question_ids="{}"),
            dict(question_ids=_encoded(bad)),
            dict(question_ids=_encoded(snapshot(self.lab.rows["points"]))),
        ):
            book = self.get(self.zh, "task")
            self.lib.source = self.lab.make_source(self.lab.rows["original"], [original | change])
            self.denied(self.zh.post("/change", json=event(book)))
            self.denied(self.zh.get("/study?scope=task"))
            self.get(self.zh)
            self.lib.source = self.lab.images["original"]

    def test_unusable_sentence_even_if_digest_matches(self):
        row = self.lab.rows["original"]
        for field, value in (
            ("translation", ""),
            ("sentence_index", True),
            ("structure", []),
            ("expressions", [{}]),
            ("difficult_points", ["", "x"]),
            ("paragraph_label", ""),
        ):
            item = json.loads(row["payload_json"])
            item["sentences"][0][field] = value
            altered = row | {"payload_json": _encoded(item)}
            self.lib.source = self.lab.make_source(altered, self.lab.tasks)
            self.lib.current = snapshot(altered)["snapshot_hash"]
            self.lab.grant("a", "zh", "free", version=self.lib.current)
            self.denied(self.zh.get("/study?scope=free"))

    def test_compare_and_swap_and_older_window(self):
        first = self.get(self.zh)
        current = self.get(self.zh)
        self.denied(self.zh.post("/change", json=event(first)))

        def submit(word):
            return (
                self.lab.client("zh")
                .post("/change", json=event(current, "mark", word=word))
                .status_code
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(submit, [1, 2])), [200, 409])
        self.denied(self.zh.post("/change", json=event(current)))
        self.assertEqual(self.get(self.zh)["revision"], 1)

    def test_expiry_while_waiting_for_a_read(self):
        self.lib.now = Mock(side_effect=[self.lab.until - 1, self.lab.until])
        self.denied(self.zh.get("/study?scope=free"))
        self.assertNotIn("zh", self.lib.tickets)

    def test_clear_affects_only_current_words(self):
        book = self.get(self.zh)
        self.edit(self.zh, book, "mark", word=0)
        self.edit(self.zh, book, "select", id="A2")
        for action in ("saved", "analysis", "translation"):
            self.edit(self.zh, book, action)
        self.edit(self.zh, book, "mark", word=0)
        self.edit(self.zh, book, "mark", word=3)
        self.edit(self.zh, book, "mark", word=0)
        self.assertEqual(book["state"]["pages"]["A2"]["marks"], [3])
        self.edit(self.zh, book, "clear")
        restored = self.get(self.zh)["state"]["pages"]
        self.assertEqual(
            restored["A2"], dict(saved=True, analysis=False, translation=True, marks=[])
        )
        self.assertEqual(restored["A1"]["marks"], [0])

    def test_expiry_during_transaction_rolls_back(self):
        book = self.get(self.zh, "task")
        self.lib.now = Mock(side_effect=[self.lab.until - 1, self.lab.until])
        self.denied(self.zh.post("/change", json=event(book)))
        self.lib.now = lambda: self.lab.until - 1
        self.assertEqual(self.get(self.zh, "task")["revision"], 0)
