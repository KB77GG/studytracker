"""Reading Study 精读模式：学生自主标注句子结构 → 对照参考答案 → 老师查看记录。

- 学生端：``/api/reading-study/attempts``（读取本篇进度 / 提交或跳过一句）。
  未识别学生身份时照常判分、返回对照结果，只是不落库（``saved: false``）。
- 老师端：``/reading/study/review`` 页面 + ``/api/reading-study/review/...`` 只读接口，
  管理员看全部学生，老师/助教只看 ``TeacherStudentLink`` 绑定的学生。

判分逻辑在 ``api/reading_study_scoring.py``；学生身份解析复用 ``api/reading_study``。
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from urllib.parse import urlsplit

from flask import Blueprint, abort, jsonify, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import case
from sqlalchemy.dialects.sqlite import insert

from api.reading_study import _current_student, _passage_sort_key
from api.reading_study_scoring import labels_payload, score_sentence
from models import (
    ReadingPassageAnalysis,
    ReadingStudySentenceAttempt,
    StudentProfile,
    StudentSavedExpression,
    Task,
    TeacherStudentLink,
    User,
    db,
    utcnow_naive,
)
from services import reading_study_tasks as task_study

reading_study_practice_bp = Blueprint("reading_study_practice", __name__)

STAFF_ROLES = {User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT}
Attempt = ReadingStudySentenceAttempt
reading_study_practice_bp.register_error_handler(
    task_study.ReadingStudyTaskError, task_study.error_response
)


@reading_study_practice_bp.after_request
def _private_response(response):
    response.headers["Cache-Control"] = "private, no-store"
    response.vary.add("Cookie")
    return response


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _load_passage(passage_id: str) -> tuple[ReadingPassageAnalysis, dict]:
    row = ReadingPassageAnalysis.query.filter_by(passage_id=passage_id, status="ready").first()
    if row is None:
        abort(404)
    return row, json.loads(row.payload_json or "{}")


def _find_sentence(payload: dict, sentence_id: str) -> tuple[int, dict]:
    for index, sentence in enumerate(payload.get("sentences") or []):
        if str(sentence.get("id") or "") == sentence_id:
            return index, sentence
    abort(404)


def _json_body() -> dict:
    """JSON-only POST; a foreign Origin is rejected (JSON needs a CORS preflight)."""
    origin = request.headers.get("Origin")
    if origin and urlsplit(origin).netloc != request.host:
        abort(403)
    if not request.is_json:
        abort(415)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        abort(400)
    return body


def _loads(raw: str | None):
    return json.loads(raw) if raw else None


def _has_nonfinite_spans(raw_marks) -> bool:
    """Reject JSON numeric overflow without changing the scorer's cleaning rules."""
    if not isinstance(raw_marks, list):
        return False
    return any(
        isinstance(value, float) and not math.isfinite(value)
        for mark in raw_marks
        if isinstance(mark, dict)
        for value in (mark.get("start"), mark.get("end"))
    )


