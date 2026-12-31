"""Attach the original evidence only to an authorized receipt, never to an open paper."""

import json
from datetime import datetime, timedelta
from pathlib import Path

from flask import current_app, g, request

from models import PracticeRound, PracticeSubmissionAttempt, Task, db
from services import practice_access as access
from services.practice_materials import paper
from services.practice_versions import desktop_listening_section, prepared, version


def reviewable(stamp):
    if not stamp:
        return False
    days = current_app.config.get("PRACTICE_REVIEW_DAYS")
    return not days or datetime.utcnow() - timedelta(days=days) <= stamp


def _review(kind, task, submission, data):

    test_id = submission.get("test_id")
    if not test_id or test_id != (
        task.reading_test_id if kind == "reading" else task.listening_exercise_id
    ):
        return None
    jijing = kind == "listening" and task.listening_resource_type == "jijing"
    scope = None if jijing else access.task_scope(task, kind)
    query = PracticeSubmissionAttempt.query.filter_by(
        kind=kind, task_id=task.id, test_id=test_id, attempt_number=submission["attempt_count"]
    )
    if request.endpoint == "practice_history.practice_history_attempt":
        query = query.filter_by(id=request.view_args["attempt_id"])
    elif data.get("attempt_id"):
        query = query.filter_by(id=data["attempt_id"])
    attempt = query.one_or_none()
    if not attempt or (scope or 0) != (attempt.scope_number or 0):
        return None
    data["attempt_id"] = attempt.id
    row = PracticeRound.query.filter_by(attempt_id=attempt.id).one_or_none()
    if not row or not row.material_version:
        return None
    data["material_version"] = row.material_version
    if g.get("desktop_material_unavailable"):
        data["review_unavailable"] = "material_changed"
        return None
    if jijing:
        from services.exam_sprint_store import resolve_listening_part_path
        from services.jijing_draft import material_version

        root = Path(current_app.static_folder) / "listening_jijing"
        path = resolve_listening_part_path(current_app.root_path, root, test_id)
        if row.student_id != access.account_profile().id or not path or not path.exists():
            return None
        raw = path.read_bytes()
        if material_version(raw) != row.material_version:
            data["review_unavailable"] = "material_changed"
            return None
        return json.loads(raw)
    payload = current_app.extensions["practice_loaders"][kind](test_id)[0]
    if not payload:
        return None
    source = payload
    desktop_section = request.endpoint in {
        "practice_desktop.listening_submit",
        "practice_desktop.listening_submission",
    }
    if desktop_section:
        payload, current_version = desktop_listening_section(payload, scope)
    else:
        payload = prepared(payload, kind)
        current_version = version(payload, kind, scope)
    if current_version != row.material_version:
        data["review_unavailable"] = "material_changed"
        return None
    review = paper(payload, kind, review=True, scope=scope or 0)
    if desktop_section:
        from services.desktop_listening import project

        projected = project(review, task, scope, row.material_version)
        if current_app.testing and current_app.extensions.get("desktop_listening_approvals"):
            from services.desktop_listening_clips import attach

            return attach(data, task, row, source, payload, projected)
        return projected
    return review


def receipt(response):
    """Legacy latest, immutable history, fresh submit and retry share the same release policy."""
    endpoint = request.endpoint
    if response.status_code != 200 or endpoint not in {
        "practice_desktop.listening_submission",
        "practice_desktop.listening_submit",
        "practice_desktop.reading_submission",
        "practice_desktop.reading_submit",
        "api_reading_test_submission",
        "api_listening_test_submission",
        "api_reading_test_submit",
        "api_listening_test_submit",
        "api_listening_jijing_submission",
        "api_listening_jijing_submit",
        "practice_history.practice_history_attempt",
    }:
        return response
    data = response.get_json(silent=True) or {}
    sub = data.get("submission")
    if not sub or not data.get("ok") or not access.account_profile():
        return response
    task = db.session.get(Task, sub["task_id"])
    kind = data.get("kind") or ("reading" if "reading" in endpoint else "listening")
    if not access.owns(task, access.account_profile()) or not reviewable(
        datetime.fromisoformat(sub["submitted_at"]) if sub.get("submitted_at") else None
    ):
        response.set_data(current_app.json.dumps(dict(ok=False, error="review_unavailable")))
        response.status_code = 403
        return response
    # Native clients consume their existing scoped result rows.
    if not hasattr(request, "current_api_user"):
        data["review"] = _review(kind, task, sub, data)
        if not data["review"]:
            data.setdefault("review_unavailable", "version_unverified")
        response.set_data(current_app.json.dumps(data))
    return response
