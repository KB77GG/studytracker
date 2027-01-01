"""Attach the original evidence only to an authorized receipt, never to an open paper."""

import json
from datetime import datetime, timedelta
from pathlib import Path

from flask import current_app, g, request

from models import PracticeRound, PracticeSubmissionAttempt, Task, db
from services import practice_access as access
from services import practice_legacy as legacy
from services.practice_materials import paper
from services.practice_versions import desktop_listening_section, prepared, version


def reviewable(stamp):
    if not stamp:
        return False
    days = current_app.config.get("PRACTICE_REVIEW_DAYS")
    return not days or datetime.utcnow() - timedelta(days=days) <= stamp


def _legacy_review(kind, task, scope, jijing, attempt, submission, data):
    """Only an authorized web GET for an unversioned, pre-cutover sitting."""
    if request.method != "GET" or request.endpoint not in {
        "api_reading_test_submission",
        "api_listening_test_submission",
        "api_listening_jijing_submission",
        "practice_history.practice_history_attempt",
        "practice_history.practice_history_summary",
    }:
        return None
    record = attempt or getattr(task, kind + "_test_submission")
    if not record or not legacy.before_versions(record.submitted_at):
        return None
    data["review_unavailable"] = "legacy_unavailable"
    test_id = submission["test_id"]
    try:
        if (
            (not attempt and record.attempt_count != submission["attempt_count"])
            or record.submitted_at.isoformat() != submission.get("submitted_at")
            or record.total_count != submission.get("total_count")
            or json.loads(record.results_json) != submission.get("results")
        ):
            return None
        if jijing:
            from services.exam_sprint_store import resolve_listening_part_path

            root = Path(current_app.static_folder) / "listening_jijing"
            path = resolve_listening_part_path(current_app.root_path, root, test_id)
            review = legacy.verified_part(test_id, path.read_bytes(), record) if path else None
        else:
            payload = current_app.extensions["practice_loaders"][kind](test_id)[0]
            if legacy.mismatch(kind, test_id, scope or 0, payload, record):
                return None
            payload = prepared(payload, kind)
            review = paper(payload, kind, review=True, scope=scope or 0)
            # Bind the browser's open page to this response without inventing
            # a material_version on the old receipt.
            data["current_review_version"] = version(payload, kind, scope)
    except (
        AttributeError,
        LookupError,
        OSError,
        TypeError,
        ValueError,
        RecursionError,
        OverflowError,
    ):
        return None
    if review:
        legacy.display_status(submission["results"])
        data.pop("review_unavailable")
    return review


def _review(kind, task, submission, data):

    test_id = submission.get("test_id")
    if not test_id or test_id != (
        task.reading_test_id if kind == "reading" else task.listening_exercise_id
    ):
        return None
    jijing = kind == "listening" and task.listening_resource_type == "jijing"
    scope = None if jijing else access.task_scope(task, kind)
    attempt = PracticeSubmissionAttempt.query.filter_by(
        kind=kind, task_id=task.id, attempt_number=submission["attempt_count"]
    ).one_or_none()
    required = (
        request.view_args["attempt_id"]
        if request.endpoint == "practice_history.practice_history_attempt"
        else data.get("attempt_id")
    )
    if required and (not attempt or attempt.id != required):
        return None
    if attempt and (attempt.test_id != test_id or (scope or 0) != (attempt.scope_number or 0)):
        return None
    row = None
    if attempt:
        data["attempt_id"] = attempt.id
        row = PracticeRound.query.filter_by(attempt_id=attempt.id).one_or_none()
    if not row:
        return _legacy_review(kind, task, scope, jijing, attempt, submission, data)
    if not row.material_version:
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
        from services.desktop_listening_clips import attach

        projected = project(review, task, scope, row.material_version)
        return attach(data, task, row, source, payload, projected)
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
        "practice_history.practice_history_summary",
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
