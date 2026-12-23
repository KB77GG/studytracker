"""学生模考逐题复盘。

学生模考使用随机 ``access_token`` 作为会话凭证；本蓝图只接受该 token，且仅在整场交卷后
展示答案与原文。教师端仍使用独立的登录鉴权后台路由。
"""

from __future__ import annotations

from datetime import datetime

from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for

from models import MockExam, MockExamReview, MockExamSession, db
from services import mock_exam_arrivals as arrivals
from services import mock_exam_review as review
from services import mock_exam_review_papers as review_papers
from services import mock_exam_review_workflow as review_workflow
from services import mock_exam_runtime as runtime
from services import mock_exam_web as web
from services.ielts_exam_payload import build_review_payload
from services.mock_exam_library import load as _load_payload
from services.practice_navigation import safe_local_target
from services.web_privacy import no_store

mock_exam_student_bp = Blueprint("mock_exam_student", __name__)


def _navigation_args() -> dict[str, str]:
    values: dict[str, str] = {}
    for key in ("practice_return", "practice_exit"):
        value = safe_local_target(request.args.get(key), "")
        if value:
            values[key] = value
    for key in ("practice_source", "practice_identity"):
        value = str(request.args.get(key) or "").strip()
        if value and len(value) <= 40 and value.replace("_", "").isalnum():
            values[key] = value
    return values


def _runtime_session(exam_id: int, token: str):
    exam = MockExam.query.get(exam_id)
    if not exam:
        return None, None, ("exam_not_found", 404)
    mock_session = MockExamSession.query.filter_by(
        exam_id=exam.id,
        access_token=token,
    ).first()
    if not mock_session:
        return exam, None, ("session_not_found", 404)
    return exam, mock_session, None


@mock_exam_student_bp.errorhandler(web.Refused)
def _refused(refusal):
    return jsonify(refusal.json()), refusal.status


@mock_exam_student_bp.post(
    "/api/exam/<int:exam_id>/session/<token>/start-listening"
)
def start_listening_runtime(exam_id: int, token: str):
    """Start the server clock only after the client has passed media preflight.

    ``paper`` is the version which the page displays. The clock starts for that one or not at all.
    """
    _exam, mock_session, error = _runtime_session(exam_id, token)
    if error:
        return jsonify({"ok": False, "error": error[0]}), error[1]
    data = request.get_json(silent=True) or {}
    started_at, deadline_at = web.start_listening(
        mock_session, request.args.get("paper"), data.get("audio_duration_seconds"), _load_payload
    )
    return jsonify(
        {
            "ok": True,
            "started_at": started_at.isoformat() + "Z",
            "deadline_at": deadline_at.isoformat() + "Z",
        }
    )


@mock_exam_student_bp.post(
    "/api/exam/<int:exam_id>/session/<token>/complete-listening-audio"
)
def complete_listening_audio(exam_id: int, token: str):
    """Close the server-owned Listening deadline to the official review window."""
    _exam, mock_session, error = _runtime_session(exam_id, token)
    if error:
        return jsonify({"ok": False, "error": error[0]}), error[1]
    deadline_at = web.close_audio(mock_session)
    return jsonify({"ok": True, "deadline_at": deadline_at.isoformat() + "Z"})


@mock_exam_student_bp.put(
    "/api/exam/<int:exam_id>/session/<token>/draft/<section>"
)
def save_objective_draft(exam_id: int, token: str, section: str):
    """Persist the last pre-deadline objective answers used for recovery."""
    exam, mock_session, error = _runtime_session(exam_id, token)
    if error:
        return jsonify({"ok": False, "error": error[0]}), error[1]
    if section not in runtime.OBJECTIVE_SECTIONS:
        return jsonify({"ok": False, "error": "unsupported_section"}), 404
    data = request.get_json(silent=True) or {}
    try:
        mock_session, saved = web.save_draft(
            mock_session, section, data.get("answers"), _load_payload, arrivals.number(data)
        )
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    if saved:
        deadline_at = getattr(mock_session, f"{section}_deadline_at")
        return jsonify(
            {
                "ok": True,
                "saved_at": datetime.utcnow().isoformat() + "Z",
                "deadline_at": deadline_at.isoformat() + "Z",
            }
        )
    next_url = url_for(
        "mock_exam_process",
        exam_id=exam.id,
        token=mock_session.access_token,
        **_navigation_args(),
    )
    submitted = bool(getattr(mock_session, f"{section}_submitted_at"))
    receipt = {"ok": False, "error": "time_expired", "submitted": submitted, "next_url": next_url}
    return jsonify(receipt), 409


