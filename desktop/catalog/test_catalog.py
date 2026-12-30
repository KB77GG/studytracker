"""Numbered shelf, using a fresh pair of Flask clients and fake grants per test."""

import ast
import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reader.lab import _encoded, snapshot
from reader.source import Unavailable
from reader.test_reader import event, source_functions
from shelf.service import create_app
from shelf.test_shelf import binding, select

from catalog.bridge import WideLab
from catalog.coordinates import directory, parse
from catalog.lab import DIRECTORY, ISLAND, PASSAGES, PENDING, Lab
from catalog.samples import HEADERS, originals

SNOW = "ielts18_test2_p3"
RADIO = "reading_jijing_18_test_2_p3"
EXPECTED = [
    "ielts12_test5_p1",
    "ielts12_test6_p2",
    "ielts12_test7_p3",
    "ielts12_test8_p1",
    "ielts18_test1_p2",
    "ielts18_test2_p1",
    SNOW,
    RADIO,
]


def ids(menu):
    return [row["passage"] for row in menu["items"]]


class NumbersTest(unittest.TestCase):
    def test_compare_original_generators_without_opening_material(self):
        file = "scripts/build_reading_test_practice.py"
        code = subprocess.check_output(["git", "show", "HEAD:" + file], cwd=Path(__file__).parent)
        tree = ast.parse(code)
        tree.body = [
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in {"passage_id_for", "test_id_for"}
        ]
        self.assertEqual(len(tree.body), 2)
        functions = {}
        exec(compile(tree, file, "exec"), functions)
        for series, name, numbers in (
            (
                "reading_test",
                "cambridge",
                [(4, 1), (12, 5), (12, 6), (12, 7), (12, 8), (18, 2), (21, 4)],
            ),
            (
                "reading_jijing",
                "jijing",
                [(18, 2), (11, 78), (11, 103), (78, 102), (49, 105), (60, 101)],
            ),
        ):
            for book, test in numbers:
                tid = functions["test_id_for"](book, test, name)
                for part in (1, 2, 3):
                    pid = functions["passage_id_for"](book, test, part, name)
                    slot = parse(series, tid, pid)
                    self.assertEqual((slot.number, slot.test, slot.part), (book, test, part))

    def test_canonical_only_no_fallback_or_duplicate(self):
        for bad in (
            ("reading_test", "ielts12_test1_reading", "ielts12_test1_p1"),
            ("reading_test", "ielts13_test8_reading", "ielts13_test8_p1"),
            ("reading_test", "ielts12_test5", ISLAND),
            ("reading_jijing", "ielts12_test5_reading", ISLAND),
            ("reading_jijing", "reading_jijing_18_test_2_reading", RADIO),
            ("reading_jijing", "reading_jijing_2_test_18", RADIO),
            ("reading_jijing", "reading_jijing_18_test_02", RADIO.replace("_2_", "_02_")),
            ("reading_jijing", "reading_jijing_18_test_2", RADIO + "\n"),
            ("reading_test", "ielts18_test2_reading", SNOW[:-1] + "4"),
            ("reading_test", "ielts18_test2_reading", SNOW[:-1] + "３"),
            (None, None, None),
        ):
            with self.assertRaises(Unavailable):
                parse(*bad)
        rows = list(HEADERS.values())
        with self.assertRaises(Unavailable):
            directory(rows + rows[:1], {})
        self.assertEqual(list(directory(reversed(rows), {})), EXPECTED)


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.lab = self.enterContext(Lab())
        self.lib = self.lab.library
        self.client = self.lab.client("zh")

    def tearDown(self):
        for db, image in self.lab.images:
            self.assertEqual(db.total_changes, 0)
            self.assertEqual(db.serialize(), image)
        self.assertNotIn("app", sys.modules)
        self.assertNotIn("config", sys.modules)

    def ok(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.private and response.cache_control.no_store)
        self.assertNotIn("Set-Cookie", response.headers)
        self.assertNotIn(b"PRIVATE_SENTINEL", response.data)
        return response.json

    def deny(self, path, data):
        response = self.client.post(path, json=data)
        self.assertIn(response.status_code, (400, 403, 409))
        self.assertEqual(response.json, {"error": "unavailable"})

    def post(self, path, data):
        return self.ok(self.client.post(path, json=data))

    def catalog(self, scope="free"):
        return self.ok(self.client.get("/catalog?scope=" + scope))

    def index(self, menu):
        return self.post("/check", binding(menu) | dict(index=True))

    def saved(self, scope="free", page=1):
        return self.post("/saved", binding(self.catalog(scope)) | dict(page=page))

    def book(self, pid, scope="free"):
        return self.post("/study", select(self.catalog(scope), pid))

    def test_synthetic_sources_original_validation_and_normalization(self):
        funcs = source_functions()
        drafts = originals()
        with tempfile.TemporaryDirectory() as folder:
            for key, header in HEADERS.items():
                item = drafts[key] | header
                pid = item["passage_id"]
                paragraph = " ".join(s["sentence"] for s in item["sentences"])
                paper = dict(
                    content=dict(
                        title=item["passage_title"], paragraphs=[dict(label="A", text=paragraph)]
                    )
                )
                file = Path(folder) / "sample.json"
                file.write_text(json.dumps(item))
                meta = {pid: dict(header, passage=paper)}
                self.assertEqual(funcs["validate_sample"](file, meta), [])
                row = self.lab.rows[pid]
                self.assertEqual(funcs["compute_content_hash"](paper), row["content_hash"])
                self.assertEqual(funcs["normalize_payload"](item), json.loads(row["payload_json"]))

    def test_default_closed_and_authorized_projection(self):
        self.assertEqual(create_app(self.lib, "zh").test_client().get("/").status_code, 404)
        self.assertNotEqual(list(self.lab.rows), EXPECTED)
        self.assertEqual(list(PASSAGES), EXPECTED)
        for account, lang in itertools.product(("a", "b"), ("zh", "en")):
            self.lab.login(lang, account)
            self.client = self.lab.client(lang)
            menu = self.catalog()
            self.assertEqual(ids(menu), EXPECTED)
            self.assertEqual(self.post("/check", binding(menu)), {"ok": True})
            index = self.index(menu)
            self.assertEqual(set(index["index"]), set(EXPECTED))
            self.assertEqual(
                index["pending"],
                []
                if account == "b"
                else [
                    dict(
                        book="cambridge-18",
                        bookTitle="剑雅 18" if lang == "zh" else "Cambridge IELTS 18",
                        number=18,
                        test=2,
                        part=2,
                    )
                ],
            )
            self.assertNotIn(PENDING, str(index))
            self.deny("/study", select(menu, PENDING))
            self.deny("/study", select(menu, "ielts18_test1_p1"))
            self.deny("/check", binding(menu) | dict(index=True, pending=True))
            self.deny("/review", select(self.saved(), PENDING) | dict(id="A1"))
            task = self.catalog("task")
            self.assertEqual(ids(task), [ISLAND])
            self.assertEqual(self.index(task)["pending"], [])
            self.deny("/study", select(task, SNOW))

    def test_wide_test_numbers_and_sort(self):
        with WideLab() as lab:
            self.client = lab.client("en")
            menu = self.catalog()
            self.assertEqual(
                [(i["bookTitle"], i["test"]) for i in menu["items"][-2:]],
                [("Reading Jijing 11", 78), ("Reading Jijing 11", 103)],
            )
            article = self.book("reading_jijing_11_test_103_p3")
            self.assertEqual(article["title"], "Midnight Radio")
            self.post("/change", event(article))
            saved = self.saved()["items"][0]
            self.assertEqual((saved["number"], saved["test"], saved["part"]), (11, 103, 3))
            self.assertTrue(
                all(db.total_changes == 0 and db.serialize() == img for db, img in lab.images)
            )

    def test_explicit_notice_only_and_revocation(self):
        menu = self.catalog()
        self.lab.notice("a", "zh", PENDING, False)
        self.deny("/check", binding(menu) | dict(index=True))
        for pid in PASSAGES:
            self.lab.permit("a", "zh", "free", pid, False)
        empty = self.catalog()
        self.assertEqual((ids(empty), self.index(empty)), ([], dict(ok=True, index={}, pending=[])))
        with self.assertRaises(Unavailable):
            self.lab.notice("a", "zh", SNOW, True)
        self.lab.notice("a", "zh", PENDING, True)
        self.assertEqual(len(self.index(self.catalog())["pending"]), 1)
        self.deny("/study", select(self.catalog(), PENDING))
        self.lab.login("zh", "b")
        self.assertEqual(self.index(self.catalog())["pending"], [])

    def test_same_numbers_filter_and_independent_saved_rows(self):
        for pid in (RADIO, SNOW):
            article = self.book(pid)
            self.assertEqual(article["revision"], 0)
            self.post("/change", event(article))
        both = self.saved()
        self.assertEqual(ids(both), [SNOW, RADIO])
        self.assertNotEqual(*[i["sentence"] for i in both["items"]])
        self.assertEqual([i["bookTitle"] for i in both["items"]], ["剑雅 18", "阅读机经 18"])
        self.assertEqual(self.catalog()["resume"], SNOW)
        for account, lang in (("b", "zh"), ("a", "en"), ("b", "en")):
            self.lab.login(lang, account)
            self.client = self.lab.client(lang)
            self.assertEqual(self.saved()["items"], [])
        self.lab.login("zh", "a")
        self.client = self.lab.client("zh")
        self.lab.permit("a", "zh", "free", SNOW, False)
        menu = self.catalog()
        self.assertEqual(menu["resume"], RADIO)
        self.assertNotIn(SNOW, self.index(menu)["index"])
        self.assertNotIn("Snow", str(menu))
        self.deny("/study", select(menu, SNOW))
        saved = self.saved()
        self.assertEqual(ids(saved), [RADIO])
        self.deny("/review", select(saved, SNOW) | dict(id="A1"))
        self.lab.withdraw(RADIO, True)
        self.deny("/review", select(saved, RADIO) | dict(id="A1"))
        self.assertNotIn("Radio", str(self.catalog()))
        self.assertEqual(self.saved()["items"], [])
        self.assertEqual(len(self.index(self.catalog())["pending"]), 1)

    def test_all_grant_subsets_no_inferred_notices(self):
        for flags in itertools.product((False, True), repeat=len(PASSAGES)):
            allowed = []
            for pid, active in zip(PASSAGES, flags, strict=True):
                self.lab.permit("a", "zh", "free", pid, active)
                if active:
                    allowed.append(pid)
            menu = self.catalog()
            result = self.index(menu)
            self.assertEqual(ids(menu), allowed)
            self.assertEqual(set(result["index"]), set(allowed))
            self.assertEqual([v["part"] for v in result["pending"]], [2])
            for pid in allowed:
                self.assertEqual(result["index"][pid], DIRECTORY[pid].index())

    def test_rehashed_wrong_test_or_kind_hidden_in_both_scopes(self):
        original = self.lab.rows[ISLAND].copy()
        for patch in (dict(test_id="ielts12_test6_reading"), dict(source_kind="reading_jijing")):
            row = self.lab.rows[ISLAND] = original | patch
            row["payload_json"] = _encoded(json.loads(original["payload_json"]) | patch)
            version = self.lib.current[ISLAND] = snapshot(row)["snapshot_hash"]
            self.lab.grant("a", "zh", "free", ISLAND, version=version)
            self.lab.refresh()
            for scope in ("free", "task"):
                menu = self.catalog(scope)
                self.assertNotIn(ISLAND, ids(menu))
                self.assertNotIn("Island", str(menu))
                self.assertNotIn(ISLAND, self.index(menu)["index"])
                self.deny("/study", select(menu, ISLAND))

    def test_bad_assignment_with_consistent_digest_and_valid_current(self):
        row = self.lab.rows[ISLAND].copy()
        row["test_id"] = "ielts12_test7_reading"
        row["payload_json"] = _encoded(
            dict(json.loads(row["payload_json"]), test_id=row["test_id"])
        )
        bad = snapshot(row)
        self.lab.tasks[0]["question_ids"] = _encoded(bad)
        self.lab.grant("a", "zh", "task", ISLAND, version=bad["snapshot_hash"])
        self.lab.refresh()
        self.assertEqual(ids(self.catalog("task")), [])
        self.assertIn(ISLAND, ids(self.catalog()))

    def test_task_is_pinned_and_notes_bound_to_exact_version(self):
        self.client = self.lab.client("en")
        initial = self.book(ISLAND, "task")
        self.assertTrue(initial["sentences"][0]["points"])
        self.post("/change", event(initial))
        self.lab.publish("translation")
        fresh = self.book(ISLAND)
        self.assertNotEqual(fresh["version"], initial["version"])
        self.assertEqual(fresh["sentences"][0]["points"], [])
        self.assertEqual(self.saved()["items"], [])
        task = self.book(ISLAND, "task")
        self.assertEqual(task["sentences"], initial["sentences"])
        self.assertEqual(task["revision"], 1)
        self.lab.grant("a", "en", "task", ISLAND, task=102)
        self.assertEqual(self.book(ISLAND, "task")["revision"], 0)
        self.lab.withdraw(ISLAND, True)
        self.assertEqual(ids(self.catalog("task")), [])

    def test_hot_catalog_checks_and_page_excerpts(self):
        for scope in ("task", "free"):
            for pid in PASSAGES if scope == "free" else [ISLAND]:
                self.post("/change", event(self.book(pid, scope)))
            self.catalog(scope)
            statements = []
            self.lib.source.db.set_trace_callback(statements.append)
            menu = self.catalog(scope)
            self.index(menu)
            self.post("/check", binding(menu))
            self.assertFalse(any("payload_json" in q or "question_ids" in q for q in statements))
            saved = self.saved(scope)
            self.post("/check", binding(saved))
            if scope == "free":
                self.saved(scope, 2)
            body = [q for q in statements if "payload_json" in q or "question_ids" in q]
            self.assertEqual(len(body), 8 if scope == "free" else 1)
            self.assertTrue(all("json_extract" in q for q in body))
            self.lib.source.db.set_trace_callback(None)

    def test_hidden_rows_do_not_trigger_scans_or_disclose_old_pending_titles(self):
        old = self.catalog()
        self.lab.rows[SNOW]["status"] = "paused"
        self.lab.rows[RADIO]["payload_json"] = "{}"
        self.lab.rows[PENDING] = dict(
            self.lab.rows[SNOW], passage_id=PENDING, passage_title="Old title for withdrawn sample"
        )
        self.lab.refresh()
        self.deny("/check", binding(old))
        menu = self.catalog()
        self.assertNotIn(SNOW, ids(menu))
        self.assertNotIn(RADIO, ids(menu))
        self.assertNotIn("Old title", str(menu))
        self.assertEqual(self.index(menu)["pending"], [])
        log = []
        self.lib.source.db.set_trace_callback(log.append)
        self.index(self.catalog())
        self.assertFalse(any("payload_json" in q or "question_ids" in q for q in log))
        del self.lab.rows[PENDING]
        self.lab.withdraw(SNOW, False)
        self.assertIn(SNOW, ids(self.catalog()))

    def test_return_rejects_expired_original_grant_and_live_task(self):
        now = int(self.lib.now())
        self.lab.grant("a", "zh", "free", RADIO, expires=now + 10)
        book = self.book(SNOW)
        self.lib.now = lambda: now + 11
        self.deny("/return", binding(book))
        self.lab.tasks[0]["expires"] = now + 15
        self.lab.refresh()
        menu = self.catalog("task")
        self.assertEqual(ids(menu), [ISLAND])
        self.lib.now = lambda: now + 16
        self.deny("/check", binding(menu))
        self.assertEqual(ids(self.catalog("task")), [])

    def test_notice_change_other_revocation_login_and_exam_end_trip(self):
        for action in (
            lambda: self.lab.notice("a", "zh", PENDING, False),
            lambda: self.lab.permit("a", "zh", "free", RADIO, False),
            lambda: self.lab.login("zh", "a"),
            lambda: self.lab.exam("a", True),
        ):
            book = self.book(SNOW)
            action()
            self.deny("/return", binding(book))
            self.deny("/change", event(book))
        self.assertEqual(self.client.get("/catalog?scope=free").status_code, 403)
