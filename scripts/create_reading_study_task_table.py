#!/usr/bin/env python3
"""Create only the task-specific Reading Study table; standard library only.

Run this additive migration before publishing code; no app or model imports.
"""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

STATEMENTS = [
    "CREATE TABLE IF NOT EXISTS reading_study_task_attempt (\n\tid INTEGER NOT NULL, \n\ttask_id INTEGER NOT NULL, \n\tstudent_id INTEGER NOT NULL, \n\tpassage_id VARCHAR(64) NOT NULL, \n\tsentence_id VARCHAR(16) NOT NULL, \n\tsentence_index INTEGER NOT NULL, \n\tstatus VARCHAR(16) NOT NULL, \n\tskipped_before_submit BOOLEAN NOT NULL, \n\tattempt_count INTEGER NOT NULL, \n\tfirst_score INTEGER, \n\tfirst_result_json TEXT, \n\tscore INTEGER, \n\tresult_json TEXT, \n\tcreated_at DATETIME NOT NULL, \n\tupdated_at DATETIME NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_reading_study_task_sentence UNIQUE (task_id, sentence_id), \n\tFOREIGN KEY(task_id) REFERENCES task (id), \n\tFOREIGN KEY(student_id) REFERENCES student_profile (id)\n)",
    "CREATE INDEX IF NOT EXISTS ix_reading_study_task_attempt_created_at ON reading_study_task_attempt (created_at)",
    "CREATE INDEX IF NOT EXISTS ix_reading_study_task_attempt_passage_id ON reading_study_task_attempt (passage_id)",
    "CREATE INDEX IF NOT EXISTS ix_reading_study_task_attempt_student_id ON reading_study_task_attempt (student_id)",
    "CREATE INDEX IF NOT EXISTS ix_reading_study_task_attempt_task_id ON reading_study_task_attempt (task_id)",
    "CREATE INDEX IF NOT EXISTS ix_reading_study_task_attempt_updated_at ON reading_study_task_attempt (updated_at)",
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
        expected = {
            "id",
            "task_id",
            "student_id",
            "passage_id",
            "sentence_id",
            "sentence_index",
            "status",
            "skipped_before_submit",
            "attempt_count",
            "first_score",
            "first_result_json",
            "score",
            "result_json",
            "created_at",
            "updated_at",
        }
        actual = {row[1] for row in conn.execute("PRAGMA table_info(reading_study_task_attempt)")}
        if actual != expected:
            raise ValueError("Existing Reading Study task table has incompatible columns")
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
        print("reading_study_task_attempt ready (existing data unchanged).")


if __name__ == "__main__":
    main()
