"""Read-only compatibility checks for web receipts saved before paper versions.

The original grade is the record of truth. Only generate the *blank* rubric for
comparison, never mark a student's answers again or backfill a version.
"""

import json
from datetime import datetime

from services import ielts_practice_scoring as scoring
from services.exam_sprint_store import VERSIONED_ID
from services.practice_legacy_sources import source_matches

CUTOVER = datetime(2027, 1, 1, 5, 3)  # Database timestamps are UTC.


def before_versions(stamp):
    return isinstance(stamp, datetime) and stamp.tzinfo is None and stamp < CUTOVER


def _signature(row, fields):
    # Compare JSON types as well as values (in Python, True == 1).
    return json.dumps([row[key] for key in fields], allow_nan=False, sort_keys=True)


def mismatch(kind, test_id, scope, payload, record):
    """Return a rejection reason or None. Load ninefen_* only via its verified store."""
    if not before_versions(record.submitted_at) or record.test_id != test_id:
        return "receipt"
    if not isinstance(payload, dict) or payload.get("id") != test_id:
        return "paper"
    if kind not in ("reading", "listening", "listening_jijing"):
        return "subject"
    try:
        rows = json.loads(record.results_json)
        if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
            return "results"
        if kind == "listening_jijing":
            if scope:
                return "scope"
            blank = scoring.grade_listening_jijing_answers(payload, {})
        else:
            grade = getattr(scoring, f"grade_{kind}_test_answers")
            blank = grade(payload, {}, scope or None)
        expected = blank["results"]
        if blank["total"] != record.total_count or len(rows) != len(expected):
            return "count"
        for saved, current in zip(rows, expected, strict=True):
            fields = ["ids", "numbers", "marks", "passage" if kind == "reading" else "section"]
            if "answer_key" in saved:  # Not recorded by the earliest listening grader.
                fields.append("answer_key")
            if _signature(saved, fields) != _signature(current, fields):
                return "questions"
            if _signature(saved, ["answer"]) != _signature(current, ["answer"]):
                return "answer"
            if type(saved.get("awarded")) is not int or not 0 <= saved["awarded"] <= saved["marks"]:
                return "awarded"
        # The sprint loader checks the immutable content receipt before returning
        # these documents. Mutable static papers require a separate dated digest.
        if kind in ("reading", "listening_jijing") and VERSIONED_ID.fullmatch(test_id):
            return None
        if not source_matches(kind, test_id, scope, payload, record.submitted_at):
            return "source"
    except (
        AttributeError,
        LookupError,
        OSError,
        TypeError,
        ValueError,
        RecursionError,
        OverflowError,
    ):
        return "invalid"
    return None


def display_status(rows):
    """Fill missing display fields in the response only, from the actual points awarded."""
    for row in rows:
        if not row.get("status"):
            points, marks = row["awarded"], row["marks"]
            status = "correct" if points == marks else "partial" if points else "incorrect"
            label = {"correct": "正确", "partial": "部分正确", "incorrect": "错误"}[status]
            row.update(status=status, status_label=f"{label} {points}/{marks}")


def verified_part(part_id, raw, record):
    """Both the history HTML and the web receipt use the identical part check."""
    if not raw or not before_versions(record.submitted_at):
        return None
    try:
        part = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None
    if isinstance(part, dict) and not mismatch("listening_jijing", part_id, 0, part, record):
        return part
    return None
