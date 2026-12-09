#!/usr/bin/env python3
"""Inspect, privately back up, and add only the standalone Reading Study table.

Default is read-only inspection. --apply permits an online SQLite backup and
the six reviewed CREATE statements. No app/config/model imports or student data
are emitted. Run locally; the standard-library implementation travels via SSH.
"""

from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

TABLE = "reading_study_task_attempt"
SERVER_ROOT = Path("/root/apps/studytracker")
MIGRATION = "scripts/create_reading_study_task_table.py"


class ReleaseError(RuntimeError):
    """Fixed diagnostics safe for a public release receipt."""


def require(condition, message):
    if not condition:
        raise ReleaseError(message)


def migration_statements(payload):
    matches = [
        node.value for node in ast.parse(payload).body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "STATEMENTS" for target in node.targets)
    ]
    require(len(matches) == 1, "Migration must declare one literal STATEMENTS list")
    statements = ast.literal_eval(matches[0])
    require(isinstance(statements, list) and len(statements) == 6, "Unexpected migration statement count")
    for index, statement in enumerate(statements):
        require(isinstance(statement, str) and ";" not in statement, "Migration contains a compound statement")
        pattern = (
            rf"CREATE TABLE IF NOT EXISTS {TABLE}\s*\([\s\S]*\)"
            if index == 0 else
            rf"CREATE INDEX IF NOT EXISTS ix_{TABLE}_[a-z_]+ ON {TABLE} \([a-z_]+\)"
        )
        require(re.fullmatch(pattern, statement) is not None, "Migration exceeds the permitted new table/index scope")
    return statements


def table_schema(connection):
    indexes = {}
    for row in connection.execute(f"PRAGMA index_list({TABLE})"):
        indexes[row[1]] = {
            "unique": row[2], "origin": row[3], "partial": row[4],
            "columns": [entry[0] for entry in connection.execute(
                "SELECT name FROM pragma_index_info(?) ORDER BY seqno", (row[1],)
            )],
        }
    return {
        "columns": connection.execute(f"PRAGMA table_info({TABLE})").fetchall(),
        "foreign_keys": sorted(connection.execute(f"PRAGMA foreign_key_list({TABLE})").fetchall()),
        "indexes": indexes,
    }


def expected_schema(statements):
    with closing(sqlite3.connect(":memory:")) as connection:
        for statement in statements:
            connection.execute(statement)
        return table_schema(connection)


def check_repository(root, expected_head):
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    require(head == expected_head, "Production HEAD changed; inspect before applying schema")
    dirty = subprocess.check_output(
        ["git", "--no-optional-locks", "status", "--porcelain", "--untracked-files=no"], cwd=root, text=True,
    )
    require(not dirty.strip(), "Production contains tracked changes")


def preflight(root, database, head, expected):
    require(database.is_absolute() and database.is_file(), "Confirmed database must be an existing absolute file")
    require(database.resolve() == root.resolve() / "app.db", "Database is outside the confirmed application path")
    require(sqlite3.sqlite_version_info >= (3, 24), "SQLite is too old for atomic upsert")
    check_repository(root, head)
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=10)) as connection:
        connection.execute("PRAGMA query_only=ON")
        names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        require({"task", "plan_item", "study_plan", "student_profile", "reading_passage_analysis", "reading_study_sentence_attempt"} <= names,
                "Required existing application tables are missing")
        exists = TABLE in names
        if exists:
            require(table_schema(connection) == expected, "Existing task attempt schema is incompatible")
        ready = connection.execute("SELECT count(*) FROM reading_passage_analysis WHERE status='ready'").fetchone()[0]
        require(ready > 0, "No ready Reading Study content in confirmed database")
        rows = connection.execute(f"SELECT count(*) FROM {TABLE}").fetchone()[0] if exists else 0
    return {"table_exists": exists, "attempt_rows": rows, "ready_passages": ready}


