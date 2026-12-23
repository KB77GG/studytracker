#!/usr/bin/env python3
"""Create only the tables which replacing a mock paper and voiding a sitting need. Stdlib only.

Two of them link a void sitting to the one which counts: after its paper was replaced, or as a
duplicate. The third one counts how often answers were stored for a sitting. Run it on the server
before MOCK_EXAM_REPLACEMENT_ENABLED is switched on: without the tables no sitting can be replaced
or declared void, and everything else works as before. Use an explicit local SQLite path.
--dry-run does not open or create the DB. Existing tables are never altered, and the script never
imports the application.
"""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

STATEMENTS = [
    "CREATE TABLE IF NOT EXISTS mock_exam_replacement (\n\tid INTEGER NOT NULL, \n\told_session_id INTEGER NOT NULL, \n\tnew_session_id INTEGER NOT NULL, \n\tstudent_profile_id INTEGER NOT NULL, \n\trequest_id VARCHAR(64) NOT NULL, \n\tcreated_by INTEGER, \n\treason VARCHAR(200), \n\tpapers_json TEXT, \n\tcreated_at DATETIME NOT NULL, \n\tsent_at DATETIME NOT NULL, \n\tsent_count INTEGER NOT NULL, \n\treceived_at DATETIME, \n\tPRIMARY KEY (id), \n\tUNIQUE (old_session_id), \n\tUNIQUE (new_session_id), \n\tUNIQUE (request_id)\n)",
    "CREATE INDEX IF NOT EXISTS ix_mock_exam_replacement_student_profile_id ON mock_exam_replacement (student_profile_id)",
    "CREATE TABLE IF NOT EXISTS mock_exam_duplicate (\n\tvoid_session_id INTEGER NOT NULL, \n\tkept_session_id INTEGER NOT NULL, \n\tstudent_profile_id INTEGER NOT NULL, \n\tcreated_by INTEGER, \n\treason VARCHAR(200) NOT NULL, \n\tcreated_at DATETIME NOT NULL, \n\tPRIMARY KEY (void_session_id)\n)",
    "CREATE TABLE IF NOT EXISTS mock_exam_save_count (\n\tsession_id INTEGER NOT NULL, \n\tsaves INTEGER NOT NULL, \n\tlast_at DATETIME NOT NULL, \n\tPRIMARY KEY (session_id)\n)",
]


def create_tables(database, dry_run=False):
    if not dry_run:
        path = Path(database).expanduser().resolve()
        if not path.is_file():
            raise ValueError(
                "Database must already exist; refusing to create a wrong-path database"
            )
        with closing(sqlite3.connect(str(path), timeout=5)) as conn, conn:
            for statement in STATEMENTS:
                conn.execute(statement)
    return list(STATEMENTS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    statements = create_tables(args.database, args.dry_run)
    if args.dry_run:
        print(";\n\n".join(statements) + ";")
    else:
        print("Replacement tables ready (existing exam tables unchanged).")


if __name__ == "__main__":
    main()
