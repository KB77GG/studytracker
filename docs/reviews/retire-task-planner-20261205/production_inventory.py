"""Read-only production inventory; prints only aggregate counts, never student data."""

import json
import sqlite3
from datetime import datetime, timezone

connection = sqlite3.connect("file:/root/apps/studytracker/app.db?mode=ro", uri=True)
connection.execute("PRAGMA query_only=ON")
connection.execute("BEGIN")


def scalar(sql):
    return connection.execute(sql).fetchone()[0]


def grouped(table, column):
    return dict(connection.execute(f"SELECT {column}, COUNT(*) FROM {table} GROUP BY {column}"))


result = {
    "checked_at_utc": datetime.now(timezone.utc).isoformat(),  # noqa: UP017 - server Python 3.10
    "read_only": True,
    "enabled_students": scalar("SELECT COUNT(*) FROM task_planner_student WHERE enabled=1"),
    "series_statuses": grouped("task_planner_series", "status"),
    "entry_statuses": grouped("task_planner_entry", "status"),
    "series_to_cancel": scalar(
        "SELECT COUNT(*) FROM task_planner_series WHERE status != 'cancelled'"
    ),
    "entries_to_cancel": scalar(
        "SELECT COUNT(*) FROM task_planner_entry WHERE status IN ('draft','ready','blocked','failed')"
    ),
    "pending_with_published_task": scalar(
        "SELECT COUNT(*) FROM task_planner_entry WHERE status IN ('draft','ready','blocked','failed') AND published_task_id IS NOT NULL"
    ),
    "events_before": scalar("SELECT COUNT(*) FROM task_planner_event"),
}
print(json.dumps(result, indent=2, sort_keys=True))
connection.rollback()
connection.close()
