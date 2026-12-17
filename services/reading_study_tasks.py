"""Identity, frozen content and atomic progress for assigned Reading Study.

A valid capability token resolves the student of its task. An already known
student identity must agree; staff/classroom mode cannot act for the student.
Read operations never create attempts or change task state.
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from types import SimpleNamespace
from urllib.parse import urlsplit

from flask import jsonify, request, session
from flask_login import current_user
from sqlalchemy import case, or_
from sqlalchemy.dialects.sqlite import insert

from api.reading_study_scoring import score_sentence
from models import PlanItem, StudentProfile, StudyPlan, Task, User, db, utcnow_naive
from models_reading_study_tasks import ReadingStudyTaskAttempt as Attempt
from services.homework_policy import assignment_note
from services.practice_access import classroom, legacy_classroom
from services.task_assignment_duplicates import begin_assignment_transaction
from services.task_date_gate import task_date_access


class ReadingStudyTaskError(ValueError):
    def __init__(self, code, message, status=400, *, task=None):
        super().__init__(message)
        self.code, self.message, self.status, self.task = code, message, status, task


def error_response(error):
    db.session.rollback()
    body = {"error": error.code, "message": error.message}
    if error.task is not None:
        body["task"] = error.task
    return jsonify(body), error.status


@dataclass
class TaskContext:
    task: Task
    student: StudentProfile
    snapshot: dict


def requested_task(data=None):
    """Presence is significant: an invalid task id must not fall back to self-study."""
    return (isinstance(data, dict) and "task_id" in data) or "task_id" in request.args


def _request_value(key, data):
    body_value = (data or {}).get(key)
    query_value = request.args.get(key)
    if body_value is not None and query_value is not None and str(body_value) != query_value:
        raise ReadingStudyTaskError("task_context_mismatch", "任务信息不一致，请从任务列表重新进入")
    return body_value if body_value is not None else query_value


def _known_identity_matches(student):
    if getattr(current_user, "is_authenticated", False):
        if (
            current_user.role != User.ROLE_STUDENT
            or not current_user.is_active
            or student.user_id != current_user.id
        ):
            raise ReadingStudyTaskError("task_forbidden", "请使用该任务学生身份进入", 403)
    elif classroom() or legacy_classroom():
        raise ReadingStudyTaskError("task_forbidden", "课堂模式不能代学生完成任务", 403)
    elif session.get("practice_student_name"):
        name = str(session["practice_student_name"]).strip()
        matches = StudentProfile.query.filter_by(full_name=name, is_deleted=False).limit(2).all()
        if len(matches) != 1 or matches[0].id != student.id:
            raise ReadingStudyTaskError("task_forbidden", "当前学生身份与任务不一致", 403)


def load_context(data=None, *, test_id=None, passage_id=None, writing=False, now=None):
    from services.reading_study_task_resources import task_snapshot

    if data is not None and not isinstance(data, dict):
        raise ReadingStudyTaskError("invalid_request", "请求格式无效")
    origin = request.headers.get("Origin")
    if request.method not in {"GET", "HEAD"} and origin and urlsplit(origin).netloc != request.host:
        raise ReadingStudyTaskError("task_forbidden", "请求来源无效", 403)
    raw = _request_value("task_id", data)
    if isinstance(raw, bool) or not str(raw or "").isdigit() or int(raw) <= 0:
        raise ReadingStudyTaskError("invalid_task_id", "任务编号无效")
    task = db.session.get(Task, int(raw))
    if (
        not task
        or task.grading_mode != "reading_study"
        or task.cancelled_at
        or task.status == "cancelled"
    ):
        raise ReadingStudyTaskError("task_not_found", "精读任务不存在或已取消", 404)
    item = task.plan_item
    plan = item.plan if item else None
    student = db.session.get(StudentProfile, plan.student_id) if plan else None
    if (
        not item
        or item.is_deleted
        or not plan
        or plan.is_deleted
        or not student
        or student.is_deleted
        or task.student_name != student.full_name
        or (student.user and (not student.user.is_active or student.user.role != User.ROLE_STUDENT))
        or item.resource_type != "reading_study"
    ):
        raise ReadingStudyTaskError("task_not_found", "精读任务关联无效", 404)
    token = str(_request_value("token", data) or "")
    if (
        not token
        or not task.reading_access_token
        or not item.access_token
        or not all(
            secrets.compare_digest(str(expected).encode(), token.encode())
            for expected in (task.reading_access_token, item.access_token)
        )
    ):
        raise ReadingStudyTaskError("task_forbidden", "任务链接无效，请从任务列表重新进入", 403)
    _known_identity_matches(student)
    try:
        snapshot = task_snapshot(task)
    except ValueError as exc:
        raise ReadingStudyTaskError("task_content_invalid", "精读任务内容不可用", 409) from exc
    if item.resource_id != snapshot["passage_id"] or task.date != plan.plan_date.isoformat():
        raise ReadingStudyTaskError("task_content_invalid", "任务日期或文章关联不一致", 409)
    if test_id is not None and test_id != snapshot["test_id"]:
        raise ReadingStudyTaskError("task_content_mismatch", "这篇文章不属于当前任务", 403)
    if passage_id is not None and passage_id != snapshot["passage_id"]:
        raise ReadingStudyTaskError("task_content_mismatch", "这篇文章不属于当前任务", 403)
    if plan.status != StudyPlan.STATUS_PUBLISHED or item.locked:
        raise ReadingStudyTaskError("task_unavailable", "任务尚未发布或已锁定", 409)
    context = TaskContext(task, student, snapshot)
    progress = summary(context, now=now) if writing else None
    if writing and not progress["can_write"]:
        raise ReadingStudyTaskError(
            "task_read_only",
            "该任务尚未开放、已完成或已截止，只能查看",
            409,
            task=progress,
        )
    return context


def attempts(context):
    return (
        Attempt.query.filter_by(task_id=context.task.id, student_id=context.student.id)
        .order_by(Attempt.sentence_index)
        .all()
    )


def _completion(context, rows=None):
    rows = attempts(context) if rows is None else rows
    expected = set(context.snapshot["sentence_ids"])
    relevant = [r for r in rows if r.sentence_id in expected]
    submitted = sum(r.attempt_count > 0 for r in relevant)
    return {
        "total_count": len(expected),
        "submitted_count": submitted,
        "skipped_count": sum(r.attempt_count == 0 for r in relevant),
        "completion_rate": round(submitted / len(expected) * 100, 1) if expected else 0,
        "completed": submitted == len(expected) and bool(expected),
    }


def task_completion(task, profile=None):
    """Read only task-scoped completion, rejecting inconsistent ownership/content."""
    from services.reading_study_task_resources import task_snapshot

    item = task.plan_item if task else None
    plan = item.plan if item else None
    student = db.session.get(StudentProfile, plan.student_id) if plan else None
    if (
        not task
        or task.grading_mode != "reading_study"
        or task.cancelled_at
        or task.status == "cancelled"
        or not item
        or item.is_deleted
        or not plan
        or plan.is_deleted
        or not student
        or student.is_deleted
        or task.student_name != student.full_name
        or item.resource_type != "reading_study"
        or (profile is not None and profile.id != student.id)
    ):
        raise ValueError("Reading Study task ownership is invalid")
    snapshot = task_snapshot(task)
    if item.resource_id != snapshot["passage_id"] or task.date != plan.plan_date.isoformat():
        raise ValueError("Reading Study task assignment is inconsistent")
    return _completion(TaskContext(task, student, snapshot))


def summary(context, *, rows=None, now=None):
    progress = _completion(context, rows)
    status = (
        "done"
        if progress["completed"]
        else ("progress" if progress["submitted_count"] or progress["skipped_count"] else "pending")
    )
    # The independent record is authoritative even if a legacy manual route
    # previously wrote a generic status. GET stays strictly read-only.
    projected = SimpleNamespace(
        date=context.task.date, status=status, homework_role=getattr(context.task, "homework_role", None),
        plan_item=getattr(context.task, "plan_item", None),
    )
    access = task_date_access(projected, now)
    return {
        "id": context.task.id,
        "title": context.task.detail,
        "assignment_note": assignment_note(context.task),
        "date": context.task.date,
        "passage_id": context.snapshot["passage_id"],
        **progress,
        "can_write": access.can_write,
        "cutoff_at": access.cutoff_at.isoformat() if access.cutoff_at else None,
        "status": status,
        "status_label": access.workflow_label,
    }


def page_context(context):
    snapshot = context.snapshot
    return {
        "test_id": snapshot["test_id"],
        "source_kind": snapshot["source_kind"],
        "practice_url": "/practice?mode=tasks",
        "passages": [
            {
                "passage_id": snapshot["passage_id"],
                "title": snapshot["passage_title"],
                "difficulty": snapshot["payload"].get("difficulty"),
                "sentence_count": len(snapshot["sentence_ids"]),
            }
        ],
        "task": summary(context),
        "task_token": context.task.reading_access_token,
    }


def review_context(task_id, student):
    """Staff caller must check its student binding before calling this helper."""
    from services.reading_study_task_resources import task_snapshot

    task = db.session.get(Task, task_id)
    item = task.plan_item if task else None
    if (
        not task
        or task.grading_mode != "reading_study"
        or task.cancelled_at
        or task.status == "cancelled"
        or not item
        or item.is_deleted
        or item.resource_type != "reading_study"
        or not item.plan
        or item.plan.is_deleted
        or item.plan.student_id != student.id
        or task.student_name != student.full_name
    ):
        raise ReadingStudyTaskError("task_not_found", "精读任务不存在", 404)
    try:
        snapshot = task_snapshot(task)
    except ValueError as exc:
        raise ReadingStudyTaskError("task_content_invalid", "精读任务内容不可用", 409) from exc
    if item.resource_id != snapshot["passage_id"] or task.date != item.plan.plan_date.isoformat():
        raise ReadingStudyTaskError("task_content_invalid", "任务日期或文章关联不一致", 409)
    return TaskContext(task, student, snapshot)


def review_summaries(student, *, creator_id=None):
    query = (
        Task.query.join(PlanItem, Task.plan_item_id == PlanItem.id)
        .join(StudyPlan, PlanItem.plan_id == StudyPlan.id)
        .filter(
            Task.grading_mode == "reading_study",
            StudyPlan.student_id == student.id,
            PlanItem.is_deleted.is_(False),
            StudyPlan.is_deleted.is_(False),
        )
        .order_by(Task.date.desc(), Task.id.desc())
    )
    if creator_id is not None:
        query = query.filter(Task.created_by == creator_id)
    result = []
    for task in query.all():
        try:
            result.append(summary(review_context(task.id, student)))
        except ReadingStudyTaskError:
            continue
    return result


def assigned_students(allowed=None, *, creator_id=None):
    """Include assigned learners in staff review before their first activity."""
    query = (
        StudentProfile.query.join(StudyPlan, StudyPlan.student_id == StudentProfile.id)
        .join(PlanItem, PlanItem.plan_id == StudyPlan.id)
        .join(Task, Task.plan_item_id == PlanItem.id)
        .filter(
            StudentProfile.is_deleted.is_(False),
            StudyPlan.is_deleted.is_(False),
            PlanItem.is_deleted.is_(False),
            PlanItem.resource_type == "reading_study",
            Task.grading_mode == "reading_study",
            Task.cancelled_at.is_(None),
            Task.status != "cancelled",
            Task.student_name == StudentProfile.full_name,
        )
    )
    if allowed is not None:
        visible = StudentProfile.id.in_(allowed or [-1])
        if creator_id is not None:
            visible = or_(visible, Task.created_by == creator_id)
        query = query.filter(visible)
    return query.distinct().all()


def _record(context, sentence_id, index, result):
    submitted = result is not None
    encoded = json.dumps(result, ensure_ascii=False) if submitted else None
    score = result["summary"]["score"] if submitted else None
    identity = {"task_id": context.task.id, "sentence_id": sentence_id}
    statement = insert(Attempt).values(
        **identity,
        student_id=context.student.id,
        passage_id=context.snapshot["passage_id"],
        sentence_index=index,
        status="submitted" if submitted else "skipped",
        attempt_count=int(submitted),
        skipped_before_submit=not submitted,
        first_result_json=encoded,
        first_score=score,
        result_json=encoded,
        score=score,
    )
    changes = {"updated_at": utcnow_naive()}
    if submitted:
        changes.update(
            status="submitted",
            attempt_count=Attempt.attempt_count + 1,
            first_result_json=case(
                (Attempt.attempt_count == 0, encoded), else_=Attempt.first_result_json
            ),
            first_score=case((Attempt.attempt_count == 0, score), else_=Attempt.first_score),
            result_json=encoded,
            score=score,
        )
    else:
        changes["skipped_before_submit"] = case(
            (Attempt.attempt_count == 0, True), else_=Attempt.skipped_before_submit
        )
    db.session.execute(statement.on_conflict_do_update(index_elements=list(identity), set_=changes))
    return Attempt.query.filter_by(**identity).populate_existing().one()


def _sync_progress(context, rows):
    task, item, stamp = context.task, context.task.plan_item, utcnow_naive()
    progress = summary(context, rows=rows)
    task.completion_rate = progress["completion_rate"]
    first_scores = [
        r.first_score for r in rows if r.attempt_count > 0 and r.first_score is not None
    ]
    task.accuracy = round(sum(first_scores) / len(first_scores), 1) if first_scores else None
    task.started_at = task.started_at or stamp
    task.status = "done" if progress["completed"] else "progress"
    item.student_status = (
        PlanItem.STUDENT_SUBMITTED if progress["completed"] else PlanItem.STUDENT_IN_PROGRESS
    )
    if progress["completed"]:
        task.ended_at = stamp
        task.student_submitted = True
        task.submitted_at = stamp
        item.submitted_at = stamp
        item.review_status = PlanItem.REVIEW_APPROVED
        item.review_at = stamp


def _submit_locked(data):
    from api.reading_study_practice import _attempt_payload, _record_attempt

    context = load_context(data, passage_id=str(data.get("passage_id") or ""), writing=True)
    sentence_id = str(data.get("sentence_id") or "")
    selected = [
        (i, s)
        for i, s in enumerate(context.snapshot["payload"]["sentences"])
        if str(s.get("id")) == sentence_id
    ]
    if len(selected) != 1 or sentence_id not in context.snapshot["sentence_ids"]:
        raise ReadingStudyTaskError("sentence_not_assigned", "该句不属于当前精读任务", 400)
    index, sentence = selected[0]
    action = data.get("action") or "submit"
    result = score_sentence(sentence, data.get("marks")) if action == "submit" else None
    if action == "submit" and not result["marks"]:
        raise ReadingStudyTaskError("marks_required", "请先标注句子再提交", 400)
    row = _record(context, sentence_id, index, result)
    # Keep the existing lifelong first attempt immutable; task-specific progress
    # is separate and starts empty for each newly assigned/makeup task.
    passage = SimpleNamespace(
        **{k: context.snapshot[k] for k in ("passage_id", "test_id", "source_kind")}
    )
    _record_attempt(context.student, passage, index, sentence_id, result, commit=False)
    _sync_progress(context, attempts(context))
    db.session.flush()
    response = {
        "saved": True,
        "result": result,
        "attempt": _attempt_payload(row),
        "task": summary(context),
    }
    db.session.commit()
    return response


def submit(data):
    """Lock, recheck ownership/date/content, persist both histories, then settle atomically."""
    try:
        begin_assignment_transaction()
        return _submit_locked(data)
    except Exception:
        db.session.rollback()
        raise
