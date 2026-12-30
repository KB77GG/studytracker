"""Closed Flask host, isolated temporary DB, real bridge process replacement."""

import json
import sqlite3
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from marks import test_marks as old
from notes.fixtures import CLOCK
from reader.progress import blank
from reader.test_reader import event
from shelf.test_shelf import binding

from resume.lab import ISLAND, PASSAGES, Lab, Rehearsal
from resume.service import HEADER, create_app
from resume.storage import DB

MENU = "/catalog?scope=free"
BELL = PASSAGES[1]


class SessionTest(unittest.TestCase):
    ok, reject, post = old.MarkTest.ok, old.MarkTest.reject, old.MarkTest.post
    catalog, write, seed = old.MarkTest.catalog, old.MarkTest.write, old.MarkTest.seed
    locate = old.MarkTest.locate
    dump, tamper, tearDown = old.MarkTest.dump, old.MarkTest.tamper, old.MarkTest.tearDown

    def page(self, query=""):
        return self.post("/marks", self.catalog(), page=1, query=query, exact=False)

    def setUp(self):
        self.lab = self.enterContext(Lab())
        self.lib = self.lab.library
        self.client = self.lab.client("zh")

    def login(self, sample="a", lang="zh"):
        self.client = self.lab.client(lang)
        challenge = self.ok(self.client.get("/entry"))["challenge"]
        request = dict(sample=sample, challenge=challenge)
        result = self.ok(self.client.post("/login", json=request))
        self.assertEqual((result["lang"], result["sample"]), (lang, sample))
        self.client.environ_base["HTTP_X_REHEARSAL"] = result["session"]
        return self.client

    def study(self, scope="free", passage=ISLAND):
        return self.post("/study", self.catalog(scope), passage=passage)

    def denied(self, response):
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json, {"error": "sign_in"})

    def test_opt_in_and_cold_surface(self):
        for app in (
            create_app(),
            create_app(self.lab, "zh"),
            create_app(self.lab, "en", testing=1),
        ):
            self.assertFalse(list(app.url_map.iter_rules()))
        self.assertEqual(self.lib.sessions, dict(zh=None, en=None))
        before = self.dump()
        self.assertNotIn(b"Lantern Pier", self.client.get("/").data)
        self.denied(self.client.get(MENU))
        for path in (
            "study",
            "return",
            "marks",
            "saved",
            "change",
            "check",
            "review",
            "locate",
            "context",
            "logout",
        ):
            self.denied(self.client.post("/" + path, json={}))
        self.assertEqual(self.dump(), before)
        self.login()
        self.assertEqual([item["passage"] for item in self.catalog()["items"]], list(PASSAGES))
        self.assertEqual(len(self.catalog("task")["items"]), 1)

    def test_challenge_once_one_language_exact_sample_only(self):
        other = self.lab.client("en")
        old = self.ok(self.client.get("/entry"))["challenge"]
        challenge = self.ok(self.client.get("/entry"))["challenge"]
        good = dict(sample="a", challenge=challenge)
        self.reject(other.post("/login", json=good))
        for body in (
            dict(good, challenge=old),
            dict(good, username="x"),
            dict(good, sample="other"),
            dict(good, sample=True),
            dict(good, sample=["a"]),
            dict(sample="a"),
        ):
            self.reject(self.client.post("/login", json=body))
        token = self.ok(self.client.post("/login", json=good))["session"]
        self.reject(self.client.post("/login", json=good))
        self.denied(other.get(MENU, headers={HEADER: token}))
        self.denied(self.client.get(MENU))
        self.denied(self.client.get(MENU + "&session=" + token))

    def test_rotate_stale_ticket_late_logout_account_and_language(self):
        first = self.login()
        book = self.seed([33])
        self.write(book, "saved")
        before = self.dump()
        for who in ("a", "b"):
            current = self.login(who)
            self.denied(first.get(MENU))
            self.denied(first.post("/logout", json={}))
            self.denied(first.post("/change", json=event(book)))
            self.reject(current.post("/change", json=event(book)))
            self.assertEqual(self.catalog()["resume"], ISLAND if who == "a" else None)
            self.assertEqual(self.dump(), before)
        self.assertEqual(self.page()["items"], [])
        self.login(lang="en")
        self.assertEqual(self.study()["revision"], 0)
        self.ok(current.post("/logout", json={}))
        self.denied(current.get(MENU))
        self.assertEqual(len(self.catalog()["items"]), 8)

    def test_scopes_editions_task_number_and_republish(self):
        self.login()
        original = self.seed([33])
        self.write(original, "analysis")
        task = self.seed([1], "s03", scope="task")
        self.lab.publish("gaps")
        self.assertIsNone(self.catalog()["resume"])
        revised = self.seed([], "s19")
        self.assertNotEqual(original["version"], revised["version"])
        self.assertEqual(self.study("task")["state"], task["state"])
        self.lab.grant("a", "zh", "task", ISLAND, task=102)
        self.assertEqual(self.study("task")["revision"], 0)
        self.lab.grant("a", "zh", "task", ISLAND, task=101)
        self.lab.publish("original")
        self.assertEqual(self.study()["state"], original["state"])
        self.assertEqual(self.study("task")["state"], task["state"])

    def test_revoked_regranted_and_withdrawn(self):
        self.login()
        self.seed([0], "A2", BELL)
        old = self.seed([33])
        before = self.dump()
        self.lab.permit("a", "zh", "free", ISLAND, False)
        self.reject(self.client.post("/change", json=event(old)))
        menu = self.catalog()
        self.assertEqual(menu["resume"], BELL)
        self.assertNotIn(ISLAND, str(menu))
        self.reject(self.client.post("/study", json=binding(menu) | dict(passage=ISLAND)))
        self.lab.permit("a", "zh", "free", ISLAND, True)
        self.assertEqual(self.catalog()["resume"], ISLAND)
        self.lab.withdraw(ISLAND, True)
        self.assertNotIn(ISLAND, str(self.catalog("task")))
        self.assertNotIn(ISLAND, str(self.catalog()))
        self.lab.withdraw(ISLAND, False)
        self.reject(self.client.post("/change", json=event(old)))
        self.assertEqual(self.dump(), before)

    def test_expired_cancelled_exam_and_host_disable(self):
        self.login()
        original = self.lab.tasks[0].copy()
        for fields in (
            dict(expires=0),
            dict(cancelled_at="cancel"),
            dict(status="done"),
            dict(grading_mode="exam"),
            dict(owner="b"),
        ):
            old = self.study("task")
            self.lab.tasks[0] = original | fields
            self.lab.refresh()
            self.assertEqual(self.catalog("task")["items"], [])
            self.reject(self.client.post("/change", json=event(old)))
            self.lab.tasks[0] = original
            self.lab.refresh()
        self.lab.expire("zh")
        self.denied(self.client.get(MENU))
        zh = self.login()
        en = self.login(lang="en")
        self.lab.exam("a", True)
        for client in (zh, en):
            self.denied(client.get(MENU))
        self.reject(
            zh.post("/login", json=dict(sample="a", challenge=zh.get("/entry").json["challenge"]))
        )
        self.lab.exam("a", False)
        self.denied(zh.get(MENU))
        self.login()
        self.lab.allow("zh", False)
        self.lab.allow("zh", True)
        self.denied(self.client.get(MENU))

    def test_atomic_rollback_retry_and_minimal_heartbeat(self):
        self.login()
        book = self.seed([33])
        change = event(book)
        self.lab.fail("zh", True)
        before = self.dump()
        self.assertEqual(self.client.post("/change", json=change).status_code, 503)
        self.assertEqual(self.dump(), before)
        self.assertNotIn("receipt", self.post("/check", book, revision=book["revision"]))
        self.lab.fail("zh", False)
        result = self.ok(self.client.post("/change", json=change))
        self.assertNotIn("receipt", self.post("/check", book))
        receipt = self.post("/check", book, revision=book["revision"])["receipt"]
        self.assertEqual(receipt["result"], result)
        self.reject(self.client.post("/change", json=change))
        self.ok(self.client.post("/logout", json={}))
        self.assertFalse(self.lib.receipts)
        self.login()
        self.assertEqual(self.study()["state"], result["state"])

    def test_receipt_retired_on_navigate_or_revoke(self):
        self.login()
        book = self.seed([33])
        self.assertIn("zh", self.lib.receipts)
        self.catalog()
        self.assertNotIn("zh", self.lib.receipts)
        self.reject(self.client.post("/check", json=binding(book) | dict(revision=1)))
        self.seed([1])
        self.lab.permit("a", "zh", "free", ISLAND, False)
        self.assertNotIn("zh", self.lib.receipts)

    def test_two_inflight_changes_only_one_commit(self):
        self.login()
        book = self.study()
        headers = {HEADER: self.client.environ_base["HTTP_X_REHEARSAL"]}

        def submit(action):
            return (
                self.lab.client("zh")
                .post("/change", headers=headers, json=event(book, action))
                .status_code
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(sorted(executor.map(submit, ["translation", "saved"])), [200, 409])
        self.assertEqual(self.study()["revision"], 1)

    def test_read_only_returns_and_no_query_or_body_in_db(self):
        self.login()
        selected = self.seed([33])
        self.write(selected, "saved")
        self.write(selected, "select", id="s21")
        before = self.dump()
        self.locate(self.page(query="she"))
        self.page(query="never-persist-this")
        saved = self.post("/saved", self.catalog(), page=1)
        self.post("/review", saved, id="s16", passage=ISLAND)
        self.assertEqual(self.study()["state"]["current"], "s21")
        self.assertEqual(self.dump(), before)
        raw = self.lab.path.read_bytes()
        for value in (
            "never-persist-this",
            selected["ticket"],
            self.client.environ_base["HTTP_X_REHEARSAL"],
            selected["title"],
            "On her first morning",
            "PRIVATE_SENTINEL",
        ):
            self.assertNotIn(value.encode(), raw)

    def test_companion_revocation_at_commit(self):
        self.login(lang="en")
        self.seed([1, 33])
        view = self.locate(self.page(query="she"))
        before = self.dump()
        original = self.lib._window

        def withdraw(*args, **kwargs):
            window = original(*args, **kwargs)
            if kwargs.get("transaction") is not None:
                self.lab.notes.pop(CLOCK)
                self.lab.refresh()
            return window

        with patch.object(self.lib, "_window", side_effect=withdraw):
            self.reject(self.client.post("/change", json=event(view, "translation")))
        self.assertEqual(self.dump(), before)

    def test_corrupt_text_isolated_by_passage_and_true_io_failure(self):
        self.login()
        self.seed([0], "A2", BELL)
        self.seed([33])
        self.tamper("UPDATE page SET marks=CAST(x'80' AS TEXT) WHERE sentence='s16'")
        menu = self.catalog()
        self.assertEqual(menu["resume"], BELL)
        self.assertEqual(len(menu["items"]), 7)
        self.assertNotIn(ISLAND, str(menu))
        self.assertEqual(self.page()["items"][0]["passage"], BELL)
        with closing(sqlite3.connect(self.lab.path)) as db:
            db.execute("BEGIN EXCLUSIVE")
            self.assertEqual(self.client.get(MENU).status_code, 503)
        self.assertEqual(self.catalog()["resume"], BELL)

    def test_corrupt_valid_utf8_and_stale_write(self):
        self.login()
        book = self.seed([33])
        self.tamper("UPDATE reading SET current='s09'")
        before = self.dump()
        self.reject(self.client.post("/change", json=event(book)))
        self.assertNotIn(ISLAND, str(self.catalog()))
        self.assertEqual(self.dump(), before)
        self.login("b")
        self.assertEqual(self.study()["revision"], 0)

    def test_missing_parent_never_adopts_another_students_pages(self):
        self.login()
        book = self.seed([33])
        self.write(book, "saved")
        self.write(book, "translation")
        self.tamper("DELETE FROM reading")
        for who, lang, scope in (
            ("b", "zh", "free"),
            ("a", "en", "free"),
            ("a", "zh", "task"),
            ("a", "zh", "free"),
        ):
            if who == "a" and lang == "zh" and scope == "free":
                self.lab.publish("translation")
            self.login(who, lang)
            self.assertIsNone(self.catalog(scope)["resume"])
            self.seed([], "s26", scope=scope)
            new = self.study(scope)
            self.assertEqual(new["state"]["pages"]["s16"], blank())
            self.assertEqual(new["state"]["current"], "s26")
        with closing(sqlite3.connect(self.lab.path)) as db:
            self.assertEqual(
                db.execute(
                    "SELECT saved,translation,marks FROM page WHERE reading_id=1"
                ).fetchone(),
                (1, 1, "[33]"),
            )
            self.assertEqual(db.execute("SELECT min(id) FROM reading").fetchone()[0], 2)

    def test_future_orphan_ids_in_each_table_are_skipped(self):
        self.login()
        self.tamper("INSERT INTO page VALUES(1,'s16',1,1,1,'[33]')")
        self.seed([], "s26")
        self.assertEqual(self.study()["state"]["pages"]["s16"], blank())
        self.tamper("INSERT INTO recent(reading_id) VALUES(3)")
        self.seed([], "s04", scope="task")
        self.tamper("INSERT INTO integrity VALUES(5,'orphan')")
        self.login("b")
        self.seed([], "s02")
        with closing(sqlite3.connect(self.lab.path)) as db:
            self.assertEqual(
                db.execute("SELECT id FROM reading ORDER BY id").fetchall(), [(2,), (4,), (6,)]
            )


@contextmanager
def process(key):
    with subprocess.Popen(
        [sys.executable, "-IB", str(HERE / "bridge.py"), key],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as child:

        def send(path, body=None, headers=None, status=200):
            packet = dict(
                lang="zh",
                path=path,
                method="GET" if body is None else "POST",
                body=body,
                headers=headers or {},
            )
            child.stdin.write(json.dumps(packet) + "\n")
            child.stdin.flush()
            reply = json.loads(child.stdout.readline())
            if reply["status"] != status:
                raise AssertionError((path, reply["status"]))
            return json.loads(reply["body"])

        try:
            yield send
        finally:
            child.stdin.close()
            if child.wait(timeout=8) != 0:
                raise AssertionError("Host did not exit normally")


class LifetimeTest(unittest.TestCase):
    def test_real_process_exit_new_session_same_records(self):
        previous = stale = None
        with Rehearsal() as run:
            for turn in range(2):
                with process(run.key) as send:
                    send(MENU, status=401)
                    if turn:
                        send(MENU, headers=previous, status=401)
                    credentials = send(
                        "/login", dict(sample="a", challenge=send("/entry")["challenge"])
                    )
                    headers = {HEADER: credentials["session"]}
                    if turn:
                        self.assertNotEqual(headers, previous)
                        send("/change", stale, headers, status=409)
                    menu = send(MENU, headers=headers)
                    self.assertEqual(menu["resume"], ISLAND if turn else None)
                    book = send("/study", binding(menu) | dict(passage=ISLAND), headers)
                    if not turn:
                        for action, fields in (
                            ("select", dict(id="s16")),
                            ("mark", dict(word=33)),
                            ("saved", {}),
                            ("translation", {}),
                            ("analysis", {}),
                        ):
                            book.update(send("/change", event(book, action, **fields), headers))
                        previous, stale = headers, event(book)
                        # Deliberately no logout. No browser or host survives EOF.
                    else:
                        self.assertEqual(book["state"]["current"], "s16")
                        self.assertEqual(
                            book["state"]["pages"]["s16"],
                            dict(marks=[33], saved=True, translation=True, analysis=False),
                        )
                        send("/logout", {}, headers)
        self.assertFalse(run.folder.exists())
        with self.assertRaises(FileNotFoundError):
            Lab(run.key)

    def test_private_owner_and_no_paths_or_links(self):
        for value in ("", "/tmp/no", "..", "a" * 32 + "/file", Path("."), False):
            with self.assertRaises(ValueError):
                Lab(value)
        with Rehearsal() as run:
            with Lab(run.key):
                with self.assertRaises(BlockingIOError):
                    Lab(run.key)
            path = run.folder / DB
            original = run.folder / "closed"
            path.rename(original)
            try:
                path.symlink_to(original)
                with self.assertRaises(ValueError):
                    Lab(run.key)
                path.unlink()
                path.hardlink_to(original)
                with self.assertRaises(ValueError):
                    Lab(run.key)
            finally:
                path.unlink(missing_ok=True)
                original.rename(path)

    def test_fresh_owner_empty_not_logged_in(self):
        with Lab() as lab:
            path = lab.path
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            self.assertEqual(lab.sessions, {})
        with Lab() as other:
            self.assertNotEqual(path, other.path)
            self.assertFalse(path.exists())
            self.assertEqual(other.sessions, {})
