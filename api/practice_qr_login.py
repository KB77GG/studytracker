"""Mini-program QR login for the practice website; off unless PRACTICE_QR_LOGIN_ENABLED.

Browser actions (session cookie, CSRF and same-origin checks): create, status, consume,
browser/cancel. Mini-program actions (Bearer, strictly a student): scan, confirm, cancel.
The logic lives in services/practice_qr_login.py; routes only parse, call and answer.
"""

from flask import Blueprint, jsonify, request

from api.auth_utils import require_api_user
from models import User, db
from services import practice_channel
from services import practice_qr_login as qr
from services.classroom_passcode import client_key
from services.web_session import finish

practice_qr_login_bp = Blueprint("practice_qr_login", __name__, url_prefix="/api/practice/qr-login")


def _body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _slow(action: str, *keys: str) -> None:
    if qr.limited(action, *keys):
        raise qr.QrLoginError("rate_limited", "操作太频繁，请稍后再试", 429)


def _phone_keys() -> tuple[str, str]:
    return f"user:{request.current_api_user.id}", "ip:" + client_key()


@practice_qr_login_bp.errorhandler(qr.QrLoginError)
def refused(error):
    db.session.rollback()
    return jsonify(ok=False, error=error.code, message=error.message), error.status


@practice_qr_login_bp.after_request
def private(response):
    response.headers["Cache-Control"] = "private, no-store, max-age=0"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.vary.update(("Cookie", "Authorization"))
    return response


# ---- browser ----


@practice_qr_login_bp.post("/create")
def create():
    qr.check_browser_write()
    _slow("create", *qr.browser_keys())
    return jsonify(ok=True, **qr.create(_body().get("next")))


@practice_qr_login_bp.get("/status")
def status():
    _slow("status", *qr.browser_keys())
    return jsonify(ok=True, **qr.status(request.args.get("ticket")))


@practice_qr_login_bp.post("/consume")
def consume():
    qr.check_browser_write()
    _slow("consume", *qr.browser_keys())
    target = qr.consume(_body().get("ticket"))
    return finish(jsonify(ok=True, redirect=target))


@practice_qr_login_bp.post("/browser/cancel")
def browser_cancel():
    qr.check_browser_write()
    _slow("cancel", *qr.browser_keys())
    return jsonify(ok=True, **qr.cancel_browser(_body().get("ticket")))


# ---- mini program ----


@practice_qr_login_bp.post("/scan")
@require_api_user(User.ROLE_STUDENT)
def scan():
    _slow("scan", *_phone_keys())
    return jsonify(ok=True, **qr.scan(_body().get("code")))


@practice_qr_login_bp.post("/confirm")
@require_api_user(User.ROLE_STUDENT)
def confirm():
    _slow("confirm", *_phone_keys())
    return jsonify(ok=True, **qr.confirm(_body().get("code")))


@practice_qr_login_bp.post("/cancel")
@require_api_user(User.ROLE_STUDENT)
def cancel():
    _slow("cancel", *_phone_keys())
    return jsonify(ok=True, **qr.cancel_phone(_body().get("code")))


@practice_qr_login_bp.app_context_processor
def login_entry():
    """``practice_qr_login_entry()`` for templates/login.html; None hides the option. The
    desktop app has a switch of its own, which its entrance asks first."""
    return {
        "practice_qr_login_entry": qr.entry,
        "practice_desktop_qr": practice_channel.qr_offered,
    }
