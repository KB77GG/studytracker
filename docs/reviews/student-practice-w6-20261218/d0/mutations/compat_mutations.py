"""Counterexamples for the W6 D0.1 compatibility baseline (applied to the candidate only).

    compat_baseline.py --worktree --mutation NAME

Each mutation is a deliberate regression injected into the candidate's app object inside the
isolated child (hooks registered after the app is built; no file of the product is changed).
compat_baseline must report it as UNEXPECTED and exit 1, even though C1 (a KNOWN_ISSUE that
alone exits 2) is present in the same run.
"""

from __future__ import annotations

import json
import re

SUBMIT = re.compile(r"/api/reading/test/[^/]+/submit")


def _rewrite_json(response, change):
    data = response.get_json(silent=True)
    if data is None:
        return response
    change(data)
    response.set_data(json.dumps(data, ensure_ascii=False))
    return response


def web_submit_500(app):
    """Web reading submit (session cookie, no Bearer) answers 500 instead of 200."""
    from flask import abort, request

    @app.before_request
    def _mutation():
        if request.method == "POST" and SUBMIT.fullmatch(request.path) and not request.headers.get("Authorization"):
            abort(500)


def mp_today_drops_tasks(app):
    """Mini program today list loses its top-level ``tasks`` key."""
    from flask import request

    @app.after_request
    def _mutation(response):
        if request.path == "/api/miniprogram/student/tasks/today":
            return _rewrite_json(response, lambda data: data.pop("tasks", None))
        return response


def teacher_total_plus_one(app):
    """Every total_count a teacher endpoint returns is one higher."""
    from flask import request

    def bump(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "total_count" and isinstance(item, int):
                    value[key] = item + 1
                else:
                    bump(item)
        elif isinstance(value, list):
            for item in value:
                bump(item)

    @app.after_request
    def _mutation(response):
        if request.path.startswith(("/api/miniprogram/teacher/", "/api/staff/")):
            return _rewrite_json(response, bump)
        return response


def reading_submission_plus_one(app):
    """The first successful reading submit also writes one extra reading_test_submission
    row (on a duplicated task row), i.e. the stored reading submission count is one higher."""
    from flask import request
    from sqlalchemy import text

    from models import db

    state = {"done": False}

    @app.after_request
    def _mutation(response):
        if state["done"] or request.method != "POST" or not SUBMIT.fullmatch(request.path):
            return response
        if response.status_code != 200:
            return response
        task_id = (request.get_json(silent=True) or {}).get("task_id")
        if not task_id:
            return response
        run = db.session.execute
        run(
            text(
                "INSERT INTO task (date, student_name, category, detail, status, accuracy, created_by) "
                "SELECT date, student_name, category, detail || ' (dup)', status, accuracy, created_by "
                "FROM task WHERE id = :id"
            ),
            {"id": task_id},
        )
        new_id = run(text("SELECT MAX(id) FROM task")).scalar()
        run(
            text(
                "INSERT INTO reading_test_submission (task_id, student_name, test_id, test_title, "
                "correct_count, total_count, accuracy, ielts_score, completion_rate, duration_seconds, "
                "answers_json, results_json, wrong_numbers_json, attempt_count, submitted_at, created_at, "
                "updated_at) SELECT :new, student_name, test_id, test_title, correct_count, total_count, "
                "accuracy, ielts_score, completion_rate, duration_seconds, answers_json, results_json, "
                "wrong_numbers_json, attempt_count, submitted_at, created_at, updated_at "
                "FROM reading_test_submission WHERE task_id = :id"
            ),
            {"new": new_id, "id": task_id},
        )
        db.session.commit()
        state["done"] = True
        return response


def c1_fix_preview(app):
    """Not a counterexample: the proposed C1 fix (mutations/c1_fix_preview.py). With it the
    baseline must exit 0 (no KNOWN_ISSUE, nothing unexpected)."""
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("w6_d0_c1_fix_preview", Path(__file__).with_name("c1_fix_preview.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.apply()


MUTATIONS = {
    "web_submit_500": web_submit_500,
    "mp_today_drops_tasks": mp_today_drops_tasks,
    "teacher_total_plus_one": teacher_total_plus_one,
    "reading_submission_plus_one": reading_submission_plus_one,
    "c1_fix_preview": c1_fix_preview,
}


def apply(app, name):
    MUTATIONS[name](app)
