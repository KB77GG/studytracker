"""Build permission-neutral first/latest attempt summaries for IELTS practice."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable

from models import PracticeSubmissionAttempt
from services.ielts_practice_scoring import is_blank_answer

BLANK_LABEL = "未作答"


def _json_list(value: str | None) -> list:
    try:
        decoded = json.loads(value or "[]")
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    return decoded if isinstance(decoded, list) else []


def load_attempts_by_task(
    task_ids: Iterable[int],
) -> dict[int, list[PracticeSubmissionAttempt]]:
    """Load immutable snapshots in one query for authorized practice reports."""
    normalized_ids = sorted({int(task_id) for task_id in task_ids if task_id})
    if not normalized_ids:
        return {}
    rows = (
        PracticeSubmissionAttempt.query.filter(
            PracticeSubmissionAttempt.task_id.in_(normalized_ids)
        )
        .order_by(
            PracticeSubmissionAttempt.task_id.asc(),
            PracticeSubmissionAttempt.attempt_number.asc(),
            PracticeSubmissionAttempt.id.asc(),
        )
        .all()
    )
    grouped: dict[int, list[PracticeSubmissionAttempt]] = defaultdict(list)
    for row in rows:
        grouped[int(row.task_id)].append(row)
    return dict(grouped)


def retained_attempt_records(
    submission,
    snapshots: Iterable[PracticeSubmissionAttempt],
    *,
    kind: str,
) -> list[tuple[int, object]]:
    """Return known attempts without pretending overwritten legacy rows exist."""
    current_number = max(1, int(submission.attempt_count or 1))
    by_number: dict[int, object] = {}
    for row in snapshots:
        if row.kind != kind or int(row.task_id or 0) != int(submission.task_id or 0):
            continue
        number = max(1, int(row.attempt_number or 1))
        by_number[number] = row

    # The retained submission row is the canonical latest result. Newer
    # deployments also snapshot it, while legacy rows may have no snapshot.
    by_number[current_number] = submission
    return sorted(by_number.items())


def _is_correct_result(result: dict) -> bool:
    status = result.get("status")
    return status == "correct" or (status is None and result.get("correct") is True)


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def is_blank_result(result) -> bool:
    """An unanswered result row: nothing awarded and the raw submitted answer empty.

    Decided from the raw ``value`` only (``is_blank_answer``), never from display text: an
    answer of spaces is blank, a typed 未作答 is an answer. A partly scored row was answered.
    A legacy row that recorded no ``value`` had no answer and is blank.
    """
    if not isinstance(result, dict) or _is_correct_result(result):
        return False
    if _int(result.get("awarded")) > 0:
        return False
    return is_blank_answer(result.get("value"))


def _attempt_summary(number: int, row, *, latest_number: int) -> dict:
    correct_count = int(row.correct_count or 0)
    total_count = int(row.total_count or 0)
    # wrong_count keeps main's meaning for the published mini programs: every mark not
    # awarded, unanswered ones included. The split is additive.
    wrong_count = max(0, total_count - correct_count)
    blank_count = sum(
        _int(result.get("marks"), 1) or 1
        for result in _json_list(getattr(row, "results_json", None))
        if is_blank_result(result)
    )
    return {
        "attempt_number": number,
        "correct_count": correct_count,
        "total_count": total_count,
        "wrong_count": wrong_count,
        "blank_count": blank_count,
        "answered_wrong_count": max(0, wrong_count - blank_count),
        "accuracy": round(float(row.accuracy or 0.0), 1),
        "ielts_score": row.ielts_score,
        "duration_seconds": int(row.duration_seconds or 0),
        "wrong_numbers": _json_list(row.wrong_numbers_json),
        "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None,
        "is_first": number == 1,
        "is_latest": number == latest_number,
    }


def build_attempt_overview(
    submission,
    snapshots: Iterable[PracticeSubmissionAttempt],
    *,
    kind: str,
) -> dict:
    """Summarize known first/latest attempts and disclose unrecoverable gaps."""
    records = retained_attempt_records(submission, snapshots, kind=kind)
    current_number = max(1, int(submission.attempt_count or 1))
    retained_numbers = {number for number, _row in records if number <= current_number}
    attempts = [
        _attempt_summary(number, row, latest_number=current_number) for number, row in records
    ]
    first_attempt = next(
        (attempt for attempt in attempts if attempt["attempt_number"] == 1),
        None,
    )
    latest_attempt = next(
        (attempt for attempt in attempts if attempt["attempt_number"] == current_number),
        attempts[-1] if attempts else None,
    )
    score_delta = None
    if first_attempt and latest_attempt and current_number > 1:
        score_delta = round(
            float(latest_attempt["accuracy"]) - float(first_attempt["accuracy"]),
            1,
        )

    return {
        "attempt_count": current_number,
        "retained_attempt_count": len(retained_numbers),
        "legacy_missing_attempts": max(
            0,
            current_number - len(retained_numbers),
        ),
        "first_attempt": first_attempt,
        "latest_attempt": latest_attempt,
        "best_accuracy": (
            max(float(attempt["accuracy"]) for attempt in attempts) if attempts else None
        ),
        "score_delta": score_delta,
        "attempts": attempts,
    }


def attempt_wrong_answer_details(row) -> list[dict]:
    """Serialize retained wrong-answer rows without exposing unrelated data."""
    return [detail for _result, detail in _wrong_answer_rows(row)]


def _wrong_answer_rows(row) -> list[tuple[dict, dict]]:
    """Every result that did not score in full, unanswered included, in question order,
    with main's detail shape (the published mini programs read it)."""
    details = []
    for index, result in enumerate(_json_list(row.results_json)):
        if not isinstance(result, dict):
            continue
        status = result.get("status")
        if status == "correct" or (status is None and result.get("correct") is True):
            continue

        raw_numbers = result.get("numbers") or []
        if not isinstance(raw_numbers, list):
            raw_numbers = [raw_numbers]
        numbers = [value for value in raw_numbers if value not in (None, "")]
        raw_label = result.get("q")
        if numbers:
            question_label = "、".join(f"Q{number}" for number in numbers)
        elif raw_label not in (None, ""):
            label = str(raw_label)
            question_label = label if label.upper().startswith("Q") else f"Q{label}"
        else:
            question_label = f"Q{index + 1}"

        awarded = result.get("awarded") or 0
        marks = result.get("marks") or 1
        normalized_status = status or (
            "correct" if result.get("correct") is True else "incorrect"
        )
        details.append(
            (
                result,
                {
                    "question_label": question_label,
                    "student_answer": (
                        result.get("value")
                        if result.get("value") not in (None, "")
                        else BLANK_LABEL
                    ),
                    "correct_answer": result.get("answer") or "",
                    "awarded": awarded,
                    "marks": marks,
                    "status": normalized_status,
                    "status_label": result.get("status_label")
                    or (
                        f"部分正确 {awarded}/{marks}"
                        if normalized_status == "partial" or awarded
                        else "错误"
                    ),
                },
            )
        )
    return details


