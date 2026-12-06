"""Staff page and JSON API for the shared daily student follow-up board."""

from __future__ import annotations

import secrets

from flask import Blueprint, jsonify, render_template, request, session
from flask_login import current_user

from api.task_planner import invalid_input, planner_error, staff_guard
from services import followup_assign as assign
from services import followup_board as board
from services import followup_catalog
from services import followup_import as importer
from services import task_batch_directory as directory
from services import task_planner as planner

followup_bp = Blueprint("followup", __name__)
followup_bp.register_error_handler(planner.TaskPlannerError, planner_error)


@followup_bp.errorhandler(board.FollowupError)
def followup_error(error):
    from models import db

    db.session.rollback()
    return (
        jsonify(ok=False, error=error.code, message=error.message, current=error.current),
        error.status,
    )


followup_bp.register_error_handler(ValueError, invalid_input)


@followup_bp.before_request
def staff_only():
    return staff_guard("/followup", max_bytes=8 * 1024 * 1024)


@followup_bp.after_request
def private(response):
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise board.FollowupError("请求格式无效")
    return data


@followup_bp.get("/followup")
def page():
    return render_template("followup.html")


@followup_bp.get("/api/followup/board")
def get_board():
    token = session.setdefault("task_planner_csrf", secrets.token_urlsafe(32))
    me = current_user.display_name or current_user.username
    return jsonify(
        ok=True, csrf_token=token, me=me, **board.board(request.args.get("date"), current_user.id)
    )


@followup_bp.get("/api/followup/students")
def students():
    return jsonify(ok=True, students=directory.students(current_user.id))


@followup_bp.post("/api/followup/profile")
def edit_profile():
    data = _body()
    board.update_profile(
        data.get("student_id"),
        data.get("field"),
        data.get("value"),
        data.get("expected"),
        current_user.id,
    )
    return jsonify(ok=True)


@followup_bp.post("/api/followup/day")
def edit_day():
    data = _body()
    board.update_day(
        data.get("student_id"),
        data.get("date"),
        data.get("field"),
        data.get("value"),
        data.get("expected"),
        current_user.id,
    )
    return jsonify(ok=True)


@followup_bp.post("/api/followup/roster")
def edit_roster():
    data = _body()
    board.roster_change(
        data.get("action"), data.get("student_id"), current_user.id, data.get("position")
    )
    return jsonify(ok=True)


@followup_bp.post("/api/followup/routine")
def edit_routine():
    row = board.save_routine(_body(), current_user.id)
    return jsonify(ok=True, id=row.id)


@followup_bp.post("/api/followup/routine/check")
def check_routine():
    data = _body()
    board.check_routine(data.get("id"), data.get("date"), bool(data.get("done")), current_user.id)
    return jsonify(ok=True)


@followup_bp.get("/api/followup/history/<int:student_id>")
def student_history(student_id):
    return jsonify(
        ok=True, **board.history(student_id, current_user.id, request.args.get("days", 7))
    )


@followup_bp.post("/api/followup/import/preview")
def import_preview():
    return jsonify(ok=True, preview=importer.preview(_body(), current_user.id))


@followup_bp.post("/api/followup/import/commit")
def import_commit():
    data = _body()
    return jsonify(ok=True, **importer.commit(data, data.get("preview_hash"), current_user.id))


@followup_bp.post("/api/followup/assign/plan")
def assign_plan():
    data = _body()
    return jsonify(
        ok=True, **assign.plan(data.get("student_ids"), current_user.id, data.get("date"))
    )


@followup_bp.post("/api/followup/assign/catalog")
def assign_catalog():
    return jsonify(ok=True, **followup_catalog.page(_body(), current_user.id))


@followup_bp.post("/api/followup/assign/preview")
def assign_preview():
    return jsonify(ok=True, rows=assign.check(_body().get("rows"), current_user.id))


@followup_bp.post("/api/followup/assign/commit")
def assign_commit():
    data = _body()
    results = assign.publish(data.get("rows"), data.get("fingerprints"), current_user.id)
    return jsonify(ok=True, results=results)
