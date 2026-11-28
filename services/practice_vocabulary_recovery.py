"""Read exact saved correction feedback without advancing either vocabulary queue."""

from __future__ import annotations

import secrets

from models import (
    VocabularyLearningQuestion,
    VocabularyReviewAttempt,
    VocabularyReviewItem,
    VocabularyReviewSession,
)
from services import vocabulary_autonomous_review as review
from services import vocabulary_group_learning as learning
from services.practice_vocabulary_web import (
    PracticeVocabularyError,
    answer_feedback,
    sanitize_question,
)
from services.vocabulary_remediation import MAX_CORRECTION_ATTEMPTS


def group_correction_feedback(question, result):
    """Describe the saved correction, including its own answer, never the next item."""
    feedback = {key: value for key, value in result.items() if key.startswith("correction_")}
    feedback.update(
        is_correct=bool(result.get("correction_is_correct")),
        student_answer=question.correction_answer,
        idempotent=bool(result.get("correction_idempotent")),
        learning_question_id=question.id,
        word_id=question.word_id,
        revealed_answer=learning._revealed_answer(question),
        answer_feedback=answer_feedback(question.word, question),
    )
    return feedback


def _identifier(payload, key):
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise PracticeVocabularyError("invalid_" + key, 400)
    try:
        result = int(value)
    except (ValueError, TypeError):
        raise PracticeVocabularyError("invalid_" + key, 400) from None
    if not 0 < result <= 2**63 - 1:
        raise PracticeVocabularyError("invalid_" + key, 400)
    return result


def _group_saved(user, task, payload, attempt_id):
    question = VocabularyLearningQuestion.query.filter_by(
        id=_identifier(payload, "learning_question_id"),
        student_id=user.id,
        task_id=task.id,
        correction_attempt_id=attempt_id,
    ).first()
    if not question or not question.first_attempt_id or question.correction_is_correct is None:
        return None
    correct = bool(question.correction_is_correct)
    count = int(question.correction_count or 0)
    exhausted = not correct and count >= MAX_CORRECTION_ATTEMPTS
    result = {
        "correction_is_correct": correct,
        "correction_count": count,
        "correction_exhausted": exhausted,
        "correction_completed": correct or exhausted,
        "correction_required": not correct and not exhausted,
        "correction_idempotent": True,
        "correction_attempt_id": attempt_id,
    }
    question_data = sanitize_question(
        learning._public_question(question, correction=True), reveal=True
    )
    return {
        "stage": "feedback",
        "feedback": group_correction_feedback(question, result),
        "question": question_data,
    }


def _review_saved(user, payload, attempt_id):
    session_id = _identifier(payload, "session_id")
    item_id = _identifier(payload, "review_item_id")
    token = payload.get("session_token")
    session = VocabularyReviewSession.query.filter_by(id=session_id, student_id=user.id).first()
    if not isinstance(token, str) or not token or not session or not secrets.compare_digest(
        session.session_token.encode(), token.encode()
    ):
        raise PracticeVocabularyError("review_session_not_found", 404)
    item = VocabularyReviewItem.query.filter_by(
        id=item_id, session_id=session.id, student_id=user.id
    ).first()
    attempt = VocabularyReviewAttempt.query.filter_by(
        student_id=user.id,
        session_id=session.id,
        item_id=item_id,
        attempt_id=attempt_id,
        attempt_kind="correction",
    ).first()
    if not item or not attempt or not item.first_attempt_id:
        return None
    # A later correction must not overwrite the verdict of the requested one.
    count = VocabularyReviewAttempt.query.filter(
        VocabularyReviewAttempt.item_id == item.id,
        VocabularyReviewAttempt.attempt_kind == "correction",
        VocabularyReviewAttempt.id <= attempt.id,
    ).count()
    correct = bool(attempt.is_correct)
    exhausted = not correct and count >= MAX_CORRECTION_ATTEMPTS
    feedback = review._answer_result(item, attempt, idempotent=True)
    feedback.update(
        correction_is_correct=correct,
        correction_answer=attempt.student_answer,
        correction_count=count,
        correction_exhausted=exhausted,
        correction_completed=correct or exhausted,
        correction_required=not correct and not exhausted,
        correction_attempt_id=attempt_id,
    )
    return {
        "stage": "review_feedback",
        "feedback": feedback,
        "question": sanitize_question(review._public_item(item), reveal=True),
    }


def recover_correction(student, task, payload):
    """Only reveal a correction owned by this identity and named by its saved attempt."""
    kind = payload.get("kind")
    if kind not in {"corrections", "review/corrections"}:
        raise PracticeVocabularyError("invalid_recovery_kind", 400)
    attempt_id = payload.get("attempt_id")
    if not isinstance(attempt_id, str) or not attempt_id.strip() or len(attempt_id) > 96:
        raise PracticeVocabularyError("invalid_attempt_id", 400)
    result = (
        _group_saved(student.user, task, payload, attempt_id)
        if kind == "corrections"
        else _review_saved(student.user, payload, attempt_id)
    )
    return {"ok": True, "recovered": bool(result), **(result or {})}
