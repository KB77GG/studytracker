"""Web teacher writing review and student mock-exam review routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.orm import joinedload
from sqlalchemy.orm.exc import StaleDataError
from werkzeug.exceptions import NotFound

from models import MockExamReview, MockExamSession, User, db
from services import mock_exam_review_papers as review_papers
from services import mock_exam_review_workflow as workflow
from services import mock_exam_sitting as sitting
from services.mock_exam_library import load as _load_payload
from services.web_privacy import no_store

mock_exam_review_bp = Blueprint("mock_exam_review", __name__)


def _can_manage(user) -> bool:
    return bool(
        user.is_authenticated
        and user.role in (User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
    )


def _no_store(response):
    return no_store(response)


def _json(payload, status=200):
    return _no_store(jsonify(payload)), status


def _require_json():
    if not request.is_json:
        return _json({"ok": False, "error": "json_required"}, 415)
    return None


def _get_submitted_review(exam_id: int, session_id: int):
    mock_session = MockExamSession.query.filter_by(id=session_id, exam_id=exam_id).first()
    if not mock_session:
        raise NotFound()
    if mock_session.status != MockExamSession.STATUS_SUBMITTED:
        return mock_session, None
    review = workflow.ensure_review_draft(mock_session)
    return mock_session, review


def _editor_context(review: MockExamReview) -> dict:
    mock_session = review.session
    objective = review_papers.objective(mock_session, _load_payload)
    prompts = review_papers.prompts(mock_session, _load_payload)
    return {
        "review": review,
        "mock_session": mock_session,
        "exam": mock_session.exam,
        "review_payload": workflow.review_payload(
            review,
            writing_tasks=prompts.tasks,
        ),
        "listening_units": objective["listening"][1],
        "reading_units": objective["reading"][1],
        "prompt_version": prompts.check,
        "score_options": workflow.score_options(),
    }


def _scope_or_forbidden(review_id: int):
    review = db.session.get(MockExamReview, review_id)
    if not review:
        return None, _no_store(jsonify({"ok": False, "error": "not_found"})), 404
    scope = workflow.current_editor_scope(review_id)
    if not scope:
        # Do not let clean review IDs become an existence oracle.
        return review, _no_store(jsonify({"ok": False, "error": "not_found"})), 404
    return review, None, None


def _expected_version(data: dict):
    try:
        return int(data.get("version"))
    except (TypeError, ValueError):
        return None


def _editing(review_id: int):
    """The review as it stands now, held until this transaction ends."""
    found = _scope_or_forbidden(review_id)
    if found[1] is None:
        sitting.begin_write()
        found = _scope_or_forbidden(review_id)
    return found


def _review_update_payload(review: MockExamReview, data: dict, *, publish: bool = False):
    """The prompts are read once: checked, published and kept is one and the same paper."""
    prompts = review_papers.prompts(review.session, _load_payload)
    if review.status == MockExamReview.STATUS_PUBLISHED and not publish:
        return {"ok": False, "status": 409, "payload": {"ok": False, "error": "read_only"}}
    expected = _expected_version(data)
    if expected is None:
        return {"ok": False, "status": 400, "payload": {"ok": False, "error": "version_required"}}
    if expected != review.version:
        return {
            "ok": False,
            "status": 409,
            "payload": {
                "ok": False,
                "error": "version_conflict",
                "current": workflow.review_payload(review, writing_tasks=prompts.tasks),
            },
        }
    fields = data.get("fields") if isinstance(data.get("fields"), dict) else data
    has_writing = bool(review.session.exam.writing_test_id)
    if publish:
        if prompts.check and data.get("prompt_confirmed") != prompts.check:
            return {
                "ok": False,
                "status": 409,
                "payload": {
                    "ok": False,
                    "error": "prompt_unverified",
                    "message": prompts.hint(data.get("prompt_confirmed")),
                    "prompt_version": prompts.check,
                },
            }
        result = workflow.publish_review(
            review,
            fields,
            has_writing=has_writing,
            saved_by=current_user.id if current_user.is_authenticated else None,
        )
    else:
        result = workflow.apply_review_fields(
            review,
            fields,
            has_writing=has_writing,
            saved_by=current_user.id if current_user.is_authenticated else None,
        )
    if not result["ok"]:
        return {"ok": False, "status": 422, "payload": {"ok": False, "errors": result["errors"]}}
    if publish and prompts.check:
        who = {"name": review.reviewer_name, "by": review.last_saved_by}
        review_papers.confirm_prompts(review.session, who, prompts)
    review.version += 1
    try:
        db.session.commit()
    except StaleDataError:
        db.session.rollback()
        current = db.session.get(MockExamReview, review.id)
        return {
            "ok": False,
            "status": 409,
            "payload": {
                "ok": False,
                "error": "version_conflict",
                "current": workflow.review_payload(current or review, writing_tasks=prompts.tasks),
            },
        }
    return {
        "ok": True,
        "status": 200,
        "payload": {
            "ok": True,
            "review": workflow.review_payload(review, writing_tasks=prompts.tasks),
        },
    }


@mock_exam_review_bp.post("/admin/mock-exams/<int:exam_id>/sessions/<int:session_id>/review-link")
@login_required
def issue_review_link(exam_id: int, session_id: int):
    if not _can_manage(current_user):
        return _json({"ok": False, "error": "forbidden"}, 403)
    json_error = _require_json()
    if json_error is not None:
        return json_error
    mock_session, review = _get_submitted_review(exam_id, session_id)
    if review is None:
        return _json({"ok": False, "error": "exam_not_submitted"}, 409)
    token, expires_at = workflow.issue_capability(review)
    db.session.commit()
    return _json(
        {
            "ok": True,
            "review_id": review.id,
            "status": review.status,
            "url": workflow.capability_url(token),
            "expires_at": expires_at.isoformat(),
        }
    )


@mock_exam_review_bp.post("/admin/mock-exams/<int:exam_id>/sessions/<int:session_id>/review-link/revoke")
@login_required
def revoke_review_link(exam_id: int, session_id: int):
    if not _can_manage(current_user):
        return _json({"ok": False, "error": "forbidden"}, 403)
    json_error = _require_json()
    if json_error is not None:
        return json_error
    _mock_session, review = _get_submitted_review(exam_id, session_id)
    if review is None:
        return _json({"ok": False, "error": "exam_not_submitted"}, 409)
    workflow.revoke_capability(review)
    db.session.commit()
    return _json({"ok": True, "revoked": True, "link_version": review.link_version})


@mock_exam_review_bp.post("/admin/mock-exams/<int:exam_id>/sessions/<int:session_id>/review-link/reopen")
@login_required
def reopen_review(exam_id: int, session_id: int):
    if not _can_manage(current_user):
        return _json({"ok": False, "error": "forbidden"}, 403)
    json_error = _require_json()
    if json_error is not None:
        return json_error
    _mock_session, review = _get_submitted_review(exam_id, session_id)
    if review is None:
        return _json({"ok": False, "error": "exam_not_submitted"}, 409)
    review.status = MockExamReview.STATUS_DRAFT
    review.published_at = None
    review.version += 1
    token, expires_at = workflow.issue_capability(review)
    db.session.commit()
    return _json(
        {
            "ok": True,
            "status": review.status,
            "url": workflow.capability_url(token),
            "expires_at": expires_at.isoformat(),
        }
    )


@mock_exam_review_bp.get("/admin/mock-exams/<int:exam_id>/sessions/<int:session_id>/review/open")
@login_required
def open_admin_review(exam_id: int, session_id: int):
    if not _can_manage(current_user):
        return redirect(url_for("index"))
    _mock_session, review = _get_submitted_review(exam_id, session_id)
    if review is None:
        return _no_store(jsonify({"ok": False, "error": "exam_not_submitted"})), 409
    active = workflow.active_capability(review)
    if active is None:
        token, _expires_at = workflow.issue_capability(review)
    else:
        token, _expires_at = active
    db.session.commit()
    return _no_store(redirect(url_for("mock_exam_review.access_link", token=token)))


@mock_exam_review_bp.get("/mock-review/access/<token>")
def access_link(token: str):
    review, error = workflow.decode_capability(token)
    if error or not review:
        return _no_store(jsonify({"ok": False, "error": "link_invalid_or_expired"})), 404
    workflow.create_editor_scope(review)
    db.session.commit()
    response = redirect(url_for("mock_exam_review.editor", review_id=review.id), code=303)
    return _no_store(response)


@mock_exam_review_bp.get("/mock-review/<int:review_id>")
def editor(review_id: int):
    review, error_response, error_status = _scope_or_forbidden(review_id)
    if error_response is not None:
        return error_response, error_status
    db.session.commit()
    context = _editor_context(review)
    return _no_store(render_template("admin/mock_exam_review_editor.html", **context))


@mock_exam_review_bp.post("/mock-review/<int:review_id>/save")
def save_review(review_id: int):
    review, error_response, error_status = _editing(review_id)
    if error_response is not None:
        return error_response, error_status
    data = request.get_json(silent=True) or {}
    result = _review_update_payload(review, data)
    if not result["ok"]:
        db.session.rollback()
        return _json(result["payload"], result["status"])
    return _json(result["payload"])


@mock_exam_review_bp.post("/mock-review/<int:review_id>/publish")
def publish_review(review_id: int):
    review, error_response, error_status = _editing(review_id)
    if error_response is not None:
        return error_response, error_status
    if review.status == MockExamReview.STATUS_PUBLISHED:
        return _json({"ok": False, "error": "already_published"}, 409)
    data = request.get_json(silent=True) or {}
    result = _review_update_payload(review, data, publish=True)
    if not result["ok"]:
        db.session.rollback()
        return _json(result["payload"], result["status"])
    return _json(result["payload"])


@mock_exam_review_bp.get("/api/practice/mock-exams")
def student_mock_exams():
    profile = workflow.current_student_profile()
    if not profile:
        return _json({"ok": False, "error": "not_verified"}, 401)
    if current_user.is_authenticated and current_user.role == User.ROLE_STUDENT:
        sessions = (
            MockExamSession.query.filter_by(student_profile_id=profile.id)
            .filter(MockExamSession.status != MockExamSession.STATUS_REPLACED)
            .options(joinedload(MockExamSession.exam), joinedload(MockExamSession.review))
            .order_by(MockExamSession.started_at.desc())
            .all()
        )
    else:
        current_id = workflow.light_browser_exam_session_id()
        sessions = (
            [
                db.session.get(MockExamSession, current_id)
            ]
            if current_id
            else []
        )
        sessions = [
            mock_session
            for mock_session in sessions
            if mock_session and workflow.can_student_view_session(mock_session, profile)
        ]
    rows = []
    created_draft = False
    for mock_session in sessions:
        review = mock_session.review
        if getattr(request, "desktop_admitted", False):
            from services.desktop_exam import stage, stopped

            row = workflow.student_session_summary(mock_session, review)
            row["desktop_exam"] = "stopped" if stopped(mock_session) else stage(mock_session)
            row["desktop_started"] = bool(
                mock_session.reading_started_at
                if row["desktop_exam"] == "reading"
                else mock_session.listening_started_at
            )
            rows.append(row)
            continue
        if mock_session.status == MockExamSession.STATUS_SUBMITTED and review is None:
            review = workflow.ensure_review_draft(mock_session)
            created_draft = created_draft or review is not None
        row = workflow.student_session_summary(mock_session, review)
        if mock_session.status != MockExamSession.STATUS_SUBMITTED:
            try:
                row["continue_url"] = url_for(
                    "mock_exam_process",
                    exam_id=mock_session.exam_id,
                    token=mock_session.access_token,
                )
            except RuntimeError:
                row["continue_url"] = None
        else:
            row["detail_url"] = url_for(
                "mock_exam_review.student_review",
                session_id=mock_session.id,
            )
        rows.append(row)
    if created_draft:
        db.session.commit()
    from api.mock_exam_replacement import announcement

    listing = {"ok": True, "verified": True, "name": profile.full_name, "sessions": rows}
    if arrival := announcement(profile):
        listing["arrival"] = arrival
    return _json(listing)


@mock_exam_review_bp.get("/practice/mock-exams/<int:session_id>/review")
def student_review(session_id: int):
    profile = workflow.current_student_profile()
    mock_session = db.session.get(MockExamSession, session_id)
    if not profile or not mock_session or not workflow.can_student_view_session(mock_session, profile):
        return _no_store(jsonify({"ok": False, "error": "not_found"})), 404
    if mock_session.status != MockExamSession.STATUS_SUBMITTED:
        return _no_store(jsonify({"ok": False, "error": "exam_not_submitted"})), 409
    from api.mock_exam_student import render_student_review_page

    return _no_store(
        render_student_review_page(
            mock_session.exam,
            mock_session,
            template_name="practice/mock_exam_review.html",
        )
    )
