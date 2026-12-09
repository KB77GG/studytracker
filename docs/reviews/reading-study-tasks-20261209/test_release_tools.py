"""Synthetic SQLite safety checks; never opens production or invokes SSH."""

import ast
import hashlib
import importlib.util
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

REVIEW = Path(__file__).resolve().parent
ROOT = REVIEW.parents[2]


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, REVIEW / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


schema = load("standalone_schema_release_test", "deploy_schema.py")
verifier = load("standalone_verify_release_test", "verify_deployment.py")


class SchemaReleaseTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.database = self.root / "app.db"
        self.backups = self.root / "backups"
        self.backups.mkdir()
        self.head = "a" * 40
        self.payload = (ROOT / schema.MIGRATION).read_bytes()
        self.old_umask = os.umask(0o022)
        self.repo_guard = patch.object(schema, "check_repository")
        self.repo_guard.start()
        with closing(sqlite3.connect(self.database)) as connection, connection:
            for name in ("plan_item", "study_plan", "student_profile", "student_saved_expression"):
                connection.execute(f"CREATE TABLE {name}(id INTEGER PRIMARY KEY)")
            connection.execute("CREATE TABLE task(id INTEGER PRIMARY KEY, grading_mode TEXT)")
            connection.execute("CREATE TABLE reading_passage_analysis(id INTEGER PRIMARY KEY, status TEXT)")
            connection.execute("INSERT INTO reading_passage_analysis VALUES (1, 'ready')")
            connection.execute("CREATE TABLE sentinel(value TEXT)")
            connection.execute("INSERT INTO sentinel VALUES ('PRIVATE_SYNTHETIC_VALUE')")
            source = ast.parse((ROOT / "scripts/create_reading_study_attempt_table.py").read_bytes())
            statements = next(ast.literal_eval(node.value) for node in source.body
                              if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "STATEMENTS" for target in node.targets))
            for statement in statements:
                connection.execute(statement)

    def tearDown(self):
        self.repo_guard.stop()
        os.umask(self.old_umask)
        self.temp.cleanup()

    def run_schema(self, **options):
        return schema.deploy(self.root, self.database, self.head, self.payload, backup_root=self.backups, **options)

    def test_default_dry_run_does_not_write_database_or_create_backup(self):
        before = hashlib.sha256(self.database.read_bytes()).hexdigest()
        report = self.run_schema()
        self.assertTrue(report["read_only"])
        self.assertFalse(report["applied"])
        self.assertEqual(before, hashlib.sha256(self.database.read_bytes()).hexdigest())
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_apply_backs_up_before_ddl_preserves_rows_and_repeats_read_only(self):
        report = self.run_schema(apply=True)
        self.assertTrue(report["applied"])
        self.assertTrue(report["repeat_verified"])
        self.assertEqual(report["backup_permissions"], "0o600")
        self.assertEqual(report["archive_permissions"], "0o700")
        self.assertNotIn("PRIVATE_SYNTHETIC_VALUE", json.dumps(report))
        with closing(sqlite3.connect(report["backup"])) as backup:
            self.assertFalse(backup.execute("SELECT 1 FROM sqlite_master WHERE name=?", (schema.TABLE,)).fetchone())
            self.assertEqual(backup.execute("SELECT value FROM sentinel").fetchone(), ("PRIVATE_SYNTHETIC_VALUE",))
        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(connection.execute("SELECT value FROM sentinel").fetchone(), ("PRIVATE_SYNTHETIC_VALUE",))
            self.assertEqual(connection.execute(f"SELECT count(*) FROM {schema.TABLE}").fetchone(), (0,))
        again = self.run_schema(apply=True)
        self.assertTrue(again["read_only"])
        self.assertTrue(again["schema_matches"])
        self.assertEqual(len(list(self.backups.iterdir())), 1)

    def test_wrong_database_and_incompatible_existing_table_fail_before_backup(self):
        with self.assertRaises(schema.ReleaseError):
            schema.deploy(self.root, self.root / "missing.db", self.head, self.payload, apply=True, backup_root=self.backups)
        self.assertFalse((self.root / "missing.db").exists())
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute(f"CREATE TABLE {schema.TABLE}(id INTEGER PRIMARY KEY)")
        with self.assertRaisesRegex(schema.ReleaseError, "incompatible"):
            self.run_schema(apply=True)
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_only_new_table_statements_are_permitted(self):
        self.assertEqual(len(schema.migration_statements(self.payload)), 6)
        for fragment in (b"DROP TABLE task", b"CREATE TABLE IF NOT EXISTS other_table (id INTEGER)"):
            altered = self.payload.replace(b"CREATE INDEX IF NOT EXISTS ix_reading_study_task_attempt_created_at ON reading_study_task_attempt (created_at)", fragment)
            with self.assertRaises(schema.ReleaseError):
                schema.migration_statements(altered)

    def test_schema_verifier_reads_only_and_emits_aggregates(self):
        self.run_schema(apply=True)
        before = hashlib.sha256(self.database.read_bytes()).hexdigest()
        report = verifier.database_checks(str(self.database))
        self.assertTrue(report["read_only"])
        self.assertTrue(report["task_schema_matches"])
        self.assertEqual(report["task_attempt_rows"], 0)
        self.assertEqual(report["standalone_task_count"], 0)
        self.assertNotIn("PRIVATE_SYNTHETIC_VALUE", json.dumps(report))
        self.assertEqual(before, hashlib.sha256(self.database.read_bytes()).hexdigest())

    def test_schema_verifier_rejects_missing_unique_constraint(self):
        statements = schema.migration_statements(self.payload)
        statements[0] = statements[0].replace(
            "\tCONSTRAINT uq_reading_study_task_sentence UNIQUE (task_id, sentence_id), \n", ""
        )
        with closing(sqlite3.connect(self.database)) as connection, connection:
            for statement in statements:
                connection.execute(statement)
        with self.assertRaisesRegex(verifier.base.VerificationError, "schema differs"):
            verifier.database_checks(str(self.database))

    def test_release_tool_modules_do_not_import_application_or_models(self):
        for filename in ("deploy_schema.py", "verify_deployment.py"):
            tree = ast.parse((REVIEW / filename).read_text())
            imports = [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
            imports += [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
            self.assertFalse(any(name and name.split(".")[0] in {"app", "config", "models", "flask", "sqlalchemy"} for name in imports))


if __name__ == "__main__":
    unittest.main()
