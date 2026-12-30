"""Fixed desktop routes for assigned word study and the student's daily review."""

import re
import secrets

from flask import g, jsonify, make_response, render_template, request, session
from sqlalchemy.exc import SQLAlchemyError

from api import practice_vocabulary as study
from api import practice_vocabulary_review as daily
from models import db
from services import desktop_word_audio as audio
from services import desktop_words as scope
from services import practice_access, practice_channel
from services import practice_vocabulary_review_web as review_web
from services import practice_vocabulary_web as web
from services import vocabulary_autonomous_review as review
from services.homework_policy import assignment_note
from services.practice_vocabulary_http import prepare_request
from services.task_date_gate import task_date_access

HOME = "/practice/desktop/"
ROOT = HOME + "words/"
TASK = {
    "sync": study.sync,
    "familiarity": study.familiarity,
    "answers": study.answers,
    "corrections": study.corrections,
    "settle": study.settle,
    "recover": study.recover,
    "review/answers": study.review_answers,
    "review/corrections": study.review_corrections,
    "review/settle": study.review_settle,
}
DAILY = {
    "sync": daily.state,
    "recover": daily.recover,
    "review/answers": daily.answers,
    "review/corrections": daily.corrections,
    "review/settle": daily.settle,
}


def register(desktop):
    for base, actions in (
        ("words/tasks/<int:task_id>", [*TASK, "review/claim"]),
        ("words/review", [*DAILY, "review/claim", "review/continue"]),
    ):
        desktop.add_url_rule(
            base + "/audio/<clip>",
            "words_audio",
            dispatch,
            methods=["GET"],
            defaults={"op": "audio"},
        )
        for op in ("", "state", *actions):
            method = "GET" if op in ("", "state") else "POST"
            desktop.add_url_rule(
                base + ("/" + op if op else ""),
                "words_" + method.lower(),
                dispatch,
                methods=[method],
                defaults={"op": op},
            )


def _page(student, task):
    boot = dict(
        task_id=task.id if task else "review",
        task=web.task_metadata(task) if task else {"id": "review", "title": "今日错词复习"},
        stage="booting",
        api_base=request.path,
        desktop=True,
        study_v2=True,
        review_only=not task,
        review_url=ROOT + "review",
        return_url=HOME,
        return_label="返回学习桌",
        identity_key=student.identity_key,
        csrf_token=session.setdefault("practice_vocabulary_csrf", secrets.token_urlsafe(32)),
    )
    if task:
        boot.update(assignment_note=assignment_note(task), access=task_date_access(task).as_dict())
    return render_template(
        "practice/vocabulary_task.html", boot_data=boot, paper_owner=practice_access.owner_key()
    )


def _claim(student, task, op):
    # Keep the entire finite batch, even if a clip is temporarily unavailable.
    if task and not review.review_preflight(student.user, task.id, gate_only=True)["required"]:
        return web.read_state(student, task)
    if op == "review/continue":
        body = g.practice_payload
        batch = review.continue_review(
            student.user,
            body["session_id"],
            session_token=body["session_token"],
            independent_review=True,
        )
    else:
        batch = review.claim_today_review(student.user, origin_task_id=task.id if task else None)
    scope.check_batch(batch, task)
    if task:
        result = (
            web.envelope(student, task, "review", review=web.sanitize_review(batch))
            if batch.get("session_id")
            else web.read_state(student, task)
        )
    else:
        result = review_web.claim_response(student, batch)
    db.session.commit()
    return result


def _begins(op, student, task, flow):
    """Whether this opens a new batch of words, or the first one of an assignment."""
    if op != "sync":
        return op in ("review/claim", "review/continue")
    return bool(task and not flow) and web.read_state(student, task)["stage"] == "not_started"


def _data(op, student, task, flow):
    if op == "state":
        if task:
            return scope.task_state(student, task, flow)
        data = review_web.read_state(student)
        scope.check_batch(data.get("review"), None)
        return data
    if task and op != "settle" and not task_date_access(task).can_write:
        raise web.PracticeVocabularyError("task_completed_read_only", 403)
    batch = scope.validate(op, g.practice_payload, student, task, flow)
    if (reason := practice_channel.closed()) and _begins(op, student, task, flow):
        raise web.PracticeVocabularyError(reason, practice_channel.CLOSED[reason][1])
    if op in ("review/claim", "review/continue"):
        return _claim(student, task, op)
    audio.check_answer(op, flow, batch, g.practice_payload)
    response = TASK[op](task.id) if task else DAILY[op]()
    data = response.get_json()
    if not task and op == "sync":
        scope.check_batch(data.get("review"), None)
    return data


def _unavailable(status, code=None):
    return render_template(
        "practice/desktop_closed.html",
        reason="words_unavailable",
        audio_required=code == "desktop_audio_required",
    ), status


def dispatch(op, task_id=None, clip=None):
    base = ROOT + (f"tasks/{task_id}" if task_id is not None else "review")
    path = base + ("/" + op if op else "")
    if clip is not None:
        path += "/" + clip
        if not re.fullmatch("[a-f0-9]{64}", clip) or request.environ.get("RAW_URI", path) != path:
            return "", 400
    if (
        request.path != path
        or request.query_string
        or (task_id is not None and not 0 < task_id < 10**15)
        or (
            request.method in {"GET", "HEAD"} and (request.content_length or request.stream.read(1))
        )
    ):
        return (jsonify(ok=False, error="invalid_parameters"), 400) if op else _unavailable(400)
    if not scope.enabled():
        return (jsonify(ok=False, error="feature_disabled"), 404) if op else _unavailable(404)
    try:
        prepare_request()
        student = g.practice_student
        if op and not clip and not request.headers.get("X-Practice-Identity"):
            raise web.PracticeVocabularyError("identity_changed", 409)
        task = flow = None
        if task_id:
            task = g.practice_task = web.owned_task(student, task_id)
            flow = scope.check_task(task, student.profile)
        if not op:
            return _page(student, task)
        if clip:
            return audio.play(student, task, flow, base, path)
        return jsonify(audio.project(_data(op, student, task, flow), student, task, base))
    except (
        study.PracticeIdentityError,
        web.PracticeVocabularyError,
        study.learning.VocabularyGroupLearningError,
        review.VocabularyAutonomousReviewError,
        study.VocabularyMasteryError,
        study.TaskDateGateError,
    ) as error:
        response = make_response(study.domain_error(error))
        if not op:
            return _unavailable(response.status_code, response.get_json()["error"])
        return jsonify(scope.project(response.get_json())), response.status_code
    except SQLAlchemyError as error:
        response = study.database_error(error)
        return response if op else _unavailable(response[1])
