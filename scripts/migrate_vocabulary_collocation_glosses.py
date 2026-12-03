"""Add the nullable display-only column before starting the new server.

No application imports, no default database, dry-run unless --apply is supplied.
"""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

FIELD = "usage_pattern_glosses_json"


def migrate(database, *, apply=False):
    path = Path(database).resolve(strict=True)
    with (
        closing(
            sqlite3.connect(path.as_uri() + ("?mode=rw" if apply else "?mode=ro"), uri=True)
        ) as conn,
        conn,
    ):
        if apply:
            conn.execute("BEGIN IMMEDIATE")
        columns = {row[1] for row in conn.execute('PRAGMA table_info("dictation_word")')}
        if not columns:
            raise ValueError("dictation_word table is missing")
        missing = FIELD not in columns
        if missing and apply:
            conn.execute(f"ALTER TABLE dictation_word ADD COLUMN {FIELD} TEXT")
    return {"needs_migration": missing, "applied": bool(missing and apply)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(migrate(args.database, apply=args.apply))
