"""Desktop scope layered over the existing vocabulary and review services."""

from flask import current_app, has_request_context, request

from models import VocabularyLearningFlow, VocabularyTaskSettlement
from services import desktop_paper, practice_access, vocabulary_error_review
from services import practice_vocabulary_web as web
from services import vocabulary_autonomous_review as review
from services import vocabulary_group_learning as learning
from services.dictation_review import local_date
from services.practice_vocabulary_tasks import _is_vocabulary_list_task
from services.practice_vocabulary_web import PracticeVocabularyError as Refuse
from services.task_date_gate import task_date_access
from services.vocabulary_mastery import _assigned_words, vocabulary_goal_for_task


def enabled():
    return current_app.config.get("PRACTICE_VOCABULARY_WEB_ENABLED") is True


def check_task(task, profile):
    flow, _ = _checked_task(task, profile)
    return flow


def _checked_task(task, profile):
    if (
        not _is_vocabulary_list_task(task)
        or task.student_name != profile.full_name
        or task.reading_test_id is not None
        or task.listening_exercise_id is not None
        or task.listening_resource_type not in (None, "", "intensive")
        or task.listening_access_token
        or task.reading_access_token
        or task.reading_passage_number
        or task.listening_training_mode
        or task.grading_mode in ("reading_study", "reading_test")
        or not desktop_paper.eligible(task, profile, None)
    ):
        raise Refuse("task_not_found", 403)
    flow = VocabularyLearningFlow.query.filter_by(
        student_id=profile.user_id, task_id=task.id
    ).first()
    goal = vocabulary_goal_for_task(task)
    if flow and (flow.vocabulary_goal != goal or flow.book_id != task.dictation_book_id):
        raise Refuse("task_changed", 403)
    if task_date_access(task).completed:
        saved = VocabularyTaskSettlement.query.filter_by(
            student_id=profile.user_id, task_id=task.id
        ).first()
        if not saved or not flow or flow.queue_token != saved.queue_token:
            raise Refuse("task_not_found", 403)
        return flow, saved
    words = _assigned_words(task)
    if not words:
        raise Refuse("task_not_found", 403)
    if flow:
        groups = web.json_value(flow.groups_json, [])
        if [i for group in groups for i in group["word_ids"]] != [w.id for w in words]:
            raise Refuse("task_changed", 403)
    return flow, None


def _word_score(flow, saved):
    # The settled first pass is authoritative. Total words, retries and notes are not scores.
    if flow.status != VocabularyLearningFlow.STATUS_COMPLETED or not saved.queue_token:
        return None
    try:
        result = web.json_value(saved.result_json, {})
    except RecursionError:
        return None
    correct, total = result.get("correct_count"), result.get("total_count")
    if (
        result.get("ok") is True
        and result.get("server_scored") is True
        and result.get("queue_token") == saved.queue_token
        and result.get("vocabulary_goal") == flow.vocabulary_goal
        and type(correct) is int
        and type(total) is int
        and 0 <= correct <= total
        and 0 < total < 2**53
    ):
        return {"correct": correct, "total": total}
    return None


def summary(task):
    if not enabled():
        return {}
    try:
        flow, saved = _checked_task(task, practice_access.account_profile())
    except Refuse:
        return {}
    summary = {"desktop_words": True}
    if saved and has_request_context() and getattr(request, "desktop_admitted", False) is True:
        score = _word_score(flow, saved)
        if score is not None:
            summary["desktop_word_score"] = score
    return summary


def task_state(student, task, flow):
    # GET must never call the mutating queue builder on a writable task.
    if flow and not task_date_access(task).read_only:
        return web.flow_envelope(student, task, learning._public_flow(flow))
    state = web.read_state(student, task)
    gate = state.get("gate") or {}
    if gate.get("required") and gate.get("active_session_id"):
        batch = review.get_review_session(
            student.user, gate["active_session_id"], gate["active_session_token"]
        )
        if batch["origin_task_id"] == task.id:
            check_batch(batch, task)
            return web.envelope(student, task, "review", review=web.sanitize_review(batch))
    return state


