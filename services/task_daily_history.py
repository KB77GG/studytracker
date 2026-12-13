"""Verified repeat ancestry; only identical, earlier work for the same student."""

import json
import re
from collections import defaultdict

from models import AuditLogEntry, Task
from models_task_planner import TaskPlannerRecoveryDecision, TaskPlannerSeries
from services.listening_training import selected_segment_indices
from services.task_assignment_duplicates import resource_identity_from_task


def _legacy_words_makeup(child, parent, verified_pairs, receipts):
    """Recognize the range frozen by a trusted daily-desk legacy-word makeup.

    The old task may have had no end bound, while the copy has an explicit end.
    Never infer that historical end from today's mutable book size. The service
    only copies the source's complete range; require its key, repeat audit,
    publish receipt and matching PlanItem snapshot as evidence of that copy.
    """
    if (
        (child.id, parent.id) not in verified_pairs
        or child.id not in receipts
        or child.assignment_idempotency_key != f"daily:makeup:{parent.id}:{child.date}"
        or parent.date >= child.date
        or not parent.dictation_book_id
        or child.dictation_book_id != parent.dictation_book_id
        or parent.dictation_word_end is not None
        or not child.dictation_word_end
        or (parent.dictation_word_start or 1) != child.dictation_word_start
        or child.dictation_word_end < child.dictation_word_start
        or parent.vocabulary_goal
        or child.vocabulary_goal
        or parent.grading_mode != child.grading_mode
        or (parent.dictation_mode or "audio_to_en") != child.dictation_mode
        or (parent.dictation_order or "sequence") != child.dictation_order
    ):
        return False
    item = child.plan_item
    if (
        not item
        or item.resource_type != "dictation"
        or item.resource_id != f"dictation_book:{parent.dictation_book_id}"
    ):
        return False
    try:
        snapshot = json.loads(item.resource_metadata or "{}")
    except (ValueError, TypeError):
        return False
    fields = (
        "dictation_book_id",
        "dictation_word_start",
        "dictation_word_end",
        "vocabulary_goal",
        "dictation_mode",
        "dictation_order",
        "grading_mode",
    )
    return isinstance(snapshot, dict) and all(
        field in snapshot and snapshot[field] == getattr(child, field) for field in fields
    )


def parent_graph(student_name, tasks=None):
    tasks = tasks if tasks is not None else Task.query.filter_by(student_name=student_name).all()
    return _parent_graph({student_name}, tasks)


def makeup_links(tasks):
    """Batch teacher display links. Expired overlaps never become assignment ancestors."""
    overlaps = defaultdict(set)
    graph = _parent_graph({t.student_name for t in tasks}, tasks, overlaps=overlaps)
    return graph, overlaps


def _same_makeup_scope(child, parent, identity, *, overlap):
    if child.date <= parent.date:
        return False
    if not identity["certain"]:
        return not overlap and (child.category, child.detail) == (parent.category, parent.detail)
    if identity["kind"] == "listening" and identity["base"][0] == "intensive":
        # Sentence zero is significant even when the general picker omits falsy IDs.
        # The daily adapter maps a legacy student-choice task to system mode.
        mode = parent.listening_training_mode
        if not mode and not overlap and child.listening_training_mode == "system":
            mode = "system"
        return child.listening_training_mode == mode and selected_segment_indices(
            child
        ) == selected_segment_indices(parent)
    if identity["kind"] == "dictation":
        return (child.vocabulary_goal, child.dictation_mode) == (
            parent.vocabulary_goal,
            parent.dictation_mode,
        )
    return True


def _parent_graph(names, tasks, *, overlaps=None):
    makeup_only = overlaps is not None
    by_id = {t.id: t for t in tasks}
    graph = defaultdict(set)
    identities = {}
    query = AuditLogEntry.query.filter(
        AuditLogEntry.entity_type == "task",
        AuditLogEntry.field.in_(["assignment_repeat", "daily_desk"]),
    )
    if makeup_only:
        audits = query.filter(AuditLogEntry.entity_id.in_(by_id)).all()
    else:
        audits = (
            query.join(Task, Task.id == AuditLogEntry.entity_id)
            .filter(Task.student_name.in_(names))
            .all()
        )
    receipts = set()
    verified_pairs = set()
    for audit in audits:
        payload = audit.metadata_payload or {}
        if audit.field == "daily_desk" and all(
            re.fullmatch(r"[0-9a-f]{64}", str(payload.get(field) or ""))
            for field in ("fingerprint", "request_hash")
        ):
            receipts.add(audit.entity_id)
        if audit.field == "assignment_repeat" and payload.get("mode") == "daily_makeup":
            verified_pairs.update(
                (audit.entity_id, parent)
                for parent in payload.get("source_task_ids", [])
                if isinstance(parent, int)
            )

    def link(child_id, parent_id, *, overlap=False):
        child, parent = by_id.get(child_id), by_id.get(parent_id)
        if (
            not child
            or not parent
            or child.student_name not in names
            or parent.student_name != child.student_name
            or child_id <= parent_id
            or not parent.date
            or not child.date
            or parent.date > child.date
        ):
            return
        for task in (child, parent):
            if task.id not in identities:
                identities[task.id] = resource_identity_from_task(task)
        if (
            parent.plan_item
            and child.plan_item
            and (parent.plan_item.plan.student_id != child.plan_item.plan.student_id)
        ):
            return
        same = identities[child_id] == identities[parent_id]
        if makeup_only:
            if not same or not _same_makeup_scope(
                child, parent, identities[child_id], overlap=overlap
            ):
                return
            if overlap:
                overlaps[child_id].add(parent_id)
            else:
                graph[child_id].add(parent_id)
            return
        if (same or _legacy_words_makeup(child, parent, verified_pairs, receipts)) and (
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
    for audit in audits:
        if audit.field != "assignment_repeat":
            continue
        if makeup_only and (audit.metadata_payload or {}).get("mode") != "daily_makeup":
            continue
        for parent in (audit.metadata_payload or {}).get("source_task_ids", []):
            if isinstance(parent, int):
                link(audit.entity_id, parent)
    if makeup_only:
        for audit in audits:
            if audit.field != "daily_desk" or audit.entity_id not in receipts:
                continue
            parents = graph.get(audit.entity_id)
            if not parents:
                continue
            source_date = max(by_id[source].date for source in parents)
            for old_id in audit.metadata_payload.get("expired_unfinished_overlap_task_ids") or []:
                old = by_id.get(old_id) if isinstance(old_id, int) else None
                if old and old.date and old.date <= source_date:
                    link(audit.entity_id, old_id, overlap=True)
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
