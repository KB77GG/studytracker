"""Review shares taskdesk's projection, read checks, storage and signed-out boundary."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]
from reader.test_reader import event
from retain.test_retain import rows
from shelf.test_shelf import binding
from taskdesk import test_taskdesk as desk
from taskdesk.lab import Lab as DeskLab
from taskdesk.service import page as desk_page

from taskreview.lab import Lab
from taskreview.service import create_app


class ReviewTest(unittest.TestCase):
    setup = desk.TaskTest
    setUp, tearDown, restart = setup.setUp, setup.tearDown, setup.restart
    login, catalog, choose = setup.login, setup.catalog, setup.choose
    post, write, study = setup.post, setup.write, setup.study
    ok, reject, denied = setup.ok, setup.reject, setup.denied
    open_task, check_dead = setup.open_task, setup.check_dead
    forbid_collection = setup.forbid_collection

    def start(self):
        self.lab = self.enterContext(Lab(self.key))
        self.lib = self.lab.library
        self.path = self.lab.paths["a", "zh"]
        self.client = self.lab.client("zh")

    def example(self):
        book = self.open_task(-1)
        self.write(book, "select", id="s16")
        self.write(book, "mark", word=33)
        self.write(book, "mark", word=1)
        self.write(book, "saved")
        self.write(book, "select", id="s21")
        return book

    def test_no_new_data_routes_or_public_assets_in_old_host(self):
        for app in (
            create_app(),
            create_app(self.lab, "zh"),
            create_app(self.lab, "en", testing=1),
        ):
            self.assertFalse(list(app.url_map.iter_rules()))
        self.assertNotIn("taskreview", desk_page())
        self.denied(self.client.get(desk.TASKS))
        html = self.client.get("/").get_data(as_text=True)
        self.assertNotIn(self.key, html)
        self.assertNotIn("Lantern Pier", html)
        self.assertLess(html.index("/taskreview.js"), html.index("/reader.js"))
        old = desk.create_app(self.lab, "zh", testing=True)

        def rules(app):
            return {r.rule for r in app.url_map.iter_rules()}

        self.assertEqual(
            rules(self.client.application) - rules(old), {"/taskreview.js", "/taskreview.css"}
        )
        for asset in ("/taskreview.js", "/taskreview.css"):
            with self.client.get(asset) as response:
                self.assertTrue(response.cache_control.no_store and response.cache_control.private)
                self.assertNotIn(b"Lantern Pier", response.data)
                self.assertNotIn(self.key.encode(), response.data)

    def test_check_read_only_same_selection_single_source(self):
        self.login()
        self.choose("keep")
        book = self.example()
        db, tasks = rows(self.path), json.dumps(self.lab.tasks)
        source = self.lib.source
        with patch.object(source, "read", wraps=source.read) as reads:
            for _ in range(5):
                ack = self.post("/check", book)
                self.assertEqual(set(ack), {"ok", "lang", "choice", "version", "passage"})
                for field in ("lang", "choice", "version", "passage"):
                    self.assertEqual(ack[field], book[field])
            self.assertTrue(reads.called)
            self.assertEqual({c.args[0].task for c in reads.call_args_list}, {102})
        menu = self.post("/return", book)
        self.assertEqual(menu["items"][-1]["position"], 21)
        again = self.open_task(-1, menu)
        self.assertEqual(again["revision"], 5)
        self.assertEqual(again["state"], book["state"])
        self.assertEqual(again["state"]["pages"]["s16"]["marks"], [1, 33])
        self.assertEqual(
            [again["sentences"][15]["sentence"].split()[i] for i in (1, 33)], ["she", "she"]
        )
        self.assertEqual((rows(self.path), json.dumps(self.lab.tasks)), (db, tasks))

    def test_no_review_cursor_or_legacy_collection_in_task(self):
        self.login()
        menu = self.catalog("task")
        self.forbid_collection(menu)
        book = self.example()
        self.forbid_collection(book)
        for field in (dict(task=102), dict(word=33), dict(id="s16"), dict(choice=book["choice"])):
            for path in ("/return", "/check"):
                self.reject(self.client.post(path, json=binding(book) | field))
        self.reject(self.client.post("/change", json=event(book, "mark", word=33, id="s16")))
        self.reject(self.client.post("/change", json=event(book, "review", id="s16")))
        self.assertEqual(self.open_task(-1)["state"], book["state"])

    def test_siblings_free_edition_and_remove_last(self):
        self.login()
        book = self.example()
        sibling = self.open_task()
        free = self.study()
        self.assertEqual([sibling["revision"], free["revision"]], [0, 0])
        self.write(free, "saved")
        self.lab.publish("translation")
        revised = self.study()
        self.assertNotEqual(free["version"], revised["version"])
        self.assertEqual(revised["revision"], 0)
        reopened = self.open_task(-1)
        self.assertEqual(reopened["sentences"], book["sentences"])
        self.assertEqual(reopened["state"], book["state"])
        self.write(reopened, "select", id="s16")
        self.write(reopened, "clear")
        self.write(reopened, "saved")
        state = self.open_task(-1)["state"]
        self.assertFalse(any(p["marks"] or p["saved"] for p in state["pages"].values()))
        self.assertEqual(state["current"], "s16")
        self.assertEqual(self.open_task()["revision"], 0)

    def test_lost_access_never_reuses_prior_review(self):
        self.login()
        book = self.example()
        self.lab.assignment(101, "cancelled")
        self.assertEqual(self.post("/check", book)["choice"], book["choice"])
        changed = self.post("/return", book)
        self.assertEqual(changed["items"][-1]["choice"], changed["selected"])
        self.assertEqual(len(changed["items"]), 8)
        for condition in ("cancelled", "wrong", "expired"):
            book = self.open_task(-1)
            self.lab.assignment(102, condition)
            self.lab.assignment(102, "ready")
            self.check_dead(book)
        book = self.open_task(-1)
        self.lab.expire("zh")
        self.denied(self.client.post("/check", json=binding(book)))
        self.login()
        book = self.open_task(-1)
        self.lab.exam("a", True)
        self.denied(self.client.post("/check", json=binding(book)))

    def test_desk_device_shared_and_unkept_discarded(self):
        self.login()
        self.example()
        self.restart()
        self.login()
        self.assertEqual(self.open_task(-1)["revision"], 0)
        kept = self.example()
        self.choose("keep")
        self.tearDown()
        self.lab.close()
        with DeskLab(self.key) as self.lab:
            self.login()
            old = self.open_task(-1)
            self.assertEqual(old["state"], kept["state"])
            self.write(old, "saved")
            self.tearDown()
        self.start()
        self.login()
        self.assertEqual(self.open_task(-1)["state"], old["state"])

    def test_four_partitions_clear_withdrawn_and_reopen(self):
        snapshots = {}
        for pos, key in enumerate((("a", "zh"), ("b", "zh"), ("a", "en"), ("b", "en")), 2):
            self.login(*key)
            book = self.open_task()
            self.assertEqual(book["revision"], 0)
            self.write(book, "select", id=f"s{pos:02}")
            self.write(book, "saved")
            self.write(book, "mark", word=pos)
            self.choose("keep")
            snapshots[key] = book["state"]
        self.login()
        self.example()
        self.lab.assignment(102, "cancelled")
        self.choose("clear")
        self.assertFalse(any(rows(self.path).values()))
        self.restart()
        for key, state in snapshots.items():
            self.login(*key)
            if key == ("a", "zh"):
                self.assertEqual(self.open_task()["revision"], 0)
                self.assertEqual(self.open_task(-1)["revision"], 0)
            else:
                self.assertEqual(self.open_task()["state"], state)

    def test_wrong_session_old_ticket_and_fail_retry_receipt(self):
        zh = self.login()
        book = self.example()
        en = self.login("a", "en")
        self.reject(en.post("/check", json=binding(book)))
        self.client = zh
        self.lab.fail("zh", True)
        edit = event(book)
        self.assertEqual(self.client.post("/change", json=edit).status_code, 503)
        self.lab.fail("zh", False)
        self.write(book, "saved")
        self.reject(self.client.post("/change", json=edit))
        receipt = self.post("/check", book, revision=edit["revision"])["receipt"]
        self.assertEqual(receipt["result"]["state"], book["state"])
        self.login("b")
        self.denied(zh.post("/check", json=binding(book)))
        self.check_dead(book)
        self.assertEqual(self.open_task()["revision"], 0)
