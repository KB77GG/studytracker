"""One dedicated entrance, using the existing web session and desk projections."""

import re

from flask import (
    Blueprint,
    after_this_request,
    g,
    make_response,
    redirect,
    render_template,
    request,
)

from api import (
    desktop_exam,
    desktop_listening,
    desktop_reading,
    desktop_words,
    student_passwords,
    study_desk,
)
from services import practice_access, practice_channel, practice_qr_login, web_session
from services.desktop_exam import begun, next_paper, replaced_exam, running

HOME = practice_channel.HOME
desktop = Blueprint("practice_desktop", __name__, url_prefix=HOME)
desktop.record_once(practice_channel.install_proxy)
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
_QR = {
    "practice_qr_login.create",
    "practice_qr_login.status",
    "practice_qr_login.consume",
    "practice_qr_login.browser_cancel",
}
_PAGES = {"practice_desktop.exam", "practice_desktop.reading", "practice_desktop.listening", "practice_desktop.password"}
# What a page which is open needs to finish its work. Word study refuses new batches itself.
_FINISH = {
    "api_practice_identity",
    "practice_desktop.reading_submission",
    "practice_desktop.reading_submit",
    "practice_desktop.listening_audio",
    "practice_desktop.listening_submission",
    "practice_desktop.listening_submit",
    "practice_desktop.words_audio",
    "practice_desktop.words_post",
}
_UI = re.compile(
    r"/static/(?:brand|css|js|vendor)/[a-zA-Z0-9_/-]+\.(?:css|js|svg|png|jpg|json|woff2)"
)


def _protocol(response):
    response.headers["X-StudyTracker-Desktop"] = "1"
    # A capable release must see BOTH the student's opt-in and the usual
    # admission checks on the redirected GET. Keep the Flask session transient.
    if getattr(request, "desktop_resume", False):
        if (
            request.endpoint == "login"
            and request.method == "POST"
            and response.status_code == 302
            and response.location == HOME
            and request.form.getlist("keep_login") == ["1"]
        ):
            response.headers["X-Desktop-Resume"] = "requested"
        elif request.endpoint == "practice_desktop.entry" and getattr(request, "desktop_admitted", False):
            response.headers["X-Desktop-Resume"] = "admitted"
    return response


@desktop.get("/compat", provide_automatic_options=False)
def compat():
    """Supervisor preflight, with no ambient credentials, before any admission checks."""
    if (
        request.method != "GET"
        or request.query_string
        or any(name in request.headers for name in ("Cookie", "Authorization"))
    ):
        return "", 404
    state = practice_channel.compatibility()
    if state is None:
        return "", 404
    response = make_response(state)
    response.cache_control.no_store = True
    return _protocol(response)


def _not_found():
    # A protected paper-page denial normally renders regular-site navigation.
    # The desktop origin must not offer that navigation, even on errors.
    response = make_response("", 404)
    response.cache_control.no_store = True
    return response


