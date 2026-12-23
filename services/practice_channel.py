"""Admission to the dedicated, local student desktop. No grants to other channels."""

import re

from flask import current_app, request, session
from flask_login import current_user

from models import User
from services import practice_access

CAPABILITIES = frozenset({"entry", "eligibility", "pause"})

# Why nothing new begins in the app: status of its pages and of its data.
CLOSED = {"desktop_paused": (503, 403)}

# SemVer core and numeric prerelease identifiers cannot contain leading zeroes.
_NUMBER = r"(?:0|[1-9][0-9]*)"
_PRE = rf"(?:{_NUMBER}|[0-9]*[a-zA-Z-][a-zA-Z0-9-]*)"
_CLIENT = re.compile(
    rf"desktop/{_NUMBER}\.{_NUMBER}\.{_NUMBER}(?:-{_PRE}(?:\.{_PRE})*)?"
    r"(?:\+[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*)?"
)


def dedicated_host():
    """Only an explicitly reserved loopback server. Never trust forwarded host headers."""
    config = current_app.config
    host = config.get("PRACTICE_DESKTOP_HOSTS")
    if not isinstance(host, str) or request.scheme != "http" or request.headers.get("Host") != host:
        return False
    if not enabled() and "X-StudyTracker-Client" not in request.headers:
        return False
    match = re.fullmatch(r"127\.0\.0\.1:([1-9][0-9]{3,4})", host)
    return bool(match and 1024 <= int(match[1]) <= 65535)


def enabled():
    return current_app.config.get("PRACTICE_DESKTOP_ENABLED") is True


def admits(profile):
    """Whether this student may use the desktop app at all, whatever the current request is."""
    users = practice_access.pilot_ids("PRACTICE_DESKTOP_USER_IDS")
    return enabled() and profile.user_id is not None and str(profile.user_id) in users


def marked():
    return (
        enabled()
        and _CLIENT.fullmatch(request.headers.get("X-StudyTracker-Client", "")) is not None
    )


def paused():
    """Whether the operator holds the app back. Only the exact value False lets it go on."""
    held = current_app.config.get("PRACTICE_DESKTOP_ADMISSION_PAUSED", False) is not False
    return held and enabled()


def closed():
    """Why nothing new may begin in the app just now, or None. What has begun goes on."""
    return "desktop_paused" if paused() else None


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
