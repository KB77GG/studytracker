"""Task choices, source reads, cursor isolation and return in real Flask clients."""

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
from retain import test_retain as old
from retain.device import SLOTS, create, destroy
from shelf.test_shelf import binding

from taskdesk.lab import ISLAND, PASSAGES, Lab
from taskdesk.service import create_app

TASKS = "/catalog?scope=task"
BELL = PASSAGES[1]


def select(menu, index):
    return binding(menu) | {"choice": menu["items"][index]["choice"]}


class TaskTest(unittest.TestCase):
    ok, reject, denied = old.RetainTest.ok, old.RetainTest.reject, old.RetainTest.denied
    post, write, study = old.RetainTest.post, old.RetainTest.write, old.RetainTest.study
    login, catalog, choose = old.RetainTest.login, old.RetainTest.catalog, old.RetainTest.choose
    tearDown, restart = old.RetainTest.tearDown, old.RetainTest.restart

    def setUp(self):
        self.key = create()
        self.addCleanup(destroy, self.key)
        self.start()

    def start(self):
        self.lab = self.enterContext(Lab(self.key))
        self.lib = self.lab.library
        self.path = self.lab.paths["a", "zh"]
        self.client = self.lab.client("zh")

    def open_task(self, index=0, menu=None):
        menu = menu or self.catalog("task")
        chosen = select(menu, index)
        book = self.ok(self.client.post("/study", json=chosen))
        self.assertEqual(book["choice"], chosen["choice"])
        self.assertNotIn("task", book)
        self.assertEqual(self.post("/check", book)["choice"], chosen["choice"])
        return book

    def check_dead(self, book):
        for path, body in (
            ("/return", binding(book)),
            ("/check", binding(book)),
            ("/change", event(book)),
        ):
            self.reject(self.client.post(path, json=body))

    def test_closed_and_minimal_projection(self):
        for app in (
            create_app(),
            create_app(self.lab, "zh"),
            create_app(self.lab, "zh", testing=1),
        ):
            self.assertFalse(list(app.url_map.iter_rules()))
        self.denied(self.client.get(TASKS))
        self.assertNotIn(b"Lantern Pier", self.client.get("/").data)
        self.login()
        menu = self.catalog("task")
        self.assertEqual(
            set(menu), set("lang scope ticket items selected retained damaged unavailable".split())
        )
        self.assertIsNone(menu["selected"])
        self.assertFalse(menu["unavailable"])
        self.assertEqual(len({i["choice"] for i in menu["items"]}), 9)
        for item in menu["items"]:
            self.assertEqual(
                set(item), set("choice title alias position total round repeated".split())
            )
            self.assertEqual(item["position"], 0)
        self.assertEqual([i["round"] for i in menu["items"] if i["repeated"]], [1, 2])
        for secret in (
            self.key,
            "On her first morning",
            ISLAND,
            "snapshot_hash",
            "question_ids",
            "teacher_note",
            "/Users/",
        ):
            self.assertNotIn(secret, json.dumps(menu))
        self.assertEqual(self.post("/check", menu), {"ok": True})
        self.login("b")
        menu = self.catalog("task")
        self.assertEqual(len(menu["items"]), 3)
        self.assertFalse(any(i["repeated"] for i in menu["items"]))
        self.assertNotIn("Midnight Radio", str(menu))

    def test_no_passage_selection_or_task_shelf_side_door(self):
        self.login()
        menu = self.catalog("task")
        good = select(menu, -1)
        for fields in [
            dict(choice=102),
            dict(choice=ISLAND),
            dict(passage=ISLAND),
            dict(scope="free"),
            dict(task=101),
            dict(owner="a"),
            dict(choice=None),
            dict(version="other"),
        ]:
            self.reject(self.client.post("/study", json=good | fields))
        self.reject(self.client.post("/study", json=binding(menu) | dict(passage=ISLAND)))
        self.reject(self.client.post("/return", json=binding(menu)))
        self.reject(self.client.post("/check", json=binding(menu) | dict(index=True)))
        self.forbid_collection(menu)
        book = self.open_task(-1, menu)
        self.forbid_collection(book)
        self.reject(self.client.post("/change", json=event(book) | dict(scope="free")))
        self.reject(self.client.post("/return", json=binding(book) | dict(scope="free")))
        self.assertEqual(self.post("/return", book)["items"][-1]["position"], 0)

    def forbid_collection(self, record):
        for path, fields in (
            ("/saved", dict(page=1)),
            ("/marks", dict(page=1, query="", exact=False)),
            ("/retain", dict(action="clear")),
            ("/retain", dict(action="keep")),
            ("/review", dict(passage=ISLAND, id="s01")),
            ("/context", dict(direction=1)),
        ):
            self.reject(self.client.post(path, json=binding(record) | fields))

    def test_double_open_and_late_choice(self):
        self.login()
        first = self.catalog("task")
        second = self.catalog("task")
        old_choice = select(first, -1)
        self.reject(self.client.post("/study", json=old_choice))
        self.reject(self.client.post("/study", json=old_choice | binding(second)))

        def submit(index):
            client = self.lab.client("zh")
            client.environ_base.update(self.client.environ_base)
            return client.post("/study", json=select(second, index))

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(submit, [0, -1]))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        book = next(r.json for r in responses if r.status_code == 200)
        self.post("/return", book)
        self.check_dead(book)
        fresh = self.catalog()
        self.reject(self.client.post("/study", json=old_choice | dict(ticket=fresh["ticket"])))

    def test_same_text_three_distinct_places_and_receipts(self):
        self.login()
        original = json.dumps(self.lab.tasks)
        first = self.open_task()
        self.write(first, "select", id="s36")
        self.write(first, "saved")
        menu = self.post("/return", first)
        self.assertEqual(menu["selected"], menu["items"][0]["choice"])
        second = self.open_task(-1, menu)
        self.assertEqual(second["revision"], 0)
        self.write(second, "select", id="s16")
        self.write(second, "mark", word=33)
        self.write(second, "translation")
        self.write(second, "analysis")
        ack = self.post("/check", second, revision=3)
        self.assertEqual(ack["receipt"]["result"]["state"], second["state"])
        menu = self.post("/return", second)
        self.assertEqual(menu["selected"], menu["items"][-1]["choice"])
        self.assertEqual([i["position"] for i in menu["items"]], [36] + 7 * [0] + [16])
        self.assertNotIn("completed", str(menu))
        free = self.study()
        self.assertEqual(free["revision"], 0)
        self.write(free, "select", id="s04")
        self.assertEqual(self.open_task()["state"], first["state"])
        self.assertEqual(self.open_task(-1)["state"], second["state"])
        self.assertEqual(self.study()["state"], free["state"])
        self.assertEqual(json.dumps(self.lab.tasks), original)

    def test_change_elsewhere_rebinds_exact_return_row(self):
        self.login()
        for task in (101, 103):
            for state in ("cancelled", "wrong", "expired"):
                book = self.open_task(-1)
                self.lab.assignment(task, state)
                self.write(book, "select", id="s12")
                result = self.post("/return", book)
                self.assertEqual(len(result["items"]), 8)
                selected = result["items"][7]
                self.assertEqual(selected["choice"], result["selected"])
                self.assertEqual(
                    (selected["round"], selected["position"], selected["repeated"]), (2, 12, True)
                )
                self.assertTrue(result["unavailable"])
                self.lab.assignment(task, "ready")
        book = self.open_task(-1)
        self.lab.withdraw(BELL, True)
        result = self.post("/return", book)
        self.assertNotIn("A Bell in the Fog", str(result))
        self.assertEqual(result["selected"], result["items"][7]["choice"])

    def test_revocation_and_rapid_restoration_retire_old_reader(self):
        self.login()
        for state in ("wrong", "expired", "cancelled"):
            book = self.open_task(-1)
            self.lab.assignment(102, state)
            self.lab.assignment(102, "ready")
            self.check_dead(book)
            self.lab.assignment(102, state)
            items = self.catalog("task")["items"]
            self.assertFalse(any(i["repeated"] for i in items))
            self.assertEqual(len(items), 8)
            self.lab.assignment(102, "ready")
        book = self.open_task()
        self.lab.withdraw(ISLAND, True)
        self.lab.withdraw(ISLAND, False)
        self.check_dead(book)
        book = self.open_task()
        self.lab.permit("a", "zh", "task", ISLAND, False)
        self.lab.permit("a", "zh", "task", ISLAND, True)
        self.check_dead(book)
        self.assertEqual(self.open_task()["revision"], 0)

    def test_missing_corrupt_foreign_and_unavailable(self):
        self.login()
        row = next(r for r in self.lab.tasks if r["id"] == 103)
        saved = row.copy()
        for bad in (
            dict(owner="b"),
            dict(status="done"),
            dict(grading_mode="exam"),
            dict(question_ids='{"version":1,"version":2}'),
            dict(question_ids=self.lab.tasks[0]["question_ids"]),
        ):
            row.update(saved | bad)
            self.lab.refresh()
            menu = self.catalog("task")
            self.assertTrue(menu["unavailable"])
            self.assertNotIn("A Bell in the Fog", str(menu))
            self.assertEqual(len(menu["items"]), 8)
        self.lab.tasks.remove(row)
        self.lab.refresh()
        self.assertNotIn("A Bell in the Fog", str(self.catalog("task")))
        self.lab.grant("a", "zh", "task", ISLAND, task=201)
        self.assertNotIn("Lantern Pier", str(self.catalog("task")))
        self.assertEqual(self.study()["passage"], ISLAND)
        for pid in PASSAGES:
            self.lab.permit("a", "zh", "task", pid, False)
        self.assertEqual(self.catalog("task")["items"], [])

    def test_current_edition_changes_cannot_rewrite_assigned_snapshot(self):
        self.login()
        book = self.open_task(-1)
        self.write(book, "select", id="s11")
        for version in ("translation", "points", "gaps"):
            self.lab.publish(version)
            self.assertEqual(self.post("/check", book)["version"], book["version"])
            free = self.study()
            self.assertNotEqual(free["version"], book["version"])
            self.assertEqual(free["revision"], 0)
            self.write(free, "select", id="s32")
            reopened = self.open_task(-1)
            self.assertEqual(reopened["state"], book["state"])
            self.assertEqual(reopened["sentences"], book["sentences"])
            book = reopened
        self.lab.assignment(102, "wrong")
        self.check_dead(book)
        self.assertFalse(any(r["round"] == 2 for r in self.catalog("task")["items"]))

    def test_session_expiry_exam_switch_and_language(self):
        previous = self.login()
        menu = self.catalog("task")
        en = self.login("a", "en")
        self.reject(en.post("/study", json=select(menu, 0)))
        self.client = previous
        book = self.open_task(0, menu)
        self.login("b")
        self.denied(previous.post("/return", json=binding(book)))
        self.check_dead(book)
        book = self.open_task()
        self.lab.exam("b", True)
        self.denied(self.client.post("/change", json=event(book)))
        self.denied(self.client.get(TASKS))
        self.assertEqual(len(self.ok(en.get(TASKS))["items"]), 9)
        self.lab.expire("en")
        self.denied(en.get(TASKS))

    def test_return_rechecks_ticket_after_waiting_for_positions(self):
        self.login()
        book = self.open_task(-1)
        original = self.lib.progress.positions

        def replace(*args):
            self.lab.assignment(102, "cancelled")
            self.lab.assignment(102, "ready")
            return original(*args)

        with patch.object(self.lib.progress, "positions", side_effect=replace):
            self.reject(self.client.post("/return", json=binding(book)))
        self.check_dead(book)

    def test_access_rechecked_after_read_and_before_commit(self):
        self.login()
        self.choose("keep")
        menu = self.catalog("task")
        slot = self.lib.progress
        original = slot.read

        def wait(*args):
            reply = original(*args)
            self.lab.assignment(102, "expired")
            return reply

        with patch.object(slot, "read", side_effect=wait):
            self.reject(self.client.post("/study", json=select(menu, -1)))
        self.lab.assignment(102, "ready")
        book = self.open_task(-1)
        change = slot.change

        def racing(key, rows, edit, recheck, **kwargs):
            def revoked():
                self.lab.assignment(102, "cancelled")
                self.lab.assignment(102, "ready")
                recheck()

            return change(key, rows, edit, revoked, **kwargs)

        before = old.rows(self.path)
        with patch.object(slot, "change", side_effect=racing):
            self.reject(self.client.post("/change", json=event(book)))
        self.assertEqual(old.rows(self.path), before)
        self.check_dead(book)

    def test_volatile_and_kept_all_assignments_clear_even_after_withdrawal(self):
        self.login()
        book = self.open_task(-1)
        self.write(book, "select", id="s16")
        self.assertFalse(any(old.rows(self.path).values()))
        self.restart()
        self.login()
        self.assertEqual(self.open_task(-1)["revision"], 0)
        for index in range(9):
            book = self.open_task(index)
            self.write(book, "select", id=book["sentences"][-1]["id"])
            self.write(book, "saved")
        self.choose("keep")
        self.assertEqual(len(old.rows(self.path)["reading"]), 9)
        self.restart()
        self.login()
        menu = self.catalog("task")
        self.assertTrue(menu["retained"])
        self.assertTrue(all(i["position"] == i["total"] for i in menu["items"]))
        for index in range(9):
            book = self.open_task(index)
            self.assertTrue(book["state"]["pages"][book["state"]["current"]]["saved"])
        self.lab.assignment(101, "cancelled")
        self.lab.withdraw(BELL, True)
        late = self.open_task(-1)
        before = json.dumps(self.lab.tasks)
        self.choose("clear")
        self.check_dead(late)
        self.assertEqual(json.dumps(self.lab.tasks), before)
        self.assertFalse(any(old.rows(self.path).values()))
        self.restart()
        self.login()
        self.assertTrue(all(not i["position"] for i in self.catalog("task")["items"]))

    def test_four_slots_and_clearing_one(self):
        expected = {}
        for index, slot in enumerate(SLOTS, 1):
            self.login(*slot)
            book = self.open_task()
            self.assertEqual(book["revision"], 0)
            self.write(book, "select", id=f"s{index + 3:02}")
            self.choose("keep")
            expected[slot] = book["state"]
        self.restart()
        self.login()
        self.choose("clear")
        for slot in SLOTS:
            self.login(*slot)
            book = self.open_task()
            if slot == ("a", "zh"):
                self.assertEqual(book["revision"], 0)
            else:
                self.assertEqual(book["state"], expected[slot])

    def test_damaged_sibling_hidden_and_still_clearable(self):
        self.login()
        self.choose("keep")
        book = self.open_task()
        self.write(book, "select", id="s16")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE reading SET current='s01' WHERE scope='task:101'")
        self.reject(self.client.post("/check", json=binding(book)))
        menu = self.catalog("task")
        self.assertTrue(menu["damaged"])
        self.assertEqual(len(menu["items"]), 8)
        self.assertEqual(menu["items"][-1]["round"], 2)
        self.assertEqual(self.open_task(-1, menu)["revision"], 0)
        self.choose("clear")
        self.assertFalse(any(old.rows(self.path).values()))

    def test_d35_device_in_both_directions(self):
        self.login()
        book = self.open_task(-1)
        self.write(book, "select", id="s21")
        self.choose("keep")
        self.tearDown()
        self.lab.close()
        with old.Lab(self.key) as self.lab:
            self.login()
            book = self.study("task")
            self.assertEqual(book["revision"], 0)
            self.write(book, "select", id="s09")
            self.tearDown()
        self.start()
        self.login()
        self.assertEqual(self.open_task()["state"]["current"], "s09")
        self.assertEqual(self.open_task(-1)["state"]["current"], "s21")
