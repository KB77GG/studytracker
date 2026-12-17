"""Start a browser session for an account: shared by password and mini-program QR login."""

from __future__ import annotations

from flask import session
from flask_login import login_user

from services import practice_materials

CLASSROOM_COOKIE_NAME = "classroom_unlocked"


def start(user) -> None:
    """Leave any classroom room, name-only practice or mock-exam scope behind, then sign in."""
    session.pop("practice_student_name", None)
    practice_materials.close_room()
    practice_materials.clear_exam_scope()
    login_user(user)


def finish(response):
    """Drop the pre-room classroom cookie from the response that completes the sign-in."""
    response.delete_cookie(CLASSROOM_COOKIE_NAME)
    return response