def check_batch(batch, task):
    if not batch:
        return
    if batch.get("session_mode") == "maintenance":
        raise Refuse("desktop_mandatory_only", 403)
    if task and batch.get("session_id") and batch["origin_task_id"] != task.id:
        raise Refuse("desktop_other_task", 403)


def check_session(student, task, body):
    user = student.user
    batch = review._session_for_user(
        user, body["session_id"], body["session_token"], require_token=True
    )
    now = review.utc_naive()
    if task and batch.origin_task_id != task.id:
        raise Refuse("desktop_other_task", 403)
    policy = vocabulary_error_review.session_mode(user, batch, now)
    day = review._review_date_for_origin_task(task, now) if task and not policy else local_date(now)
    if batch.review_date != day or batch.status not in (batch.STATUS_ACTIVE, batch.STATUS_SETTLED):
        raise Refuse("review_session_unavailable", 403)
    if policy == "maintenance":
        raise Refuse("desktop_mandatory_only", 403)
    if "queue_token" in body and batch.queue_token != body["queue_token"]:
        raise Refuse("queue_changed", 409)
    return batch


def project(value):
    """No web pronunciation endpoint, optional drills or unrelated session credentials."""
    if isinstance(value, list):
        return [project(v) for v in value]
    if isinstance(value, dict):
        return {
            k: project(v)
            for k, v in value.items()
            if k not in ("audio_url", "audio_tts_url", "active_session_token")
            and not k.startswith("optional_")
        }
    return value


SESSION = {"session_id", "session_token"}
QUEUE = {"queue_token"}
ATTEMPT = QUEUE | {"answer", "attempt_id"}
ANSWER = ATTEMPT | {"question_id", "word_id", "sense_id", "dimension", "response_kind"}
TASK_QUESTION = {"learning_question_id", "queue_item_id"}
REVIEW_ITEM = SESSION | {"review_item_id"}
FIELDS = {
    "sync": set(),
    "familiarity": QUEUE | {"word_id"},
    "answers": ANSWER | TASK_QUESTION | {"retry"},
    "corrections": ATTEMPT | {"learning_question_id"},
    "settle": QUEUE | {"duration_seconds"},
    "review/claim": set(),
    "review/answers": ANSWER | REVIEW_ITEM,
    "review/corrections": ANSWER | REVIEW_ITEM,
    "review/settle": QUEUE | SESSION | {"duration_seconds"},
    "review/continue": SESSION,
}


def validate(operation, body, student, task, flow):
    expected = FIELDS.get(operation)
    if operation == "recover":
        kind = body.get("kind")
        if kind == "review/corrections":
            expected = {"kind", "attempt_id"} | REVIEW_ITEM
        elif kind == "corrections" and task:
            expected = {"kind", "attempt_id", "learning_question_id"}
    if operation == "sync" and task and "attempt_id" in body:
        expected = {"attempt_id"}
    if request.headers.get("Origin") != request.host_url.rstrip("/"):
        raise Refuse("csrf", 403)
    if set(body) != expected:
        raise Refuse("invalid_parameters", 400)
    for key, value in body.items():
        if key == "retry":
            valid = type(value) is bool
        elif key == "duration_seconds":
            valid = type(value) is int and 0 <= value <= 2**31 - 1
        elif key.endswith("_id") and key not in ("attempt_id", "question_id"):
            valid = type(value) is int and 0 < value < 2**63
        else:
            valid = isinstance(value, str) and (key == "answer" or bool(value.strip()))
        if not valid:
            raise Refuse("invalid_parameters", 400)
    if "session_id" in body:
        return check_session(student, task, body)
    elif task and operation not in ("sync", "review/claim"):
        if not flow or ("queue_token" in body and body["queue_token"] != flow.queue_token):
            raise Refuse("queue_changed", 409)
