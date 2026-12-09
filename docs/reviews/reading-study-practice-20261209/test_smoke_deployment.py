"""Disposable loopback HTTP and cleanup safety tests; no production access."""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent
ROOT = DIRECTORY.parents[2]
sys.path.insert(0, str(ROOT))

from werkzeug.serving import WSGIRequestHandler, make_server  # noqa: E402


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, DIRECTORY / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool = load("smoke_deployment", "smoke_deployment.py")
harness = load("reading_study_harness", "serve_integration.py")


class QuietHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        pass


class SmokeSafetyTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="rs-smoke-safety-")
        self.directory = Path(self.temporary.name)
        self.database = self.directory / "test.db"
        self.app = harness.create_integration(self.database)
        self.server = make_server("127.0.0.1", 0, self.app, request_handler=QuietHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.backup = self.directory / "before.db"
        with contextlib.closing(sqlite3.connect(self.database)) as source:
            with contextlib.closing(sqlite3.connect(self.backup)) as backup:
                source.backup(backup)
        self.head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
        self.private = self.directory / "private"
        self.before = self.snapshot()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        with self.app.app_context():
            harness.db.session.remove()
            harness.db.engine.dispose()
        self.temporary.cleanup()

    def snapshot(self):
        with contextlib.closing(sqlite3.connect(self.database)) as connection:
            return {
                name: connection.execute(f'SELECT * FROM "{name}" ORDER BY id').fetchall()
                for name in (
                    "user",
                    "student_profile",
                    "teacher_student_link",
                    "reading_passage_analysis",
                    "reading_study_sentence_attempt",
                    "student_saved_expression",
                )
            }

    def command(self, *options, secret=None):
        env = os.environ.copy()
        env["SECRET_KEY"] = secret or self.app.secret_key
        result = subprocess.run(
            [
                sys.executable,
                str(DIRECTORY / "smoke_deployment.py"),
                "--app-dir",
                str(ROOT),
                "--database",
                str(self.database),
                "--backup",
                str(self.backup),
                "--private-dir",
                str(self.private),
                "--expected-head",
                self.head,
                "--base-url",
                f"http://127.0.0.1:{self.server.server_port}",
                *options,
            ],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.stderr, "")
        self.assertNotIn(env["SECRET_KEY"], result.stdout)
        self.assertNotIn("rs_smoke_", result.stdout)
        return result.returncode, json.loads(result.stdout)

    def seed(self):
        self.private.mkdir(mode=0o700)
        journal = {
            "nonce": secrets.token_hex(12),
            "database": str(self.database.resolve()),
            "passage_id": harness.PASSAGE_ID,
            "sentence_ids": ["A-01", "A-02"],
        }
        tool.private_json(self.private / "journal.json", journal)
        tool.create_identities(self.database, journal, self.private)
        return journal

    def test_default_is_readonly_and_successful_apply_cleans_every_synthetic_row(self):
        code, result = self.command()
        self.assertEqual(code, 0)
        self.assertFalse(result["applied"])
        self.assertFalse(self.private.exists())
        self.assertEqual(self.snapshot(), self.before)
        code, result = self.command("--apply")
        self.assertEqual(code, 0, result)
        self.assertTrue(result["ok"])
        self.assertEqual(result["checks"]["latest_score"], 100)
        self.assertTrue(result["checks"]["first_preserved"])
        self.assertEqual(result["checks"]["unbound_status"], 403)
        self.assertEqual(
            result["cleanup"]["deleted"],
            {
                "reading_study_sentence_attempt": 2,
                "teacher_student_link": 1,
                "student_profile": 2,
                "user": 1,
            },
        )
        self.assertEqual(self.snapshot(), self.before)
        self.assertEqual(self.private.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.private / "journal.json").stat().st_mode & 0o777, 0o600)
        code, repeated = self.command("--cleanup-only")
        self.assertEqual(code, 0, repeated)
        self.assertEqual(repeated["remaining"], 0)
        self.assertEqual(self.snapshot(), self.before)

    def test_wrong_signing_key_fails_without_leaving_synthetic_rows(self):
        code, result = self.command("--apply", secret="isolated-wrong-secret")
        self.assertEqual(code, 1)
        self.assertFalse(result["ok"])
        self.assertTrue(result["cleanup"]["ok"])
        self.assertEqual(result["cleanup"]["remaining"], 0)
        self.assertEqual(self.snapshot(), self.before)

    def test_partial_seed_failure_rolls_back_and_leaves_recoverable_initial_journal(self):
        self.private.mkdir(mode=0o700)
        journal = {"nonce": secrets.token_hex(12), "database": str(self.database.resolve())}
        tool.private_json(self.private / "journal.json", journal)
        with contextlib.closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute(
                "CREATE TRIGGER block_smoke_link BEFORE INSERT ON teacher_student_link BEGIN SELECT RAISE(ABORT, 'fixture failure'); END"
            )
        with self.assertRaises(sqlite3.IntegrityError):
            tool.create_identities(self.database, journal, self.private)
        self.assertNotIn("teacher", journal)
        durable = json.loads((self.private / "journal.json").read_text())
        self.assertTrue(tool.cleanup(self.database, durable)["ok"])
        self.assertEqual(self.snapshot(), self.before)

    def test_changed_root_identity_refuses_all_deletes(self):
        journal = self.seed()
        with contextlib.closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute(
                "UPDATE student_profile SET full_name='different fixture identity' WHERE id=?",
                (journal["student"]["id"],),
            )
        before_cleanup = self.snapshot()
        with self.assertRaisesRegex(tool.SmokeError, "cleanup_root_identity_changed"):
            tool.cleanup(self.database, journal)
        self.assertEqual(self.snapshot(), before_cleanup)

    def test_missing_root_with_remaining_owned_rows_refuses_all_deletes(self):
        journal = self.seed()
        with contextlib.closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute(
                "DELETE FROM student_profile WHERE id=?", (journal["unbound"]["id"],)
            )
        before_cleanup = self.snapshot()
        with self.assertRaisesRegex(tool.SmokeError, "cleanup_incomplete_root_identity"):
            tool.cleanup(self.database, journal)
        self.assertEqual(self.snapshot(), before_cleanup)

    def test_unexpected_dependency_refuses_all_deletes(self):
        journal = self.seed()
        with contextlib.closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute(
                "CREATE TABLE dependency_fixture(id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES student_profile(id))"
            )
            connection.execute(
                "INSERT INTO dependency_fixture(student_id) VALUES(?)", (journal["student"]["id"],)
            )
        before_cleanup = self.snapshot()
        with self.assertRaisesRegex(tool.SmokeError, "cleanup_unexpected_dependency"):
            tool.cleanup(self.database, journal)
        self.assertEqual(self.snapshot(), before_cleanup)

    def test_invalid_url_rejected_before_creating_identities(self):
        code, result = self.command("--apply", "--base-url", "https://example.com")
        self.assertEqual(code, 1)
        self.assertEqual(result["error"], "only_explicit_loopback_http_allowed")
        self.assertFalse(self.private.exists())
        self.assertEqual(self.snapshot(), self.before)


if __name__ == "__main__":
    unittest.main()
