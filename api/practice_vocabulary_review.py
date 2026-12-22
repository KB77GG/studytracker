"""Independent cookie-authenticated vocabulary review, without a teacher task."""

import secrets

from flask import Blueprint, current_app, g, jsonify, render_template, request, session
from sqlalchemy.exc import SQLAlchemyError

from api import study_desk
from api.practice_vocabulary import ANSWER_FIELDS, database_error, domain_error, private_response
from models import db
from services import practice_vocabulary_review_web as web
from services import vocabulary_autonomous_review as review
from services.practice_student_identity import PracticeIdentityError, resolve_practice_student
from services.practice_vocabulary_http import enabled, payload_fields, prepare_request
from services.practice_vocabulary_recovery import _identifier, recover_correction
from services.practice_vocabulary_web import PracticeVocabularyError, sanitize_review
from services.task_date_gate import TaskDateGateError
from services.vocabulary_mastery import VocabularyMasteryError

practice_vocabulary_review_bp = Blueprint("practice_vocabulary_review", __name__)
API = "/api/practice/vocabulary/review"
APP_WORDS = "/practice/app/#words"


@practice_vocabulary_review_bp.before_request
def validate_request():
    if request.path.startswith(API + "/"):
        prepare_request()


practice_vocabulary_review_bp.after_request(private_response)


@practice_vocabulary_review_bp.get("/practice/vocabulary/review")
def review_page():
    boot = {"review_only": True, "task_id": "review", "stage": "booting", "api_base": API}
    status = 200
    try:
        enabled()
        student = resolve_practice_student()
        return_url = web.return_url(student, request.args.get("return_to"))
        boot.update(
            identity_key=student.identity_key,
            task={"id": "review", "title": "今日错词复习"},
            return_url=return_url,
            return_label=(
                "返回原任务"
                if return_url.startswith("/practice/vocabulary/tasks/")
                else "返回任务列表"
            ),
            csrf_token=session.setdefault("practice_vocabulary_csrf", secrets.token_urlsafe(32)),
        )
        if request.args.getlist("return_to") == [APP_WORDS] and study_desk.app_words_eligible():
            boot.update(return_url=APP_WORDS, return_label="返回词汇中心")
            if len(request.args) == 1 and current_app.config.get("PRACTICE_APP_WORD_STUDY_V2_ENABLED") is True:
                boot["study_v2"] = True
    except (PracticeIdentityError, PracticeVocabularyError) as error:
        status = getattr(error, "status", getattr(error, "status_code", 400))
        boot.update(
            stage="blocked",
            error=getattr(error, "code", getattr(error, "error", "identity_missing")),
            return_url=web.DEFAULT_RETURN_URL,
            return_label="返回任务列表",
        )
    return render_template("practice/vocabulary_task.html", boot_data=boot), status


@practice_vocabulary_review_bp.get(API + "/summary")
def summary():
    student = g.practice_student
    return jsonify(
        web.envelope(student, "review_home", summary=review.review_summary(student.user))
    )


@practice_vocabulary_review_bp.get(API + "/state")
@practice_vocabulary_review_bp.post(API + "/sync")
def state():
    return jsonify(web.read_state(g.practice_student))


def _reply(payload):
    db.session.commit()
    return jsonify(payload)


def _optional():
    mode = g.practice_payload.get("mode", "mandatory")
    if not isinstance(mode, str) or mode not in {"mandatory", "maintenance"}:
        raise PracticeVocabularyError("invalid_review_mode", 400)
    return mode == "maintenance"


@practice_vocabulary_review_bp.post(API + "/review/claim")
def claim():
    result = review.claim_today_review(g.practice_student.user, optional=_optional())
    return _reply(web.claim_response(g.practice_student, result))


def _context():
    payload = payload_fields(
        g.practice_payload,
        *ANSWER_FIELDS,
        "session_id",
        "session_token",
        "review_item_id",
        "duration_seconds",
    )
    return _identifier(payload, "session_id"), payload.get("session_token"), payload


def _answer(fn):
    student = g.practice_student
    session_id, token, payload = _context()
    feedback = fn(student.user, session_id, payload, session_token=token, independent_review=True)
    current = review.get_review_session(student.user, session_id, token)
    return _reply(
        web.envelope(student, "review_feedback", feedback=feedback, review=sanitize_review(current))
    )


@practice_vocabulary_review_bp.post(API + "/review/answers")
def answers():
    return _answer(review.submit_review_answer)


@practice_vocabulary_review_bp.post(API + "/review/corrections")
def corrections():
    return _answer(review.submit_review_correction)


@practice_vocabulary_review_bp.post(API + "/review/settle")
def settle():
    student = g.practice_student
    session_id, token, payload = _context()
    result = review.settle_review_session(
        student.user, session_id, payload, session_token=token, independent_review=True
    )
    current = review.get_review_session(student.user, session_id, token)
    return _reply(
        web.envelope(
            student,
            "review_done",
            settlement=result,
            summary=review.review_summary(student.user),
            review={
                key: current.get(key) for key in ("session_id", "session_token", "session_mode")
            },
        )
    )


@practice_vocabulary_review_bp.post(API + "/review/continue")
def next_batch():
    session_id, token, _payload = _context()
    result = review.continue_review(
        g.practice_student.user, session_id, session_token=token, independent_review=True
    )
    return _reply(web.claim_response(g.practice_student, result))


@practice_vocabulary_review_bp.post(API + "/recover")
def recover():
    if g.practice_payload.get("kind") != "review/corrections":
        raise PracticeVocabularyError("invalid_recovery_kind", 400)
    return jsonify(recover_correction(g.practice_student, None, g.practice_payload))


for _error in (
    PracticeIdentityError,
    PracticeVocabularyError,
    review.VocabularyAutonomousReviewError,
    VocabularyMasteryError,
    TaskDateGateError,
):
    practice_vocabulary_review_bp.register_error_handler(_error, domain_error)
practice_vocabulary_review_bp.register_error_handler(SQLAlchemyError, database_error)
