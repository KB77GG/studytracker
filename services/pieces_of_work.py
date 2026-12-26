"""Homework from a teacher is recorded twice: as a task and as an item of the study plan.

A report lists both, since each has something of its own, but it counts them as one.
"""

from collections import defaultdict
from typing import NamedTuple

from models import PlanItem

REVIEWED = (PlanItem.REVIEW_APPROVED, PlanItem.REVIEW_PARTIAL, PlanItem.REVIEW_REJECTED)


class Work(NamedTuple):
    module: str
    planned_minutes: int
    actual_seconds: int
    finished: bool


def pieces_of_work(items, tasks):
    linked = defaultdict(list)
    for task in tasks:
        linked[task.plan_item_id].append(task)
    work = []
    for item in items:
        same = linked.pop(item.id, [])  # what is left has no item in this report
        work.append(
            Work(
                item.module,
                int(item.planned_minutes or 0),
                max(int(row.actual_seconds or 0) for row in (item, *same)),
                item.review_status in REVIEWED or any(map(_done, same)),
            )
        )
    for task in (task for rest in linked.values() for task in rest):
        module = (task.category or "").strip() or "旧版任务"
        minutes, seconds = int(task.planned_minutes or 0), int(task.actual_seconds or 0)
        work.append(Work(module, minutes, seconds, _done(task)))
    return work


def _done(task):
    return (task.status or "").lower() == "done"