def build_detailed_attempt_history(
    submission,
    snapshots: Iterable[PracticeSubmissionAttempt],
    *,
    kind: str,
) -> dict:
    """Build one permission-neutral history payload for authorized viewers."""
    overview = build_attempt_overview(submission, snapshots, kind=kind)
    summaries = {
        int(attempt["attempt_number"]): attempt for attempt in overview["attempts"]
    }
    detailed_attempts = []
    for attempt_number, row in retained_attempt_records(
        submission,
        snapshots,
        kind=kind,
    ):
        summary = dict(summaries.get(attempt_number) or {})
        if not summary:
            continue
        # wrong_details keeps main's rows (unanswered included, main's status values); each
        # row only gains ``order`` and ``is_blank``. blank_details is an additive copy of the
        # unanswered rows. Readers that show blanks apart use is_blank, never both lists.
        wrong_details = []
        for order, (result, detail) in enumerate(_wrong_answer_rows(row)):
            detail["order"] = order
            detail["is_blank"] = is_blank_result(result)
            wrong_details.append(detail)
        summary["wrong_details"] = wrong_details
        summary["blank_details"] = [
            {**detail, "status": "blank", "status_label": BLANK_LABEL}
            for detail in wrong_details
            if detail["is_blank"]
        ]
        detailed_attempts.append(summary)
    overview["attempts"] = detailed_attempts
    return overview
