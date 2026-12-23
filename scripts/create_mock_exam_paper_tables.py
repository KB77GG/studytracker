#!/usr/bin/env python3
"""Create only the two tables which keep the papers of mock exam sittings. Standard library only.

Run it on the server before the code which needs them: without the tables no new sitting starts.
Use an explicit local SQLite path. --dry-run does not open or create the DB. Existing tables are
never altered, and the script never imports the application. --report only reads: what the kept
papers take and which of them are still needed. Nothing here deletes a paper.
"""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

STATEMENTS = [
    "CREATE TABLE IF NOT EXISTS mock_exam_paper_copy (\n\tversion VARCHAR(64) NOT NULL, \n\tsection VARCHAR(20) NOT NULL, \n\tcontent TEXT NOT NULL, \n\tcreated_at DATETIME NOT NULL, \n\tPRIMARY KEY (version)\n)",
    "CREATE TABLE IF NOT EXISTS mock_exam_binding (\n\tsession_id INTEGER NOT NULL, \n\tsession_key VARCHAR(64) NOT NULL, \n\tlistening_version VARCHAR(64), \n\treading_version VARCHAR(64), \n\twriting_version VARCHAR(64), \n\tmedia_json TEXT, \n\tconfirmed_json TEXT, \n\tbound_at DATETIME NOT NULL, \n\tPRIMARY KEY (session_id)\n)",
]

# A paper is needed while a sitting is under way, waits for marking, or has no published review.
REPORT = """
SELECT c.version, c.section, length(CAST(c.content AS BLOB)), count(b.session_id),
       coalesce(sum(b.session_id IS NOT NULL AND (
           s.id IS NULL OR s.status != 'submitted' OR s.listening_total IS NULL
           OR s.reading_total IS NULL OR r.status IS NULL OR r.status != 'published')), 0)
FROM mock_exam_paper_copy c
LEFT JOIN mock_exam_binding b
    ON c.version IN (b.listening_version, b.reading_version, b.writing_version)
LEFT JOIN mock_exam_session s ON s.id = b.session_id
LEFT JOIN mock_exam_review r ON r.session_id = b.session_id
GROUP BY c.version ORDER BY c.created_at, c.version
"""


def _existing(database):
    path = Path(database).expanduser().resolve()
    if not path.is_file():
        raise ValueError("Database must already exist; refusing to create a wrong-path database")
    return path


def create_tables(database, dry_run=False):
    if not dry_run:
        with closing(sqlite3.connect(str(_existing(database)), timeout=5)) as conn, conn:
            for statement in STATEMENTS:
                conn.execute(statement)
    return list(STATEMENTS)


def report(database):
    """[(version, section, bytes, sittings, sittings which still need it)], read only."""
    uri = _existing(database).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as conn:
        return conn.execute(REPORT).fetchall()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true")
    action.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.report:
        rows = report(args.database)
        for version, section, size, sittings, needed in rows:
            print(f"{version[:12]}  {section:9}  {size:>9} B  sittings {sittings}  needed {needed}")
        print(f"{len(rows)} papers, {sum(row[2] for row in rows)} bytes")
        return
    statements = create_tables(args.database, args.dry_run)
    if args.dry_run:
        print(";\n\n".join(statements) + ";")
    else:
        print("Paper tables ready (existing exam tables unchanged).")


if __name__ == "__main__":
    main()
