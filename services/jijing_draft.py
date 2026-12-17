"""Where a jijing page may keep its unsubmitted answers in the browser.

The page stores the draft in localStorage under an opaque key made here, so that a draft
can only come back to the same account, the same task (or free-practice round) and the same
version of the material. The key holds no name, account ID or task token: it is an HMAC of
them under the app secret. Pages without a confirmed owner get no key and keep no draft:
staff, a classroom room, and anonymous free practice are shared screens.
"""

from __future__ import annotations

import hashlib
import hmac

from flask import current_app, g, request
from sqlalchemy import func

from models import ListeningTestSubmission, Task, db
from services import practice_access as access
from services import practice_materials

JIJING = "jijing"


def _attempts(task: Task | None) -> int:
    submission = task.listening_test_submission if task else None
    return int(submission.attempt_count or 0) if submission else 0


def _requested_task(part_id: str, profile) -> Task | None:
    """The task on this page: a valid task link (already checked by the material gate), or a
    task of the signed-in student for this very part."""
    linked = g.get("task_link")
    if linked is not None:
        return linked
    raw = request.args.get("task_id")
    if raw is None or profile is None:
        return None
    try:
        task = db.session.get(Task, int(raw))
    except (TypeError, ValueError):
        return None
    if (
        task is None
        or not access.owns(task, profile)
        or task.listening_resource_type != JIJING
        or task.listening_exercise_id != part_id
    ):
        return None
    return task


def _free_round(profile, part_id: str) -> int:
    """Submissions so far for this part; each one starts a new round, so a redo starts empty."""
    total = (
        db.session.query(func.coalesce(func.sum(ListeningTestSubmission.attempt_count), 0))
        .join(Task, Task.id == ListeningTestSubmission.task_id)
        .filter(
            access.owner_filter(profile),
            Task.listening_resource_type == JIJING,
            Task.listening_exercise_id == part_id,
        )
        .scalar()
    )
    return int(total or 0)


def scope(part_id: str, part_bytes: bytes) -> str | None:
    """The page's draft key, or None when it must neither keep nor restore a draft."""
    if practice_materials.staff() or practice_materials.room_active():
        return None
    profile = access.account_profile()
    task = _requested_task(part_id, profile)
    if task is not None:
        owner = f"profile:{profile.id}" if profile else "link"
        identity = f"{owner}|task:{task.id}|attempt:{_attempts(task)}"
    elif request.args.get("task_id") is not None or profile is None:
        return None  # An unconfirmed task, or nobody to keep it for.
    else:
        identity = f"profile:{profile.id}|free|round:{_free_round(profile, part_id)}"
    version = hashlib.sha256(part_bytes).hexdigest()[:16]
    secret = current_app.secret_key
    key = secret if isinstance(secret, bytes) else str(secret or "").encode()
    message = f"jijing-answer-draft:v2|{identity}|part:{part_id}|material:{version}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()[:32]
