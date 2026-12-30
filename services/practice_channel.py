"""Admission to the dedicated, local student desktop. No grants to other channels."""

import re

from flask import current_app, request, session
from flask_login import current_user

from models import User
from services import practice_access

CAPABILITIES = frozenset({"entry", "eligibility", "pause", "min_version", "qr", "dual_list"})
CLIENT = "X-StudyTracker-Client"
HOME = "/practice/desktop/"
WEB, DESKTOP = "web", "desktop"

# Why nothing new begins in the app: status of its pages and of its data.
CLOSED = {"desktop_paused": (503, 403), "client_upgrade_required": (426, 426)}

# SemVer core and numeric prerelease identifiers cannot contain leading zeroes.
_NUMBER = r"(?:0|[1-9][0-9]*)"
_PRE = rf"(?:{_NUMBER}|[0-9]*[a-zA-Z-][a-zA-Z0-9-]*)"
_VERSION = re.compile(
    rf"{_NUMBER}\.{_NUMBER}\.{_NUMBER}(?:-{_PRE}(?:\.{_PRE})*)?"
    r"(?:\+[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*)?"
)


def dedicated_host():
    """Only an explicitly reserved loopback server. Never trust forwarded host headers."""
    config = current_app.config
    host = config.get("PRACTICE_DESKTOP_HOSTS")
    if not isinstance(host, str) or (not enabled() and CLIENT not in request.headers):
        return False
    match = re.fullmatch(r"(https://)?(127\.0\.0\.1:([1-9][0-9]{3,4}))", host)
    return bool(
        match
        and 1024 <= int(match[3]) <= 65535
        and request.scheme == ("https" if match[1] else "http")
        and request.headers.get("Host") == match[2]
    )


def enabled():
    return current_app.config.get("PRACTICE_DESKTOP_ENABLED") is True


def admits(user_id):
    """Whether this account may use the desktop app at all, whatever the current request is."""
    users = practice_access.pilot_ids("PRACTICE_DESKTOP_USER_IDS")
    return enabled() and user_id is not None and str(user_id) in users


def qr_offered():
    """Whether students of the app may sign in by QR code. Its switch is not the website's."""
    return (
        enabled()
        and current_app.config.get("PRACTICE_DESKTOP_QR_ENABLED") is True
        and bool(practice_access.pilot_ids("PRACTICE_DESKTOP_USER_IDS"))
    )


def _client():
    """The version which the app says it has, or None when the request is not from the app."""
    name, _, version = request.headers.get(CLIENT, "").partition("/")
    return version if name == "desktop" else None


def _order(version):
    """What SemVer compares, or None when this is no version. Build metadata does not count."""
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        return None
    core, _, pre = version.partition("+")[0].partition("-")
    # Without leading zeroes the longer number is the larger one, however long it may be.
    parts = [(0, len(p), p) if p.isdigit() else (1, 0, p) for p in pre.split(".")]
    return [(len(n), n) for n in core.split(".")], not pre, parts


def marked():
    return enabled() and _order(_client()) is not None


def compatibility():
    """Public channel state, never a grant or a lookup of the current student."""
    version = _client()
    if not version or len(version) > 128 or _order(version) is None:
        return None
    status = (closed() or "ready") if enabled() else "disabled"
    return dict(protocol=1, channel=DESKTOP, version=version, status=status)


def current():
    """The channel of a request from a computer. On the ordinary hosts a marker means nothing."""
    return DESKTOP if dedicated_host() and marked() else WEB


def outdated():
    """Whether this app is older than the oldest one still in use. The unreadable counts as old."""
    least = current_app.config.get("PRACTICE_DESKTOP_MIN_VERSION")
    if least in ("", None) or not enabled() or _client() is None:
        return False
    mine, least = _order(_client()), _order(least)
    return mine is None or least is None or mine < least


def version():
    """This app's version, and the newest one if the operator has named one that is newer."""
    newest = current_app.config.get("PRACTICE_DESKTOP_LATEST_VERSION")
    mine, latest = _order(_client()), _order(newest)
    return _client(), newest if latest and mine < latest else None


def paused():
    """Whether the operator holds the app back. Only the exact value False lets it go on."""
    held = current_app.config.get("PRACTICE_DESKTOP_ADMISSION_PAUSED", False) is not False
    return held and enabled()


def closed():
    """Why nothing new may begin in the app just now, or None. What has begun goes on."""
    if paused():
        return "desktop_paused"
    return "client_upgrade_required" if outdated() else None


def web_student_context():
    return (
        "Authorization" not in request.headers
        and not hasattr(request, "current_api_user")
        and "miniprogram" not in request.user_agent.string.lower()
        and not practice_access.classroom()
        and not practice_access.legacy_classroom()
    )


def denial():
    """A missing session may log in. A stale session must first sign out."""
    if not web_student_context():
        return "desktop_students_only"
    if current_user.is_anonymous and not session.get("_user_id"):
        return "login_required"
    if not current_user.is_active or current_user.role != User.ROLE_STUDENT:
        return "desktop_students_only"
    profile = practice_access.account_profile()
    if not profile or str(profile.user_id) not in practice_access.pilot_ids(
        "PRACTICE_DESKTOP_USER_IDS"
    ):
        return "desktop_not_enabled"
    owner = request.headers.get("X-Practice-Owner")
    if owner is not None and owner != practice_access.owner_key():
        return "desktop_owner_changed"
    return None