@desktop.before_app_request
def dedicated_server():
    """Run before existing material and blueprint checks. Only this server reserves paths."""
    endpoint = request.endpoint
    if practice_channel.reserved_host():
        if not practice_channel.dedicated_host() or (
            endpoint != "practice_desktop.compat" and not practice_channel.enabled()
        ):
            return _not_found()
    elif request.blueprint == "miniprogram" or endpoint in _PHONE:
        return None
    elif not practice_channel.dedicated_host():
        if request.blueprint == desktop.name:
            g.protected_material = True
            return "", 404
        return None
    if endpoint == "practice_desktop.compat":
        return None
    if endpoint == "static" and _UI.fullmatch(request.path):
        return None
    if endpoint in _QR and practice_channel.qr_offered():
        if not practice_channel.marked():
            return practice_access.deny("channel_mismatch", 409)
        if request.is_secure:
            after_this_request(_protocol)
        return None if practice_channel.web_student_context() else ("", 403)
    if endpoint not in _READS and endpoint != "login" and request.blueprint != desktop.name:
        return _not_found()
    g.protected_material = True
    if not practice_channel.marked():
        if practice_channel.outdated():
            return _refuse(practice_channel.closed())
        return practice_access.deny("desktop_client_required") if endpoint in _READS else ("", 404)
    if request.is_secure:
        after_this_request(_protocol)
    if endpoint in {"login", "practice_desktop.entry"}:
        request.desktop_resume = (
            practice_channel.reserved_host()
            and request.headers.get("X-StudyTracker-Resume") == "1"
            and not practice_channel.closed()
        )
    if endpoint == "practice_desktop.logout":
        return None
    if endpoint == "login":
        if request.method != "POST":
            return redirect(HOME)
        if not practice_channel.web_student_context():
            return "", 403
        request.desktop_home = HOME
        # A failed password attempt renders login.html in the same POST.
        # Keep the exam recovery form on the current admission notice.
        request.desktop_closed = practice_channel.closed()
        return None
    if (
        endpoint in _READS
        and request.query_string
        and not (
            endpoint == "practice_history.practice_history" and request.query_string == b"limit=10"
        )
    ):
        return practice_access.deny("invalid_parameters", 400)
    if endpoint == "practice_desktop.password":
        if request.headers.get("X-StudyTracker-Password") != "1" or request.query_string:
            return _not_found()
        if request.method not in {"GET", "POST"}:
            return "", 405
    elif endpoint in {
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

    error, closed = practice_channel.denial(), practice_channel.closed()
    if error:
        if endpoint == "practice_desktop.entry":
            if error == "login_required":
                if closed:
                    practice_qr_login.abandon()  # opening the channel again must not revive it
                    return _refuse(closed)
                return render_template("login.html", next_url=HOME, desktop_home=HOME)
            return render_template("practice/desktop_closed.html", reason=error), 403
        if error == "login_required" and endpoint in {
            "practice_desktop.exam", "practice_desktop.exam_post",
        }:
            # A password change can invalidate the old window after the deadline.
            # This is never a receipt and must not release the exam lock.
            if endpoint == "practice_desktop.exam":
                response = make_response(render_template("practice/desktop_closed.html", reason=error), 401)
            else:
                response = make_response(*practice_access.deny(error, 401))
            response.headers["X-Desktop-Exam"] = "login_required"
            return response
        if endpoint != "practice_desktop.exam" and _page():
            return redirect(HOME)
        return practice_access.deny(error, 401 if error == "login_required" else 403)
    profile = practice_access.account_profile()
    if not endpoint.startswith("practice_desktop.exam"):
        active = running(profile.id)
        if endpoint == "practice_desktop.entry" and (exam := active or replaced_exam(profile.id)):
            if not closed or begun(profile.id, exam):
                return redirect(HOME + f"exams/{exam}")
        if active and endpoint == "practice_desktop.password":
            return redirect(HOME)
        if active:
            return practice_access.deny("exam_active", 409)
    if closed and not _goes_on(profile):
        return _refuse(closed, next_paper(profile.id))
    request.desktop_admitted = True
    return None


def _page():
    """Whether this opens a page of its own, so that a refusal leads back to the entrance."""
    words = request.endpoint == "practice_desktop.words_get" and not request.view_args["op"]
    return words or request.endpoint in _PAGES


def _goes_on(profile):
    """Nothing new begins while the channel is closed. An exam or an open page goes on."""
    if request.endpoint.startswith("practice_desktop.exam"):
        return begun(profile.id, request.view_args["sid"])
    return request.endpoint in _FINISH or (
        request.endpoint == "practice_desktop.words_get" and not _page()
    )


def _refuse(reason, paper=None):
    """``paper``: the student was in an exam and got another paper, which may still begin."""
    page, data = practice_channel.CLOSED[reason]
    if request.endpoint == "practice_desktop.entry":
        return render_template("practice/desktop_closed.html", reason=reason, paper=paper), page
    if _page():
        return redirect(HOME)
    return practice_access.deny(reason, data)


@desktop.get("/")
def entry():
    if request.query_string:
        return redirect(HOME)
    version = practice_channel.version()
    # Old installers cannot navigate to this page. This opt-in is for display only.
    request.desktop_password = request.headers.get("X-StudyTracker-Password") == "1"
    return study_desk.page(app_window=True, desktop_home=HOME, desktop_version=version)


@desktop.route("/password", methods=["GET", "POST"], provide_automatic_options=False)
def password():
    after_this_request(student_passwords.private_page)
    return student_passwords.student_form(desktop_home=HOME)


@desktop.get("/logout")
def logout():
    web_session.end()
    return web_session.finish(redirect(HOME))