def _attempt_payload(row: Attempt) -> dict:
    data = {
        "sentence_id": row.sentence_id,
        "sentence_index": row.sentence_index,
        "status": row.status,
        "score": row.score,
        "first_score": row.first_score,
        "attempt_count": row.attempt_count,
        "skipped_before_submit": row.skipped_before_submit,
        "result": _loads(row.result_json),
        "first_result": _loads(row.first_result_json),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    return data


def _record_attempt(
    student: StudentProfile,
    passage: ReadingPassageAnalysis,
    index: int,
    sentence_id: str,
    result: dict | None,
    *,
    commit=True,
) -> dict:
    """Serialize competing SQLite writes without a read/modify/write race.

    Each submit increments in SQL; only the first submit fills the immutable
    first result. A later skip cannot erase an existing submission. SQLite's
    write lock covers both the upsert and response snapshot until commit.
    """
    submitted = result is not None
    encoded = json.dumps(result, ensure_ascii=False) if submitted else None
    score = result["summary"]["score"] if submitted else None
    identity = {
        "student_id": student.id,
        "passage_id": passage.passage_id,
        "sentence_id": sentence_id,
    }
    statement = insert(Attempt).values(
        **identity,
        test_id=passage.test_id,
        source_kind=passage.source_kind,
        sentence_index=index,
        status=Attempt.STATUS_SUBMITTED if submitted else Attempt.STATUS_SKIPPED,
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
            status=Attempt.STATUS_SUBMITTED,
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
    statement = statement.on_conflict_do_update(index_elements=list(identity), set_=changes)
    try:
        db.session.execute(statement)
        row = Attempt.query.filter_by(**identity).populate_existing().one()
        payload = _attempt_payload(row)
        if commit:
            db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return payload


def _staff_or_error():
    if not getattr(current_user, "is_authenticated", False):
        return jsonify({"error": "login_required"}), 401
    if not getattr(current_user, "is_active", False) or current_user.role not in STAFF_ROLES:
        return jsonify({"error": "forbidden"}), 403
    return None


def _accessible_student_ids(user: User) -> set[int] | None:
    """``None`` = every student (admin); otherwise the linked students only."""
    if user.role == User.ROLE_ADMIN:
        return None
    links = (
        TeacherStudentLink.query.filter_by(teacher_id=user.id)
        .filter(TeacherStudentLink.student.has(StudentProfile.is_deleted.is_(False)))
        .all()
    )
    return {link.student_id for link in links}


def _require_student_access(student_id: int) -> StudentProfile:
    allowed = _accessible_student_ids(current_user)
    if allowed is not None and student_id not in allowed:
        abort(403)
    student = db.session.get(StudentProfile, student_id)
    if student is None or student.is_deleted:
        abort(404)
    return student


def _student_and_history_access(student_id):
    """Caller must separately authorize own-task access when history is forbidden."""
    allowed = _accessible_student_ids(current_user)
    history_allowed = allowed is None or student_id in allowed
    student = db.session.get(StudentProfile, student_id)
    if not student or student.is_deleted:
        abort(404 if history_allowed else 403)
    return student, history_allowed


def _task_review_context(student_id, task_id):
    student, history_allowed = _student_and_history_access(student_id)
    if not history_allowed:
        task = db.session.get(Task, task_id)
        if not task or task.created_by != current_user.id:
            abort(403)
    return task_study.review_context(task_id, student), history_allowed


def _average(values: list[int]) -> int | None:
    return round(sum(values) / len(values)) if values else None


def _group_rates(rows: list[Attempt]) -> dict:
    """Sum first-attempt group counts → {group: {required, earned}} for weak-spot hints."""
    totals = defaultdict(lambda: {"required": 0, "earned": 0.0})
    for row in rows:
        result = _loads(row.first_result_json) or {}
        for key, group in (result.get("summary") or {}).get("groups", {}).items():
            totals[key]["required"] += group.get("required", 0)
            totals[key]["earned"] += group.get("matched", 0) + 0.5 * group.get("partial", 0)
    return {
        key: {
            "required": value["required"],
            "rate": round(value["earned"] / value["required"] * 100) if value["required"] else None,
        }
        for key, value in totals.items()
    }


def _passage_summaries(student_id: int) -> list[dict]:
    rows = Attempt.query.filter_by(student_id=student_id).all()
    by_passage: dict[str, list[Attempt]] = defaultdict(list)
    for row in rows:
        by_passage[row.passage_id].append(row)
    passages = (
        {
            row.passage_id: row
            for row in ReadingPassageAnalysis.query.filter(
                ReadingPassageAnalysis.passage_id.in_(list(by_passage))
            ).all()
        }
        if by_passage
        else {}
    )
    saved_counts = dict(
        db.session.query(
            StudentSavedExpression.passage_id, db.func.count(StudentSavedExpression.id)
        )
        .filter(StudentSavedExpression.student_id == student_id)
        .group_by(StudentSavedExpression.passage_id)
        .all()
    )
    summaries = []
    for passage_id, items in by_passage.items():
        meta = passages.get(passage_id)
        submitted = [row for row in items if row.attempt_count > 0]
        summaries.append(
            {
                "passage_id": passage_id,
                "test_id": items[0].test_id,
                "title": meta.passage_title if meta else passage_id,
                "sentence_count": meta.sentence_count if meta else None,
                "submitted": len(submitted),
                "skipped": sum(1 for row in items if row.attempt_count == 0),
                "first_average": _average(
                    [row.first_score for row in submitted if row.first_score is not None]
                ),
                "groups": _group_rates(submitted),
                "saved_count": saved_counts.get(passage_id, 0),
                "last_activity": max(row.updated_at for row in items).isoformat(),
            }
        )
    summaries.sort(key=lambda item: item["last_activity"], reverse=True)
    return summaries


# --------------------------------------------------------------------------- #
# Student API
# --------------------------------------------------------------------------- #
@reading_study_practice_bp.route("/api/reading-study/attempts", methods=["GET"])
def list_attempts():
    passage_id = (request.args.get("passage_id") or "").strip()
    if not passage_id:
        return jsonify({"error": "passage_id_required"}), 400
    if task_study.requested_task():
        context = task_study.load_context(passage_id=passage_id)
        return jsonify(
            {
                "student": {"id": context.student.id, "name": context.student.full_name},
                "attempts": [_attempt_payload(row) for row in task_study.attempts(context)],
                "task": task_study.summary(context),
            }
        )
    student = _current_student()
    if student is None:
        return jsonify({"student": None, "attempts": []})
    rows = Attempt.query.filter_by(student_id=student.id, passage_id=passage_id).all()
    return jsonify(
        {
            "student": {"id": student.id, "name": student.full_name},
            "attempts": [_attempt_payload(row) for row in rows],
        }
    )


@reading_study_practice_bp.route("/api/reading-study/attempts", methods=["POST"])
def submit_attempt():
    body = _json_body()
    action = body.get("action") or "submit"
    if action not in ("submit", "skip"):
        return jsonify({"error": "invalid_action"}), 400
    if action == "submit" and _has_nonfinite_spans(body.get("marks")):
        return jsonify({"error": "invalid_marks"}), 400
    if task_study.requested_task(body):
        return jsonify(task_study.submit(body))
    passage, payload = _load_passage(str(body.get("passage_id") or "").strip())
    sentence_id = str(body.get("sentence_id") or "").strip()
    index, sentence = _find_sentence(payload, sentence_id)

    result = score_sentence(sentence, body.get("marks")) if action == "submit" else None
    student = _current_student()
    if student is None:
        return jsonify({"saved": False, "result": result, "attempt": None})
    attempt = _record_attempt(student, passage, index, sentence_id, result)
    return jsonify({"saved": True, "result": result, "attempt": attempt})


# --------------------------------------------------------------------------- #
# Teacher review
# --------------------------------------------------------------------------- #
@reading_study_practice_bp.route("/reading/study/review")
@login_required
def review_page():
    if not current_user.is_active or current_user.role not in STAFF_ROLES:
        abort(403)
    return render_template("reading/study_review.html", marking=labels_payload())


def _review_student_rows(allowed):
    query = (
        db.session.query(
            Attempt.student_id,
            db.func.count(Attempt.id),
            db.func.count(db.func.distinct(Attempt.passage_id)),
            db.func.max(Attempt.updated_at),
        )
        .join(StudentProfile, StudentProfile.id == Attempt.student_id)
        .filter(StudentProfile.is_deleted.is_(False))
        .group_by(Attempt.student_id)
    )
    if allowed is not None:
        query = query.filter(Attempt.student_id.in_(allowed or [-1]))
    rows = query.all()
    names = {
        student.id: student.full_name
        for student in StudentProfile.query.filter(
            StudentProfile.id.in_([row[0] for row in rows] or [-1])
        ).all()
    }
    students = [
        {
            "id": student_id,
            "name": names.get(student_id, ""),
            "sentence_count": sentence_count,
            "passage_count": passage_count,
            "last_activity": last.isoformat() if last else None,
        }
        for student_id, sentence_count, passage_count, last in rows
    ]
    for student in task_study.assigned_students(allowed, creator_id=current_user.id):
        if student.id not in names:
            students.append(
                {
                    "id": student.id,
                    "name": student.full_name,
                    "sentence_count": 0,
                    "passage_count": 0,
                    "last_activity": None,
                }
            )
    students.sort(key=lambda item: item["last_activity"] or "", reverse=True)
    return students


@reading_study_practice_bp.route("/api/reading-study/review/students")
def review_students():
    error = _staff_or_error()
    if error:
        return error
    students = _review_student_rows(_accessible_student_ids(current_user))
    return jsonify({"students": students})


@reading_study_practice_bp.route("/api/reading-study/review/students/<int:student_id>")
def review_student(student_id: int):
    error = _staff_or_error()
    if error:
        return error
    student, history_allowed = _student_and_history_access(student_id)
    tasks = task_study.review_summaries(
        student, creator_id=None if history_allowed else current_user.id
    )
    if not history_allowed and not tasks:
        abort(403)
    return jsonify(
        {
            "student": {"id": student.id, "name": student.full_name},
            "passages": _passage_summaries(student.id) if history_allowed else [],
            "tasks": tasks,
        }
    )


@reading_study_practice_bp.route(
    "/api/reading-study/review/students/<int:student_id>/tasks/<int:task_id>"
)
def review_student_task(student_id: int, task_id: int):
    error = _staff_or_error()
    if error:
        return error
    context, history_allowed = _task_review_context(student_id, task_id)
    student = context.student
    snap = context.snapshot
    rows = {row.sentence_id: row for row in task_study.attempts(context)}
    sentences = [
        {
            "id": sentence.get("id"),
            "paragraph_label": sentence.get("paragraph_label"),
            "sentence": sentence.get("sentence"),
            "translation": sentence.get("translation"),
            "attempt": _attempt_payload(rows[str(sentence["id"])])
            if str(sentence["id"]) in rows
            else None,
        }
        for sentence in snap["payload"]["sentences"]
    ]
    saved = []
    if history_allowed:
        saved = (
            StudentSavedExpression.query.filter_by(
                student_id=student.id, passage_id=snap["passage_id"]
            )
            .order_by(StudentSavedExpression.created_at)
            .all()
        )
    return jsonify(
        {
            "student": {"id": student.id, "name": student.full_name},
            "task": task_study.summary(context),
            "passage": {
                "passage_id": snap["passage_id"],
                "test_id": snap["test_id"],
                "title": snap["passage_title"],
                "difficulty": snap["payload"].get("difficulty"),
            },
            "sentences": sentences,
            "saved": [
                {"text": item.text, "meaning_zh": item.meaning_zh, "sentence_id": item.sentence_id}
                for item in saved
            ],
        }
    )


@reading_study_practice_bp.route(
    "/api/reading-study/review/students/<int:student_id>/passages/<passage_id>"
)
def review_student_passage(student_id: int, passage_id: str):
    error = _staff_or_error()
    if error:
        return error
    student = _require_student_access(student_id)
    passage, payload = _load_passage(passage_id)
    rows = {
        row.sentence_id: row
        for row in Attempt.query.filter_by(student_id=student.id, passage_id=passage_id).all()
    }
    sentences = []
    for sentence in payload.get("sentences") or []:
        row = rows.get(str(sentence.get("id") or ""))
        sentences.append(
            {
                "id": sentence.get("id"),
                "paragraph_label": sentence.get("paragraph_label"),
                "sentence": sentence.get("sentence"),
                "translation": sentence.get("translation"),
                "attempt": _attempt_payload(row) if row else None,
            }
        )
    saved = (
        StudentSavedExpression.query.filter_by(student_id=student.id, passage_id=passage_id)
        .order_by(StudentSavedExpression.created_at)
        .all()
    )
    return jsonify(
        {
            "student": {"id": student.id, "name": student.full_name},
            "passage": {
                "passage_id": passage.passage_id,
                "test_id": passage.test_id,
                "title": passage.passage_title,
                "difficulty": passage.difficulty,
                "order": _passage_sort_key(passage)[0],
            },
            "sentences": sentences,
            "saved": [
                {"text": item.text, "meaning_zh": item.meaning_zh, "sentence_id": item.sentence_id}
                for item in saved
            ],
        }
    )
