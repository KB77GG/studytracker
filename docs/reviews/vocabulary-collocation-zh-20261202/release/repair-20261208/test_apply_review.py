"""Safety checks use a complete 315-row synthetic journal and temporary SQLite."""

import copy
import hashlib
import importlib.util
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).with_name("apply_review.py")
spec = importlib.util.spec_from_file_location("apply_review", SCRIPT)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)
from services.vocabulary_collocation_glosses import record  # noqa: E402


class ApplyReviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.database = self.root / "fixture.sqlite"
        self.rows = []
        for index in range(315):
            before = dict(
                word=f"fixture-{index}",
                accepted_answers=None,
                translation="合成词义",
                core_meaning_zh=None,
                usage_pattern="original phrase",
                usage_pattern_glosses_json=None,
            )
            after = dict(before)
            group = "unchanged_english" if index < 142 else "minimal_english_fix"
            if group == "minimal_english_fix":
                after["usage_pattern"] = "corrected phrase"
            after["usage_pattern_glosses_json"] = record(
                after,
                [{"en": after["usage_pattern"], "zh": "合成释义"}],
                reviewed=True,
                origin="synthetic-test",
            )
            self.rows.append(
                dict(id=index + 1, book_id=1 + index % 3, group=group, before=before, after=after)
            )
        with closing(sqlite3.connect(self.database)) as conn, conn:
            conn.execute(
                "CREATE TABLE dictation_word (id INTEGER PRIMARY KEY, book_id INTEGER, "
                + ", ".join(f"{key} TEXT" for key in review.FIELDS)
                + ", untouched TEXT DEFAULT 'preserve')"
            )
            conn.executemany(
                "INSERT INTO dictation_word (id, book_id, "
                + ", ".join(review.FIELDS)
                + ") VALUES ("
                + ", ".join("?" for _ in range(8))
                + ")",
                [
                    (r["id"], r["book_id"], *(r["before"][k] for k in review.FIELDS))
                    for r in self.rows
                ],
            )

    def snapshots(self):
        with closing(sqlite3.connect(self.database)) as conn, conn:
            return conn.execute("SELECT * FROM dictation_word ORDER BY id").fetchall()

    def alter(self, column, value, id=315):
        with closing(sqlite3.connect(self.database)) as conn, conn:
            conn.execute(f"UPDATE dictation_word SET {column} = ? WHERE id = ?", (value, id))

    def assert_blocked_without_write(self, rows=None):
        before = self.snapshots()
        result = review.transfer(self.database, self.rows if rows is None else rows, apply=True)
        self.assertFalse(result["committed"])
        self.assertEqual(result["counts"]["changed"], 0)
        self.assertEqual(self.snapshots(), before)
        return result

    def test_preview_is_read_only_and_full_apply_is_idempotent(self):
        before = self.snapshots()
        connect = sqlite3.connect
        calls = []

        def capture(filename, **kwargs):
            calls.append(filename)
            return connect(filename, **kwargs)

        with mock.patch.object(review.sqlite3, "connect", side_effect=capture):
            preview = review.transfer(self.database, self.rows)
        self.assertTrue(calls[0].endswith("?mode=ro"))
        self.assertEqual(preview["status"], "ready")
        self.assertEqual(preview["would_change"], 315)
        self.assertEqual(preview["counts"]["changed"], 0)
        self.assertEqual(self.snapshots(), before)
        applied = review.transfer(self.database, self.rows, apply=True)
        self.assertEqual(applied["counts"]["changed"], 315)
        for actual, expected in zip(self.snapshots(), self.rows, strict=True):
            self.assertEqual(actual[2:8], tuple(expected["after"][k] for k in review.FIELDS))
            self.assertEqual(actual[-1], "preserve")
        twice = review.transfer(self.database, self.rows, apply=True)
        self.assertEqual(twice["counts"], dict(changed=0, unchanged=315, conflicts=0, invalid=0))

    def test_same_id_wrong_book_is_not_updated_or_idempotent(self):
        self.alter("book_id", 999)
        self.assertEqual(self.assert_blocked_without_write()["counts"]["conflicts"], 1)
        with closing(sqlite3.connect(self.database)) as conn, conn:
            for key, value in self.rows[-1]["after"].items():
                conn.execute(f"UPDATE dictation_word SET {key}=? WHERE id=315", (value,))
        self.assertEqual(self.assert_blocked_without_write()["counts"]["conflicts"], 1)

    def test_every_snapshot_field_is_compared_exactly(self):
        for key in review.FIELDS:
            with self.subTest(field=key):
                self.alter(key, "third-party change")
                self.assertEqual(self.assert_blocked_without_write()["counts"]["conflicts"], 1)
                self.alter(key, self.rows[-1]["before"][key])
        self.alter("core_meaning_zh", "")  # null and empty are different for CAS
        self.assertEqual(self.assert_blocked_without_write()["counts"]["conflicts"], 1)

    def test_invalid_journals_are_rejected_as_a_whole(self):
        variants = []
        duplicate = copy.deepcopy(self.rows)
        duplicate[-1]["id"] = duplicate[0]["id"]
        variants.append(duplicate)
        variants.extend([{}, [], self.rows[:-1]])
        for location, key, value in [
            ("entry", "id", True),
            ("entry", "book_id", 0),
            ("entry", "group", "other"),
            ("after", "word", "different word"),
            ("after", "translation", "changed meaning"),
            ("after", "accepted_answers", "changed answers"),
            ("after", "core_meaning_zh", "changed core meaning"),
            ("after", "usage_pattern", "wrong for unchanged group"),
            ("after", "usage_pattern_glosses_json", "{}"),
            ("before", "translation", []),
        ]:
            candidate = copy.deepcopy(self.rows)
            target = candidate[0] if location == "entry" else candidate[0][location]
            target[key] = value
            variants.append(candidate)
        missing = copy.deepcopy(self.rows)
        del missing[0]["before"]["accepted_answers"]
        variants.append(missing)
        for index, rows in enumerate(variants):
            with self.subTest(index=index):
                result = self.assert_blocked_without_write(rows)
                self.assertGreater(result["counts"]["invalid"], 0)

    def test_glosses_require_reviewed_hash_matching_strict_display_items(self):
        mutations = [
            ("review_status", "pending"),
            ("source_sha256", "wrong"),
            ("version", True),
            ("items", []),
            ("items", [{"en": "different phrase", "zh": "中文"}]),
            ("items", [{"en": "original phrase", "zh": "English only"}]),
            ("items", [{"en": "original phrase", "zh": "中文\n换行"}]),
            ("items", [{"en": "original phrase", "zh": "中" * 161}]),
        ]
        for key, value in mutations:
            candidate = copy.deepcopy(self.rows)
            data = json.loads(candidate[0]["after"]["usage_pattern_glosses_json"])
            data[key] = value
            candidate[0]["after"]["usage_pattern_glosses_json"] = json.dumps(data)
            with self.subTest(key=key, value=str(value)[:20]):
                self.assertGreater(
                    self.assert_blocked_without_write(candidate)["counts"]["invalid"], 0
                )

    def test_rollback_round_trip_idempotence_and_third_party_conflict(self):
        before = self.snapshots()
        review.transfer(self.database, self.rows, apply=True)
        preview = review.transfer(self.database, self.rows, rollback=True)
        self.assertEqual(preview["would_change"], 315)
        restored = review.transfer(self.database, self.rows, apply=True, rollback=True)
        self.assertEqual(restored["counts"]["changed"], 315)
        self.assertEqual(self.snapshots(), before)
        twice = review.transfer(self.database, self.rows, apply=True, rollback=True)
        self.assertEqual(twice["counts"]["unchanged"], 315)
        review.transfer(self.database, self.rows, apply=True)
        self.alter("translation", "teacher edit after release")
        current = self.snapshots()
        conflict = review.transfer(self.database, self.rows, apply=True, rollback=True)
        self.assertEqual(conflict["counts"]["conflicts"], 1)
        self.assertEqual(conflict["counts"]["changed"], 0)
        self.assertEqual(self.snapshots(), current)

    def test_update_exception_rolls_back_earlier_updates(self):
        with closing(sqlite3.connect(self.database)) as conn, conn:
            conn.execute(
                "CREATE TRIGGER fail_second BEFORE UPDATE ON dictation_word "
                "WHEN NEW.id=2 BEGIN SELECT RAISE(ABORT, 'private content'); END"
            )
        result = self.assert_blocked_without_write()
        self.assertEqual(result["status"], "error")
        self.assertNotIn("private content", json.dumps(result))

    def test_trigger_change_causes_cas_failure_and_full_rollback(self):
        with closing(sqlite3.connect(self.database)) as conn, conn:
            conn.execute(
                "CREATE TRIGGER alter_next AFTER UPDATE ON dictation_word "
                "WHEN NEW.id=1 BEGIN UPDATE dictation_word SET translation='changed' "
                "WHERE id=2; END"
            )
        result = self.assert_blocked_without_write()
        self.assertEqual(result["counts"]["conflicts"], 1)

    def test_trigger_change_to_previous_row_detected_before_commit(self):
        with closing(sqlite3.connect(self.database)) as conn, conn:
            conn.execute(
                "CREATE TRIGGER alter_previous AFTER UPDATE ON dictation_word "
                "WHEN NEW.id=315 BEGIN UPDATE dictation_word SET translation='changed' "
                "WHERE id=1; END"
            )
        result = self.assert_blocked_without_write()
        self.assertEqual(result["counts"]["conflicts"], 1)

    def test_missing_database_is_never_created(self):
        missing = self.root / "never.sqlite"
        for apply in (False, True):
            result = review.transfer(missing, self.rows, apply=apply)
            self.assertEqual(result["status"], "error")
            self.assertFalse(missing.exists())

    def cli(self, raw=None, extra=(), output=None):
        source = self.root / "journal.json"
        source.write_text(json.dumps(self.rows) if raw is None else raw)
        output = output or self.root / "report.json"
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--input",
                str(source),
                "--database",
                str(self.database),
                "--output",
                str(output),
                *extra,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        return result, source, output

    def test_cli_report_hash_and_existing_output_prevent_write(self):
        before = self.snapshots()
        result, source, output = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(output.read_text())
        self.assertEqual(data["journal_sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertEqual(data["would_change"], 315)
        self.assertNotIn("合成", result.stdout)
        old_report = output.read_bytes()
        result, _, _ = self.cli(extra=("--apply",), output=output)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(output.read_bytes(), old_report)
        self.assertEqual(self.snapshots(), before)

    def test_duplicate_json_keys_and_malformed_json_are_rejected(self):
        for index, raw in enumerate(['[{"id":1,"id":2}]', "{", "[NaN]"]):
            result, _, output = self.cli(
                raw, extra=("--apply",), output=self.root / f"bad-{index}.json"
            )
            self.assertEqual(result.returncode, 2)
            self.assertGreater(json.loads(output.read_text())["counts"]["invalid"], 0)

    def test_cli_does_not_import_app_config_models_or_heavy_modules(self):
        code = """
import importlib.abc, importlib.util, sys
class Guard(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, *args):
        if fullname.split('.')[0] in {'app','config','models','torch','whisper','kokoro'}:
            raise RuntimeError('forbidden import')
sys.meta_path.insert(0, Guard())
spec=importlib.util.spec_from_file_location('isolated_review',sys.argv[1])
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
assert not any(k in sys.modules for k in ('app','config','models','torch','whisper','kokoro'))
"""
        result = subprocess.run(
            [sys.executable, "-c", code, str(SCRIPT)], capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
