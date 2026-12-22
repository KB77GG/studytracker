"""One assigned Cambridge passage on the admitted desktop. No web links or free mode."""

import re
import secrets
from dataclasses import dataclass

from flask import current_app, g, jsonify, make_response, render_template, request

from models import PracticeRound, PracticeSubmissionAttempt, Task, db
from services import (
    desktop_reading_template,
    practice_feedback,
    practice_materials,
    practice_rounds,
)
from services import practice_access as access
from services.homework_policy import assignment_group, assignment_note
from services.task_date_gate import beijing_today, task_date_access

PATH = "/reading/<task_id>/<test_id>/<passage>"
TEST = re.compile(r"ielts[1-9][0-9]?_test[1-4]_reading")
ROUND = re.compile(r"[A-Za-z0-9_-]{1,96}")
SUBMIT_FIELDS = {
    "task_id",
    "passage_number",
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


def _latest(task, profile):
    sub = task.reading_test_submission
    if (
        not sub
        or sub.test_id != task.reading_test_id
        or not practice_feedback.reviewable(sub.submitted_at)
    ):
        return None
    attempt = PracticeSubmissionAttempt
    return (
        PracticeRound.query.join(PracticeRound.attempt)
        .filter(
            PracticeRound.student_id == profile.id,
            attempt.task_id == task.id,
            attempt.kind == "reading",
            attempt.test_id == task.reading_test_id,
            attempt.scope_number == task.reading_passage_number,
            attempt.attempt_number == sub.attempt_count,
        )
        .one_or_none()
    )


def _eligible(task, profile):
    if (
        not task
        or task.cancelled_at
        or task.grading_mode != "reading_test"
        or task.listening_exercise_id
        or not TEST.fullmatch(task.reading_test_id or "")
        or not access.valid_scope(task.reading_passage_number, "reading")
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
        and not task.reading_test_submission
    )


def _assignment(task):
    profile = access.account_profile()
    if not _eligible(task, profile):
        return None
    receipt = None
    if task.reading_test_submission or task.status in {"done", "completed", "finished"}:
        receipt = _latest(task, profile)
        if not receipt or not practice_feedback.reviewable(receipt.attempt.submitted_at):
            return None
    test_id = task.reading_test_id
    payload = current_app.extensions["practice_loaders"]["reading"](test_id)[0]
    if not payload or payload.get("id") != test_id or payload.get("source") != "idictation_reading":
        return None
    units = payload.get("passages") or []
    n = task.reading_passage_number
    if len(units) < n or any(str(p.get("passage")) != str(i) for i, p in enumerate(units, 1)):
        return None
    keys = [
        str(q.get("id") or "")
        for group in units[n - 1].get("groups", [])
        for q in group.get("questions", [])
    ]
    if not keys or not all(keys) or len(set(keys)) != len(keys):
        return None
    return Assignment(task, payload, frozenset(keys), receipt)


def summary(task):
    item = _assignment(task)
    if not item:
        return {}
    details = dict(material=task.reading_test_id, scope=task.reading_passage_number)
    if item.receipt:
        attempt = item.receipt.attempt
        details.update(correct=attempt.correct_count, total=attempt.total_count)
    return {"desktop_reading": details}


def _resolve(task_id, test_id, passage):
    if not getattr(request, "desktop_admitted", False) or not re.fullmatch(
        r"[1-9][0-9]{0,14}", task_id
    ):
        return None
    task = db.session.get(Task, int(task_id))
    if not task or task.reading_test_id != test_id or str(task.reading_passage_number) != passage:
        return None
    return _assignment(task)


def page(task_id, test_id, passage):
    item = _resolve(task_id, test_id, passage)
    if not item or request.query_string:
        return render_template("practice/desktop_closed.html", reason="reading_unavailable"), 403
    task = item.task
    g.paper_scope = task.reading_passage_number
    home = "/practice/desktop/"
    nonce = secrets.token_hex(24)
    context = dict(
        desktop_reading=True,
        task_type="assigned_task",
        task_id=task.id,
        assignment_note=assignment_note(task),
        read_only=bool(item.receipt),
        can_write=not item.receipt,
        exit_url=home,
        submit_url=request.path + "/submit",
        submission_url=request.path + "/submission",
    )
    response = make_response(
        render_template(
            desktop_reading_template.template(),
            student_desk=True,
            desktop_nonce=nonce,
            test=practice_materials.paper(item.payload, "reading"),
            practice_source="reading_test",
            practice_source_ref=test_id,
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
        "reading",
        task.reading_test_id,
        task.reading_passage_number,
        identifier,
    ]
    key = practice_rounds.digest([task.id, signature])
    return item.receipt and key in (item.receipt.key, item.receipt.canonical_key)


def submission(task_id, test_id, passage):
    item = _resolve(task_id, test_id, passage)
    if not item:
        return access.deny()
    identifier = request.args.get("round_id")
    if request.query_string and (
        not ROUND.fullmatch(identifier or "")
        or request.query_string != b"round_id=" + identifier.encode()
    ):
        return access.deny("invalid_round", 400)
    if not item.receipt or (identifier and not _matches(item, identifier)):
        return jsonify(ok=True, received=False, submission=None)
    return practice_rounds.replay(item.receipt, item.receipt.fingerprint, access.account_profile())


def _valid_body(item, body):
    return (
        isinstance(body, dict)
        and body.keys() == SUBMIT_FIELDS
        and type(body["task_id"]) is int
        and body["task_id"] == item.task.id
        and type(body["passage_number"]) is int
        and body["passage_number"] == item.task.reading_passage_number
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


def submit(task_id, test_id, passage):
    item = _resolve(task_id, test_id, passage)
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
    g.desktop_reading_task = item.task
    return current_app.view_functions["api_reading_test_submit"](test_id)