@mock_exam_student_bp.get(
    "/api/exam/<int:exam_id>/session/<token>/draft/<section>"
)
def load_objective_draft(exam_id: int, token: str, section: str):
    """Return only the student's saved answers; never return grading data.

    ``confirmed`` is false when the newest ones are not stored yet. A page which goes on from
    them saves them again.
    """
    _exam, mock_session, error = _runtime_session(exam_id, token)
    if error:
        return jsonify({"ok": False, "error": error[0]}), error[1]
    if section not in runtime.OBJECTIVE_SECTIONS:
        return jsonify({"ok": False, "error": "unsupported_section"}), 404
    answers, stored = web.read_draft(mock_session, section)
    web.refuse_void(mock_session)
    if getattr(mock_session, f"{section}_submitted_at", None):
        return jsonify({"ok": False, "error": "section_already_submitted"}), 409
    return jsonify(
        {
            "ok": True,
            "answers": answers,
            "confirmed": stored,
            "started_at": (
                getattr(mock_session, f"{section}_started_at").isoformat() + "Z"
                if getattr(mock_session, f"{section}_started_at", None)
                else None
            ),
            "deadline_at": (
                getattr(mock_session, f"{section}_deadline_at").isoformat() + "Z"
                if getattr(mock_session, f"{section}_deadline_at", None)
                else None
            ),
        }
    )


@mock_exam_student_bp.get("/api/exam/<int:exam_id>/session/<token>/receipt/<section>")
def section_receipt(exam_id: int, token: str, section: str):
    """Whether a section has been handed in, and the time, for a page which cannot be sure."""
    exam, mock_session, error = _runtime_session(exam_id, token)
    if error:
        return jsonify({"ok": False, "error": error[0]}), error[1]
    if section not in {*runtime.OBJECTIVE_SECTIONS, "writing"}:
        return jsonify({"ok": False, "error": "unsupported_section"}), 404
    web.refuse_void(mock_session)
    page = "mock_exam_result" if section == "writing" else "mock_exam_process"
    return jsonify(
        {
            "ok": True,
            "submitted": bool(getattr(mock_session, f"{section}_submitted_at")),
            "now": datetime.utcnow().isoformat() + "Z",
            "next_url": url_for(page, exam_id=exam.id, token=token, **_navigation_args()),
        }
    )


@mock_exam_student_bp.after_request
def _private_review_headers(response):
    return no_store(response)


def student_review_context(exam: MockExam, mock_session: MockExamSession) -> dict:
    """Build the single context shared by token and profile-authorized pages."""
    review_row = None
    if mock_session.status == MockExamSession.STATUS_SUBMITTED:
        review_row = mock_session.review
        if review_row is None:
            review_row = review_workflow.ensure_review_draft(mock_session)
            db.session.commit()

    from services.practice_materials import mock_assets

    objective = review_papers.objective(mock_session, _load_payload)
    prompts = review_papers.load(mock_session, "writing", _load_payload)
    writing_tasks = review.build_writing_review_tasks(prompts.content)
    shown = {section: paper for section, (paper, _) in objective.items()} | {"writing": prompts}
    for section, paper in shown.items():
        mock_assets(section, paper.content, mock_session)
    teacher_review = (
        review_workflow.review_payload(review_row, writing_tasks=writing_tasks)
        if review_row and review_row.status == MockExamReview.STATUS_PUBLISHED
        else None
    )
    return {
        "exam": exam,
        "session": mock_session,
        "summary": review.summarize_session(mock_session),
        "listening_units": objective["listening"][1],
        "reading_units": objective["reading"][1],
        "paper_notes": {
            **{section: paper.note for section, (paper, _) in objective.items()},
            "writing": prompts.note,
        },
        "writing_tasks": writing_tasks,
        "has_writing": bool(exam.writing_test_id),
        "teacher_review": teacher_review,
        "review_paper_urls": {
            section: _review_paper_url(exam, mock_session, section)
            for section, (paper, _) in objective.items()
            if paper.content and getattr(mock_session, f"{section}_submitted_at", None)
        },
    }


