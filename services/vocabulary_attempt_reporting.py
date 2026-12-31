"""Display persisted dictation actions in existing answer history surfaces."""

from __future__ import annotations

import json

from models import (
    DictationRecord,
    DictationWord,
    StudentProfile,
    StudentWordMastery,
    VocabularyLearningQuestion,
    VocabularyTaskSettlement,
)


def dictation_attempt_display(attempts: list) -> dict:
    """Keep a forgotten action visible even when a later retry was correct."""
    latest = attempts[-1] if attempts else None
    kind = (getattr(latest, "response_kind", None) or "answer") if latest else None
    answer = (latest.student_answer or "") if latest else ""
    forgot_count = sum(
        (getattr(attempt, "response_kind", None) or "answer") == "forgot" for attempt in attempts
    )
    if kind == "forgot":
        displayed = f"忘了（已输入：{answer}）" if answer else "忘了"
    else:
        displayed = answer or "未作答"
        if forgot_count:
            displayed += "（曾点忘了）"
    return {
        "student_answer": displayed,
        "response_kind": kind,
        "first_response_kind": (
            getattr(attempts[0], "response_kind", None) or "answer" if attempts else None
        ),
        "forgot_count": forgot_count,
    }


def _group_score(task_id, student_id):
    receipt = VocabularyTaskSettlement.query.filter_by(
        task_id=task_id, student_id=student_id
    ).first()
    if receipt is None:
        return None
    try:
        result = json.loads(receipt.result_json)
    except (TypeError, ValueError):
        return None
    if not isinstance(result, dict) or result.get("task_mode") != "vocabulary_group_v2":
        return None
    right, total = result.get("correct_count"), result.get("total_count")
    if type(right) is int and type(total) is int and 0 <= right <= total and total:
        return f"首答 {right}/{total} 题正确"
    return None


def _group_answers(task, student_id, attempts):
    """Use the exact question already answered, never a different meaning of the word."""
    from services.vocabulary_group_learning import _revealed_answer

    last = {key: rows[-1] for key, rows in attempts.items() if rows[-1].vocabulary_phase}
    answers = {}
    if not last:
        return answers
    questions = VocabularyLearningQuestion.query.filter_by(
        task_id=task.id, student_id=student_id, book_id=task.dictation_book_id
    )
    for question in questions:
        record = last.get(question.word_id)
        if not record or not record.attempt_id or record.book_id != question.book_id:
            continue
        if record.vocabulary_question_id != question.question_id:
            continue
        if record.attempt_id not in (question.first_attempt_id, question.retry_attempt_id):
            continue
        try:
            answer = _revealed_answer(question)
        except (TypeError, AttributeError):
            continue
        if isinstance(answer, str) and answer.strip():
            answers[question.word_id] = answer
    return answers


def parent_dictation_report(task, include_items):
    """Keep the existing per-word latest result separate from the graded first attempts."""
    word_query = DictationWord.query.filter_by(book_id=task.dictation_book_id)
    start = max(1, int(task.dictation_word_start or 1))
    word_query = word_query.filter(DictationWord.sequence >= start)
    if task.dictation_word_end:
        word_query = word_query.filter(DictationWord.sequence <= int(task.dictation_word_end))
    words = word_query.order_by(DictationWord.sequence).all()

    record_rows = (
        DictationRecord.query.filter_by(task_id=task.id)
        .order_by(DictationRecord.created_at, DictationRecord.id)
        .all()
    )
    records_by_word = {}
    for row in record_rows:
        records_by_word.setdefault(row.word_id, []).append(row)

    known_word_ids = {word.id for word in words} | set(records_by_word)
    if not words and known_word_ids:
        words = (
            DictationWord.query.filter(DictationWord.id.in_(known_word_ids))
            .order_by(DictationWord.sequence)
            .all()
        )

    student_id = None
    if record_rows:
        student_id = record_rows[-1].student_id
    else:
        profile = StudentProfile.query.filter_by(
            full_name=task.student_name, is_deleted=False
        ).first()
        student_id = profile.user_id if profile else None

    mastery_by_word = {}
    if student_id and known_word_ids:
        mastery_rows = StudentWordMastery.query.filter(
            StudentWordMastery.student_id == student_id,
            StudentWordMastery.word_id.in_(known_word_ids),
        ).all()
        mastery_by_word = {row.word_id: row for row in mastery_rows}

    group_score, group_answers = None, {}
    if any(row.vocabulary_phase for row in record_rows) and all(
        row.student_id == student_id for row in record_rows
    ):
        group_score = _group_score(task.id, student_id)
        if include_items:
            group_answers = _group_answers(task, student_id, records_by_word)

    items = []
    attempted = correct = wrong = mastered = 0
    for word in words:
        attempts = records_by_word.get(word.id) or []
        latest = attempts[-1] if attempts else None
        mastery = mastery_by_word.get(word.id)
        if latest:
            attempted += 1
            if latest.is_correct:
                correct += 1
                result_status, result_label = "correct", "正确"
            else:
                wrong += 1
                result_status, result_label = "wrong", "需复习"
        else:
            result_status, result_label = "unanswered", "未测试"

        level = int(mastery.review_level or 0) if mastery else 0
        if level >= StudentWordMastery.LEVEL_GRADUATED:
            mastered += 1
            mastery_label = "已掌握"
        elif level > 0:
            mastery_label = "巩固中"
        else:
            mastery_label = "未掌握"

        if include_items:
            items.append(
                {
                    "id": f"word-{word.id}",
                    "number": word.sequence,
                    "prompt": word.word,
                    "translation": word.translation or word.core_meaning_zh or "",
                    **dictation_attempt_display(attempts),
                    "correct_answer": (
                        group_answers.get(word.id, "暂无可核对的答案")
                        if latest and latest.vocabulary_phase
                        else word.word
                    ),
                    "result_status": result_status,
                    "result_label": result_label,
                    "attempt_count": len(attempts),
                    "mistake_count": int(mastery.mistake_count or 0)
                    if mastery
                    else sum(1 for row in attempts if not row.is_correct),
                    "mastery_label": mastery_label,
                    "review_level": level,
                    "next_review_at": mastery.next_review_at.isoformat()
                    if mastery and mastery.next_review_at
                    else None,
                }
            )

    summary = f"应背 {len(words)} 词 · 已测 {attempted} · 正确 {correct} · 需复习 {wrong}"
    if group_score:
        summary = f"{group_score}。最近作答按词统计，已测 {attempted} 词，正确 {correct} 词，需复习 {wrong} 词。"
    return {
        "kind": "dictation",
        "summary_text": summary,
        "summary": {
            "assigned_total": len(words),
            "attempted_total": attempted,
            "correct_total": correct,
            "wrong_total": wrong,
            "pending_total": 0,
            "mastered_total": mastered,
        },
        "items": items,
    }
