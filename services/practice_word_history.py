"""Read-only student projections of settled vocabulary tasks and review batches."""

import re

from sqlalchemy import and_, func, or_

from dictation_answers import canonical_vocabulary_word
from models import DictationBook, DictationWord, Task, db
from models import VocabularyLearningFlow as Flow
from models import VocabularyLearningQuestion as Question
from models import VocabularyReviewSession as Review
from models import VocabularyReviewSettlement as ReviewReceipt
from models import VocabularyTaskSettlement as TaskReceipt
from services import practice_access, vocabulary_autonomous_review
from services.practice_vocabulary_tasks import vocabulary_task_clause, vocabulary_task_metadata
from services.practice_vocabulary_web import json_value
from services.task_date_gate import beijing_now


def _page(rows, number, size, render):
    total = rows.order_by(None).with_entities(func.count()).scalar()
    pages = max(1, (total + size - 1) // size)
    page = min(number, pages)
    batch = rows.offset((page - 1) * size).limit(size).all()
    return dict(total=total, pages=pages, page=page, items=[render(row) for row in batch])


def _count(value):
    return value if type(value) is int and 0 <= value <= 2**31 - 1 else None


def _score(row, result):
    # Retain missing legacy fields as unknown. Never use today's mutable Task.accuracy.
    total = _count(result.get("total_count", result.get("scorable_count")))
    correct = _count(result.get("correct_count"))
    if total is None or (correct is not None and correct > total):
        correct = None
    return dict(
        at=beijing_now(row.settled_at).strftime("%Y-%m-%d %H:%M"), correct=correct, total=total
    )


def _task(row):
    result = json_value(row.result_json, {})
    score = _score(row, result)
    accuracy = result.get("accuracy")
    # Both v2 settlement writers round to a tenth. Do not invent a percentage
    # for an empty task or retain one that conflicts with the frozen counts.
    if (
        type(accuracy) not in (int, float)
        or not score["total"]
        or score["correct"] is None
        or accuracy != round(score["correct"] / score["total"] * 100, 1)
    ):
        accuracy = None
    metadata = vocabulary_task_metadata(row, book_titles={row.dictation_book_id: row.book_title})
    return dict(
        task_id=row.id,
        title=metadata["title"],
        **score,
        accuracy=accuracy,
        retries=_count(result.get("retry_count")),
        missed=score["total"] - score["correct"] if score["correct"] is not None else None,
    )


def _settled(profile):
    # Require the web task's current name, the desk owner and the immutable receipt owner.
    # task_date_access treats completed tasks as history even after their cutoff.
    return (
        db.session.query(TaskReceipt)
        .select_from(TaskReceipt)
        .join(Task, Task.id == TaskReceipt.task_id)
        .outerjoin(Flow, and_(Flow.task_id == Task.id, Flow.student_id == TaskReceipt.student_id))
        .filter(
            TaskReceipt.student_id == profile.user_id,
            Task.student_name == profile.full_name,
            practice_access.owner_filter(profile),
            Task.cancelled_at.is_(None),
            Task.status.in_(("done", "completed", "finished")),
            vocabulary_task_clause(),
            # Support older receipts without a group flow, but never mix a newer or live queue.
            or_(
                Flow.id.is_(None),
                and_(
                    Flow.status == Flow.STATUS_COMPLETED,
                    Flow.queue_token == TaskReceipt.queue_token,
                    Flow.book_id == Task.dictation_book_id,
                    Flow.vocabulary_goal == func.lower(func.trim(Task.vocabulary_goal)),
                ),
            ),
        )
    )


def _tasks(profile, number):
    rows = (
        _settled(profile)
        .outerjoin(DictationBook, DictationBook.id == Task.dictation_book_id)
        .with_entities(
            Task.id,
            Task.detail,
            Task.dictation_book_id,
            Task.vocabulary_goal,
            Task.dictation_word_start,
            Task.dictation_word_end,
            DictationBook.title.label("book_title"),
            TaskReceipt.settled_at,
            TaskReceipt.result_json,
        )
        .order_by(TaskReceipt.settled_at.desc(), TaskReceipt.id.desc())
    )
    return _page(rows, number, 5, _task)


def _reviews(profile, number):
    rows = (
        db.session.query(ReviewReceipt.settled_at, ReviewReceipt.result_json)
        .join(Review, Review.id == ReviewReceipt.session_id)
        .filter(
            ReviewReceipt.student_id == profile.user_id,
            Review.student_id == profile.user_id,
            Review.status == Review.STATUS_SETTLED,
            Review.session_token == ReviewReceipt.session_token,
        )
        .order_by(ReviewReceipt.settled_at.desc(), ReviewReceipt.id.desc())
    )
    return _page(rows, number, 5, lambda row: _score(row, json_value(row.result_json, {})))


def _miss(row):
    return dict(
        word=canonical_vocabulary_word(row.word, row.accepted_answers) if row.word else "",
        meaning=row.core_meaning_zh or row.translation or "",
        forgot=row.first_response_kind == "forgot",
        retry=row.retry_is_correct if row.retried else None,
    )


def _misses(profile, task_id, number):
    receipt = _settled(profile).filter(Task.id == task_id).with_entities(Flow.id).first()
    if receipt is None:
        return None
    # Legacy settlements may have no group or no material. Never fall back to another queue.
    rows = (
        db.session.query(
            Question.first_response_kind,
            Question.retry_attempt_id.isnot(None).label("retried"),
            Question.retry_is_correct,
            DictationWord.word,
            DictationWord.accepted_answers,
            DictationWord.core_meaning_zh,
            DictationWord.translation,
        )
        .join(Flow, Flow.id == Question.flow_id)
        .outerjoin(
            DictationWord,
            and_(
                DictationWord.id == Question.word_id,
                DictationWord.book_id == Question.book_id,
                DictationWord.sense_id == Question.sense_id,
            ),
        )
        .filter(
            Question.flow_id == receipt.id,
            Question.student_id == profile.user_id,
            Question.task_id == task_id,
            Question.book_id == Flow.book_id,
            Question.score_eligible.is_(True),
            Question.first_attempt_id.isnot(None),
            Question.first_is_correct.is_(False),
        )
        .order_by(Question.question_order, Question.id)
    )
    return dict(task_id=task_id, **_page(rows, number, 10, _miss))


def history_page(profile, args):
    """Return a page, None for an unavailable task, or raise ValueError for bad filters."""
    allowed = {"task_id", "page"} if "task_id" in args else {"kind", "page"}
    number = args.get("page", "1")
    kind = args.get("kind", "tasks")
    if (
        any(k not in allowed or len(args.getlist(k)) != 1 for k in args)
        or not re.fullmatch("[1-9][0-9]{0,8}", number)
        or kind not in ("tasks", "reviews")
    ):
        raise ValueError("invalid_filter")
    if "task_id" in args:
        key = args["task_id"]
        if not re.fullmatch("[1-9][0-9]{0,18}", key) or int(key) >= 2**63:
            raise ValueError("invalid_filter")
        return _misses(profile, int(key), int(number))

    records = _tasks(profile, int(number)) if kind == "tasks" else _reviews(profile, int(number))
    summary = vocabulary_autonomous_review.review_summary(profile.user)
    return dict(
        kind=kind,
        **records,
        review=dict(
            due=summary["review_due_count"],
            active=bool(summary["has_active_session"] or summary.get("optional_active_session_id")),
            optional=bool(summary.get("optional_available")),
        ),
    )
