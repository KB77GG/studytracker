"""Use the same real edit, grant, source and receipt paths as the reading lab."""

import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[i]) for i in (1, 2)]
from reader.test_reader import event
from retain.test_retain import rows
from shelf.test_shelf import binding
from taskdesk.lab import ISLAND
from taskdesk.test_taskdesk import select
from taskresume import service as previous
from taskresume import test_taskresume as old
from taskresume.test_taskresume import pick

from taskcare.lab import Lab
from taskcare.service import create_app


class CareTest(unittest.TestCase):
    base = old.ShortcutTest
    setUp, tearDown, restart = base.setUp, base.tearDown, base.restart
    login, catalog, choose = base.login, base.catalog, base.choose
    post, write, study = base.post, base.write, base.study
    ok, reject, denied = base.ok, base.reject, base.denied
    open_task, example, direct = base.open_task, base.example, base.direct

    def start(self):
        self.lab = self.enterContext(Lab(self.key))
        self.lib = self.lab.library
        self.path = self.lab.paths["a", "zh"]
        self.client = self.lab.client("zh")

    def seed(self, kept=True, lang="zh"):
        self.login(lang=lang)
        if kept:
            self.choose("keep")
        self.write(self.study(), "select", id="s07")
        self.write(self.open_task(), "select", id="s11")
        self.example()
        return self.catalog()

    def test_closed_rehearsal_and_unchanged_legacy(self):
        for app in (
            create_app(),
            create_app(self.lab, "zh"),
            create_app(self.lab, "en", testing=1),
        ):
            self.assertFalse(list(app.url_map.iter_rules()))
        before = previous.create_app(self.lab, "zh", testing=True)
        old_rules = {rule.rule for rule in before.url_map.iter_rules()}
        self.assertEqual(
            {rule.rule for rule in self.client.application.url_map.iter_rules()} - old_rules,
            {"/taskcare.js", "/taskcare.css"},
        )
        self.assertNotIn("record-care", previous.page())
        self.denied(self.client.get("/catalog?scope=free"))
        self.login()
        self.reject(self.client.post("/fault", json={"control": "fault"}))
        for scope in ("free", "task"):
            data = self.catalog(scope)
            self.assertEqual(data["care"], "ok")
            self.assertEqual(self.post("/check", data)["care"], "ok")
        self.assertIsNone(self.catalog()["taskResume"])

    def test_authorized_damage_only_and_no_fallback(self):
        self.seed()
        self.lab.fault("zh", "task")
        home = self.catalog()
        self.assertIsNone(home["taskResume"])
        self.assertEqual(home["care"], "order")
        menu = self.catalog("task")
        self.assertEqual((menu["care"], len(menu["items"])), ("local", 8))
        self.assertEqual(self.open_task(0, menu)["state"]["current"], "s11")
        self.lab.permit("a", "zh", "free", ISLAND, False)
        self.lab.assignment(101, "cancelled")
        for state in ("expired", "wrong", "cancelled"):
            self.lab.assignment(102, state)
            for scope in ("free", "task"):
                data = self.catalog(scope)
                for result in (data, self.post("/check", data)):
                    self.assertEqual(result["care"], "ok")
                    self.assertNotIn("Lantern Pier", str(result))
                    self.assertNotIn("task:102", str(result))
                    self.assertIsNone(result.get("taskResume"))
        self.lab.assignment(102, "ready")
        self.assertEqual(self.catalog()["care"], "order")
        self.lab.fault("zh", "restore")
        self.assertEqual(self.catalog()["taskResume"]["position"], 21)

    def test_free_hidden_damage_is_not_a_warning(self):
        self.seed()
        self.lab.fault("zh", "free")
        data = self.catalog()
        self.assertEqual(data["care"], "local")
        self.assertIsNone(data["resume"])
        self.assertEqual(data["taskResume"]["round"], 2)
        self.assertTrue(data["items"])
        self.lab.permit("a", "zh", "free", ISLAND, False)
        self.assertEqual(self.catalog()["care"], "ok")
        self.lab.fault("zh", "restore")

    def test_unchanged_bytes_repair_and_retired_shortcut(self):
        self.seed()
        before = rows(self.path)
        for kind, expected in (("order", "order"), ("task", "order"), ("busy", "busy")):
            home = self.catalog()
            self.lab.fault("zh", kind)
            damaged = self.path.read_bytes()
            for _ in range(3):
                result = self.post("/check", home)
                self.assertEqual(result, dict(ok=True, taskResume=None, care=expected))
            self.assertEqual(damaged, self.path.read_bytes())
            self.assertEqual(self.catalog()["care"], expected)
            self.lab.fault("zh", "restore")
            self.reject(self.client.post("/study", json=pick(home)))
            self.assertEqual(self.direct()["state"]["current"], "s21")
            self.assertEqual(rows(self.path), before)
        self.restart()
        self.login()
        self.assertEqual(self.catalog()["taskResume"]["round"], 2)

    def test_old_choice_is_dead_after_failed_check_but_not_invalid_session(self):
        self.seed(False)
        for scope in ("free", "task"):
            home = self.catalog(scope)
            study = pick(home) if scope == "free" else select(home, 0)
            self.lab.fault("zh", "read")
            self.denied(self.lab.client("zh").post("/check", json=binding(home)))
            self.lab.fault("zh", "restore")
            self.ok(self.client.post("/study", json=study))
            home = self.catalog(scope)
            study = pick(home) if scope == "free" else select(home, 0)
            self.lab.fault("zh", "read")
            failed = self.client.post("/check", json=binding(home))
            self.assertEqual(failed.status_code, 503)
            self.lab.fault("zh", "restore")
            self.reject(self.client.post("/study", json=study))
            self.assertEqual(self.catalog(scope)["care"], "ok")

    def test_direct_return_even_if_order_cannot_be_proved(self):
        self.seed()
        for kind in ("busy", "order"):
            book = self.direct()
            self.lab.fault("zh", kind)
            result = self.post("/return", book)
            self.assertEqual((result["scope"], result["care"]), ("free", kind))
            self.assertIsNone(result["taskResume"])
            self.assertEqual(result["resume"], ISLAND)
            self.lab.fault("zh", "restore")
            self.assertEqual(self.post("/check", result)["taskResume"]["position"], 21)
        book = self.direct()
        self.lab.fault("zh", "busy")
        self.lab.assignment(102, "cancelled")
        self.reject(self.client.post("/return", json=binding(book)))

    def test_write_failure_is_not_a_receipt_or_an_ambiguous_503(self):
        self.seed()
        book = self.direct()
        change = event(book)
        before = self.path.read_bytes()
        self.lab.fail("zh", True)
        for _ in range(2):
            failed = self.client.post("/change", json=change)
            self.assertEqual(failed.status_code, 503)
            self.assertTrue(failed.json["rolledBack"])
            check = self.post("/check", book, revision=book["revision"])
            self.assertNotIn("receipt", check)
            self.assertEqual(check["currentRevision"], book["revision"])
        self.assertEqual(before, self.path.read_bytes())
        self.lab.fail("zh", False)
        self.lab.fault("zh", "read")
        self.assertNotIn("rolledBack", self.client.post("/change", json=change).json)
        self.lab.fault("zh", "restore")
        saved = self.ok(self.client.post("/change", json=change))
        self.lab.fault("zh", "read")
        query = binding(book) | dict(revision=book["revision"])
        self.assertEqual(self.client.post("/check", json=query).status_code, 503)
        self.lab.fault("zh", "restore")
        for _ in range(2):
            checked = self.ok(self.client.post("/check", json=query))
            self.assertEqual(checked["currentRevision"], book["revision"] + 1)
            self.assertEqual(checked["receipt"]["result"], saved)
        self.reject(self.client.post("/change", json=change))
        self.assertNotIn("receipt", self.post("/check", book))

    def test_stale_receipt_cannot_confirm_a_different_revision(self):
        self.login()
        book = self.open_task()
        change = event(book)
        self.write(book, "saved")
        self.lib.progress.change(
            self.lib.tickets["zh"][1].grant.key, book["sentences"], event(book), lambda: None
        )
        checked = self.post("/check", book, revision=change["revision"])
        self.assertEqual(checked["currentRevision"], 2)
        self.assertNotIn("receipt", checked)

    def test_no_mixed_sessions_or_heartbeat_receipts(self):
        self.seed(False, "en")
        self.lab.fault("en", "task")
        self.assertEqual(self.catalog()["care"], "order")
        self.login("b", "en")
        self.assertEqual(self.catalog()["care"], "ok")
        self.login()
        self.assertEqual(self.catalog()["care"], "ok")
        book = self.open_task()
        self.write(book, "saved")
        self.lab.exam("a", True)
        self.denied(self.client.post("/check", json=binding(book) | dict(revision=0)))

    def test_single_candidate_read_and_cached_history(self):
        self.seed()
        self.write(self.study(), "saved")
        home = self.catalog()
        db = self.lib.history["zh"].disk
        calls = []
        db.set_trace_callback(calls.append)
        with patch.object(self.lib, "_read_task", wraps=self.lib._read_task) as reads:
            data = self.post("/check", home)
            self.assertEqual([call.args[1].task for call in reads.call_args_list], [102])
            self.assertEqual(data["taskResume"], home["taskResume"])
            self.assertLessEqual(len(calls), 8)
        with patch.object(self.lib, "_revision", side_effect=sqlite3.OperationalError):
            book = self.direct()
            self.assertTrue(self.post("/check", book)["ok"])
            result = self.client.post("/check", json=binding(book) | dict(revision=0))
            self.assertEqual(result.status_code, 503)

    def test_failure_between_heartbeat_and_click(self):
        self.seed()
        for kind, status in (("busy", 503), ("read", 503), ("order", 409)):
            choice = pick(self.catalog())
            self.lab.fault("zh", kind)
            failed = self.client.post("/study", json=choice)
            self.assertEqual(failed.status_code, status)
            self.assertIn(failed.json["care"], ("busy", "refresh"))
            self.lab.fault("zh", "restore")
            self.reject(self.client.post("/study", json=choice))
            self.assertEqual(self.direct()["state"]["current"], "s21")
        menu = self.catalog()
        self.lab.assignment(102, "wrong")
        self.reject(self.client.post("/study", json=pick(menu)))
