"""Display completed makeups on the teacher's original homework, without moving results."""

from collections import defaultdict
from pathlib import Path

from flask import current_app
from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from api.listening_intensive import load_registered_intensive_exercise
from models import (
    ListeningSegmentResult,
    ListeningTestSubmission,
    PlanItem,
    ReadingTestSubmission,
    StudentProfile,
    Task,
    db,
)
from services.listening_training import selected_segment_count, selected_segment_indices
from services.task_daily_desk import workflow
from services.task_daily_history import ancestors, makeup_links
from services.task_date_gate import beijing_today


def _related_tasks(originals):
    """Include later tasks outside the teacher/date page, limited to the relevant materials."""
    profiles = defaultdict(list)
    names = {t.student_name for t in originals}
    for profile in StudentProfile.query.filter(
        StudentProfile.full_name.in_(names), StudentProfile.is_deleted.is_(False)
    ):
        profiles[profile.full_name].append(profile)
    unique = {name: rows[0] for name, rows in profiles.items() if len(rows) == 1}
    tasks = (
        Task.query.options(joinedload(Task.plan_item).joinedload(PlanItem.plan))
        .filter(
            Task.student_name.in_(unique),
            Task.date >= min(t.date for t in originals),
            Task.status != Task.STATUS_CANCELLED,
            or_(
                Task.listening_exercise_id.in_({t.listening_exercise_id for t in originals}),
                Task.reading_test_id.in_({t.reading_test_id for t in originals}),
                Task.detail.in_(
                    {
                        t.detail
                        for t in originals
                        if not t.listening_exercise_id and not t.reading_test_id
                    }
                ),
            ),
        )
        .all()
    )
    by_id = {}
    for task in tasks:
        if task.plan_item:
            plan = task.plan_item.plan
            if not plan or plan.student_id != unique[task.student_name].id:
                continue
        by_id[task.id] = task
    return by_id, unique


def _practice_labels(tasks):
    """Expose only date and score, never another creator's submission or access token."""
    labels = {}
    for model, field in (
        (ListeningTestSubmission, "listening_exercise_id"),
        (ReadingTestSubmission, "reading_test_id"),
    ):
        ids = [t.id for t in tasks.values() if getattr(t, field)]
        if not ids:
            continue
        rows = db.session.query(
            model.task_id,
            model.student_name,
            model.test_id,
            model.submitted_at,
            model.total_count,
            model.correct_count,
        ).filter(model.task_id.in_(ids), model.total_count > 0, model.completion_rate == 100)
        for row in rows:
            task = tasks[row.task_id]
            if (
                row.student_name != task.student_name
                or row.test_id != getattr(task, field)
                or not row.submitted_at
            ):
                continue
            day = beijing_today(row.submitted_at)
            labels[task.id] = (
                f"已补做 {day.month}月{day.day}日 · {row.correct_count}/{row.total_count}"
            )
    return labels


def _intensive_labels(tasks):
    completed = defaultdict(set)
    rows = db.session.query(
        ListeningSegmentResult.task_id,
        ListeningSegmentResult.student_name,
        ListeningSegmentResult.segment_index,
    ).filter(
        ListeningSegmentResult.task_id.in_(tasks), ListeningSegmentResult.is_completed.is_(True)
    )
    for row in rows:
        if row.student_name == tasks[row.task_id].student_name:
            completed[row.task_id].add(row.segment_index)
    labels = {}
    for tid, indices in completed.items():
        task = tasks[tid]
        if task.completion_rate != 100:
            continue
        expected = selected_segment_indices(task)
        if not expected:
            exercise, _, _ = load_registered_intensive_exercise(
                Path(current_app.static_folder) / "listening", task.listening_exercise_id
            )
            expected = range(selected_segment_count(task, exercise or {}))
        if expected and indices.issuperset(expected):
            labels[tid] = "已补做"
    return labels


def _completed_labels(tasks):
    intensive, practices, labels = {}, {}, {}
    for task in tasks:
        if task.listening_exercise_id and task.listening_resource_type in (None, "", "intensive"):
            intensive[task.id] = task
        elif task.listening_exercise_id or task.reading_test_id:
            practices[task.id] = task
        else:
            labels[task.id] = "已补做"
    if intensive:
        labels.update(_intensive_labels(intensive))
    labels.update(_practice_labels(practices))
    return labels


def makeup_status_labels(tasks):
    originals = [
        t
        for t in tasks
        if t.date
        and t.status in ("pending", "progress", "in_progress")
        and not t.student_submitted
        and not t.submitted_at
    ]
    if not originals:
        return {}
    by_id, profiles = _related_tasks(originals)
    targets = {t.id for t in originals if t.id in by_id}
    if not targets:
        return {}
    graph, overlaps = makeup_links(by_id.values())
    completed = _completed_labels(
        by_id[tid]
        for tid in graph
        if workflow(by_id[tid], profiles[by_id[tid].student_name])[0] == "completed"
    )
    labels = {}
    for tid in sorted(completed):
        chain = ancestors(tid, graph)
        for source in targets.intersection(chain - {tid}):
            labels[source] = completed[tid]
        # An older identical assignment may be listed separately in the publish receipt.
        # It is covered by the same submission, not a second attempt or a second parent.
        for child in chain:
            for other in targets.intersection(overlaps.get(child, ())):
                labels.setdefault(other, "同题已完成")
    return labels
