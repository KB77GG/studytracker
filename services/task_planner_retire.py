"""Retire automatic task planning (user decision, 2026-12-05).

Turns every student's auto-publish switch off and cancels every learning line and
every arrangement not yet published, so nothing is sent later and the daily desk and
the follow-up board stop treating old auto tasks as part of a line. Published tasks,
answers, scores and history are not touched.

Dry run unless apply=True. Applying is one transaction under the assignment writer
lock, with a planner event per change; running it again finds nothing to do.
"""

from __future__ import annotations

import json

from models import db
from models_task_planner import (
    TaskPlannerEntry,
    TaskPlannerEvent,
    TaskPlannerSeries,
    TaskPlannerStudent,
)
from services import task_planner as planner
from services.task_assignment_duplicates import begin_assignment_transaction

PENDING = ("draft", "ready", "blocked", "failed")
NOTE = "自动布置功能停用"


def _targets():
    students = (
        TaskPlannerStudent.query.filter(TaskPlannerStudent.enabled.is_(True))
        .order_by(TaskPlannerStudent.student_id)
        .all()
    )
    lines = (
        TaskPlannerSeries.query.filter(TaskPlannerSeries.status != "cancelled")
        .order_by(TaskPlannerSeries.id)
        .all()
    )
    entries = (
        TaskPlannerEntry.query.filter(TaskPlannerEntry.status.in_(PENDING))
        .order_by(TaskPlannerEntry.id)
        .all()
    )
    return students, lines, entries


def report():
    students, lines, entries = _targets()
    return {
        "enabled_students": [row.student_id for row in students],
        "series": [
            {"id": r.id, "student_id": r.student_id, "name": r.name, "status": r.status}
            for r in lines
        ],
        "entries": [
            {
                "id": r.id,
                "student_id": r.student_id,
                "target_date": r.target_date.isoformat(),
                "title": r.title,
                "status": r.status,
            }
            for r in entries
        ],
    }


def retire(actor_id, apply=False):
    if not apply:
        planner._actor(actor_id)
        return dict(report(), applied=False)
    begin_assignment_transaction()
    try:
        planner._actor(actor_id)
        before = report()
        students, lines, entries = _targets()
        for row in students:
            row.enabled, row.updated_by = False, actor_id
            db.session.add(
                TaskPlannerEvent(
                    student_id=row.student_id, actor_id=actor_id, action="disable", detail=NOTE
                )
            )
        for row in lines:
            detail = json.dumps(
                {
                    "reason": NOTE,
                    "series_id": row.id,
                    "previous_status": row.status,
                    "previous_version": row.version,
                    "status": "cancelled",
                    "version": row.version + 1,
                },
                ensure_ascii=False,
                sort_keys=True,
            )
            db.session.add(
                TaskPlannerEvent(
                    student_id=row.student_id,
                    actor_id=actor_id,
                    action="series_cancel",
                    detail=detail,
                )
            )
            row.status, row.version, row.updated_by = "cancelled", row.version + 1, actor_id
        for row in entries:
            row.status, row.last_error = "cancelled", ""
            row.version, row.updated_by = row.version + 1, actor_id
            planner._event(row, "cancel", actor_id, NOTE)
        db.session.commit()
        return dict(before, applied=True)
    except Exception:
        db.session.rollback()
        raise
