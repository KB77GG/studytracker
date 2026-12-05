"""Read-only aggregate audit for changes since the first inventory."""

import json
import sqlite3

con = sqlite3.connect("file:/root/apps/studytracker/app.db?mode=ro", uri=True)
con.execute("PRAGMA query_only=ON")
con.execute("BEGIN")
result = {}
for table in ("task_planner_entry", "task_planner_series"):
    result[table] = [
        dict(zip(("status", "count", "latest_update"), row, strict=True))
        for row in con.execute(
            f"SELECT status,COUNT(*),MAX(updated_at) FROM {table} GROUP BY status"
        )
    ]
result["events_since_inventory"] = [
    dict(zip(("action", "count", "first_utc", "last_utc"), row, strict=True))
    for row in con.execute(
        "SELECT action,COUNT(*),MIN(created_at),MAX(created_at) FROM task_planner_event WHERE id>2003 GROUP BY action"
    )
]
result["new_event_staff_roles"] = [
    dict(zip(("role", "action", "count"), row, strict=True))
    for row in con.execute(
        "SELECT u.role,e.action,COUNT(*) FROM task_planner_event e LEFT JOIN user u ON u.id=e.actor_id WHERE e.id>2003 GROUP BY u.role,e.action"
    )
]
result["new_event_reason_groups"] = [
    dict(zip(("action", "retirement_note", "manual_handoff_note", "count"), row, strict=True))
    for row in con.execute(
        "SELECT action,detail='自动布置功能停用',detail LIKE '%人工%',COUNT(*) FROM task_planner_event WHERE id>2003 GROUP BY action,detail='自动布置功能停用',detail LIKE '%人工%'"
    )
]
result["events_total"] = con.execute("SELECT COUNT(*) FROM task_planner_event").fetchone()[0]
print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
con.rollback()
con.close()
