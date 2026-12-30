"""D5.39. Synthetic data only, including out-of-band edits to the private device."""

import sqlite3
import sys
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[i]) for i in (1, 2)]
from reader.test_reader import event
from resume.progress import fingerprint
from shelf.test_shelf import binding
from taskdesk.test_taskdesk import BELL

from taskresume import order
from taskresume import test_taskresume as old
from taskresume.measure import prepare

FIRST = "(SELECT id FROM reading WHERE scope='task:101')"


class PaceTest(unittest.TestCase):
    base = old.ShortcutTest
    setUp, start, tearDown, restart = base.setUp, base.start, base.tearDown, base.restart
    login, catalog, choose = base.login, base.catalog, base.choose
    post, write, study = base.post, base.write, base.study
    ok, reject, denied = base.ok, base.reject, base.denied
    open_task, example, place, direct = base.open_task, base.example, base.place, base.direct

    def seed(self, keep=True):
        self.login()
        if keep:
            self.choose("keep")
        self.write(self.open_task(), "saved")
        self.example()
        free = self.study()
        self.write(free, "select", id="s07")
        self.write(free, "select", id="s11")
        return self.place(2, 21)

    def external(self, sql):
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(db.execute(sql).rowcount, 1)

    def test_bounded_queries_and_same_result_after_reopen(self):
        for size in (10, 500):
            prepare(self, size)
            db = self.lib.history["zh"].disk
            queries = []
            db.set_trace_callback(queries.append)
            home = self.catalog()
            self.assertLessEqual(len(queries), 12)
            self.assertFalse(db.in_transaction)
            queries.clear()
            self.assertEqual(self.post("/check", home)["taskResume"], home["taskResume"])
            self.assertFalse(any("FROM page ORDER BY" in sql for sql in queries))
            self.assertLessEqual(len(queries), 8)
            self.assertFalse(db.in_transaction)
            self.restart()
            self.login()
            self.place(2, 21)
            self.choose("clear")

    def test_contiguous_free_suffix_isolates_older_damage_in_both_languages(self):
        for lang in ("zh", "en"):
            self.login("a", lang)
            self.choose("keep")
            self.write(self.study(passage=BELL), "saved")
            self.write(self.open_task(), "saved")
            self.example()
            self.write(self.study(), "saved")
            # The tail's reading IDs are out of order, both have annotations.
            self.write(self.study(passage=BELL), "saved")
            with self.lib.progress.connection() as db, db:
                db.execute(f"UPDATE page SET marks=x'ff' WHERE reading_id={FIRST}")
            self.assertEqual(self.direct(self.place(2, 21))["state"]["current"], "s21")
            # Revisiting the same free text leaves a hole. We can no longer
            # prove order without the damaged history.
            self.write(self.study(passage=BELL), "saved")
            self.assertIsNone(self.catalog()["taskResume"])
            self.assertEqual(self.open_task(-1)["state"]["current"], "s21")

    def test_other_connection_commit_rollback_damage_and_repair(self):
        home = self.seed()
        original = old.pick(home)
        damage = f"UPDATE page SET marks=CAST(x'80' AS TEXT) WHERE reading_id={FIRST}"
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(damage)
            self.place(2, 21, home)
            db.rollback()
        self.place(2, 21, home)
        with patch.object(order, "_verified", wraps=order._verified) as verify:
            self.external(damage)
            self.reject(self.client.post("/study", json=original))
            for _ in range(3):
                self.assertIsNone(self.post("/check", home)["taskResume"])
            self.assertEqual(verify.call_count, 1)
            self.external(f"UPDATE page SET marks='[]' WHERE reading_id={FIRST}")
            fresh = self.post("/check", home)["taskResume"]
            self.assertEqual(verify.call_count, 2)
            self.assertNotEqual(fresh["choice"], original["choice"])
            self.reject(self.client.post("/study", json=original))
            self.direct(home | {"taskResume": fresh})

    def test_external_commits_even_if_restored_between_polls_retire_the_choice(self):
        home = self.seed()
        self.external(f"UPDATE page SET saved=0 WHERE reading_id={FIRST}")
        self.external(f"UPDATE page SET saved=1 WHERE reading_id={FIRST}")
        self.reject(self.client.post("/study", json=old.pick(home)))
        refreshed = self.post("/check", home)["taskResume"]
        self.assertNotEqual(refreshed["choice"], home["taskResume"]["choice"])
        self.direct(home | {"taskResume": refreshed})

    def test_external_task_change_during_click_rechecks_both_snapshots(self):
        home = self.seed()
        slot = self.lib.progress
        read = slot.read
        grant, _ = self.lib.roster["a", "zh"][0]

        def switch(*args):
            result = read(*args)
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute(
                    "UPDATE reading SET current='s09',revision=revision+1 WHERE scope='task:101'"
                )
                db.execute(
                    "INSERT OR REPLACE INTO integrity VALUES(?,?)", fingerprint(db, grant.key)
                )
            return result

        with patch.object(slot, "read", side_effect=switch):
            self.reject(self.client.post("/study", json=old.pick(home)))
        new = self.post("/check", home)["taskResume"]
        self.direct(self.place(1, 9, home | {"taskResume": new}))

    def test_disappearing_assignment_including_all_its_children(self):
        home = self.seed()
        with closing(sqlite3.connect(self.path)) as db, db:
            rid = db.execute("SELECT id FROM reading WHERE scope='task:102'").fetchone()[0]
            for name in ("page", "recent", "integrity"):
                db.execute(f"DELETE FROM {name} WHERE reading_id=?", (rid,))
            db.execute("DELETE FROM reading WHERE id=?", (rid,))
        self.reject(self.client.post("/study", json=old.pick(home)))
        self.assertIsNone(self.catalog()["taskResume"])
        self.assertEqual(self.study()["state"]["current"], "s11")

    def test_gap_hides_null_orphan_and_mismatched_children_with_unchanged_counts(self):
        home = self.seed()
        self.external("INSERT INTO page VALUES(NULL,'s01',1,1,0,'[]')")
        self.assertIsNone(self.post("/check", home)["taskResume"])
        self.external("DELETE FROM page WHERE reading_id IS NULL")
        self.place(2, 21)
        self.external(f"UPDATE integrity SET reading_id=999 WHERE reading_id={FIRST}")
        self.assertIsNone(self.catalog()["taskResume"])

    def test_volatile_changes_and_uncommitted_edits_do_not_escape(self):
        home = self.seed(keep=False)
        slot = self.lib.progress
        db = slot.memory.db
        db.execute(f"UPDATE page SET saved=0 WHERE reading_id={FIRST}")
        with self.assertRaises(sqlite3.OperationalError):
            order.latest(slot)
        self.assertTrue(db.in_transaction)
        db.rollback()
        self.place(2, 21)
        with db:
            db.execute(f"UPDATE page SET saved=0 WHERE reading_id={FIRST}")
        self.assertIsNone(self.catalog()["taskResume"])
        with db:
            db.execute(f"UPDATE page SET saved=1 WHERE reading_id={FIRST}")
        self.reject(self.client.post("/study", json=old.pick(home)))
        self.direct(self.place(2, 21))

    def test_volatile_image_swap_must_not_reuse_positive_or_negative_results(self):
        home = self.seed(keep=False)
        db = self.lib.progress.memory.db
        good = db.serialize()
        with closing(sqlite3.connect(":memory:")) as other:
            other.deserialize(good)
            with other:
                other.execute(f"UPDATE page SET saved=0 WHERE reading_id={FIRST}")
            bad = other.serialize()
        original = old.pick(home)
        db.deserialize(bad)
        self.reject(self.client.post("/study", json=original))
        db.deserialize(good)
        self.reject(self.client.post("/study", json=original))
        renewed = self.post("/check", home)["taskResume"]
        self.assertNotEqual(renewed["choice"], original["choice"])
        db.deserialize(bad)
        self.assertIsNone(self.post("/check", home)["taskResume"])
        db.deserialize(good)
        self.direct(self.place(2, 21))

    def assert_edits(self, expected):
        with self.lib.progress.connection() as db:
            actual = db.execute("""
                SELECT coalesce(sum(revision),0),
                       coalesce((SELECT seq FROM sqlite_sequence WHERE name='recent'),0)
                FROM reading
            """).fetchone()
            self.assertEqual(actual, (expected, expected))

    def test_real_revision_totals_across_keep_failure_reopen_and_clear(self):
        home = self.seed(keep=False)
        self.assert_edits(8)
        self.lab.fail("zh", True)
        request = binding(home) | {"action": "keep"}
        self.assertEqual(self.client.post("/retain", json=request).status_code, 503)
        self.assert_edits(8)
        self.lab.fail("zh", False)
        self.choose("keep")
        self.assert_edits(8)
        book = self.direct()
        self.lab.fail("zh", True)
        self.assertEqual(self.client.post("/change", json=event(book)).status_code, 503)
        self.assert_edits(8)
        self.lab.fail("zh", False)
        self.write(book, "saved")
        self.assert_edits(9)
        self.restart()
        self.login()
        self.place(2, 21)
        self.assert_edits(9)
        db = self.lib.history["zh"].disk
        self.choose("clear")
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
        self.assertIsNone(self.catalog()["taskResume"])
        self.assert_edits(0)

    def test_release_on_logout_switch_and_exit(self):
        self.seed()
        for action in (
            lambda: self.client.post("/logout", json={}),
            lambda: self.login("b"),
            self.restart,
        ):
            db = self.lib.history["zh"].disk
            self.assertFalse(db.in_transaction)
            action()
            with self.assertRaises(sqlite3.ProgrammingError):
                db.execute("SELECT 1")
            self.login()
            self.place(2, 21)

    def test_transient_sql_failure_does_not_poison_next_visit(self):
        self.seed()
        self.lib.forget_history("zh")
        with patch.object(order, "_verified", side_effect=sqlite3.OperationalError):
            home = self.catalog()
            self.assertIsNone(home["taskResume"])
            self.assertTrue(home["items"])
        self.place(2, 21)
