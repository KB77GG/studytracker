"""One-time SQLite upgrade for assignments still within their original window."""

from collections import defaultdict
from types import SimpleNamespace

from sqlalchemy import inspect, text

from services.homework_policy import assignment_group
from services.task_date_gate import active_task_grace_date, beijing_now, task_date_cutoff_local


def _snapshot(conn, tables, now):
    first_day = (active_task_grace_date(now) or now.date()).isoformat()
    has_plans = {"plan_item", "study_plan"} <= tables
    items = {}
    if has_plans:
        rows = conn.execute(
            text("""
            SELECT i.id, i.homework_role, p.plan_date, u.role
              FROM plan_item i JOIN study_plan p ON p.id = i.plan_id
              LEFT JOIN user u ON u.id = COALESCE(p.published_by, p.created_by)
             WHERE p.plan_date >= :first AND i.is_deleted = 0 AND p.is_deleted = 0
        """),
            {"first": first_day},
        )
        items = {row.id: row for row in rows}

    by_item = defaultdict(set)
    updates = []
    if "task" in tables:
        # A linked plan's date takes precedence, just as in task_date().
        query = """
            SELECT t.id, t.plan_item_id, t.assignment_idempotency_key, t.date,
                   t.grading_mode, t.note, t.cancelled_at, t.status, t.homework_role, u.role
              FROM task t LEFT JOIN user u ON u.id = t.created_by
        """
        if has_plans:
            query += (
                " WHERE (t.date >= :first OR t.plan_item_id IN ("
                "SELECT i.id FROM plan_item i JOIN study_plan p ON i.plan_id=p.id "
                "WHERE p.plan_date >= :first))"
            )
        else:
            query += " WHERE t.date >= :first"
        for row in conn.execute(text(query), {"first": first_day}):
            item = items.get(row.plan_item_id)
            if row.plan_item_id and has_plans and not item:
                continue
            if row.cancelled_at or row.status == "cancelled":
                if item:
                    by_item[item.id].add(None)
                continue
            cutoff = task_date_cutoff_local(
                SimpleNamespace(date=item.plan_date if item else row.date)
            )
            if not cutoff or cutoff <= now:
                continue
            group = assignment_group(row, row.role)
            if item:
                by_item[item.id].add(group)
            if group and not row.homework_role:
                updates.append({"role": group, "id": row.id})
    if updates:
        conn.execute(text("UPDATE task SET homework_role=:role WHERE id=:id"), updates)

    plans = []
    for item in items.values():
        # Never let the first author of a shared day confer a longer window
        # on another author's task, or infer a teacher for mixed bindings.
        groups = by_item.get(item.id, {assignment_group(None, item.role)})
        if not item.homework_role and len(groups) == 1 and None not in groups:
            plans.append({"role": next(iter(groups)), "id": item.id})
    if plans:
        conn.execute(text("UPDATE plan_item SET homework_role=:role WHERE id=:id"), plans)
    return len(updates), len(plans)


def _missing_columns(conn, targets):
    schema = inspect(conn)
    return [
        name
        for name in sorted(targets)
        if "homework_role" not in {col["name"] for col in schema.get_columns(name)}
    ]


def ensure_homework_schema(engine, now=None):
    """Commit DDL and snapshots together. Subsequent starts never reclassify rows."""
    with engine.begin() as conn:
        tables = set(inspect(conn).get_table_names())
        targets = {"task", "plan_item"} & tables
        if not _missing_columns(conn, targets):
            return 0, 0
        if conn.dialect.name == "sqlite":
            # Recheck under the write lock if two processes started together.
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        missing = _missing_columns(conn, targets)
        for name in missing:
            conn.exec_driver_sql(f"ALTER TABLE {name} ADD COLUMN homework_role VARCHAR(12)")
        if not missing or "user" not in tables:
            return 0, 0
        return _snapshot(conn, tables, beijing_now(now))
