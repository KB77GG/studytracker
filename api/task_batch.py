"""Staff page: paste a table, check every row, publish the good rows at once."""

from __future__ import annotations

import secrets

from flask import Blueprint, Response, jsonify, render_template, request, session
from flask_login import current_user

from api.task_planner import invalid_input, planner_error, staff_guard
from services import task_batch_import as batch
from services import task_planner as planner
from services.task_date_gate import beijing_now

task_batch_bp = Blueprint("task_batch", __name__)
task_batch_bp.register_error_handler(planner.TaskPlannerError, planner_error)
task_batch_bp.register_error_handler(ValueError, invalid_input)

TEMPLATE_CSV = (
    "学生,日期,类型,内容,分钟,备注,方式\n"
    "示例学生,明天,阅读,剑18 T2 P1,20,先限时完成再看解析,\n"
    "示例学生,明天,听力,剑18 T2 S1,15,,\n"
    "示例学生,明天,词汇,四级词汇 Day3 1-30,20,,听音写词\n"
    "示例学生,明天,精听,剑18 T2 S1,20,,系统推荐\n"
    "示例学生,明天,题型,剑18 T2 P1 判断,15,,训练节奏\n"
)


@task_batch_bp.before_request
def staff_only():
    return staff_guard("/task-planner/batch", max_bytes=262144)


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise planner.TaskPlannerError("请求内容必须为对象")
    return data


def _args(data):
    return (data.get("text"), data.get("default_date"), data.get("choices"),
            data.get("request_key"))


@task_batch_bp.get("/task-planner/batch")
def page():
    return render_template("task_batch.html")


@task_batch_bp.get("/api/task-batch/bootstrap")
def bootstrap():
    token = session.setdefault("task_planner_csrf", secrets.token_urlsafe(32))
    return jsonify(ok=True, csrf_token=token, today=beijing_now().date().isoformat(),
                   request_key=secrets.token_urlsafe(18), max_rows=batch.MAX_ROWS)


@task_batch_bp.get("/api/task-batch/template.csv")
def template():
    return Response("﻿" + TEMPLATE_CSV, mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=batch-template.csv"})


@task_batch_bp.post("/api/task-batch/preview")
def preview():
    result = batch.build_preview(*_args(_body()), actor_id=current_user.id)
    return jsonify(ok=True, preview=batch.public_preview(result))


@task_batch_bp.post("/api/task-batch/commit")
def commit():
    data = _body()
    try:
        result = batch.commit(*_args(data), data.get("preview_hash"), actor_id=current_user.id)
    except batch.PreviewChanged as changed:
        return jsonify(ok=False, error=changed.code, message=changed.message,
                       preview=changed.preview), changed.status
    return jsonify(ok=True, **result)
