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
import re

from flask import abort, current_app, g, request, session
from flask_login import current_user
from sqlalchemy import func

from models import ListeningTestSubmission, PracticeRound, PracticeSubmissionAttempt, Task, db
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


def _history(part_id: str, part_bytes: bytes | None) -> dict:
    """Bind a history link to one owned submission, even after a summary was archived."""
    from api.practice_history import _json_object, _json_rows
    from services.practice_feedback import reviewable

    profile = access.account_profile()
    if not profile or "task_id" in request.args:
        abort(404)
    if "history_attempt" in request.args:
        attempt = access.owned_attempt(profile, request.args.get("history_attempt", type=int))
        if not attempt or attempt.kind != "listening" or "history_summary" in request.args:
            abort(404)
        task, number = attempt.task, attempt.attempt_number
    else:
        task_id = request.args.get("history_summary", type=int)
        number = request.args.get("history_number", type=int)
        if not task_id or not number or number < 1:
            abort(404)
        task = db.session.get(Task, task_id)
        if not access.owns(task, profile):
            abort(404)
        attempt = PracticeSubmissionAttempt.query.filter_by(
            task_id=task_id, kind="listening", test_id=part_id, attempt_number=number
        ).one_or_none()
    if task.listening_resource_type != JIJING or task.listening_exercise_id != part_id:
        abort(404)
    record = attempt or task.listening_test_submission
    if (
        not record
        or record.test_id != part_id
        or (not attempt and max(1, record.attempt_count or 1) != number)
        or not reviewable(record.submitted_at or task.submitted_at)
    ):
        abort(404)
    claim = PracticeRound.query.filter_by(attempt_id=attempt.id).one_or_none() if attempt else None
    if claim and claim.student_id != profile.id:
        abort(404)
    if claim and part_bytes and claim.material_version == material_version(part_bytes):
        return {
            "jijing_draft_scope": None,
            "jijing_no_save_notice": NOTICES["history"],
            "jijing_history_attempt": attempt.id,
        }
    # Keep the page read-only, with the archived grade even if its paper changed.
    from services.practice_legacy import verified_part

    return {
        "jijing_record": record,
        "verified_part": verified_part(part_id, part_bytes, record) if not claim else None,
        "number": number,
        "answers": _json_object(record.answers_json),
        "results": _json_rows(record.results_json),
    }


def _shared_context(part_id: str, part_bytes: bytes) -> str | None:
    """A mode/identity check, never a draft key or a grant to open material."""
    if practice_materials.room_active():
        identity = f"room:{session.get('practice_room')}"
    elif practice_materials.staff():
        user = getattr(request, "current_api_user", current_user)
        identity = f"staff:{user.id}:{user.role}"
    else:
        return None
    return _key(f"shared:{identity}", part_id, part_bytes)


def matches_shared(part_id: str, part_bytes: bytes, fields) -> bool:
    """A shared page can only grade locally, in the original room or staff account."""
    if any(
        key in source
        for source in (request.args, fields)
        for key in ("task_id", "token", "round_id")
    ):
        return False
    given = fields.get("shared_context")
    expected = _shared_context(part_id, part_bytes)
    return bool(
        expected
        and isinstance(given, str)
        and re.fullmatch(r"[a-f0-9]{32}", given)
        and hmac.compare_digest(expected, given)
    )


def page(part_id: str, part_bytes: bytes | None) -> dict:
    """Template values: the draft key, or the notice of a page that keeps nothing."""
    if "history_attempt" in request.args or "history_summary" in request.args:
        return _history(part_id, part_bytes)
    if part_bytes is None:
        return {}
    identity, reason = _owner(part_id)
    if identity is None:
        return {
            "jijing_draft_scope": None,
            "jijing_no_save_notice": NOTICES[reason],
            "jijing_shared_context": _shared_context(part_id, part_bytes) or "unconfirmed",
        }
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


def matches_page(part_id: str, part_bytes: bytes) -> bool:
    """Check the page's opaque account/task, edition and round before returning answers."""
    if "shared_context" in request.args:
        return matches_shared(part_id, part_bytes, request.args)
    identity, _ = _owner(part_id)
    supplied = request.args.get("round_id", "")
    return bool(
        identity
        and re.fullmatch(r"[a-f0-9]{32}", supplied)
        and hmac.compare_digest(_key(identity, part_id, part_bytes), supplied)
    )


def matches_write(identifier, next_round) -> bool:
    """After replay lookup and lock. Older clients did not use server-issued draft keys."""
    if not isinstance(identifier, str) or not re.fullmatch(r"[a-f0-9]{32}", identifier):
        return True
    expected = next_round()
    return bool(expected and hmac.compare_digest(identifier, expected))


def material_version(part_bytes: bytes) -> str:
    """The version of a part's material: its bytes as served."""
    return hashlib.sha256(part_bytes).hexdigest()[:16]


def _key(identity: str, part_id: str, part_bytes: bytes) -> str:
    version = material_version(part_bytes)
    secret = current_app.secret_key
    key = secret if isinstance(secret, bytes) else str(secret or "").encode()
    message = f"jijing-answer-draft:v2|{identity}|part:{part_id}|material:{version}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()[:32]
