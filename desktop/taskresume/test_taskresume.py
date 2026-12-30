"""Exercise the optional D5.38 host through its authenticated Flask client."""

import json
import sqlite3
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]
from reader.test_reader import event
from retain.test_retain import rows
from shelf.test_shelf import binding
from taskdesk.lab import ISLAND, PASSAGES
from taskdesk.test_taskdesk import BELL, select
from taskreview import service as review
from taskreview import test_taskreview as old

from taskresume.lab import Lab
from taskresume.service import create_app


def pick(home):
    return dict(scope="task", ticket=home["ticket"], choice=home["taskResume"]["choice"])


class ShortcutTest(unittest.TestCase):
    base = old.ReviewTest
    setUp, tearDown, restart = base.setUp, base.tearDown, base.restart
    login, catalog, choose = base.login, base.catalog, base.choose
    post, write, study = base.post, base.write, base.study
    ok, reject, denied = base.ok, base.reject, base.denied
    open_task, check_dead, example = base.open_task, base.check_dead, base.example
    forbid_collection = base.forbid_collection

    def start(self):
        self.lab = self.enterContext(Lab(self.key))
        self.lib = self.lab.library
        self.path = self.lab.paths["a", "zh"]
        self.client = self.lab.client("zh")

    def direct(self, home=None):
        target = pick(home or self.catalog())
        book = self.ok(self.client.post("/study", json=target))
        self.assertEqual(book["choice"], target["choice"])
        self.assertEqual(self.post("/check", book)["choice"], target["choice"])
        self.assertEqual(book["scope"], "task")
        return book

    def place(self, turn, position, home=None):
        home = home or self.catalog()
        card = home["taskResume"]
        self.assertEqual((card["round"], card["position"]), (turn, position))
        self.assertEqual(self.post("/check", home), {"ok": True, "taskResume": card})
        return home

    def test_closed_and_no_new_data_paths(self):
        for app in (
            create_app(),
            create_app(self.lab, "zh"),
            create_app(self.lab, "en", testing=1),
        ):
            self.assertFalse(list(app.url_map.iter_rules()))
        old_app = review.create_app(self.lab, "zh", testing=True)

        def rules(app):
            return {r.rule for r in app.url_map.iter_rules()}

        self.assertEqual(
            rules(self.client.application) - rules(old_app), {"/taskresume.js", "/taskresume.css"}
        )
        self.assertNotIn("taskResume", review.page())
        self.denied(self.client.get("/catalog?scope=free"))
        for url in ("/", "/taskresume.js", "/taskresume.css"):
            with self.client.get(url) as reply:
                self.assertTrue(reply.cache_control.no_store and reply.cache_control.private)
                self.assertNotIn(self.key.encode(), reply.data)
                self.assertNotIn(b"Lantern Pier", reply.data)
        self.login()
        self.assertIsNone(self.catalog()["taskResume"])
        self.post("/return", self.open_task())
        self.write(self.study(), "select", id="s16")
        self.assertIsNone(self.catalog()["taskResume"])

    def test_last_edit_beats_sentence_order_and_free_visit(self):
        self.login()
        self.choose("keep")
        original = json.dumps(self.lab.tasks)
        first = self.open_task()
        self.write(first, "select", id="s36")
        second = self.example()
        self.write(self.study(), "select", id="s32")
        self.post("/return", self.open_task())
        before = rows(self.path)
        home = self.place(2, 21)
        self.assertEqual(home["resume"], ISLAND)
        self.assertTrue(home["taskResume"]["repeated"])
        book = self.direct(home)
        self.assertEqual(book["state"], second["state"])
        self.assertEqual(book["state"]["pages"]["s16"]["marks"], [1, 33])
        self.place(2, 21, self.post("/return", book))
        self.assertEqual(rows(self.path), before)
        self.write(self.open_task(), "saved")
        home = self.place(1, 36)
        self.assertFalse(home["taskResume"]["repeated"])
        self.lab.assignment(102, "cancelled")
        self.assertEqual(self.post("/check", home)["taskResume"], home["taskResume"])
        self.lab.assignment(102, "ready")
        self.assertNotIn("completed", str(home))
        last = self.direct(home)
        self.write(last, "select", id="s02")
        self.place(1, 2, self.post("/return", last))
        self.assertEqual(self.open_task(-1)["state"], second["state"])
        self.assertEqual(json.dumps(self.lab.tasks), original)

    def test_free_empty_only_authorized_candidate_no_hidden_title(self):
        self.login()
        self.example()
        for pid in PASSAGES:
            self.lab.permit("a", "zh", "free", pid, False)
        source = self.lib.source
        with patch.object(source, "read", wraps=source.read) as reads:
            home = self.place(2, 21)
            self.assertFalse(home["items"])
            self.assertEqual(
                set(home["taskResume"]), set("title choice round position total repeated".split())
            )
            for secret in (
                ISLAND,
                "task:102",
                '"task":',
                '"account"',
                "https:",
                "snapshot_hash",
                '"version"',
                "sentences",
                "On her first morning",
                "/Users/",
                self.key,
            ):
                self.assertNotIn(secret, json.dumps(home))
            self.assertEqual(self.post("/check", home, index=True)["index"], {})
            self.assertEqual(self.post("/return", self.direct(home))["items"], [])
            self.assertEqual({call.args[0].task for call in reads.call_args_list}, {102})
        self.lab.assignment(102, "wrong")
        self.assertNotIn("Lantern Pier", str(self.catalog()))
        self.assertIsNone(self.catalog()["taskResume"])
        self.write(self.open_task(1), "saved")
        self.assertFalse(self.catalog()["taskResume"]["repeated"])

    def test_choice_bound_to_exact_current_home_and_not_collections(self):
        self.login()
        self.example()
        menu = self.catalog("task")
        old_home = self.catalog()
        home = self.catalog()
        request = pick(home)
        for bad in (
            pick(old_home),
            request | dict(choice=pick(old_home)["choice"]),
            select(menu, -1) | dict(ticket=home["ticket"]),
            request | dict(task=102),
            request | dict(passage=ISLAND),
            request | dict(scope="free"),
            request | dict(choice=None),
            request | dict(choice=ISLAND),
            request | dict(version="other"),
            request | dict(choice=102),
        ):
            self.reject(self.client.post("/study", json=bad))
        page = self.post("/saved", home, page=1)
        self.reject(self.client.post("/study", json=request | dict(ticket=page["ticket"])))
        home = self.catalog()
        direct = self.direct(home)
        self.reject(self.client.post("/study", json=pick(home)))
        self.forbid_collection(direct)
        self.reject(self.client.post("/return", json=binding(direct) | dict(scope="free")))
        self.reject(
            self.client.post("/return", json=binding(direct) | dict(choice=direct["choice"]))
        )
        self.assertEqual(self.post("/return", direct)["scope"], "free")
        self.check_dead(direct)
        menu = self.post("/return", self.open_task(-1))
        self.assertEqual(menu["selected"], menu["items"][-1]["choice"])

    def test_double_click_consumes_once(self):
        self.login()
        self.example()
        selection = pick(self.catalog())
        token = self.client.environ_base["HTTP_X_REHEARSAL"]

        def attempt(_):
            client = self.lab.client("zh")
            return client.post("/study", json=selection, headers={"X-Rehearsal": token}).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt, range(2))), [200, 409])

    def test_revoke_restore_and_sibling_changes(self):
        self.login()
        self.write(self.open_task(), "saved")
        self.example()
        home = self.catalog()
        for status in ("wrong", "expired", "cancelled"):
            self.lab.assignment(101, status)
            self.assertEqual(self.post("/check", home)["taskResume"], home["taskResume"])
            self.lab.assignment(102, status)
            self.assertIsNone(self.post("/check", home)["taskResume"])
            self.lab.assignment(101, "ready")
            self.assertIsNone(self.post("/check", home)["taskResume"])
            self.lab.assignment(102, "ready")
            self.reject(self.client.post("/study", json=pick(home)))
            restored = self.post("/check", home)["taskResume"]
            self.assertNotEqual(restored["choice"], home["taskResume"]["choice"])
            home["taskResume"] = restored
            direct = self.direct(home)
            self.lab.assignment(101, status)
            self.write(direct, "select", id="s21")
            home = self.post("/return", direct)
            self.lab.assignment(101, "ready")
        for revoke in (
            lambda active: self.lab.permit("a", "zh", "task", ISLAND, active),
            lambda active: self.lab.assignment(102, "ready" if active else "cancelled"),
        ):
            revoke(False)
            revoke(True)
            self.reject(self.client.post("/study", json=pick(home)))
            home["taskResume"] = self.post("/check", home)["taskResume"]
            book = self.direct(home)
            revoke(False)
            revoke(True)
            self.check_dead(book)
            home = self.catalog()
        self.lab.permit("a", "zh", "task", ISLAND, False)
        self.assertEqual(self.post("/study", home, passage=ISLAND)["scope"], "free")

    def test_frozen_version_remains_distinct_from_current_free(self):
        self.login()
        original = self.example()
        for edition in ("translation", "points", "gaps"):
            self.lab.publish(edition)
            free = self.study()
            self.assertNotEqual(free["version"], original["version"])
            self.write(free, "select", id="s06")
            direct = self.direct()
            self.assertEqual(direct["version"], original["version"])
            self.assertEqual(direct["state"], original["state"])
        self.lab.grant("a", "zh", "task", ISLAND, task=201)
        self.assertIsNone(self.catalog()["taskResume"])

    def test_damaged_order_scope_and_orphans_never_reveal_first(self):
        self.login()
        self.choose("keep")
        self.write(self.study(passage=BELL), "saved")
        self.write(self.open_task(), "select", id="s11")
        second = self.open_task(-1)
        self.write(second, "select", id="s21")
        self.write(second, "saved")
        self.write(self.study(passage=BELL), "select", id="A2")
        self.place(2, 21)
        with closing(sqlite3.connect(self.path)) as db:
            image = db.serialize()
        for sql in [
            "UPDATE recent SET seq=1 WHERE seq=4",
            "UPDATE recent SET seq=0 WHERE seq=4",
            "UPDATE recent SET seq=-1 WHERE seq=4",
            "UPDATE reading SET scope='free' WHERE scope='task:102'",
            "UPDATE reading SET current='s33' WHERE scope='task:102'",
            "UPDATE reading SET version='old' WHERE scope='task:102'",
            "UPDATE reading SET revision=0 WHERE scope='task:102'",
            "UPDATE reading SET account='b' WHERE scope='task:102'",
            "UPDATE page SET saved=0 WHERE reading_id=(SELECT reading_id FROM recent WHERE seq=4)",
            "DELETE FROM integrity WHERE reading_id=(SELECT reading_id FROM recent WHERE seq=4)",
            "DELETE FROM reading WHERE scope='task:102'",
            "DELETE FROM recent WHERE seq=4",
        ]:
            with self.subTest(sql=sql):
                home = self.catalog()
                with closing(sqlite3.connect(self.path)) as db, db:
                    self.assertEqual(db.execute(sql).rowcount, 1)
                self.reject(self.client.post("/study", json=pick(home)))
                now = self.catalog()
                self.assertIsNone(now["taskResume"])
                self.assertEqual(now["resume"], BELL)
                self.assertEqual(self.post("/study", now, passage=BELL)["state"]["current"], "A2")
                self.path.write_bytes(image)
        self.place(2, 21)

    def test_recheck_after_storage_wait_on_open_save_and_return(self):
        self.login()
        self.choose("keep")
        self.example()
        home = self.catalog()
        slot = self.lib.progress
        before = rows(self.path)

        def replace():
            self.lab.assignment(102, "cancelled")
            self.lab.assignment(102, "ready")

        read, change, positions = slot.read, slot.change, slot.positions

        def during_read(*args):
            data = read(*args)
            replace()
            return data

        with patch.object(slot, "read", side_effect=during_read):
            self.reject(self.client.post("/study", json=pick(home)))
        book = self.direct()

        def during_save(key, sentences, edit, recheck, **kwargs):
            def revoke():
                replace()
                recheck()

            return change(key, sentences, edit, revoke, **kwargs)

        with patch.object(slot, "change", side_effect=during_save):
            self.reject(self.client.post("/change", json=event(book)))
        self.check_dead(book)
        book = self.direct()

        def during_return(*args):
            replace()
            return positions(*args)

        with patch.object(slot, "positions", side_effect=during_return):
            self.reject(self.client.post("/return", json=binding(book)))
        self.check_dead(book)
        self.assertEqual(rows(self.path), before)

    def test_rollback_does_not_reorder_and_receipt_is_single_visit(self):
        self.login()
        self.choose("keep")
        self.example()
        before = rows(self.path)
        other = self.open_task()
        self.lab.fail("zh", True)
        self.assertEqual(self.client.post("/change", json=event(other)).status_code, 503)
        self.lab.fail("zh", False)
        self.assertEqual(rows(self.path), before)
        book = self.direct(self.place(2, 21))
        edit = event(book, "select", id="s05")
        expected = self.ok(self.client.post("/change", json=edit))
        self.assertEqual(
            self.post("/check", book, revision=edit["revision"])["receipt"]["result"], expected
        )
        self.reject(self.client.post("/change", json=edit))
        self.place(2, 5, self.post("/return", book))
        self.check_dead(book)

    def test_account_edition_reopen_clear_expiry_exam_and_late_requests(self):
        old_client = self.login()
        self.example()
        self.choose("keep")
        old_home = self.catalog()
        self.login("a", "en")
        self.reject(self.client.post("/study", json=pick(old_home)))
        self.assertIsNone(self.catalog()["taskResume"])
        self.write(self.open_task(), "select", id="s03")
        self.login("b")
        self.assertIsNone(self.catalog()["taskResume"])
        self.denied(old_client.post("/study", json=pick(old_home)))
        self.write(self.open_task(), "select", id="s08")
        self.choose("keep")
        self.restart()
        self.login("a", "en")
        self.assertIsNone(self.catalog()["taskResume"])
        self.login()
        self.reject(self.client.post("/study", json=pick(old_home)))
        book = self.direct(self.place(2, 21))
        self.lab.expire("zh")
        self.denied(self.client.post("/return", json=binding(book)))
        self.login()
        book = self.direct()
        self.lab.exam("a", True)
        self.denied(self.client.post("/change", json=event(book)))
        self.lab.exam("a", False)
        self.login()
        home = self.catalog()
        self.post("/retain", home, action="clear")
        self.reject(self.client.post("/study", json=pick(home)))
        self.assertIsNone(self.catalog()["taskResume"])
        self.assertFalse(any(rows(self.path).values()))
        self.login("b")
        self.place(1, 8)
