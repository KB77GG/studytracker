"""Shared scope, task state and immutable receipt rules for desktop assignments."""

import re
import secrets
from dataclasses import dataclass

from flask import current_app, g, jsonify, make_response, render_template, request

from models import PracticeRound, PracticeSubmissionAttempt, Task
from services import practice_access as access
from services import practice_feedback, practice_rounds
from services.homework_policy import assignment_group, assignment_note
from services.task_date_gate import beijing_today, task_date_access

ROUND = re.compile(r"[A-Za-z0-9_-]{1,96}")
SUBMIT_FIELDS = {
    "task_id",
    "owner_key",
    "round_id",
    "material_version",
    "answers",
    "duration_seconds",
    "redo",
}


@dataclass(frozen=True)
class Assignment:
    task: Task
    payload: dict
    questions: frozenset
    receipt: PracticeRound | None
    kind: str
    material: str
    scope: int

    def summary(self, version=None):
        details = dict(material=self.material, scope=self.scope)
        if self.receipt:
            attempt = self.receipt.attempt
            details.update(
                attempt=attempt.id, correct=attempt.correct_count, total=attempt.total_count
            )
            # The same rule as the review itself: only the submitted revision can be reopened.
            if not version or version != self.receipt.material_version:
                details["score_only"] = True
        elif version:
            # The desk continues a draft only for the revision which the paper would open.
            details["version"] = version
        return {"desktop_" + self.kind: details}


def latest(task, profile, kind, material, scope):
    sub = getattr(task, kind + "_test_submission")
    if not sub or sub.test_id != material or not practice_feedback.reviewable(sub.submitted_at):
        return None
    attempt = PracticeSubmissionAttempt
    return (
        PracticeRound.query.join(PracticeRound.attempt)
        .filter(
            PracticeRound.student_id == profile.id,
            attempt.task_id == task.id,
            attempt.kind == kind,
            attempt.test_id == material,
            attempt.scope_number == scope,
            attempt.attempt_number == sub.attempt_count,
        )
        .one_or_none()
    )


def eligible(task, profile, submission):
    if (
        task.cancelled_at
        or not access.owns(task, profile)
        or assignment_group(task, getattr(task.creator, "role", None))
        not in ("teacher", "assistant")
    ):
        return False
    gate = task_date_access(task)
    if not gate.task_date or gate.task_date > beijing_today():
        return False
    if task.status in {"done", "completed", "finished"}:
        return gate.completed
    return (
        task.status in {"pending", "progress", "in_progress"}
        and gate.can_start
        and gate.can_write
        and gate.workflow_status in {"pending", "in_progress"}
        and not submission
    )


def readable(kind, material):
    """The library paper as a document, or None. One damaged file must not take the desk along."""
    try:
        payload = current_app.extensions["practice_loaders"][kind](material)[0]
    except (LookupError, TypeError, ValueError, AttributeError, OSError):
        current_app.logger.warning("Unreadable %s paper %s", kind, material)
        return None
    return payload if isinstance(payload, dict) and payload.get("id") == material else None


def closed(item):
    """The submitted revision is gone. Show the receipt and send no part of the new paper."""
    return render_template(
        "practice/desktop_closed.html",
        reason="changed",
        attempt=item.receipt.attempt,
        paper_owner=access.owner_key(),
    )


def page(item, template, test):
    task = item.task
    g.paper_scope = item.scope
    home = "/practice/desktop/"
    nonce = secrets.token_hex(24)
    context = dict(
        **{"desktop_" + item.kind: True},
        task_type="assigned_task",
        task_id=task.id,
        assignment_note=assignment_note(task),
        read_only=bool(item.receipt),
        can_write=not item.receipt,
        receipt_attempt=item.receipt.attempt_id if item.receipt else None,
        exit_url=home,
        submit_url=request.path + "/submit",
        submission_url=request.path + "/submission",
    )
    response = make_response(
        render_template(
            template,
            student_desk=True,
            desktop_nonce=nonce,
            test=test,
            practice_source=item.kind + "_test",
            practice_source_ref=item.material,
            practice_context=context,
            practice_navigation=dict(
                identity_mode="student",
                module_root_url=home,
                module_exit_url=home,
                module_exit_label="返回学习桌",
            ),
        )
    )
    response.headers["X-Desktop-Script-Nonce"] = nonce
    response.headers["Content-Security-Policy"] = (
        f"script-src 'self' 'nonce-{nonce}'; base-uri 'none'; frame-ancestors 'none'"
    )
    return response


def _matches(item, identifier):
    task = item.task
    signature = [
        access.account_profile().id,
        item.kind,
        item.material,
        item.scope,
        identifier,
    ]
    key = practice_rounds.digest([task.id, signature])
    return item.receipt and key in (item.receipt.key, item.receipt.canonical_key)


def submission(item):
    if not item:
        return access.deny()
    identifier = request.args.get("round_id")
    if request.query_string and (
        not ROUND.fullmatch(identifier or "")
        or request.query_string != b"round_id=" + identifier.encode()
    ):
        return access.deny("invalid_round", 400)
    expected = request.headers.get("X-Practice-Receipt")
    if expected is not None and (not item.receipt or expected != str(item.receipt.attempt_id)):
        # The student redid this assignment elsewhere after opening the older receipt.
        return access.deny("receipt_changed", 409)
    if not item.receipt or (identifier and not _matches(item, identifier)):
        return jsonify(ok=True, received=False, submission=None)
    return practice_rounds.replay(item.receipt, item.receipt.fingerprint, access.account_profile())


def _valid_body(item, body):
    field = "passage_number" if item.kind == "reading" else "section_number"
    return (
        isinstance(body, dict)
        and body.keys() == SUBMIT_FIELDS | {field}
        and type(body["task_id"]) is int
        and body["task_id"] == item.task.id
        and type(body[field]) is int
        and body[field] == item.scope
        and body["owner_key"] == access.owner_key()
        and isinstance(body["round_id"], str)
        and ROUND.fullmatch(body["round_id"])
        and isinstance(body["material_version"], str)
        and re.fullmatch("[a-f0-9]{64}", body["material_version"])
        and body["redo"] is False
        and type(body["duration_seconds"]) is int
        and 0 <= body["duration_seconds"] <= 2147483647
        and isinstance(body["answers"], dict)
        and body["answers"].keys() <= item.questions
        and all(isinstance(v, str) for v in body["answers"].values())
    )


def submit(item):
    if not item:
        return access.deny()
    body = request.get_json(silent=True)
    if request.query_string or not _valid_body(item, body):
        return access.deny("invalid_request", 400)
    if item.receipt:
        if (
            not _matches(item, body["round_id"])
            or body["material_version"] != item.receipt.material_version
        ):
            return access.deny("stale_round", 409)
        return practice_rounds.replay(
            item.receipt, practice_rounds.digest(body["answers"]), access.account_profile()
        )
    # Reuse the decorated view, including its atomic reservation, grader, reporting and rollback.
    g.desktop_assignment = item
    return current_app.view_functions[f"api_{item.kind}_test_submit"](item.material)
