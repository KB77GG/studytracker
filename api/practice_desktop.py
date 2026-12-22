"""One dedicated entrance, using the existing web session and desk projections."""

import re

from flask import Blueprint, g, make_response, redirect, render_template, request

from api import study_desk
from services import practice_access, practice_channel, web_session

HOME = "/practice/desktop/"
desktop = Blueprint("practice_desktop", __name__, url_prefix=HOME)
_READS = {
    "api_practice_identity",
    "api_practice_tasks",
    "study_desk.library",
    "study_desk.recent",
    "practice_history.practice_history",
    "mock_exam_review.student_mock_exams",
}
_PHONE = {"practice_qr_login.scan", "practice_qr_login.confirm", "practice_qr_login.cancel"}
_UI = re.compile(
    r"/static/(?:brand|css|js|vendor)/[a-zA-Z0-9_/-]+\.(?:css|js|svg|png|jpg|json|woff2)"
)


@desktop.before_app_request
def dedicated_server():
    """Run before existing material and blueprint checks. Only this server reserves paths."""
    endpoint = request.endpoint
    if request.blueprint == "miniprogram" or endpoint in _PHONE:
        return None
    if not practice_channel.dedicated_host():
        if request.blueprint == desktop.name:
            g.protected_material = True
            return "", 404
        return None
    if endpoint == "static" and _UI.fullmatch(request.path):
        return None
    if endpoint not in _READS and endpoint != "login" and request.blueprint != desktop.name:
        # A protected paper-page denial normally renders the regular practice navigation.
        # On the dedicated host there is no regular-site navigation, including on errors.
        response = make_response("", 404)
        response.cache_control.no_store = True
        return response
    g.protected_material = True
    if not practice_channel.marked():
        return practice_access.deny("desktop_client_required") if endpoint in _READS else ("", 404)
    if endpoint == "practice_desktop.logout":
        return None
    if endpoint == "login":
        if request.method != "POST":
            return redirect(HOME)
        if not practice_channel.web_student_context():
            return "", 403
        request.desktop_home = HOME
        return None
    if request.method not in {"GET", "HEAD"}:
        return "", 405

    error = practice_channel.denial()
    if error:
        if endpoint == "practice_desktop.entry":
            if error == "login_required":
                return render_template("login.html", next_url=HOME, desktop_home=HOME)
            return render_template("practice/desktop_closed.html", reason=error), 403
        return practice_access.deny(error, 401 if error == "login_required" else 403)
    request.desktop_admitted = True
    return None


@desktop.get("/")
def entry():
    if request.query_string:
        return redirect(HOME)
    return study_desk.page(app_window=True, desktop_home=HOME)


@desktop.get("/logout")
def logout():
    web_session.end()
    return web_session.finish(redirect(HOME))
