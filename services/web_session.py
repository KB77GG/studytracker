"""Change who this browser is: shared by password login, mini-program QR login, sign-out and
the classroom room, so every identity change clears the same things."""

from __future__ import annotations

import time
from collections import OrderedDict, deque
from math import ceil
from threading import Lock

from flask import session
from flask_login import login_user, logout_user

from services import classroom_passcode, practice_access, practice_materials

CLASSROOM_COOKIE_NAME = "classroom_unlocked"

_attempts = OrderedDict()
_attempt_lock = Lock()


def _password_account(identifier):
    """An exact username always wins. Never try a second account after a password failure."""
    from models import User

    if not identifier:
        return None
    user = User.query.filter_by(username=identifier).first()
    if user is not None:
        return user

    # The same rule as homework ownership also excludes deleted namesakes.
    profile = practice_access.unique_profile(identifier)
    student = profile.user if profile else None
    return student if student and student.role == User.ROLE_STUDENT else None


def authenticate(username, password):
    """Return (user, retry seconds). Other accounts at the same school stay independent."""
    user = _password_account(username)
    # Both spellings refer to one account. Never keep submitted text in the cache.
    key = hash((classroom_passcode.client_key(), user.id if user is not None else username))
    window = classroom_passcode.WINDOW_SECONDS
    with _attempt_lock:
        now = time.monotonic()
        recent = _attempts.setdefault(key, deque())
        _attempts.move_to_end(key)
        if len(_attempts) > 10_000:
            _attempts.popitem(last=False)
        while recent and recent[0] <= now - window:
            recent.popleft()
        if len(recent) >= classroom_passcode.FAILURE_LIMIT:
            return None, ceil(recent[0] + window - now)
        # Reserve before checking so simultaneous requests share the same budget.
        recent.append(now)

    try:
        if not user or not user.is_active or not password or not user.check_password(password):
            return None, 0
    except Exception:
        with _attempt_lock:
            if now in recent:
                recent.remove(now)
        raise
    with _attempt_lock:
        if _attempts.get(key) is recent:
            _attempts.pop(key)
    return user, 0


def _leave() -> None:
    """Drop everything tied to the browser's current identity: name-only practice, the
    classroom room, a mock-exam scope and any QR login it started but did not finish."""
    from services import practice_qr_login  # practice_qr_login imports this module

    practice_qr_login.abandon()
    session.pop("practice_student_name", None)
    practice_materials.close_room()
    practice_materials.clear_exam_scope()


def start(user) -> None:
    """Sign the browser in as ``user``."""
    _leave()
    login_user(user)


def end() -> None:
    """Sign the browser out (also the first step of entering a classroom room)."""
    _leave()
    logout_user()


def finish(response):
    """Drop the pre-room classroom cookie from the response that completes the change."""
    response.delete_cookie(CLASSROOM_COOKIE_NAME)
    return response