def _review_paper_url(exam, mock_session, section):
    navigation = {
        **_navigation_args(),
        "practice_return": request.full_path.rstrip("?"),
        "practice_source": "mock_exam_review",
    }
    return url_for(
        "mock_exam_student.session_review_paper",
        exam_id=exam.id,
        token=mock_session.access_token,
        section=section,
        embed="1",
        **navigation,
    )


def render_student_review_page(
    exam: MockExam,
    mock_session: MockExamSession,
    *,
    template_name: str = "exam/review.html",
):
    return no_store(render_template(template_name, **student_review_context(exam, mock_session)))


@mock_exam_student_bp.get("/exam/<int:exam_id>/session/<token>/review")
def session_review(exam_id: int, token: str):
    """用当前模考会话 token 查看本人复盘；考试中不下发答案。"""
    exam = MockExam.query.get_or_404(exam_id)
    session = MockExamSession.query.filter_by(
        exam_id=exam.id,
        access_token=token,
    ).first_or_404()
    if session.status != MockExamSession.STATUS_SUBMITTED:
        return no_store(redirect(url_for("mock_exam_process", exam_id=exam.id, token=token)))

    return render_student_review_page(exam, session)


def _review_paper_context(exam, mock_session, section: str) -> dict:
    """Reuse the saved grade and the original browser-local highlight namespace."""
    review_url = url_for(
        "mock_exam_student.session_review",
        exam_id=exam.id,
        token=mock_session.access_token,
    )
    return {
        "task_type": "mock_exam_review",
        "session_id": mock_session.id,
        "subject": section,
        "read_only": True,
        "embed_review": request.args.get("embed") == "1",
        "status_label": "已交卷模考复盘",
        "exit_url": url_for(
            "mock_exam_student.session_review",
            exam_id=exam.id,
            token=mock_session.access_token,
            **_navigation_args(),
        ),
        # Exam highlighting has always used the original section pathname,
        # including the session token. Do not merge it with ordinary practice.
        "highlight_path": review_url.removesuffix("/review") + f"/{section}",
        "initial_review": {
            "answers": runtime.parse_draft(mock_session, section),
            "result": {
                "correct": getattr(mock_session, f"{section}_correct"),
                "total": getattr(mock_session, f"{section}_total"),
                "accuracy": getattr(mock_session, f"{section}_accuracy"),
                "ielts_score": getattr(mock_session, f"{section}_ielts_score"),
                "results": review.parse_json_list(
                    getattr(mock_session, f"{section}_results_json")
                ),
            },
        },
    }


@mock_exam_student_bp.get("/exam/<int:exam_id>/session/<token>/review/<section>")
def session_review_paper(exam_id: int, token: str, section: str):
    """Show the submitted paper in its original layout, with answers locked."""
    if section not in runtime.OBJECTIVE_SECTIONS:
        abort(404)
    exam, mock_session, error = _runtime_session(exam_id, token)
    if error:
        abort(error[1])
    if mock_session.status != MockExamSession.STATUS_SUBMITTED:
        return redirect(
            url_for("mock_exam_process", exam_id=exam.id, token=token, **_navigation_args())
        )
    if not getattr(mock_session, f"{section}_submitted_at", None):
        abort(404)
    payload = review_papers.load(mock_session, section, _load_payload).content
    if not payload:
        abort(404)
    from services.practice_materials import mock_assets

    mock_assets(section, payload, mock_session)
    return render_template(
        f"{section}/test_practice.html",
        test=build_review_payload(payload, section),
        practice_context=_review_paper_context(exam, mock_session, section),
    )
