"""Resolve a web sign-in within one explicitly selected account namespace."""

import time
from collections import OrderedDict, deque
from math import ceil
from threading import Lock

from models import StudentProfile, User
from services import classroom_passcode

_WINDOW = 600
_LIMIT = 10
_attempts = OrderedDict()
_lock = Lock()


def _account(identifier, by_name):
    if not identifier:
        return None
    if not by_name:
        return User.query.filter_by(username=identifier).first()

    # A name may also be another person's username. Never consult that
    # account, even if this profile is missing or the password is incorrect.
    matches = StudentProfile.query.filter_by(full_name=identifier).limit(2).all()
    if len(matches) != 1 or matches[0].is_deleted:
        return None
    student = matches[0].user
    return student if student and student.role == User.ROLE_STUDENT else None


def _desktop_student(identifier):
    # The app has a single student field. Resolve the pilot identity before
    # checking a password, never retry against another account on failure.
    from services.practice_channel import admits

    candidates = {}
    for by_name in (False, True):
        user = _account(identifier, by_name)
        if user and user.is_active and user.role == User.ROLE_STUDENT and admits(user.id):
            candidates[user.id] = user
    return next(iter(candidates.values())) if len(candidates) == 1 else None


def authenticate(identifier, password, *, by_name, desktop=False):
    """Return the authenticated account and the time until another try is allowed."""
    identifier = identifier.strip()
    user = _desktop_student(identifier) if desktop else _account(identifier, by_name)
    # Both spellings of one account share a budget. Other students on the
    # same network have their own. Keep no submitted text in the cache.
    identity = user.id if user else (by_name, identifier)
    key = hash((classroom_passcode.client_key(), identity))
    with _lock:
        now = time.monotonic()
        recent = _attempts.setdefault(key, deque())
        _attempts.move_to_end(key)
        if len(_attempts) > 10_000:
            _attempts.popitem(last=False)
        while recent and recent[0] <= now - _WINDOW:
            recent.popleft()
        if len(recent) >= _LIMIT:
            return None, ceil(recent[0] + _WINDOW - now)
        # Reserve before the password check, without holding the lock during it.
        recent.append(now)

    try:
        if not user or not user.is_active or not password or not user.check_password(password):
            return None, 0
    except Exception:
        with _lock:
            if now in recent:
                recent.remove(now)
        raise
    with _lock:
        if _attempts.get(key) is recent:
            _attempts.pop(key)
    return user, 0
