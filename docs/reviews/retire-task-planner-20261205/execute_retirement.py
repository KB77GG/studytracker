#!/usr/bin/env python3
"""One-off, fail-closed retirement coordinator. Never prints private reports.

Run from /root/apps/studytracker after deploying --expected-head. Without --apply,
only read-only preflight runs. --apply creates a private consistent backup, runs
the deployed CLI report/apply/report, and verifies published work and audit counts.
The caller disables the systemd timer after successful verification.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
from pathlib import Path

APP = Path("/root/apps/studytracker")
BACKUPS = Path("/root/backups/studytracker")
DEFAULT_EXPECTED = {"enabled_students": 8, "series": 3, "entries": 25}
EXPECTED_PUBLISHED = 83
NOTE = "自动布置功能停用"


def quoted(value):
    return '"' + value.replace('"', '""') + '"'


def readonly(path):
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    connection.execute("PRAGMA query_only=ON")
    return connection


def scalar(connection, sql, parameters=()):
    return connection.execute(sql, parameters).fetchone()[0]


def inventory(connection):
    return {
        "enabled_students": scalar(
            connection, "SELECT COUNT(*) FROM task_planner_student WHERE enabled=1"
        ),
        "series": scalar(
            connection, "SELECT COUNT(*) FROM task_planner_series WHERE status!='cancelled'"
        ),
        "entries": scalar(
            connection,
            "SELECT COUNT(*) FROM task_planner_entry WHERE status IN ('draft','ready','blocked','failed')",
        ),
    }


def choose_actor(connection, requested=None):
    admins = connection.execute(
        "SELECT id,username FROM user WHERE role='admin' AND is_active=1 ORDER BY id"
    ).fetchall()
    if requested:
        selected = [row for row in admins if row[1] == requested]
    else:
        selected = [row for row in admins if row[1] == "admin"] or admins
    if len(selected) != 1:
        raise RuntimeError(f"active_admin_selection_ambiguous_count_{len(admins)}")
    return selected[0]


def row_digest(rows):
    digest = hashlib.sha256()
    count = 0
    for row in rows:
        digest.update(
            json.dumps(
                list(row),
                ensure_ascii=False,
                separators=(",", ":"),
                default=lambda value: {"blob_hex": value.hex()},
            ).encode()
        )
        digest.update(b"\n")
        count += 1
    return {"rows": count, "sha256": digest.hexdigest()}


def protected_snapshot(connection):
    """All published entries plus all task/answer/score rows, not a sample."""
    result = {
        "published_entries": row_digest(
            connection.execute(
                "SELECT * FROM task_planner_entry WHERE status='published' ORDER BY id"
            )
        )
    }
    tables = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    for table in tables:
        if table.startswith("task_planner_"):
            continue
        related = table in {
            "task",
            "plan_item",
            "plan_item_session",
            "dictation_record",
            "score_record",
            "plan_evidence",
            "plan_review_log",
            "student_word_mastery",
            "student_vocabulary_mastery",
            "vocabulary_learning_flow",
            "vocabulary_learning_question",
            "vocabulary_review_session",
            "vocabulary_review_item",
            "vocabulary_task_settlement",
            "vocabulary_review_settlement",
            "dictation_task_review",
            "vocabulary_task_review",
        }
        related = related or any(
            part in table
            for part in ("answer", "result", "submission", "attempt", "score", "response")
        )
        if not related:
            continue
        columns = connection.execute(f"PRAGMA table_info({quoted(table)})").fetchall()
        primary = [row[1] for row in sorted(columns, key=lambda row: row[5]) if row[5]]
        order = ",".join(quoted(name) for name in primary) if primary else "rowid"
        result[table] = row_digest(
            connection.execute(f"SELECT * FROM {quoted(table)} ORDER BY {order}")
        )
    return result


def private_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        os.chmod(path, 0o600)
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")


def file_sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_cli(actor, directory, label, apply=False):
    command = [str(APP / ".venv/bin/python"), "scripts/retire_task_planner.py", "--actor", actor]
    if apply:
        command.append("--apply")
    result = subprocess.run(
        command,
        cwd=APP,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    # Exceptions or SQL diagnostics can contain private data, so keep both streams private.
    for suffix, output in (("stdout", result.stdout), ("stderr", result.stderr)):
        path = directory / f"{label}.{suffix}.txt"
        with path.open("x", encoding="utf-8") as stream:
            os.chmod(path, 0o600)
            stream.write(output)
    if result.returncode:
        raise RuntimeError(f"{label}_cli_failed_exit_{result.returncode}")
    payload = json.loads(result.stdout)
    private_json(directory / f"{label}.json", payload)
    return payload


def nonnegative(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("expected counts must be nonnegative")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup-dir", type=Path, required=True)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument(
        "--expected-enabled", type=nonnegative, default=DEFAULT_EXPECTED["enabled_students"]
    )
    parser.add_argument("--expected-series", type=nonnegative, default=DEFAULT_EXPECTED["series"])
    parser.add_argument("--expected-entries", type=nonnegative, default=DEFAULT_EXPECTED["entries"])
    parser.add_argument("--actor", help="Optional explicit existing active administrator username")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    expected = {
        "enabled_students": args.expected_enabled,
        "series": args.expected_series,
        "entries": args.expected_entries,
    }
    if Path.cwd().resolve() != APP or not re.fullmatch(r"[0-9a-f]{40}", args.expected_head):
        raise RuntimeError("wrong_worktree_or_invalid_head")
    directory = args.backup_dir
    if (
        not directory.is_absolute()
        or directory.exists()
        or BACKUPS.resolve() not in directory.resolve().parents
    ):
        raise RuntimeError("backup_directory_must_be_new_and_under_private_backup_root")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=APP, text=True).strip()
    if head != args.expected_head:
        raise RuntimeError("deployed_head_mismatch")
    for command in (["git", "diff", "--quiet"], ["git", "diff", "--cached", "--quiet"]):
        if subprocess.run(command, cwd=APP, check=False).returncode:
            raise RuntimeError("production_tracked_worktree_dirty")
    with readonly(APP / "app.db") as connection:
        connection.execute("BEGIN")
        counts = inventory(connection)
        actor_id, actor = choose_actor(connection, args.actor)
        published = scalar(
            connection, "SELECT COUNT(*) FROM task_planner_entry WHERE status='published'"
        )
        invalid_pending = scalar(
            connection,
            "SELECT COUNT(*) FROM task_planner_entry WHERE status IN ('draft','ready','blocked','failed') AND published_task_id IS NOT NULL",
        )
    if counts != expected or published != EXPECTED_PUBLISHED or invalid_pending:
        print(
            json.dumps(
                {
                    "ok": False,
                    "stage": "preflight",
                    "counts": counts,
                    "published": published,
                    "pending_with_published_task": invalid_pending,
                }
            )
        )
        return 2
    if not args.apply:
        print(
            json.dumps(
                {
                    "ok": True,
                    "applied": False,
                    "head": head,
                    "counts": counts,
                    "published": published,
                    "active_admin_selected": True,
                }
            )
        )
        return 0

    os.umask(0o077)
    directory.mkdir(mode=0o700)
    backup_path = directory / "before.db"
    with readonly(APP / "app.db") as source, sqlite3.connect(backup_path) as backup:
        os.chmod(backup_path, 0o600)
        source.backup(backup)
        if scalar(backup, "PRAGMA quick_check") != "ok":
            raise RuntimeError("backup_integrity_failed")
        before_snapshot = protected_snapshot(backup)
        event_start = scalar(backup, "SELECT COALESCE(MAX(id),0) FROM task_planner_event")
        if (
            inventory(backup) != expected
            or before_snapshot["published_entries"]["rows"] != EXPECTED_PUBLISHED
        ):
            raise RuntimeError("backup_counts_changed_before_apply")
    private_json(directory / "before-protected.json", before_snapshot)
    before = run_cli(actor, directory, "before")
    if before.get("applied") is not False or before.get("counts") != expected:
        raise RuntimeError("dry_run_counts_changed_before_apply")
    applied = run_cli(actor, directory, "apply", apply=True)
    if applied.get("applied") is not True or applied.get("counts") != expected:
        raise RuntimeError("apply_counts_unexpected_review_private_report")
    after = run_cli(actor, directory, "after")
    with readonly(APP / "app.db") as connection:
        connection.execute("BEGIN")
        after_snapshot = protected_snapshot(connection)
        zero = inventory(connection)
        audit_rows = connection.execute(
            "SELECT action,detail FROM task_planner_event WHERE id>? AND actor_id=? ORDER BY id",
            (event_start, actor_id),
        ).fetchall()
    private_json(directory / "after-protected.json", after_snapshot)
    audit = {"disable": 0, "series_cancel": 0, "cancel": 0}
    for action, detail in audit_rows:
        if action in {"disable", "cancel"} and detail == NOTE:
            audit[action] += 1
        elif action == "series_cancel":
            try:
                if json.loads(detail).get("reason") == NOTE:
                    audit[action] += 1
            except (TypeError, ValueError):
                pass
    changed_tables = [
        table
        for table in set(before_snapshot) | set(after_snapshot)
        if before_snapshot.get(table) != after_snapshot.get(table)
    ]
    ok = (
        after.get("applied") is False
        and after.get("counts") == {key: 0 for key in expected}
        and zero == {key: 0 for key in expected}
        and audit
        == {
            "disable": expected["enabled_students"],
            "series_cancel": expected["series"],
            "cancel": expected["entries"],
        }
        and not changed_tables
    )
    summary = {
        "ok": ok,
        "applied": True,
        "head": head,
        "backup_dir": str(directory),
        "backup_sha256": file_sha(backup_path),
        "before": counts,
        "after": zero,
        "published_before": published,
        "published_after": after_snapshot["published_entries"]["rows"],
        "audit": audit,
        "protected_tables": len(before_snapshot),
        "changed_tables": sorted(changed_tables),
        "note": "Any protected-table difference requires private review; concurrent legitimate student writes are possible and this is not attribution of damage.",
    }
    private_json(directory / "summary.json", summary)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if ok else 3


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        # Never print raw database/CLI exceptions, which may carry student values.
        safe = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        print(json.dumps({"ok": False, "error": safe}))
        raise SystemExit(2) from None
