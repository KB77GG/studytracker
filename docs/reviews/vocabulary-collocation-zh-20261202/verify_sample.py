"""Exercise the checked reserve journal against temporary vocabulary-only rows."""

import json
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from scripts.backfill_vocabulary_collocation_glosses import SOURCE_COLUMNS, transfer
from scripts.migrate_vocabulary_collocation_glosses import migrate

HERE = Path(__file__).resolve().parent
rows = json.loads((HERE / "reserve-reviewed-sample.json").read_text())
expected_ids = [row["id"] for row in rows]
with tempfile.TemporaryDirectory(prefix="collocation-sample-") as directory:
    database = Path(directory) / "sample.db"
    with sqlite3.connect(database) as conn:
        conn.execute(
            "CREATE TABLE dictation_word (id INTEGER PRIMARY KEY, "
            + ", ".join(f"{column} TEXT" for column in SOURCE_COLUMNS)
            + ")"
        )
        for row in rows:
            conn.execute(
                "INSERT INTO dictation_word VALUES (?, ?, ?, ?, ?, ?)",
                (row["id"], *(row["source"][key] for key in SOURCE_COLUMNS)),
            )
        original = conn.execute("SELECT * FROM dictation_word ORDER BY id").fetchall()
    assert migrate(database) == {"needs_migration": True, "applied": False}
    assert migrate(database, apply=True)["applied"]
    assert not migrate(database, apply=True)["applied"]
    result = {
        "dry_run": transfer(database, rows),
        "apply": transfer(database, rows, apply=True),
        "repeat": transfer(database, rows, apply=True),
        "rollback": transfer(database, rows, apply=True, rollback=True),
    }
    for key in ("dry_run", "apply", "rollback"):
        assert result[key]["changed"] == expected_ids
    assert result["repeat"]["unchanged"] == expected_ids
    for report in result.values():
        assert not report["conflicts"] and not report["invalid"]
    with sqlite3.connect(database) as conn:
        after = conn.execute("SELECT * FROM dictation_word ORDER BY id").fetchall()
    assert [row[:-1] for row in after] == original
    assert all(row[-1] is None for row in after)
(HERE / "sample-import-check.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + "\n"
)
print("4 samples: migration / dry-run / import / repeat / rollback passed; source unchanged")
