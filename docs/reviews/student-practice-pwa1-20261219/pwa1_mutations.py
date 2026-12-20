"""PWA-1 counterexamples for ``pwa1_compare.py`` (candidate child only).

    pwa1.py check ... (runs all four)   or   pwa1_compare.py --worktree --mutation NAME

Each one is a deliberate regression registered on the candidate's app object inside the
isolated child, after the app is built. No product file is changed. The comparison must
report it as UNEXPECTED and exit 1, and name the scenario it was caught in.

PWA-1.2 adds browser counterexamples (BROWSER_MUTATIONS / BROWSER_EXPECT), applied to the
serving child of ``pwa1.py browser --mutation NAME``: a wrong student score or wrong-question
order with the teacher's view left correct, and a mock reading page that loses its answers on
reload or restarts its clock. The named cases must fail with the named assertion.
"""

from __future__ import annotations

import json
import re

READING_LINK = re.compile(r"(/reading/test/[^?]+\?[^#]*?\bpassage=)2\b")


def install_flag_leaks(app):
    """With install switched on, a page of a student OUTSIDE the pilot gets the manifest link."""
    from flask import current_app, request

    from api import study_desk

    @app.after_request
    def _mutation(response):
        if (current_app.config.get("PRACTICE_INSTALL_ENABLED") is True and request.path == "/practice"
                and response.mimetype == "text/html" and not study_desk.participant()):
            body = response.get_data(as_text=True)
            response.set_data(body.replace("</head>", '<link rel="manifest" href="/practice/app/manifest.webmanifest"></head>', 1))
        return response


def old_link_wrong_passage(app):
    """After signing in from an old Cambridge link, the student lands on passage 1, not 2."""
    from flask import request

    @app.after_request
    def _mutation(response):
        if request.path == "/login" and request.method == "POST" and response.status_code in (301, 302, 303):
            response.headers["Location"] = READING_LINK.sub(r"\g<1>1", response.headers.get("Location", ""))
        return response


def today_value_changed(app):
    """The mini program home list keeps every field, but one task's value changes."""
    from flask import request

    @app.after_request
    def _mutation(response):
        if request.path == "/api/miniprogram/student/tasks/today" and response.status_code == 200:
            data = response.get_json(silent=True)

            def bump(node):
                if isinstance(node, dict):
                    if "planned_minutes" in node and isinstance(node["planned_minutes"], int):
                        node["planned_minutes"] += 5
                        return True
                    return any(bump(v) for v in node.values())
                if isinstance(node, list):
                    return any(bump(v) for v in node)
                return False

            if data is not None and bump(data):
                response.set_data(json.dumps(data, ensure_ascii=False))
        return response


def c1_error_only_when_on(app):
    """The legacy teacher/parent wrong count is off by one, only while the pilot desk is on."""
    from flask import current_app, request

    @app.after_request
    def _mutation(response):
        if current_app.config.get("PRACTICE_DESK_ENABLED") is not True or response.status_code != 200:
            return response
        if not re.fullmatch(r"/api/miniprogram/(teacher/homework/\d+/result|parent/.+)", request.path):
            return response
        data = response.get_json(silent=True)

        def shift(node):
            changed = False
            if isinstance(node, dict):
                for key, value in node.items():
                    if key == "wrong_count" and isinstance(value, int):
                        node[key] = value + 1
                        changed = True
                    else:
                        changed = shift(value) or changed
            elif isinstance(node, list):
                for value in node:
                    changed = shift(value) or changed
            return changed

        if data is not None and shift(data):
            response.set_data(json.dumps(data, ensure_ascii=False))
        return response


MUTATIONS = {
    "install_flag_leaks": install_flag_leaks,
    "old_link_wrong_passage": old_link_wrong_passage,
    "today_value_changed": today_value_changed,
    "c1_error_only_when_on": c1_error_only_when_on,
}
# What each counterexample must be caught as: (preset, a scenario-name pattern).
EXPECT = {
    "install_flag_leaks": ("F5", r"pwa1_probe\.c\.practice\b"),
    "old_link_wrong_passage": ("F0", r"pwa1_probe\.old_link\.reading\.after_login"),
    "today_value_changed": ("F0", r"pwa1_probe\.[ac]\.mp\.today"),
    "c1_error_only_when_on": ("F5", r"compat_probe\.c1\."),
}


# ---- Browser counterexamples (PWA-1.2) ------------------------------------------------------
# For ``pwa1.py browser --mutation NAME``: applied to the serving child only, so the browser
# cases run against a backend with one deliberate regression. Kept apart from MUTATIONS and
# EXPECT above, which the comparison and ``pwa1.py check`` iterate unchanged.

