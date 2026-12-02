"""Staff-only JSON API; UI lives inside the existing /tasks page."""

import secrets

from flask import Blueprint, jsonify, request, session
from flask_login import current_user

from api.task_planner import invalid_input, planner_error, staff_guard
from services import task_batch_directory as directory
from services import task_daily_desk as desk
from services import task_planner as planner
from services.task_date_gate import beijing_now

task_daily_desk_bp = Blueprint("task_daily_desk", __name__)
task_daily_desk_bp.register_error_handler(planner.TaskPlannerError, planner_error)
task_daily_desk_bp.register_error_handler(ValueError, invalid_input)


@task_daily_desk_bp.before_request
def guard():
    return staff_guard("/tasks", max_bytes=524288)


@task_daily_desk_bp.after_request
def private(response):
    response.headers["Cache-Control"] = "private, no-store"
    return response


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("请求格式无效")
    return data


@task_daily_desk_bp.get("/api/task-daily/bootstrap")
def bootstrap():
    return jsonify(
        ok=True,
        today=beijing_now().date().isoformat(),
        actor_id=current_user.id,
        csrf_token=session.setdefault("task_planner_csrf", secrets.token_urlsafe(32)),
        students=directory.students(current_user.id),
        max_rows=desk.MAX_ROWS,
    )


@task_daily_desk_bp.post("/api/task-daily/board")
def board():
    data = _body()
    return jsonify(
        ok=True, **desk.board(data.get("student_ids"), current_user.id, data.get("date"))
    )


@task_daily_desk_bp.post("/api/task-daily/preview")
def preview():
    rows = desk.preview(_body().get("rows"), current_user.id)
    return jsonify(
        ok=True, rows=[dict(desk.public(r), fingerprint=r.get("_fingerprint")) for r in rows]
    )


@task_daily_desk_bp.post("/api/task-daily/commit")
def commit():
    data = _body()
    return jsonify(
        ok=True, results=desk.commit(data.get("rows"), data.get("fingerprints"), current_user.id)
    )


@task_daily_desk_bp.post("/api/task-daily/suggest")
def suggest():
    from services.task_daily_suggestions import suggest as build_suggestion

    return jsonify(ok=True, suggestion=build_suggestion(_body(), current_user.id))
