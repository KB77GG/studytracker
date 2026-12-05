"""Synthetic cleanup guard regressions; never connects to production."""

import importlib.util
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location(
    "live_cleanup_tool", Path(__file__).with_name("verify_live_assignments.py")
)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class CleanupSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="smoke-cleanup-")
        self.addCleanup(self.temporary.cleanup)
        self.database = Path(self.temporary.name) / "live.db"
        self.backup = Path(self.temporary.name) / "before.db"
        self.connection = sqlite3.connect(self.database)
        self.addCleanup(self.connection.close)
        # Deliberately omit physical FK declarations, as legacy production can.
        self.connection.executescript("""
            CREATE TABLE user (id INTEGER PRIMARY KEY, username TEXT, role TEXT);
            CREATE TABLE student_profile (
                id INTEGER PRIMARY KEY, user_id INTEGER, full_name TEXT,
                primary_teacher_id INTEGER);
            CREATE TABLE task (id INTEGER PRIMARY KEY, created_by INTEGER, student_name TEXT);
            CREATE TABLE followup_student (
                id INTEGER PRIMARY KEY, student_id INTEGER, updated_by INTEGER);
            CREATE TABLE material_bank (id INTEGER PRIMARY KEY, created_by INTEGER);
            """)
        self.nonce = "a" * 24
        self.names = tool.names(self.nonce)
        self.journal = {
            "nonce": self.nonce,
            "users": {self.names[0]: 1, self.names[1]: 2},
            "profiles": {self.names[1]: 2},
            "task_ids": [1],
        }

    def seed_after_backup(self):
        self.connection.commit()
        with closing(sqlite3.connect(self.backup)) as backup:
            self.connection.backup(backup)
        self.connection.executemany(
            "INSERT INTO user VALUES (?,?,?)",
            [(1, self.names[0], "assistant"), (2, self.names[1], "student")],
        )
        self.connection.execute("INSERT INTO student_profile VALUES (2,2,?,1)", (self.names[1],))
        self.connection.execute("INSERT INTO task VALUES (1,1,?)", (self.names[1],))
        self.connection.execute("INSERT INTO followup_student VALUES (1,2,1)")
        self.connection.commit()

    def contents(self):
        return {
            table: self.connection.execute(f'SELECT * FROM "{table}" ORDER BY id').fetchall()
            for table in ("user", "student_profile", "task", "followup_student", "material_bank")
        }

    def test_old_profile_teacher_fk_collision_deletes_nothing(self):
        self.connection.execute("INSERT INTO student_profile VALUES (99,99,'existing',1)")
        self.seed_after_backup()
        before = self.contents()
        with self.assertRaisesRegex(RuntimeError, "cleanup_expanded_beyond_verified_roots"):
            tool.cleanup(self.database, self.journal, self.backup)
        self.assertEqual(self.contents(), before)

    def test_old_shared_resource_fk_collision_deletes_nothing(self):
        self.connection.execute("INSERT INTO material_bank VALUES (99,1)")
        self.seed_after_backup()
        before = self.contents()
        with self.assertRaisesRegex(RuntimeError, "cleanup_candidate_existed_before_run"):
            tool.cleanup(self.database, self.journal, self.backup)
        self.assertEqual(self.contents(), before)

    def test_declared_fk_cleans_legacy_schema_and_preserves_existing_rows(self):
        self.connection.execute("INSERT INTO user VALUES (99,'existing','student')")
        self.connection.execute("INSERT INTO student_profile VALUES (99,99,'existing',NULL)")
        self.connection.execute("INSERT INTO followup_student VALUES (99,99,NULL)")
        self.seed_after_backup()
        result = tool.cleanup(self.database, self.journal, self.backup)
        self.assertTrue(result["ok"])
        self.assertEqual(result["deleted_by_table"]["followup_student"], 1)
        self.assertEqual(result["remaining_roots"], 0)
        self.assertEqual(self.contents()["followup_student"], [(99, 99, None)])
        self.assertEqual(self.contents()["user"], [(99, "existing", "student")])
        self.assertTrue(tool.cleanup(self.database, self.journal, self.backup)["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