STUDENT_TASK = re.compile(r"/api/miniprogram/student/tasks/\d+")
EXAM_READING = re.compile(r"/exam/(\d+)/session/([^/]+)/reading")
RESULT_KEYS = ("reading_test_result", "listening_test_result")


def _student_result(change):
    """Change the student's own task result only; the teacher's view stays correct."""

    def install(app):
        from flask import request

        @app.after_request
        def _mutation(response):
            if (request.method == "GET" and STUDENT_TASK.fullmatch(request.path)
                    and response.status_code == 200):
                data = response.get_json(silent=True)
                task = data.get("task") if isinstance(data, dict) else None
                results = [task[k] for k in RESULT_KEYS if isinstance(task, dict) and isinstance(task.get(k), dict)]
                if results and any([change(r) for r in results]):
                    response.set_data(json.dumps(data, ensure_ascii=False))
            return response

    return install


def _reverse_wrong(result) -> bool:
    wrong = result.get("wrong_numbers")
    if isinstance(wrong, list) and len(wrong) > 1:
        result["wrong_numbers"] = wrong[::-1]
        return True
    return False


def _one_more_correct(result) -> bool:
    if isinstance(result.get("correct_count"), int):
        result["correct_count"] += 1
        return True
    return False


# Runs first in the reading page, and only when that page is reloaded: the saved answers
# (local copy and server draft) are not offered back. Opening the page by its link is untouched.
FORGET_ON_RELOAD = (
    "<script>(function(){try{var n=performance.getEntriesByType('navigation')[0];"
    "if(!n||n.type!=='reload')return;"
    "Object.keys(localStorage).forEach(function(k){if(k.indexOf('mock_exam_answers_')===0||k.indexOf('paper-v2:')===0)localStorage.removeItem(k);});"
    "var f=window.fetch;window.fetch=function(u,o){var m=String((o&&o.method)||'GET').toUpperCase();"
    "if(m==='GET'&&String((u&&u.url)||u).indexOf('/draft/reading')>=0)"
    "return Promise.resolve(new Response('{\"ok\":true,\"answers\":{}}',{status:200,headers:{'Content-Type':'application/json'}}));"
    "return f.apply(this,arguments);};}catch(e){}})();</script>"
)


def exam_reload_loses_answers(app):
    """Reloading the mock reading page drops the answers already given."""
    from flask import request

    @app.after_request
    def _mutation(response):
        if (request.method == "GET" and EXAM_READING.fullmatch(request.path) and response.status_code == 200
                and response.mimetype == "text/html"):
            body = response.get_data(as_text=True)
            if "<head>" in body:
                response.set_data(body.replace("<head>", "<head>" + FORGET_ON_RELOAD, 1))
        return response


def exam_timer_resets(app):
    """Reopening the mock reading page starts its clock again (the section start is forgotten)."""
    from flask import request

    @app.before_request
    def _mutation():
        match = EXAM_READING.fullmatch(request.path)
        if request.method != "GET" or not match:
            return None
        from models import MockExamSession, db

        sess = MockExamSession.query.filter_by(exam_id=int(match.group(1)), access_token=match.group(2)).first()
        if sess is not None and sess.reading_started_at and not sess.reading_submitted_at:
            sess.reading_started_at = None
            sess.reading_deadline_at = None
            db.session.commit()
        return None


BROWSER_MUTATIONS = {
    "student_wrong_order": _student_result(_reverse_wrong),
    "student_correct_plus_one": _student_result(_one_more_correct),
    "exam_reload_loses_answers": exam_reload_loses_answers,
    "exam_timer_resets": exam_timer_resets,
}
# What each browser counterexample must be caught as: the cases to run, and for each case
# that must fail, the assertion message it must fail with. Every other case run must pass.
BROWSER_EXPECT = {
    "student_wrong_order": ("S3,S9,S10,S11,S12", {
        "S9": r"student wrong question numbers, in order",
        "S11": r"student wrong question numbers, in order",
        "S12": r"student wrong question numbers, in order",
    }),
    "student_correct_plus_one": ("S3,S9,S10,S11,S12", {
        "S9": r"student correct count",
        "S11": r"student correct count",
        "S12": r"student correct count",
    }),
    "exam_reload_loses_answers": ("S8", {"S8": r"answer 6 kept after reload"}),
    "exam_timer_resets": ("S8", {"S8": r"countdown resumes after reload, not reset"}),
}


def apply(app, name):
    (MUTATIONS.get(name) or BROWSER_MUTATIONS[name])(app)
