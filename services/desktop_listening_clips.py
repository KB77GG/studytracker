"""Optional reviewed sentence coordinates on the assigned desktop receipt only.

No catalogue, inferred approvals or request-supplied links. Only the isolated
test bench supplies the independently checked material records for this prototype.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass

from flask import current_app, request

from services import desktop_listening as desk
from services import desktop_listening_audio as media
from services import desktop_paper, practice_access, practice_feedback
from services.ielts_practice_scoring import is_blank_answer
from services.question_type_review import _normalized_spoken_text as spoken


@dataclass(frozen=True)
class Approval:
    test: str
    section: int
    version: str
    audio: str
    media_digest: str
    duration: float  # measured for precisely these original bytes
    basis: str
    fingerprint: str
    qid: str
    frozen_row: int
    row: int
    start: float
    end: float


def _seconds(value):
    return type(value) in (int, float) and 0 <= value < math.inf


def _positive(value):
    return type(value) is int and value > 0


def _questions(section):
    return [(g, q) for g in section["groups"] for q in g["questions"]]


def _overlaps(q, row):
    a, b = q.get("start"), q.get("end")
    x, y = row.get("start"), row.get("end")
    return all(map(_seconds, (a, b, x, y))) and max(a, x) < min(b, y)


def _unique_source(original, link, text):
    rows = original["transcript"]
    if type(link.frozen_row) is not int or not 0 <= link.frozen_row < len(rows):
        return False
    row = rows[link.frozen_row]
    questions = [q for _, q in _questions(original)]
    (question,) = [q for q in questions if str(q.get("id")) == link.qid]
    return (
        spoken(row["en"]) == text
        and sum(spoken(r["en"]) == text for r in rows) == 1
        and [i for i, r in enumerate(rows) if _overlaps(question, r)] == [link.frozen_row]
        and sum(_overlaps(q, row) for q in questions) == 1
    )


def _single_miss(section, sub, qid):
    # An omitted ID may fall back to a display number in older exercises.
    # Never use that alias, nor an individual number from a checkbox group.
    ((group, q),) = [(g, q) for g, q in _questions(section) if str(q.get("id")) == qid]
    (unit,) = [r for r in sub["results"] if qid in r["ids"] or r["answer_key"] == qid]
    if (
        not (type(q["id"]) is str or _positive(q["id"]))
        or group.get("response_layout") == "combined_multi"
        or q.get("response_kind") == "multiple_choice_multiple"
        or not _positive(q["number"])
        or unit["ids"] != [qid]
        or unit["answer_key"] != qid
        or (q.get("answer_key") or qid) != qid
        or unit["numbers"] != [q["number"]]
        or not _positive(unit["numbers"][0])
        or type(unit["section"]) is not int
        or unit["section"] != section["section"] - 1
        or unit["status"] != "incorrect"
        or unit["correct"] is not False
        or type(unit["marks"]) is not int
        or unit["marks"] != 1
        or type(unit["awarded"]) is not int
        or unit["awarded"] != 0
        or not isinstance(unit["answer"], str)
        or not unit["answer"].strip()
        or unit["answer"] != q["answer"]
        or not isinstance(unit["value"], str)
        or is_blank_answer(unit["value"])
        or unit["value"] != sub["answers"].get(qid, "")
    ):
        return False
    return True


def _match(link, original, section, sub, projected):
    if not _single_miss(projected, sub, link.qid):
        return False
    (question,) = [q for _, q in _questions(section) if str(q["id"]) == link.qid]
    axis, review = section["audio_timeline"], question["audio_review"]
    if (
        axis["available"] is not True
        or review["available"] is not True
        or type(axis["version"]) is not int
        or axis["version"] != 1
        or link.basis not in ("source_original", "sidecar_current")
        or not link.basis == axis["basis"] == review["basis"]
        or not re.fullmatch("[0-9a-f]{64}", link.fingerprint)
        or not link.fingerprint == axis["fingerprint"] == review["timeline_fingerprint"]
        or not _seconds(link.duration)
    ):
        return False
    for item in (axis, review):
        expected = item.get("expected_duration")
        if expected is not None and (not _seconds(expected) or expected != link.duration):
            return False
    rows = section["transcript"]
    last = 0
    for row in rows:
        a, b = row["start"], row["end"]
        if not (_seconds(a) and _seconds(b) and last <= a < b <= link.duration):
            return False
        last = b
    if type(link.row) is not int or not 0 <= link.row < len(rows):
        return False
    row = rows[link.row]
    text = spoken(row["en"])
    a, b = review["answer_start"], review["answer_end"]
    left, right = review["start"], review["end"]
    return (
        bool(text)
        and sum(spoken(r["en"]) == text for r in rows) == 1
        and _unique_source(original, link, text)
        and review["evidence"] == [{"text": row["en"], "translation": row.get("cn", "")}]
        and projected["transcript"][link.row]["en"] == row["en"]
        and all(map(_seconds, (a, b, left, right, link.start, link.end)))
        and left <= a < b <= right <= link.duration
        and (a, b) == (row["start"], row["end"]) == (link.start, link.end)
    )


def _candidates(records, original, section, projected, digest, data):
    links = [
        r
        for r in records
        if type(r) is Approval
        and r.test == projected["id"]
        and _positive(r.section)
        and r.section == section["section"]
        and r.version == data["material_version"]
        and type(r.qid) is str
        and re.fullmatch("[A-Za-z0-9_-]+", r.qid)
    ]
    counts = Counter(link.qid for link in links)
    result = {}
    for link in links:
        if counts[link.qid] != 1 or link.audio != section["audio"] or link.media_digest != digest:
            continue
        try:
            if _match(link, original, section, data["submission"], projected["sections"][0]):
                result[link.qid] = dict(row_index=link.row, start=link.start, end=link.end)
        except (LookupError, TypeError, ValueError, AttributeError):
            # Absent/ambiguous evidence cannot disable an otherwise valid manual review.
            continue
    return result


def attach(data, task, row, source, prepared, projected):
    """Called after ordinary admission, attempt/version checks and desktop redaction."""
    profile = practice_access.account_profile()
    scope = desk.scope(task)
    if (
        not current_app.testing
        or not getattr(request, "desktop_admitted", False)
        or not profile
        or not scope
        or data.get("synced") is not True
        or row.student_id != profile.id
        or row.attempt_id != data["attempt_id"]
        or not practice_feedback.reviewable(row.attempt.submitted_at)
        or not desktop_paper.eligible(task, profile, task.listening_test_submission)
        or desktop_paper.latest(task, profile, "listening", task.listening_exercise_id, scope)
        != row
    ):
        return None
    original, section = source["sections"][scope - 1], prepared["sections"][scope - 1]
    if (
        not _positive(section["section"])
        or section["section"] != scope
        or projected["id"] != task.listening_exercise_id
        or projected["source"] != "idictation_xyy"
    ):
        return None
    try:
        path = desk.audio_path(section)
        if not path:
            raise ValueError("missing media")
        digest = media.source_digest(path)
    except (OSError, ValueError, RuntimeError):
        data["review_unavailable"] = "material_changed"
        return None
    records = current_app.extensions.get("desktop_listening_approvals")
    if type(records) is tuple:
        clips = _candidates(records, original, section, projected, digest, data)
        if clips:
            data["answer_clips"] = clips
    return projected
