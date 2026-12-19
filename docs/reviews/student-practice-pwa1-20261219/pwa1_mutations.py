"""PWA-1 counterexamples for ``pwa1_compare.py`` (candidate child only).

    pwa1.py check ... (runs all four)   or   pwa1_compare.py --worktree --mutation NAME

Each one is a deliberate regression registered on the candidate's app object inside the
isolated child, after the app is built. No product file is changed. The comparison must
report it as UNEXPECTED and exit 1, and name the scenario it was caught in.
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


def apply(app, name):
    MUTATIONS[name](app)
