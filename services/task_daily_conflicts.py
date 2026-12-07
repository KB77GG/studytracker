"""Explicit repeat eligibility for the daily desk and follow-up table."""

from models import Task
from services.task_assignment_duplicates import resource_identity_from_task
from services.task_daily_history import ancestors, parent_graph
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


def repeat_history(
    prepared, profile, workflow, *, excluded_tasks=(), excluded_entries=(), confirmed=False
):
    """Allow completed history only after confirmation; verified makeup ancestors
    belong to that same completed attempt. Independent unfinished work and pending
    planner entries always remain occupied. Returns the completed source task IDs.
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
