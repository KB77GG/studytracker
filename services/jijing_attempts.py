"""Each real jijing submission is kept as its own read-only attempt (W4.3-6).

A task's single ListeningTestSubmission row stays the summary that reports, scores and the
mini program read: the latest answers, the attempt count and the longest time. Each real
submission also appends one PracticeSubmissionAttempt with that submission's own answers,
results, time and duration; history and review read those. Rows are never rewritten.

A resend of the same round (a lost reply, a double click, a retry, two requests at once) is
claimed once in PracticeRound, by the same unique insert that ordinary papers use, and
replays the receipt instead of counting again. The page names its round (``round_id``). An
old page names none: its round is then its answers, on that day for free practice or on
that task, so a resend counts once. An old page therefore cannot record an identical
redo on the same day; that is the old clients' limit, as for Cambridge papers.

A claim needs the student. Free practice is the signed-in student's. An assignment's
student is the one owns() accepts: its binding, its plan or a unique legacy name. When
that cannot be told, no claim is possible; the task row is then locked before the date gate
reads it, and since a completed jijing assignment takes no new submission, a resend is
refused instead of counted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from flask import jsonify
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from api.practice_attempts import append_submission_attempt, preserve_legacy_submission
from models import PracticeRound, StudentProfile, Task, db
from services import practice_access as access
from services.practice_rounds import digest
from services.task_date_gate import beijing_today, task_date_access

# History, reports and review read jijing attempts as listening attempts of the part.
KIND = "listening"
ROUND = re.compile(r"[A-Za-z0-9_-]{1,96}")


@dataclass
class Claim:
    row: PracticeRound
    signature: list
    profile: StudentProfile


def owner(task: Task) -> StudentProfile | None:
    """The student an assignment's submissions belong to, as owns() decides; else None."""
    if task.practice_student_id:
        profile = db.session.get(StudentProfile, task.practice_student_id)
    elif task.plan_item_id:
        plan = task.plan_item.plan if task.plan_item else None
        profile = db.session.get(StudentProfile, plan.student_id) if plan else None
    else:
        profile = access.unique_profile(task.student_name or "")
    return profile if access.owns(task, profile) else None


def _recorded(key: str) -> PracticeRound | None:
    return db.session.get(PracticeRound, key)


def claim(profile, task, part_id: str, answers: dict, identifier, next_round=None, version=None):
    """(Claim, None) for a new round, else (None, the response: its receipt or a refusal).

    ``next_round()`` names the page's next draft round in a receipt or a conflict."""
    if identifier is None:
        identifier = "legacy:" + digest(answers)
        route = task.id if task else "free:" + beijing_today().isoformat()
    elif not isinstance(identifier, str) or not ROUND.fullmatch(identifier):
        return None, access.deny("invalid_round", 400)
    else:
        route = task.id if task else "free"
    signature = [profile.id, "jijing", part_id, None, identifier]
    key = digest([route, signature])
    fingerprint = digest(answers)
    existing = _recorded(key)
    if existing:
        return None, receipt(existing, fingerprint, profile, next_round, version)
    row = PracticeRound(key=key, fingerprint=fingerprint, student_id=profile.id)
    db.session.add(row)
    try:
        # A unique insert before anything else is read serializes concurrent resends: the
        # claim, the summary and the attempt are committed together by the handler.
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        return None, receipt(
            db.session.get(PracticeRound, key), fingerprint, profile, next_round, version
        )
    return Claim(row, signature, profile), None


def lock(task: Task) -> None:
    """Recheck the assignment under the write lock, including when a round was claimed."""
    db.session.execute(update(Task).where(Task.id == task.id).values(status=Task.status))
    db.session.refresh(task)


def bind(claim_: Claim, task: Task, material_version: str, next_round=None):
    """Tie the round to the task it is recorded on; None, or the receipt already there."""
    canonical = digest([task.id, claim_.signature])
    previous = PracticeRound.query.filter_by(canonical_key=canonical).one_or_none()
    if previous:
        return receipt(
            previous, claim_.row.fingerprint, claim_.profile, next_round, material_version
        )
    claim_.row.canonical_key = canonical
    claim_.row.material_version = material_version
    return None


def keep_legacy(submission) -> None:
    """Before the summary is overwritten, keep the submission it holds, if no attempt has it.

    Summaries from before W4.3 hold only the last of their submissions; the earlier answers
    are gone and are not invented. They held the longest time so far, which is that
    submission's own only when it was the first.
    """
    preserve_legacy_submission(
        submission,
        kind=KIND,
        scope_number=None,
        duration_known=int(submission.attempt_count or 1) <= 1,
    )


def record(claim_: Claim | None, submission, duration_seconds: int):
    """Append this submission as one attempt, with its own duration, to its claimed round."""
    attempt = append_submission_attempt(submission, kind=KIND, scope_number=None)
    attempt.duration_seconds = int(duration_seconds or 0)
    if claim_:
        claim_.row.attempt = attempt
    return attempt


def task_payload(task: Task) -> dict:
    return {
        "id": task.id,
        "status": task.status,
        **task_date_access(task).as_dict(),
        "accuracy": task.accuracy,
        "completion_rate": task.completion_rate,
        "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
    }


def receipt(row, fingerprint: str, profile, next_round=None, version=None):
    """The recorded result of a round, for a resend with the same answers; nothing changes.

    A different submission under a recorded round is refused; the page keeps its answers
    as a draft of the next round, which it learns here."""
    from api.practice_history import _serialize_attempt_submission

    # A replay may return the original result, but must not move edits to a new edition.
    changed = row is not None and version and row.material_version != version
    if changed and row.fingerprint != fingerprint:
        return access.deny("draft_changed", 409)
    following = {"next_draft_scope": next_round()} if next_round and not changed else {}
    if not row or row.fingerprint != fingerprint:
        return jsonify(ok=False, error="round_conflict", **following), 409
    attempt = access.owned_attempt(profile, row.attempt_id) if row.attempt_id else None
    task = attempt.task if attempt else None
    if (
        not attempt
        or row.student_id != profile.id
        or attempt.kind != KIND
        or task.listening_resource_type != "jijing"
        or attempt.test_id != task.listening_exercise_id
    ):
        return access.deny("round_unavailable", 409)
    submission = _serialize_attempt_submission(attempt)
    return jsonify(
        ok=True,
        synced=True,
        replayed=True,
        attempt_id=attempt.id,
        result=dict(
            correct=attempt.correct_count,
            total=attempt.total_count,
            accuracy=attempt.accuracy,
            wrong_numbers=submission["wrong_numbers"],
            results=submission["results"],
        ),
        task=task_payload(task),
        submission=submission,
        **following,
    )
