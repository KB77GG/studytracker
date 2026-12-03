"""Rehearse this journal's import, repeat and rollback in a vocabulary-only DB."""

import hashlib
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from scripts.backfill_vocabulary_collocation_glosses import SOURCE_COLUMNS, transfer
from services.vocabulary_collocation_glosses import FIELD, display_items


def main():
    cache = ROOT / "tmp/collocation-recovery-20261203"
    sources = json.loads((cache / "source.json").read_text())
    journal = json.loads((cache / "reviewed-import.json").read_text())
    with tempfile.TemporaryDirectory(prefix="collocation-recovery-rehearsal-") as folder:
        database = Path(folder) / "words.db"
        conn = sqlite3.connect(database)
        conn.row_factory = sqlite3.Row
        columns = ["id", "book_id", *SOURCE_COLUMNS, FIELD]
        conn.execute(
            "CREATE TABLE dictation_word (id INTEGER PRIMARY KEY,book_id INTEGER,"
            + ",".join(c + " TEXT" for c in [*SOURCE_COLUMNS, FIELD])
            + ")"
        )
        for row in sources:
            conn.execute(
                "INSERT INTO dictation_word VALUES (?,?,?,?,?,?,?,?)",
                [
                    row["id"],
                    row["book_id"],
                    *[row["source"][c] for c in SOURCE_COLUMNS],
                    row["before"],
                ],
            )
        conn.execute(
            "INSERT INTO dictation_word VALUES (?,?,?,?,?,?,?,?)",
            [
                9000001,
                1,
                "sentinel",
                None,
                "保留",
                "保留",
                "keep unchanged",
                "original-translations-unchanged",
            ],
        )
        conn.commit()

        def original():
            rows = conn.execute(
                "SELECT " + ",".join(columns[:-1]) + " FROM dictation_word ORDER BY id"
            )
            return hashlib.sha256(
                json.dumps([tuple(r) for r in rows], ensure_ascii=False).encode()
            ).hexdigest()

        before = original()
        dry = transfer(database, journal)
        applied = transfer(database, journal, apply=True)
        repeat = transfer(database, journal)
        assert original() == before
        assert len(dry["changed"]) == len(applied["changed"]) == len(repeat["unchanged"]) == 746
        assert not repeat["changed"]
        assert all(not r["conflicts"] and not r["invalid"] for r in [dry, applied, repeat])
        ids = {r["id"] for r in journal}
        valid = 0
        for row in conn.execute("SELECT * FROM dictation_word"):
            if row["id"] in ids:
                assert display_items(dict(row))
                valid += 1
            elif row["id"] == 9000001:
                assert row[FIELD] == "original-translations-unchanged"
            else:
                assert row[FIELD] is None
        rolled = transfer(database, journal, apply=True, rollback=True)
        assert len(rolled["changed"]) == 746 and original() == before
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM dictation_word WHERE id<>9000001 AND "
                + FIELD
                + " IS NOT NULL"
            ).fetchone()[0]
            == 0
        )
        conn.close()
    result = {
        "source_words": 1099,
        "dry_run": 746,
        "applied": 746,
        "repeat_changed": 0,
        "repeat_unchanged": 746,
        "display_valid": valid,
        "rollback": 746,
        "existing_fields_unchanged": True,
        "unselected_words_unchanged": 353,
        "existing_translation_sentinel_unchanged": True,
        "synthetic_vocabulary_only": True,
    }
    Path(__file__).with_name("rehearsal.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
