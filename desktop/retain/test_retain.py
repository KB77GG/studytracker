"""Reopen a fresh signed-out host against only this test's private device."""

import json
import os
import sqlite3
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]
from reader.progress import blank
from reader.test_reader import event
from resume import test_resume as old
from resume.service import HEADER
from shelf.test_shelf import binding

from retain.device import SLOTS, create, destroy, directory
from retain.lab import ISLAND, PASSAGES, Lab
from retain.progress import TABLES
from retain.service import create_app

MENU = "/catalog?scope=free"
BELL = PASSAGES[1]


def rows(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return {
            name: db.execute(f"SELECT * FROM {name}").fetchall() for name in (*TABLES, "preference")
        }


class RetainTest(unittest.TestCase):
    ok, reject, post = old.SessionTest.ok, old.SessionTest.reject, old.SessionTest.post
    catalog, write, seed = old.SessionTest.catalog, old.SessionTest.write, old.SessionTest.seed
    login, study = old.SessionTest.login, old.SessionTest.study
    page, locate = old.SessionTest.page, old.SessionTest.locate
    tearDown, denied = old.SessionTest.tearDown, old.SessionTest.denied

    def setUp(self):
        self.key = create()
        self.addCleanup(destroy, self.key)
        self.start()

    def start(self):
        self.lab = self.enterContext(Lab(self.key))
        self.lib = self.lab.library
        self.path = self.lab.paths["a", "zh"]
        self.client = self.lab.client("zh")

    def restart(self):
        self.tearDown()
        self.lab.close()
        self.start()

    def choose(self, action, scope="free"):
        result = self.post("/retain", self.catalog(scope), action=action)
        self.assertEqual(result, {"ok": True, "retained": action == "keep"})

    def test_default_closed_and_login_no_disclosure(self):
        for app in (
            create_app(),
            create_app(self.lab, "zh"),
            create_app(self.lab, "en", testing=1),
        ):
            self.assertFalse(list(app.url_map.iter_rules()))
        self.login()
        self.choose("keep")
        book = self.seed([33])
        before = rows(self.path)
        old_token = self.client.environ_base["HTTP_X_REHEARSAL"]
        self.restart()
        self.assertEqual(self.lib.sessions, {"zh": None, "en": None})
        self.denied(self.client.get(MENU, headers={HEADER: old_token}))
        self.denied(self.client.post("/retain", json=binding(book) | dict(action="clear")))
        self.assertNotIn(self.key.encode(), self.client.get("/").data)
        self.assertNotIn(b"data-kept=", self.client.get("/").data)
        entry = self.ok(self.client.get("/entry"))
        self.assertEqual(set(entry), {"lang", "challenge", "receipts"})
        response = self.ok(
            self.client.post("/login", json=dict(sample="a", challenge=entry["challenge"]))
        )
        self.assertEqual(set(response), {"lang", "sample", "session"})
        self.assertNotEqual(response["session"], old_token)
        self.assertEqual(before, rows(self.path))

    def test_only_temporarily_even_after_logout_clear_or_abandon(self):
        self.login()
        self.assertFalse(self.catalog()["retained"])
        first = self.seed([33])
        self.write(first, "saved")
        self.ok(self.client.post("/logout", json={}))
        self.login()
        self.assertEqual(self.study()["state"], first["state"])
        self.choose("clear")
        self.assertEqual(self.study()["revision"], 0)
        self.seed([1], "s07")
        self.assertFalse(any(rows(self.path).values()))
        self.restart()
        self.login()
        self.assertIsNone(self.catalog()["resume"])
        self.assertFalse(any(rows(self.path).values()))

    def test_keep_promotes_all_scopes_and_preserves_recency(self):
        self.login()
        book = self.seed([33])
        self.write(book, "saved")
        self.write(book, "analysis")
        self.write(book, "translation")
        task = self.seed([1], "s03", scope="task")
        self.seed([0], "A2", BELL)
        self.write(book := self.study(), "select", id="s21")
        self.choose("keep", "task")
        saved = rows(self.path)
        self.assertEqual(len(saved["reading"]), 3)
        self.assertEqual(saved["preference"], [(1,)])
        self.restart()
        self.login()
        self.assertTrue(self.catalog()["retained"])
        self.assertEqual(self.catalog()["resume"], ISLAND)
        self.assertEqual(self.study()["state"], book["state"])
        self.assertEqual(self.study("task")["state"], task["state"])
        self.assertEqual(rows(self.path), saved)
        self.assertEqual(len(self.post("/saved", self.catalog(), page=1)["items"]), 1)
        self.assertEqual(self.study()["state"]["pages"]["s16"]["marks"], [33])

    def test_four_partitions_clear_only_one(self):
        expected = {}
        for i, slot in enumerate(SLOTS):
            self.login(*slot)
            self.assertFalse(self.catalog()["retained"])
            self.choose("keep")
            self.seed([0], f"s0{i + 2}")
            self.seed([0], f"s0{i + 3}", scope="task")
            expected[slot] = rows(self.lab.paths[slot])
        self.restart()
        self.login()
        self.choose("clear", "task")
        self.seed([33])
        self.restart()
        for i, slot in enumerate(SLOTS):
            self.login(*slot)
            if slot == ("a", "zh"):
                self.assertFalse(any(rows(self.path).values()))
                self.assertFalse(self.catalog()["retained"])
                self.assertIsNone(self.catalog("task")["resume"])
                self.assertIsNone(self.catalog()["resume"])
            else:
                self.assertEqual(rows(self.lab.paths[slot]), expected[slot])
                self.assertTrue(self.catalog()["retained"])
                self.assertEqual(self.study()["state"]["current"], f"s0{i + 2}")
                self.assertEqual(self.study("task")["state"]["current"], f"s0{i + 3}")

    def test_revisions_tasks_withdrawal_and_inaccessible_cleanup(self):
        self.login()
        self.choose("keep")
        original = self.seed([33])
        task = self.seed([1], "s03", scope="task")
        self.lab.publish("gaps")
        self.assertIsNone(self.catalog()["resume"])
        revised = self.seed([], "s19")
        self.lab.grant("a", "zh", "task", ISLAND, task=102)
        self.assertEqual(self.study("task")["revision"], 0)
        self.seed([0], "s05", scope="task")
        self.restart()
        self.login()
        self.assertEqual(self.study()["state"], original["state"])
        self.assertEqual(self.study("task")["state"], task["state"])
        self.lab.publish("gaps")
        self.assertEqual(self.study()["state"], revised["state"])
        self.lab.withdraw(ISLAND, True)
        self.assertEqual(len(rows(self.path)["reading"]), 4)
        for scope in ("free", "task"):
            self.assertNotIn(ISLAND, str(self.catalog(scope)))
        tasks = json.dumps(self.lab.tasks)
        self.choose("clear", "task")
        self.assertEqual(json.dumps(self.lab.tasks), tasks)
        self.assertFalse(any(rows(self.path).values()))
        self.lab.withdraw(ISLAND, False)
        self.assertEqual(self.study()["revision"], 0)
        self.assertEqual(self.study("task")["revision"], 0)

    def test_expiry_reauthorization_and_exam(self):
        self.login()
        self.choose("keep")
        self.seed([33])
        self.seed([1], "s03", scope="task")
        self.restart()
        self.lab.exam("a", True)
        entry = self.client.get("/entry").json
        self.reject(self.client.post("/login", json=dict(sample="a", challenge=entry["challenge"])))
        self.lab.exam("a", False)
        self.lab.permit("a", "zh", "free", ISLAND, False)
        self.lab.tasks[0]["expires"] = 0
        self.lab.refresh()
        self.login()
        self.assertNotIn(ISLAND, str(self.catalog()))
        self.assertNotIn(ISLAND, str(self.catalog("task")))
        old_ticket = self.catalog()
        self.lab.expire("zh")
        self.denied(self.client.post("/retain", json=binding(old_ticket) | dict(action="clear")))
        self.login()
        self.lab.permit("a", "zh", "free", ISLAND, True)
        self.assertEqual(self.study()["state"]["current"], "s16")
        self.lab.exam("a", True)
        self.denied(self.client.get(MENU))

    def test_wrong_ticket_and_late_commands_do_not_resurrect(self):
        previous = self.login()
        self.choose("keep")
        book = self.seed([33])
        late_change = event(book)
        self.reject(previous.post("/retain", json=binding(book) | dict(action="clear")))
        menu = self.catalog()
        late_clear = binding(menu) | dict(action="clear")
        for fields in (
            dict(account="b"),
            dict(path="other"),
            dict(lang="en"),
            dict(scope="task"),
            dict(action=True),
            dict(action="off"),
            dict(ticket=""),
        ):
            self.reject(previous.post("/retain", json=late_clear | fields))
        self.ok(previous.post("/retain", json=late_clear))
        self.reject(previous.post("/change", json=late_change))
        self.reject(previous.post("/retain", json=binding(menu) | dict(action="keep")))
        self.assertFalse(self.lib.receipts)
        self.choose("keep")
        self.seed([1], "s04")
        self.reject(previous.post("/retain", json=late_clear))
        self.login("b")
        self.denied(previous.post("/retain", json=late_clear))
        self.reject(self.client.post("/retain", json=late_clear))
        self.restart()
        self.login()
        state = self.study()["state"]
        self.assertEqual(state["current"], "s04")
        self.assertEqual(state["pages"]["s16"], blank())

    def test_rollback_on_keep_clear_edit_and_sqlite_lock(self):
        self.login()
        book = self.seed([33])
        for action in ("keep", "clear"):
            before = rows(self.path)
            request = binding(self.catalog()) | dict(action=action)
            self.lab.fail("zh", True)
            self.assertEqual(self.client.post("/retain", json=request).status_code, 503)
            self.assertEqual(rows(self.path), before)
            self.assertEqual(self.study()["state"], book["state"])
            self.assertEqual(self.client.post("/change", json=event(self.study())).status_code, 503)
            self.assertEqual(rows(self.path), before)
            self.lab.fail("zh", False)
            request = binding(self.catalog()) | dict(action=action)
            with closing(sqlite3.connect(self.path)) as db:
                db.execute("BEGIN IMMEDIATE")
                self.assertEqual(self.client.post("/retain", json=request).status_code, 503)
            self.assertEqual(rows(self.path), before)
            self.ok(self.client.post("/retain", json=request))
        self.assertFalse(any(rows(self.path).values()))

    def test_recheck_before_commit(self):
        self.login()
        self.seed([33])
        for action in ("keep", "clear"):
            for change in (
                lambda: self.lab.login("zh", None),
                lambda: self.lab.exam("a", True),
                lambda: self.lab.expire("zh"),
                lambda: self.lab.withdraw(ISLAND, True),
                lambda: self.lab.publish("gaps"),
            ):
                before = rows(self.path)
                store = self.lab.stores["a", "zh"]
                decide = store.decide

                def interrupt(lang, keep, recheck, change=change, decide=decide):
                    def revoke():
                        change()
                        recheck()

                    return decide(lang, keep, revoke)

                request = binding(self.catalog()) | dict(action=action)
                with patch.object(store, "decide", side_effect=interrupt):
                    self.reject(self.client.post("/retain", json=request))
                self.assertEqual(rows(self.path), before)
                self.lab.exam("a", False)
                self.lab.withdraw(ISLAND, False)
                self.lab.publish("original")
                self.login()
                self.assertEqual(self.study()["state"]["current"], "s16")
            self.choose(action)

    def test_damaged_and_orphaned_pages_remain_clearable(self):
        self.login()
        self.choose("keep")
        self.seed([0], "A2", BELL)
        self.seed([33])
        self.seed([1], "s03", scope="task")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE page SET marks=CAST(x'80' AS TEXT) WHERE sentence='s16'")
            db.execute("DELETE FROM reading WHERE scope='task:101'")
        self.restart()
        self.login()
        menu = self.catalog()
        self.assertTrue(menu["damaged"])
        self.assertEqual(menu["resume"], BELL)
        self.assertNotIn(ISLAND, str(menu))
        self.assertEqual(self.study("task")["revision"], 0)
        self.choose("clear")
        self.assertFalse(any(rows(self.path).values()))
        self.assertFalse(self.catalog()["damaged"])
        self.assertEqual(self.study()["revision"], 0)

    def test_context_edit_and_data_minimization(self):
        self.login()
        book = self.seed([33])
        self.write(self.locate(self.page("she")), "saved")
        self.choose("keep")
        self.write(self.locate(self.page("she")), "translation")
        self.page("do-not-store-this-search")
        self.assertEqual(
            self.study()["state"]["pages"]["s16"],
            {"analysis": True, "translation": True, "marks": [33], "saved": True},
        )
        raw = self.path.read_bytes()
        for text in (
            self.client.environ_base["HTTP_X_REHEARSAL"],
            book["ticket"],
            book["title"],
            "On her first morning",
            "do-not-store-this-search",
            "PRIVATE_SENTINEL",
        ):
            self.assertNotIn(text.encode(), raw)

    def test_concurrent_clear_consumes_one_ticket(self):
        self.login()
        self.choose("keep")
        self.seed([33])
        headers = {HEADER: self.client.environ_base["HTTP_X_REHEARSAL"]}
        payload = binding(self.catalog()) | dict(action="clear")

        def submit(_):
            return self.lab.client("zh").post("/retain", json=payload, headers=headers).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(submit, range(2))), [200, 409])
        self.assertFalse(any(rows(self.path).values()))

    def test_lost_preference_never_silently_overwrites_records(self):
        self.login()
        self.choose("keep")
        self.seed([33])
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM preference")
        before = rows(self.path)
        self.restart()
        self.login()
        self.assertEqual(self.client.get(MENU).status_code, 503)
        self.ok(self.client.post("/logout", json={}))
        self.login("b")
        self.assertFalse(self.catalog()["retained"])
        self.assertEqual(rows(self.path), before)

    def test_real_sqlite_abort_preserves_every_table(self):
        self.login()
        self.choose("keep")
        self.seed([33])
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TRIGGER interrupted BEFORE DELETE ON preference
                       BEGIN SELECT RAISE(ABORT,'interrupted'); END""")
        before = rows(self.path)
        request = binding(self.catalog()) | dict(action="clear")
        self.assertEqual(self.client.post("/retain", json=request).status_code, 503)
        self.restart()
        self.login()
        self.assertEqual(rows(self.path), before)
        self.assertTrue(self.catalog()["retained"])
        self.assertEqual(self.study()["state"]["pages"]["s16"]["marks"], [33])

    def test_exclusive_private_device_and_rejection_of_links(self):
        with self.assertRaises(BlockingIOError):
            with Lab(self.key):
                pass
        with self.assertRaises(BlockingIOError):
            destroy(self.key)
        for key in (
            "../",
            self.key.upper() + "x",
            self.path,
            str(self.path),
            "0" * 32 + "/..",
            None,
        ):
            with self.assertRaises(ValueError):
                directory(key)
        self.login()
        folder = directory(self.key)
        for name in ("other", "a-zh.sqlite-journal"):
            link = folder / name
            link.symlink_to(self.path)
            try:
                self.reject(self.client.get(MENU))
            finally:
                link.unlink()
        copy = folder / "copy"
        os.link(self.path, copy)
        try:
            self.reject(self.client.get(MENU))
        finally:
            copy.unlink()
        self.assertFalse(self.catalog()["retained"])


def device(*args):
    return subprocess.check_output(
        [sys.executable, "-IB", str(HERE / "device.py"), *args], timeout=8, text=True
    ).strip()


@contextmanager
def process(key):
    with subprocess.Popen(
        [sys.executable, "-IB", str(HERE / "bridge.py"), key],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as child:

        def send(path, body=None, token=None, status=200):
            packet = dict(
                lang="zh",
                path=path,
                method="GET" if body is None else "POST",
                body=body,
                headers={HEADER: token} if token else {},
            )
            child.stdin.write(json.dumps(packet) + "\n")
            child.stdin.flush()
            response = json.loads(child.stdout.readline())
            if response["status"] != status:
                raise AssertionError((path, response["status"]))
            return json.loads(response["body"])

        try:
            yield child.pid, send
        finally:
            child.stdin.close()
            if child.wait(timeout=8):
                raise AssertionError("Host did not exit normally")


class RestartTest(unittest.TestCase):
    def test_no_live_owner_three_hosts_and_disk_evidence(self):
        key = device("create")
        folder = directory(key)
        path = folder / SLOTS["a", "zh"]
        token = None
        pids = set()
        try:
            for stage in range(3):
                with process(key) as (pid, send):
                    pids.add(pid)
                    send(MENU, token=token, status=401)
                    entry = send("/entry")
                    token = send("/login", dict(sample="a", challenge=entry["challenge"]))[
                        "session"
                    ]
                    menu = send(MENU, token=token)
                    self.assertIs(menu["retained"], stage == 1)
                    self.assertEqual(menu["resume"], ISLAND if stage == 1 else None)
                    book = send("/study", binding(menu) | dict(passage=ISLAND), token)
                    if stage == 0:
                        for action, fields in (
                            ("select", dict(id="s16")),
                            ("mark", dict(word=33)),
                            ("saved", {}),
                            ("analysis", {}),
                            ("translation", {}),
                        ):
                            book.update(send("/change", event(book, action, **fields), token))
                        expected = book["state"]
                        self.assertFalse(any(rows(path).values()))
                    elif stage == 1:
                        self.assertEqual(book["state"], expected)
                    else:
                        self.assertEqual(book["revision"], 0)
                        self.assertEqual(book["state"]["pages"]["s16"], blank())
                    if stage < 2:
                        payload = binding(send(MENU, token=token)) | dict(
                            action=("keep", "clear")[stage]
                        )
                        self.assertEqual(
                            send("/retain", payload, token), dict(ok=True, retained=stage == 0)
                        )
                        send("/change", event(book), token, status=409)
                # The creator and the entire previous bridge have exited.
                disk = rows(path)
                if stage == 0:
                    self.assertEqual(disk["reading"][0][-2:], ("s16", 5))
                    self.assertEqual(disk["page"][0][1:], ("s16", 1, 0, 1, "[33]"))
                    self.assertNotIn(token.encode(), path.read_bytes())
                else:
                    self.assertFalse(any(disk.values()))
            self.assertEqual(len(pids), 3)
        finally:
            device("destroy", key)
        self.assertFalse(folder.exists())
