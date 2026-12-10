"""Explicit repeat eligibility for the daily desk and follow-up table."""

from models import Task, db
from models_task_planner import TaskPlannerEntry, TaskPlannerSeries, TaskPlannerSeriesItem
from services.task_assignment_duplicates import resource_identity_from_task
from services.task_daily_history import ancestors, parent_graph
from services.task_date_gate import beijing_now, task_date_access
from services.task_planner_history import HistoryIndex


class AssignmentConflict(ValueError):
    """A publish rejection with a server-verified next action for the client."""

    def __init__(self, message, prepared, *, can_repeat=False, code="assignment_conflict"):
        super().__init__(message)
        self.prepared = prepared
        self.can_repeat = can_repeat
        self.code = code

    def public(self):
        return {"code": self.code, "can_repeat": self.can_repeat}


def expired_unfinished_makeup_overlaps(
    prepared, profile, source, workflow, *, now=None, excluded_tasks=()
):
    """Return older expired unfinished conflicts covered by this makeup only.

    This is not ancestry or a completion claim. A whole old reading task can
    overlap the source passage without becoming its parent, or losing the
    occupation of its other passages. The caller must keep these IDs separate
    from repeat/ancestor IDs and fingerprint their current state at commit.
    """
    current = beijing_now(now)
    source_access = task_date_access(source, current)
    if (
        source.student_name != profile.full_name
        or source_access.task_date is None
        or source.date != source_access.task_date.isoformat()
        or source_access.cutoff_at is None
        or source_access.cutoff_at > current
        or source_access.can_write
    ):
        return []
    excluded = set(excluded_tasks) | {source.id}
    tasks = Task.query.filter_by(student_name=profile.full_name).order_by(Task.id).all()
    active_series_tasks = {
        task_id
        for (task_id,) in (
            db.session.query(TaskPlannerEntry.published_task_id)
            .join(TaskPlannerSeriesItem, TaskPlannerSeriesItem.entry_id == TaskPlannerEntry.id)
            .join(TaskPlannerSeries, TaskPlannerSeries.id == TaskPlannerSeriesItem.series_id)
            .filter(
                TaskPlannerEntry.published_task_id.in_([task.id for task in tasks]),
                TaskPlannerSeries.status != "cancelled",
            )
            .all()
        )
    }
    index, covered = HistoryIndex(), []
    for task in tasks:
        if (
            task.id in excluded
            or task.cancelled_at
            or task.status == Task.STATUS_CANCELLED
            or task.id in active_series_tasks
            or (task.plan_item and task.plan_item.plan.student_id != profile.id)
        ):
            continue
        access = task_date_access(task, current)
        if (
            access.task_date is None
            or task.date != access.task_date.isoformat()
            or access.task_date > source_access.task_date
            or access.cutoff_at is None
            or access.cutoff_at > current
            or access.can_write
        ):
            continue
        index.records = [
            (
                index._identity(resource_identity_from_task(task)),
                index._task_coverage(task),
                "已经布置过",
            )
        ]
        if index.reason(prepared) and workflow(task, profile)[0] in {
            "pending",
            "in_progress",
            "unsettled",
            "partial",
            "rejected",
        }:
            covered.append(task)
    return covered


def repeat_history(
    prepared, profile, workflow, *, excluded_tasks=(), excluded_entries=(), confirmed=False
):
    """Allow completed history only after confirmation; verified makeup ancestors
    belong to that same completed attempt. Unfinished work not explicitly covered
    by a verified expired makeup and pending planner entries remain occupied.
    Returns the completed source task IDs.
    """
    excluded = set(excluded_tasks)
    original = HistoryIndex(profile, excluded_entries, excluded)
    reason = original.reason(prepared)
    if not reason:
        return []

    tasks = Task.query.filter_by(student_name=profile.full_name).all()
    matching, completed = [], []
    index = HistoryIndex()
    for task in tasks:
        if task.id in excluded or task.cancelled_at or task.status == Task.STATUS_CANCELLED:
            continue
        index.records = [
            (
                index._identity(resource_identity_from_task(task)),
                index._task_coverage(task),
                "已经布置过",
            )
        ]
        if index.reason(prepared):
            state, label = workflow(task, profile)
            matching.append((task, state, label))
            if state == "completed":
                completed.append(task.id)

    graph = parent_graph(profile.full_name, tasks) if completed else {}
    for task_id in completed:
        excluded.update(ancestors(task_id, graph))
    blocked = HistoryIndex(profile, excluded_entries, excluded).reason(prepared)
    if blocked:
        active = [
            (task, state, label) for task, state, label in matching if task.id not in excluded
        ]
        if active:
            _task, state, label = active[0]
            if state == "submitted":
                detail = "这部分已提交，正在等批改；批改完成后才能按复习布置"
            elif state == "unsettled":
                detail = "这部分词汇尚未完成有效结算；未完成任务请使用补做"
            else:
                detail = f"这部分还有{label}的任务；未完成任务请使用补做"
            message = f"已经布置过；{detail}"
        else:
            message = f"{blocked}；请先核对待发安排，不能重复布置"
        raise AssignmentConflict(message, prepared)
    if not confirmed:
        raise AssignmentConflict(
            "已经布置过；这部分历史已完成，可明确确认复习后重新布置",
            prepared,
            can_repeat=True,
            code="repeat_confirmation_required",
        )
    return sorted(completed)
