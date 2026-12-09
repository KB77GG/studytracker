#!/usr/bin/env python3
"""Create only the Reading Study 精读记录表 (reading_study_sentence_attempt).

Standard library only, never imports the application. Pass an explicit SQLite
path; --dry-run prints the SQL without opening the database. Existing tables are
never altered (CREATE ... IF NOT EXISTS). The statements must stay identical to
``models.ReadingStudySentenceAttempt`` (tests/test_reading_study_practice.py
checks this).
"""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

STATEMENTS = [
    "CREATE TABLE IF NOT EXISTS reading_study_sentence_attempt (\n"
    "\tid INTEGER NOT NULL, \n"
    "\tstudent_id INTEGER NOT NULL, \n"
    "\tpassage_id VARCHAR(64) NOT NULL, \n"
    "\ttest_id VARCHAR(64) NOT NULL, \n"
    "\tsource_kind VARCHAR(32) NOT NULL, \n"
    "\tsentence_id VARCHAR(16) NOT NULL, \n"
    "\tsentence_index INTEGER NOT NULL, \n"
    "\tstatus VARCHAR(16) NOT NULL, \n"
    "\tskipped_before_submit BOOLEAN NOT NULL, \n"
    "\tattempt_count INTEGER NOT NULL, \n"
    "\tfirst_score INTEGER, \n"
    "\tfirst_result_json TEXT, \n"
    "\tscore INTEGER, \n"
    "\tresult_json TEXT, \n"
    "\tcreated_at DATETIME NOT NULL, \n"
    "\tupdated_at DATETIME NOT NULL, \n"
    "\tPRIMARY KEY (id), \n"
    "\tCONSTRAINT uq_reading_study_attempt_sentence UNIQUE (student_id, passage_id, sentence_id), \n"
    "\tFOREIGN KEY(student_id) REFERENCES student_profile (id)\n"
    ")",
    "CREATE INDEX IF NOT EXISTS ix_reading_study_sentence_attempt_created_at "
    "ON reading_study_sentence_attempt (created_at)",
    "CREATE INDEX IF NOT EXISTS ix_reading_study_sentence_attempt_passage_id "
    "ON reading_study_sentence_attempt (passage_id)",
    "CREATE INDEX IF NOT EXISTS ix_reading_study_sentence_attempt_student_id "
    "ON reading_study_sentence_attempt (student_id)",
    "CREATE INDEX IF NOT EXISTS ix_reading_study_sentence_attempt_updated_at "
    "ON reading_study_sentence_attempt (updated_at)",
]


def create_table(database, dry_run=False):
    if dry_run:
        return list(STATEMENTS)
    path = Path(database).expanduser().resolve()
    if not path.is_file():
        raise ValueError("Database must already exist; refusing to create a wrong-path database")
    with closing(sqlite3.connect(str(path), timeout=5)) as conn, conn:
        for statement in STATEMENTS:
            conn.execute(statement)
    return list(STATEMENTS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    statements = create_table(args.database, args.dry_run)
    if args.dry_run:
        print(";\n\n".join(statements) + ";")
    else:
        print("reading_study_sentence_attempt ready (existing tables unchanged).")


if __name__ == "__main__":
    main()
