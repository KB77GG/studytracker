"""Read-only comparison with the private backup; emit aggregates, not student rows."""

import hashlib
import json
import sqlite3

backup = "/root/backups/studytracker/retire-task-planner-20261205-367986da/before.db"
con = sqlite3.connect("file:/root/apps/studytracker/app.db?mode=ro", uri=True)
con.execute("PRAGMA query_only=ON")
con.execute("ATTACH DATABASE ? AS before", ("file:" + backup + "?mode=ro",))
con.execute("BEGIN")


def q(name):
    return '"' + name.replace('"', '""') + '"'


def digest(schema, table, condition="1"):
    h = hashlib.sha256()
    count = 0
    for row in con.execute(f"SELECT * FROM {schema}.{q(table)} WHERE {condition} ORDER BY id"):
        h.update(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode())
        h.update(b"\n")
        count += 1
    return {"rows": count, "sha256": h.hexdigest()}


published_ids = 'SELECT published_task_id FROM before.task_planner_entry WHERE status="published"'
published_students = 'SELECT u.id FROM before.user u JOIN before.student_profile s ON s.user_id=u.id WHERE s.id IN (SELECT student_id FROM before.task_planner_entry WHERE status="published")'
protected = {}
tables = [r[0] for r in con.execute("SELECT name FROM main.sqlite_master WHERE type='table'")]
for table in tables:
    cols = {r[1] for r in con.execute(f"PRAGMA main.table_info({q(table)})")}
    if "id" not in cols:
        continue
    condition = None
    if table == "task_planner_entry":
        condition = 'status="published"'
    elif table == "task":
        condition = f"id IN ({published_ids})"
    elif table == "plan_item":
        condition = f"id IN (SELECT plan_item_id FROM before.task WHERE id IN ({published_ids}))"
    elif not table.startswith("task_planner_") and "task_id" in cols:
        condition = f"task_id IN ({published_ids})"
    elif table == "score_record":
        condition = "1"
    elif table == "student_vocabulary_mastery":
        condition = f"student_id IN ({published_students})"
    if condition:
        a, b = digest("before", table, condition), digest("main", table, condition)
        protected[table] = {"before_rows": a["rows"], "after_rows": b["rows"], "equal": a == b}

changes = {}
changed_student_sets = {}
for table in (
    "dictation_record",
    "student_vocabulary_mastery",
    "vocabulary_learning_flow",
    "vocabulary_learning_question",
):
    cols = [r[1] for r in con.execute(f"PRAGMA main.table_info({q(table)})")]
    condition = " OR ".join(f"a.{q(c)} IS NOT b.{q(c)}" for c in cols)
    changed_ids = [
        r[0]
        for r in con.execute(
            f"SELECT a.id FROM main.{q(table)} a JOIN before.{q(table)} b USING(id) WHERE {condition}"
        )
    ]
    added_ids = [
        r[0]
        for r in con.execute(
            f"SELECT id FROM main.{q(table)} EXCEPT SELECT id FROM before.{q(table)}"
        )
    ]
    removed = con.execute(
        f"SELECT COUNT(*) FROM (SELECT id FROM before.{q(table)} EXCEPT SELECT id FROM main.{q(table)})"
    ).fetchone()[0]
    params = changed_ids + added_ids
    marks = ",".join("?" for _ in params) or "NULL"
    students = {
        r[0]
        for r in con.execute(
            f"SELECT DISTINCT student_id FROM main.{q(table)} WHERE id IN ({marks})", params
        )
    }
    changed_student_sets[table] = students
    row = {
        "added": len(added_ids),
        "modified": len(changed_ids),
        "deleted": removed,
        "students": len(students),
    }
    if "task_id" in cols:
        row["changed_rows_linked_to_published_tasks"] = con.execute(
            f"SELECT COUNT(*) FROM main.{q(table)} WHERE id IN ({marks}) AND task_id IN ({published_ids})",
            params,
        ).fetchone()[0]
    if changed_ids:
        marks2 = ",".join("?" for _ in changed_ids)
        row["modified_columns"] = [
            c
            for c in cols
            if con.execute(
                f"SELECT COUNT(*) FROM main.{q(table)} a JOIN before.{q(table)} b USING(id) WHERE a.id IN ({marks2}) AND a.{q(c)} IS NOT b.{q(c)}",
                changed_ids,
            ).fetchone()[0]
        ]
    changes[table] = row
result = {
    "read_only": True,
    "published_related_tables": protected,
    "all_published_related_equal": all(v["equal"] for v in protected.values()),
    "live_vocabulary_changes": changes,
    "mastery_changes_belong_to_recent_answering_students": changed_student_sets[
        "student_vocabulary_mastery"
    ].issubset(changed_student_sets["dictation_record"]),
}
print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
con.rollback()
con.close()
