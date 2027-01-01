"""Student-facing assignment captions. Dates always come from the server gate."""

from datetime import timedelta

from services.task_date_gate import (
    TEACHER_HOMEWORK_DAYS,
    beijing_now,
    task_date_access,
    task_date_cutoff_local,
)


def assignment_group(task, role, *, legacy=True):
    """Keep the two practice groups consistent across clients.

    Admin accounts can publish on behalf of either team. The daily desk
    identifies its new and makeup tasks with server-generated keys. Other
    admin tasks retain the existing practice center's teacher grouping.
    """
    saved = getattr(task, "homework_role", None)
    if saved in ("teacher", "assistant", "self"):
        return saved
    if (
        legacy
        and getattr(task, "grading_mode", None) == "question_type_practice"
        and getattr(task, "note", None) == "学生自主题型专项"
        and not getattr(task, "assignment_idempotency_key", None)
    ):
        return "self"
    if role == "admin":
        key = getattr(task, "assignment_idempotency_key", None) or ""
        return (
            "assistant"
            if key.startswith(("daily:new:", "daily:makeup:", "planner:"))
            else "teacher"
        )
    return role if role in ("teacher", "assistant") else None


def set_review_note(task, note):
    """An older self-selected exercise can lose its only source marker on grading."""
    if task.homework_role != "self" and assignment_group(task, None) == "self":
        task.homework_role = "self"
        if task.plan_item and not task.plan_item.homework_role:
            task.plan_item.homework_role = "self"
    task.note = note


def assignment_note(task):
    """Return plain text suitable for task headers, without staff identities."""
    role = getattr(task, "homework_role", None) or getattr(
        getattr(task, "creator", None), "role", None
    )
    if role == "student":
        return ""
    group = assignment_group(task, role)
    label = {"teacher": "老师布置", "assistant": "助教布置", "self": "自主练习"}.get(group)
    cutoff = task_date_cutoff_local(task)
    deadline = cutoff.strftime("%m月%d日 %H:%M 截止") if cutoff else None
    if deadline and getattr(task, "homework_role", None) == "teacher":
        label = "老师布置 · 7 天有效"
    return " · ".join(part for part in (label, deadline) if part)


def record_assignment(task, item=None):
    """Freeze the source on publication, including the linked plan item."""
    from models import User, db

    user = db.session.get(User, task.created_by) if task.created_by else None
    task.homework_role = assignment_group(task, getattr(user, "role", None), legacy=False)
    if item is not None:
        item.homework_role = task.homework_role


def workspace_fields(task):
    cutoff = task_date_cutoff_local(task)
    return {
        "assignment_note": assignment_note(task),
        "deadline_day": cutoff.strftime("%Y-%m-%d") if cutoff else "",
        "deadline_time": cutoff.strftime("%H:%M") if cutoff else "",
    }


def previous_teacher_days(profile, now):
    """Separate date shortcuts for pending homework, never part of today's totals."""
    from sqlalchemy.orm import joinedload

    from models import PlanItem, Task
    from services.practice_access import owner_filter
    from services.reading_study_task_views import belongs_to_profile

    first = now.date() - timedelta(days=TEACHER_HOMEWORK_DAYS)
    tasks = (
        Task.query.options(joinedload(Task.plan_item).joinedload(PlanItem.plan))
        .filter(
            owner_filter(profile),
            Task.homework_role == "teacher",
            Task.date >= first.isoformat(),
            Task.date < now.date().isoformat(),
            Task.status != Task.STATUS_CANCELLED,
        )
        .order_by(Task.date.asc())
        .all()
    )
    days = {}
    for task in tasks:
        access = task_date_access(task, now)
        if (
            not belongs_to_profile(task, profile)
            or not access.can_write
            or access.workflow_status not in ("pending", "in_progress")
        ):
            continue
        day = days.setdefault(
            task.date,
            {
                "date": task.date,
                "pending_count": 0,
                "deadline": access.cutoff_at.strftime("%m月%d日 %H:%M"),
            },
        )
        day["pending_count"] += 1
    return list(days.values())


def earlier_manual_homework(profile):
    """Keep prior published manual work reachable on the student dashboard.

    Practice resources retain their own submission flow in the practice center.
    """
    from sqlalchemy import or_
    from sqlalchemy.orm import contains_eager, selectinload

    from models import PlanItem, StudyPlan

    now = beijing_now()
    items = (
        PlanItem.query.join(PlanItem.plan)
        .options(contains_eager(PlanItem.plan), selectinload(PlanItem.evidences))
        .filter(
            StudyPlan.student_id == profile.id,
            StudyPlan.status == StudyPlan.STATUS_PUBLISHED,
            StudyPlan.is_deleted.is_(False),
            StudyPlan.plan_date >= now.date() - timedelta(days=TEACHER_HOMEWORK_DAYS),
            StudyPlan.plan_date < now.date(),
            PlanItem.homework_role == "teacher",
            PlanItem.is_deleted.is_(False),
            PlanItem.locked.is_(False),
            or_(
                PlanItem.resource_type.is_(None),
                PlanItem.resource_type.in_(
                    (PlanItem.RESOURCE_FREEFORM, PlanItem.RESOURCE_MATERIAL)
                ),
            ),
        )
        .order_by(StudyPlan.plan_date, PlanItem.order_index)
        .all()
    )
    result = []
    for item in items:
        access = task_date_access(item, now)
        if access.can_write and access.workflow_status in ("pending", "in_progress"):
            result.append(item)
    return result
