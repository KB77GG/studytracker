"""Atomic claim and immutable retry receipt for a single ordinary practice round."""

from __future__ import annotations

import hashlib
import json
import re
from functools import wraps

from flask import g, jsonify, request
from sqlalchemy.exc import IntegrityError

from models import ListeningTestSubmission, PracticeRound, ReadingTestSubmission, db
from services import practice_access as access
from services.practice_versions import desktop_listening_section, prepared, version
from services.task_date_gate import beijing_today, task_date_access


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def lookup(kind):
    """A missing round never falls through to the latest submission."""

    def decorate(fn):
        @wraps(fn)
        def guarded(test_id):
            args = request.args
            if "round_id" not in args:
                return fn(test_id)
            profile = access.account_profile()
            if not profile or ("owner_key" in args and args["owner_key"] != access.owner_key()):
                return access.deny()
            identifier = args["round_id"]
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", identifier):
                return access.deny("invalid_round", 400)
            task, error = access.assigned_task(kind, test_id, args, write=True)
            if error:
                return error
            field = "passage" if kind == "reading" else "section"
            scope = args.get(field, type=int)
            if field in args and not access.valid_scope(scope, kind):
                return access.deny("invalid_scope", 400)
            if task:
                scope = access.task_scope(task, kind)
            key = digest(
                [task.id if task else "free", [profile.id, kind, test_id, scope, identifier]]
            )
            row = db.session.get(PracticeRound, key)
            if not row and task:
                row = PracticeRound.query.filter_by(canonical_key=key).one_or_none()
            if not row:
                return jsonify(ok=True, received=False, submission=None)
            return replay(row, row.fingerprint, profile)

        return guarded

    return decorate


def replay(row, fingerprint, profile):
    from api.practice_history import _serialize_attempt_submission

    if not row or row.fingerprint != fingerprint:
        return access.deny("round_conflict", 409)
    attempt = access.owned_attempt(profile, row.attempt_id)
    if (
        not attempt
        or row.student_id != profile.id
        or attempt.test_id
        != (
            attempt.task.reading_test_id
            if attempt.kind == "reading"
            else attempt.task.listening_exercise_id
        )
        or (attempt.scope_number or 0) != (access.task_scope(attempt.task, attempt.kind) or 0)
    ):
        return access.deny("round_unavailable", 409)
    task = attempt.task
    submission = _serialize_attempt_submission(attempt)
    return jsonify(
        ok=True,
        synced=True,
        replayed=True,
        received=True,
        scope_number=attempt.scope_number,
        attempt_id=attempt.id,
        newly_completed=False,
        submission=submission,
        result=dict(
            correct=attempt.correct_count,
            total=attempt.total_count,
            accuracy=attempt.accuracy,
            ielts_score=attempt.ielts_score,
            results=submission["results"],
            wrong_numbers=submission["wrong_numbers"],
        ),
        task=dict(
            id=task.id,
            status=task.status,
            **task_date_access(task, allow_completed_today=True).as_dict(),
            accuracy=attempt.accuracy,
            completion_rate=attempt.completion_rate,
            submitted_at=submission["submitted_at"],
        ),
    )


def reserve(profile, task, kind, test_id, scope, body):
    identifier = body.get("round_id")
    answers = body.get("answers", {})
    if not isinstance(answers, dict):
        return access.deny("invalid_answers", 400)
    if identifier is None:
        # Old clients cannot express an identical intentional redo. Ignore timer drift.
        identifier = "legacy:" + digest(answers)
    elif not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", identifier):
        return access.deny("invalid_round", 400)
    g.round_signature = [profile.id, kind, test_id, scope, identifier]
    route = (
        task.id
        if task
        else ("free:" + beijing_today().isoformat() if identifier.startswith("legacy:") else "free")
    )
    key = digest([route, g.round_signature])
    fingerprint = digest(answers)
    existing = db.session.get(PracticeRound, key)
    if existing:
        return replay(existing, fingerprint, profile)
    row = PracticeRound(key=key, fingerprint=fingerprint, student_id=profile.id)
    db.session.add(row)
    try:
        # A unique insert BEFORE task creation and scoring serializes concurrent retries.
        # The claim, score and immutable attempt are committed together by the handler.
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        return replay(db.session.get(PracticeRound, key), fingerprint, profile)
    g.paper_round = row
    return None


