"""Where a jijing page may keep its unsubmitted answers in the browser.

The page stores the draft in localStorage under an opaque key made here, so that a draft
can only come back to the same account, the same task (or free-practice round) and the same
version of the material. The key holds no name, account ID or task token: it is an HMAC of
them under the app secret. Pages without a confirmed owner get no key and keep no draft:
staff, a classroom room, and anonymous free practice are shared screens. Such a page shows
a notice saying that nothing is kept, in place of a save status (W4.2-6). A kept attempt
opened from the practice history is only looked at, so it keeps no draft either (W4.3-6).
"""

from __future__ import annotations

import hashlib
import hmac

from flask import abort, current_app, g, request
from sqlalchemy import func

from models import ListeningTestSubmission, Task, db
from services import practice_access as access
from services import practice_materials
from services.task_date_gate import task_date_access

JIJING = "jijing"
# What a page that keeps no draft shows instead of a save status.
NOTICES = {
    "room": "课堂模式不保存进度",
    "staff": "教师查看，不保存作答进度",
    "unconfirmed": "作业未确认，不保存作答进度",
    "nobody": "未登录，不保存作答进度",
    "history": "历史记录只读，不保存作答",
}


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
    """Free-practice submissions so far for this part; each one starts a new round, so a redo
    starts empty. Assignments keep their own rounds and never move this one (W4.3-3)."""
    total = (
        db.session.query(func.coalesce(func.sum(ListeningTestSubmission.attempt_count), 0))
        .join(Task, Task.id == ListeningTestSubmission.task_id)
        .filter(
            access.own_practice(profile),
            Task.listening_resource_type == JIJING,
            Task.listening_exercise_id == part_id,
        )
        .scalar()
    )
    return int(total or 0)


def _owner(part_id: str) -> tuple[str | None, str | None]:
    """(identity, None) where the page may keep a draft, else (None, a key of NOTICES)."""
    if practice_materials.room_active():
        return None, "room"
    if practice_materials.staff():
        return None, "staff"
    profile = access.account_profile()
    task = _requested_task(part_id, profile)
    if task is not None:
        owner = f"profile:{profile.id}" if profile else "link"
        return f"{owner}|task:{task.id}|attempt:{_attempts(task)}", None
    if request.args.get("task_id") is not None:
        return None, "unconfirmed"
    if profile is None:
        return None, "nobody"
    return f"profile:{profile.id}|free|round:{_free_round(profile, part_id)}", None


def _history_attempt(part_id: str) -> int:
    """The signed-in student's own kept attempt of this part, or 404 for anyone else."""
    attempt = access.owned_attempt(
        access.account_profile(), request.args.get("history_attempt", type=int)
    )
    if (
        not attempt
        or attempt.kind != "listening"
        or attempt.test_id != part_id
        or attempt.task.listening_resource_type != JIJING
    ):
        abort(404)
    return attempt.id


def page(part_id: str, part_bytes: bytes) -> dict:
    """Template values: the draft key, or the notice of a page that keeps nothing."""
    if "history_attempt" in request.args:
        return {
            "jijing_draft_scope": None,
            "jijing_no_save_notice": NOTICES["history"],
            "jijing_history_attempt": _history_attempt(part_id),
        }
    identity, reason = _owner(part_id)
    if identity is None:
        return {"jijing_draft_scope": None, "jijing_no_save_notice": NOTICES[reason]}
    return {
        "jijing_draft_scope": _key(identity, part_id, part_bytes),
        "jijing_no_save_notice": None,
    }


def next_scope(part_id: str, part_bytes: bytes, task: Task | None) -> str | None:
    """After a submission, or a round that was already recorded: the key of the page's next
    round, the same one a reload of the page computes, so a redo begun on the page without
    a reload comes back after one (W4.3-2). ``task`` is the assignment of a task link, None
    for free practice. None where the page keeps no draft: a classroom, staff, a guest, or
    an assignment that takes no more answers."""
    if practice_materials.room_active() or practice_materials.staff():
        return None
    profile = access.account_profile()
    if task is not None:
        if task_date_access(task).read_only:
            return None
        owner = f"profile:{profile.id}" if profile else "link"
        identity = f"{owner}|task:{task.id}|attempt:{_attempts(task)}"
    elif profile is None:
        return None
    else:
        identity = f"profile:{profile.id}|free|round:{_free_round(profile, part_id)}"
    return _key(identity, part_id, part_bytes)


def scope(part_id: str, part_bytes: bytes) -> str | None:
    """The page's draft key, or None when it must neither keep nor restore a draft."""
    return page(part_id, part_bytes)["jijing_draft_scope"]


def material_version(part_bytes: bytes) -> str:
    """The version of a part's material: its bytes as served."""
    return hashlib.sha256(part_bytes).hexdigest()[:16]


def _key(identity: str, part_id: str, part_bytes: bytes) -> str:
    version = material_version(part_bytes)
    secret = current_app.secret_key
    key = secret if isinstance(secret, bytes) else str(secret or "").encode()
    message = f"jijing-answer-draft:v2|{identity}|part:{part_id}|material:{version}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()[:32]
