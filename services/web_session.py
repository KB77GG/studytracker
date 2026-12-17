"""Change who this browser is: shared by password login, mini-program QR login, sign-out and
the classroom room, so every identity change clears the same things."""

from __future__ import annotations

from flask import session
from flask_login import login_user, logout_user

from services import practice_materials

CLASSROOM_COOKIE_NAME = "classroom_unlocked"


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