def bind_task(task, kind, payload, scope):
    """Resolve the actual task after the SQLite claim acquired the write lock.

    A free URL selects only the student's own free practice of the day; an assignment
    is completed only through its own valid link (W4.3-5). Rounds recorded before that
    rule, which a free URL bound to an assignment, still replay their receipt. On either
    task the same round replays its receipt, and a second window cannot silently start
    a redo.
    """
    group, number = ("passages", "passage") if kind == "reading" else ("sections", "section")
    # The shared scorer indexes the complete paper by position. Refuse ambiguous
    # documents rather than grading a different unit from the one rendered.
    seen = set()
    for index, unit in enumerate(payload.get(group) or [], 1):
        if str(unit.get(number)) != str(index):
            return access.deny("invalid_material_order", 409)
        for cluster in unit.get("groups") or []:
            for question in cluster.get("questions") or []:
                qid = str(question.get("id") or question.get("number") or "")
                if not qid or qid in seen:
                    return access.deny("ambiguous_question", 409)
                seen.add(qid)
    if (
        scope
        and group in payload
        and not any(
            str(item.get(number)) == str(scope)
            and any(g.get("questions") for g in item.get("groups", []))
            for item in payload[group]
        )
    ):
        return access.deny("invalid_scope", 400)
    if not task:
        return None
    row = g.paper_round
    profile = access.account_profile()
    if g.paper_task is not None:
        db.session.refresh(task)
    desktop_section = request.endpoint == "practice_desktop.listening_submit"
    if desktop_section:
        from services import desktop_listening, desktop_paper

        if desktop_listening.scope(task) != scope or not desktop_paper.eligible(task, profile, None):
            return access.deny("task_changed", 409)
    material = task.reading_test_id if kind == "reading" else task.listening_exercise_id
    if (
        not access.owns(task, profile)
        or access.task_scope(task, kind) != scope
        or material != g.round_signature[2]
    ):
        return access.deny("task_changed", 409)
    canonical = digest([task.id, g.round_signature])
    previous = PracticeRound.query.filter_by(canonical_key=canonical).one_or_none()
    if previous:
        return replay(previous, row.fingerprint, profile)
    row.canonical_key = canonical
    model = ReadingTestSubmission if kind == "reading" else ListeningTestSubmission
    current = model.query.filter_by(task_id=task.id).populate_existing().one_or_none()
    body = request.get_json()
    if not body.get("round_id") and current:
        # An old client can also retry a receipt that was first sent by a new one.
        last = (
            PracticeRound.query.join(PracticeRound.attempt)
            .filter_by(task_id=task.id, kind=kind, attempt_number=current.attempt_count)
            .first()
        )
        if last and last.fingerprint == row.fingerprint:
            return replay(last, row.fingerprint, profile)
    if body.get("round_id") and current:
        count = int(current.attempt_count or 1)
        if (
            body.get("redo") is not True
            or type(body.get("base_attempt")) is not int
            or type(body.get("base_task_id")) is not int
            or body["base_attempt"] != count
            or body["base_task_id"] != task.id
        ):
            return access.deny("stale_round", 409)
    if desktop_section:
        _, row.material_version = desktop_listening_section(payload, scope)
        if not row.material_version:
            return access.deny("material_changed", 409)
    else:
        row.material_version = version(prepared(payload, kind), kind, scope)
    if "material_version" in body and body["material_version"] != row.material_version:
        return access.deny("material_changed", 409)
    task.practice_student_id = profile.id
    return None


def commit_submission(attempt):
    row = g.pop("paper_round", None)
    if row:
        row.attempt = attempt
    db.session.commit()


def submission(kind):
    def decorate(fn):
        @wraps(fn)
        @access.with_native_identity
        def guarded(test_id):
            body = request.get_json(silent=True)
            if not isinstance(body, dict):
                return access.deny("invalid_request", 400)
            profile = access.account_profile()
            if request.endpoint == f"practice_desktop.{kind}_submit":
                item = g.desktop_assignment
                task = item.task
                if item.kind != kind or task.id != body.get("task_id") or item.material != test_id:
                    return access.deny()
            else:
                task, error = access.assigned_task(kind, test_id, body, write=True)
                if error:
                    return error
            if any(
                field in request.args or field in body
                for field in ("history_attempt", "history_summary", "history_number")
            ):
                return access.deny("read_only")
            if "owner_key" in body and body["owner_key"] != access.owner_key():
                return access.deny("identity_changed", 409)
            scope_key = "passage" if kind == "reading" else "section"
            raw = body.get(scope_key + "_number", request.args.get(scope_key))
            if isinstance(raw, (bool, float)):
                return access.deny("invalid_scope", 400)
            try:
                scope = int(raw) if raw not in (None, "") else None
            except (ValueError, TypeError):
                return access.deny("invalid_scope", 400)
            if scope is not None and not access.valid_scope(scope, kind):
                return access.deny("invalid_scope", 400)
            if task:
                bound = access.task_scope(task, kind)
                if scope is not None and scope != bound:
                    return access.deny("scope_mismatch", 409)
                scope = bound
            g.paper_task = task
            g.paper_scope = scope
            if profile:
                duplicate = reserve(profile, task, kind, test_id, scope, body)
                if duplicate is not None:
                    return duplicate
            try:
                return fn(test_id)
            finally:
                # Every early exit (bad payload, date gate, grading failure) releases its claim.
                if g.pop("paper_round", None) is not None:
                    db.session.rollback()

        return guarded

    return decorate
