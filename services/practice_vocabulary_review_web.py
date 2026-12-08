"""Read-only presentation for the student's independent web vocabulary review."""

import re

from services import vocabulary_autonomous_review as review
from services.dictation_review import local_date
from services.practice_vocabulary_web import PracticeVocabularyError, owned_task, sanitize_review

DEFAULT_RETURN_URL = "/practice#practiceAssignedTasks"


def return_url(student, value):
    if value in {"/practice", DEFAULT_RETURN_URL}:
        return value
    match = re.fullmatch(r"/practice/vocabulary/tasks/([1-9][0-9]{0,18})", value or "")
    if match:
        try:
            owned_task(student, int(match[1]))
            return value
        except PracticeVocabularyError:
            pass
    return DEFAULT_RETURN_URL


def envelope(student, stage, **data):
    return {
        "ok": True,
        "review_only": True,
        "stage": stage,
        "identity_key": student.identity_key,
        "task": {"id": "review", "title": "今日错词复习"},
        "access": {"can_write": True, "read_only": False, "task_date_state": "today"},
        **data,
    }


def read_state(student):
    """Never claim, expire, detach or advance a session during GET/sync."""
    now = review.utc_naive()
    summary = review.review_summary(student.user, now=now)
    active = review._active_session_for_date(student.user.id, local_date(now))
    if active:
        payload = review.get_review_session(student.user, active.id, active.session_token)
        return envelope(student, "review", summary=summary, review=sanitize_review(payload))
    return envelope(student, "review_home", summary=summary)


def claim_response(student, payload):
    summary = review.review_summary(student.user)
    if payload.get("empty") or not payload.get("session_id"):
        return envelope(student, "review_home", summary=summary, empty=True)
    return envelope(student, "review", summary=summary, review=sanitize_review(payload))
