#!/usr/bin/env python3
"""GET-only deployment verification for standalone Reading Study tasks.

Uses the already reviewed standard-library runtime/HTTP verifier, with the new
feature manifest, exact task-attempt schema, and anonymous authorization checks.
No app/config/model import, task creation, student impersonation or DB write.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shlex
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path("/root/apps/studytracker") if "--remote" in sys.argv else Path(__file__).resolve().parents[3]
PRIOR = "docs/reviews/reading-study-practice-20261209/verify_deployment.py"
SCHEMA_HELPER = "docs/reviews/reading-study-tasks-20261209/deploy_schema.py"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = load_module("reading_study_prior_deployment_verifier", ROOT / PRIOR)
base.__doc__ = __doc__
schema = load_module("reading_study_task_schema_verifier", ROOT / SCHEMA_HELPER)
ORIGINAL_HTTP = base.http_checks
ORIGINAL_DATABASE = base.database_checks
base.FILES = tuple(sorted(set(base.FILES) | {
    "api/miniprogram.py", "api/students.py", "api/reading_study_assignment.py", "app.py",
    "models_reading_study_tasks.py", "scripts/create_reading_study_task_table.py",
    "services/followup_board.py", "services/followup_catalog.py",
    "services/task_assignment_duplicates.py", "services/task_assignment_history.py",
    "services/task_daily_desk.py", "services/task_daily_resources.py", "services/task_followup_catalog_extra.py",
    "services/web_practice_reporting.py", "services/web_practice_tasks.py",
    "services/reading_study_task_resources.py", "services/reading_study_task_views.py", "services/reading_study_tasks.py",
    "static/css/reading_study_assignment.css", "static/js/reading_study_assignment.js", "static/js/followup_assign.js",
    "templates/tasks.html",
    "miniprogram/pages/parent/task-detail/index.js", "miniprogram/pages/parent/task-detail/index.wxml",
    "miniprogram/pages/parent/task-detail/index.wxss", "miniprogram/pages/student/home/index.js",
    "miniprogram/pages/student/home/index.wxml", "miniprogram/pages/student/task/index.js",
    "miniprogram/pages/student/task/index.wxml", PRIOR, SCHEMA_HELPER,
    "docs/reviews/reading-study-tasks-20261209/verify_deployment.py",
}))


def http_checks(manifest, public_base, test_id, head):
    checks = ORIGINAL_HTTP(manifest, public_base, test_id, head)
    for origin in ("http://127.0.0.1:5002", public_base):
        for path, expected, error in (
            ("/api/reading-study/assignment/catalog", 401, "unauthorized"),
            ("/api/reading-study/review/students/0/tasks/0", 401, "login_required"),
            ("/api/reading-study/attempts?passage_id=release-check&task_id=0", 400, "invalid_task_id"),
            ("/api/reading-study/passage/release-check?task_id=0", 400, "invalid_task_id"),
        ):
            row, body, headers = base.get_http(origin, path)
            base.require(row["status"] == expected, "New task API authorization/status mismatch")
            base.require(json.loads(body).get("error") == error, "New task API did not fail closed")
            base.require("no-store" in headers.get("Cache-Control", ""), "New task API lacks no-store")
            row.update({"error": error, "no_store": True})
            checks.append(row)
    return checks


def database_checks(database):
    result = ORIGINAL_DATABASE(database)
    base.require(database is not None, "Standalone task verification requires the confirmed database")
    path = Path(database)
    statements = schema.migration_statements((ROOT / schema.MIGRATION).read_bytes())
    expected = schema.expected_schema(statements)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)) as connection:
        connection.execute("PRAGMA query_only=ON")
        base.require(schema.table_schema(connection) == expected, "Task attempt schema differs from reviewed migration")
        base.require(not connection.execute(f"PRAGMA foreign_key_check({schema.TABLE})").fetchall(), "Task attempt foreign keys are inconsistent")
        result["task_attempt_rows"] = connection.execute(f"SELECT count(*) FROM {schema.TABLE}").fetchone()[0]
        result["standalone_task_count"] = connection.execute("SELECT count(*) FROM task WHERE grading_mode='reading_study'").fetchone()[0]
        base.require(connection.execute("PRAGMA quick_check").fetchone() == ("ok",), "Database integrity check failed")
    result.update({
        "task_schema_matches": True, "task_foreign_keys_valid": True, "quick_check": "ok",
        "database_mode": oct(path.stat().st_mode & 0o777), "database_owner_uid": path.stat().st_uid,
        "database_owner_gid": path.stat().st_gid, "real_task_write_test": False,
        "miniprogram_source_hashes_are_not_wechat_publication": True,
    })
    return result


def local_check(args):
    base.require(args.database is not None, "Standalone task verification requires --database")
    manifest = {
        name: hashlib.sha256(subprocess.check_output(["git", "show", f"{args.head}:{name}"], cwd=ROOT, timeout=30)).hexdigest()
        for name in base.FILES
    }
    remote = ["python3", "-B", "-", "--remote", "--head", args.head, "--public-base", args.public_base,
              "--test-id", args.test_id, "--manifest-json", json.dumps(manifest, separators=(",", ":"))]
    if args.database:
        remote.extend(("--database", args.database))
    completed = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "root@47.110.45.193", shlex.join(remote)],
        input=Path(__file__).read_text(), capture_output=True, text=True, timeout=420,
    )
    try:
        result = json.loads(completed.stdout)
    except ValueError:
        raise base.VerificationError("SSH verification did not return safe JSON; inspect connection separately") from None
    base.require(isinstance(result, dict), "SSH verification returned invalid JSON")
    base.require(not completed.returncode or not result.get("ok"), "SSH verification returned inconsistent status")
    return result


base.http_checks = http_checks
base.database_checks = database_checks
base.local_check = local_check


if __name__ == "__main__":
    sys.exit(base.main())
