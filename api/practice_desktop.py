"""One dedicated entrance, using the existing web session and desk projections."""

import re

from flask import Blueprint, g, make_response, redirect, render_template, request

from api import desktop_exam, desktop_listening, desktop_reading, desktop_words, study_desk
from services import practice_access, practice_channel, web_session
from services.desktop_exam import replaced_exam, running

HOME = "/practice/desktop/"
desktop = Blueprint("practice_desktop", __name__, url_prefix=HOME)
desktop_words.register(desktop)
desktop_exam.register(desktop)
for kind, routes in (("reading", desktop_reading), ("listening", desktop_listening)):
    desktop.add_url_rule(routes.PATH, kind, routes.page)
    desktop.add_url_rule(routes.PATH + "/submission", kind + "_submission", routes.submission)
    desktop.add_url_rule(routes.PATH + "/submit", kind + "_submit", routes.submit, methods=["POST"])
desktop.add_url_rule(
    desktop_listening.PATH + "/audio/<version>", "listening_audio", desktop_listening.audio
)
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
    if (
        endpoint in _READS
        and request.query_string
        and not (
            endpoint == "practice_history.practice_history" and request.query_string == b"limit=10"
        )
    ):
        return practice_access.deny("invalid_parameters", 400)
    if endpoint in {
        "practice_desktop.exam_post",
        "practice_desktop.words_post",
        "practice_desktop.reading_submit",
        "practice_desktop.listening_submit",
    }:
        if request.method != "POST":
            return "", 405
    elif endpoint in {
        "practice_desktop.exam",
        "practice_desktop.words_get",
        "practice_desktop.listening",
        "practice_desktop.listening_submission",
    }:
        if request.method != "GET":
            return "", 405
    elif request.method not in {"GET", "HEAD"}:
        return "", 405

    error = practice_channel.denial()
    if error:
        if endpoint == "practice_desktop.entry":
            if error == "login_required":
                return render_template("login.html", next_url=HOME, desktop_home=HOME)
            return render_template("practice/desktop_closed.html", reason=error), 403
        if endpoint in {"practice_desktop.reading", "practice_desktop.listening"} or (
            endpoint == "practice_desktop.words_get" and not request.view_args["op"]
        ):
            return redirect(HOME)
        return practice_access.deny(error, 401 if error == "login_required" else 403)
    if not endpoint.startswith("practice_desktop.exam"):
        profile = practice_access.account_profile()
        active = running(profile.id)
        if endpoint == "practice_desktop.entry" and (exam := active or replaced_exam(profile.id)):
            return redirect(HOME + f"exams/{exam}")
        if active:
            return practice_access.deny("exam_active",409)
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