def deploy(root, database, head, payload, *, apply=False, backup_root=Path("/root/backups")):
    statements = migration_statements(payload)
    expected = expected_schema(statements)
    before = preflight(root, database, head, expected)
    report = {
        "ok": True, "database": str(database), "production_head_before": head,
        "migration_sha256": hashlib.sha256(payload).hexdigest(), "sqlite_version": sqlite3.sqlite_version,
        "table": TABLE, "preflight": before, "applied": False, "backup": None,
        "application_or_config_imported": False, "student_rows_emitted": 0,
    }
    if not apply or before["table_exists"]:
        report["read_only"] = True
        report["schema_matches"] = before["table_exists"]
        return report

    os.umask(0o077)
    require(backup_root.is_dir(), "Private backup root must already exist")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")  # noqa: UP017 - server Python 3.10
    archive = Path(tempfile.mkdtemp(prefix=f"reading-study-tasks-{stamp}-", dir=backup_root))
    os.chmod(archive, 0o700)
    backup_path = archive / "app.db"
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=10)) as source:
        with closing(sqlite3.connect(backup_path)) as backup:
            source.backup(backup, pages=512, sleep=0.05)
            require(backup.execute("PRAGMA quick_check").fetchone() == ("ok",), "Backup integrity check failed")
    os.chmod(backup_path, 0o600)
    (archive / Path(MIGRATION).name).write_bytes(payload)
    check_repository(root, head)
    with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True, timeout=10)) as connection:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            require(not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (TABLE,)).fetchone(),
                    "Task table appeared during backup; inspect before retrying")
            schema_before = connection.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall()
            for statement in statements:
                connection.execute(statement)
            require(table_schema(connection) == expected, "Created schema differs from reviewed migration")
            unchanged = connection.execute(
                "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE tbl_name != ? ORDER BY type,name", (TABLE,)
            ).fetchall()
            require(unchanged == schema_before, "Migration modified an unrelated schema object")
            for statement in statements:
                connection.execute(statement)
            require(table_schema(connection) == expected, "Migration is not idempotent")
            require(connection.execute(f"SELECT count(*) FROM {TABLE}").fetchone() == (0,), "New task table is not empty")
        require(connection.execute("PRAGMA quick_check").fetchone() == ("ok",), "Production integrity check failed")
    report.update({
        "read_only": False, "applied": True, "schema_matches": True, "repeat_verified": True,
        "backup": str(backup_path), "backup_bytes": backup_path.stat().st_size,
        "backup_permissions": oct(backup_path.stat().st_mode & 0o777), "archive_permissions": oct(archive.stat().st_mode & 0o777),
        "quick_check": "ok", "attempt_rows_after": 0, "schema_objects_unchanged": True,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),  # noqa: UP017
    })
    (archive / "schema-result.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--remote", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--migration-b64", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.expected_head):
        parser.error("--expected-head requires the full confirmed production commit SHA")
    try:
        if args.remote:
            report = deploy(SERVER_ROOT, args.database, args.expected_head,
                            base64.b64decode(args.migration_b64, validate=True), apply=args.apply)
        else:
            payload = (Path(__file__).resolve().parents[3] / MIGRATION).read_bytes()
            remote = ["python3", "-B", "-", "--remote", "--database", str(args.database),
                      "--expected-head", args.expected_head, "--migration-b64", base64.b64encode(payload).decode()]
            if args.apply:
                remote.append("--apply")
            result = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "root@47.110.45.193", shlex.join(remote)],
                                    input=Path(__file__).read_text(), text=True, capture_output=True, timeout=600)
            report = json.loads(result.stdout)
            require(isinstance(report, dict) and (not result.returncode or not report.get("ok")), "SSH returned an inconsistent result")
    except ReleaseError as error:
        report = {"ok": False, "error": str(error)}
    except Exception as error:
        report = {"ok": False, "error": f"Operational schema failure: {type(error).__name__}"}
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered)
    print(rendered, end="")
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
