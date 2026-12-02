"""Verified repeat ancestry; only identical, earlier work for the same student."""

import json
import re
from collections import defaultdict

from models import AuditLogEntry, Task
from models_task_planner import TaskPlannerRecoveryDecision, TaskPlannerSeries
from services.task_assignment_duplicates import resource_identity_from_task


def parent_graph(student_name, tasks=None):
    tasks = tasks if tasks is not None else Task.query.filter_by(student_name=student_name).all()
    by_id = {t.id: t for t in tasks}
    graph = defaultdict(set)
    identities = {}

    def link(child_id, parent_id):
        child, parent = by_id.get(child_id), by_id.get(parent_id)
        if (
            not child
            or not parent
            or child_id <= parent_id
            or not parent.date
            or not child.date
            or parent.date > child.date
        ):
            return
        for task in (child, parent):
            identities.setdefault(task.id, resource_identity_from_task(task))
        if identities[child_id] == identities[parent_id] and (
            identities[child_id]["kind"] != "custom"
            or (child.category, child.detail) == (parent.category, parent.detail)
        ):
            graph[child_id].add(parent_id)

    for task in tasks:
        match = re.fullmatch(
            r"daily:makeup:(\d+):\d{4}-\d{2}-\d{2}", task.assignment_idempotency_key or ""
        )
        if match:
            link(task.id, int(match[1]))
    audits = (
        AuditLogEntry.query.join(Task, Task.id == AuditLogEntry.entity_id)
        .filter(
            Task.student_name == student_name,
            AuditLogEntry.entity_type == "task",
            AuditLogEntry.field == "assignment_repeat",
        )
        .all()
    )
    for audit in audits:
        for parent in (audit.metadata_payload or {}).get("source_task_ids", []):
            if isinstance(parent, int):
                link(audit.entity_id, parent)
    decisions = (
        TaskPlannerRecoveryDecision.query.join(
            TaskPlannerSeries, TaskPlannerSeries.id == TaskPlannerRecoveryDecision.series_id
        )
        .filter(
            TaskPlannerSeries.student_id.in_(
                {t.plan_item.plan.student_id for t in tasks if t.plan_item}
            )
        )
        .all()
    )
    for decision in decisions:
        for mapping in json.loads(decision.result_json).get("task_mappings", []):
            link(mapping.get("makeup_task_id"), mapping.get("source_task_id"))
    return graph


def ancestors(task_id, graph):
    found, frontier = {task_id}, [task_id]
    while frontier:
        for parent in graph.get(frontier.pop(), ()):
            if parent not in found:
                found.add(parent)
                frontier.append(parent)
    return found
