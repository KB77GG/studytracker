"""One authorized migration: private SQLite backup, nullable column, source digest."""

import hashlib
import json
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, "/tmp/studytracker-collocation-20261203/scripts")
from migrate_vocabulary_collocation_glosses import migrate

os.umask(0o077)
database = Path("/root/apps/studytracker/app.db")
directory = Path("/root/backups/collocation-zh-20261203")
directory.mkdir(mode=0o700, exist_ok=True)
backup_path = directory / "pre-migration.db"
if backup_path.exists():
    raise SystemExit("Backup already exists; inspect the recorded migration instead of overwriting")


def word_digest():
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
        columns = [
            r[1]
            for r in conn.execute("PRAGMA table_info(dictation_word)")
            if r[1] != "usage_pattern_glosses_json"
        ]
        digest = hashlib.sha256()
        count = 0
        for row in conn.execute("SELECT " + ",".join(columns) + " FROM dictation_word ORDER BY id"):
            digest.update(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode())
            digest.update(b"\n")
            count += 1
    return {"rows": count, "sha256": digest.hexdigest(), "columns": columns}


before = word_digest()
with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as source:
    with closing(sqlite3.connect(backup_path)) as backup:
        source.backup(backup, pages=500)
        assert backup.execute("PRAGMA quick_check").fetchone()[0] == "ok"
dry_run = migrate(database)
applied = migrate(database, apply=True)
repeat = migrate(database, apply=True)
after = word_digest()
assert before == after, "Preexisting vocabulary fields changed during migration; investigate"
result = {
    "backup": str(backup_path),
    "backup_bytes": backup_path.stat().st_size,
    "backup_quick_check": "ok",
    "dry_run": dry_run,
    "applied": applied,
    "repeat": repeat,
    "preexisting_word_fields": before,
    "source_unchanged": True,
}
(directory / "migration.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(result, ensure_ascii=False, indent=2))
