"""Verified answer sentences, only on an authorized desktop receipt."""

import math
import re
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

from flask import current_app, request

from services import desktop_listening as desk
from services import desktop_listening_audio as media
from services import desktop_paper, practice_access, practice_feedback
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
    original_cue: bool = False


# Reviewed against the source question IDs, explanations and zero-based lyric
# ranges. These are sentence indices, not a second copy of the time axis.
_VERSION = "a963d42d538d512ce3e7592348133c36fc5759a48a37e226952e4095f042dc1c"
_MEDIA = "831e88c84fff69ad22ad5576ed31b19dff5f8e2d3e94032fc1bc48b57c2e7a67"
_SIDECAR = "6f41fb51b87bd024d1ba5cdb270ce6e304dab5fcf107aa2dc73ece86deee507d"
_ROWS = (10, 20, 25, 30, 35, 40, 44, 47, 53, 56)


def _original_links(original, digest, prefix):
    """This particular original MP3 has 58 sentence cues and a closing cue.

    The quiz stores cue endpoints truncated to centiseconds in milliseconds.
    Its window can contain several lines. The web player separately adjusts
    pauses, so use its evidence to confirm the line, never as sample offsets.
    """
    if digest != _MEDIA or b'xmpDM:frameRate="f44100"' not in prefix:
        return ()
    points = [int(p) for p in re.findall(rb'xmpDM:startTime="([0-9]{1,9})"', prefix)]
    if len(points) != 59 or any(a >= b for a, b in pairwise(points)):
        return ()
    links = []
    for _, q in _questions(original):
        number = q["number"]
        if not _positive(number) or number > len(_ROWS) or str(q["id"]) != str(number):
            continue
        i = _ROWS[number - 1]
        ref = q["answer_sentences"]
        lo, hi = ref["lyc_index"]
        if not (
            type(lo) is type(hi) is int
            and 0 <= lo <= i < hi < len(points)
            and points[lo] * 100 // 44100 * 10 == ref["start_time"] == round(q["start"] * 1000)
            and points[hi] * 100 // 44100 * 10 == ref["end_time"] == round(q["end"] * 1000)
        ):
            continue
        links.append(
            Approval(
                "ielts18_test1",
                1,
                _VERSION,
                "ielts18_test1_s1.mp3",
                _MEDIA,
                325.851429,
                "sidecar_current",
                _SIDECAR,
                str(number),
                i,
                i,
                points[i] / 44100,
                points[i + 1] / 44100,
                original_cue=True,
            )
        )
    return tuple(links)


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
        and _overlaps(question, row)
        and (link.original_cue or sum(_overlaps(question, r) for r in rows) == 1)
        and sum(_overlaps(q, row) for q in questions) == 1
    )


def _single_result(section, sub, qid):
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
        or unit["status"] not in ("correct", "incorrect")
        or unit["correct"] is not (unit["status"] == "correct")
        or type(unit["marks"]) is not int
        or unit["marks"] != 1
        or type(unit["awarded"]) is not int
        or unit["awarded"] != int(unit["correct"])
        or not isinstance(unit["answer"], str)
        or not unit["answer"].strip()
        or unit["answer"] != q["answer"]
        or not isinstance(unit["value"], str)
        or (unit["correct"] and not unit["value"].strip())
        or unit["value"] != sub["answers"].get(qid, "")
    ):
        return False
    return True


def _match(link, original, section, sub, projected):
    if not _single_result(projected, sub, link.qid):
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
    evidence = {"text": row["en"], "translation": row.get("cn", "")}
    if not (
        bool(text)
        and sum(spoken(r["en"]) == text for r in rows) == 1
        and _unique_source(original, link, text)
        and projected["transcript"][link.row]["en"] == row["en"]
        and all(map(_seconds, (a, b, left, right, link.start, link.end)))
        and left <= a < b <= right <= link.duration
    ):
        return False
    if link.original_cue:
        return (
            link.frozen_row == link.row == original["transcript"][link.row]["order"] == row["order"]
            and review["evidence"].count(evidence) == 1
            and a <= row["start"] < row["end"] <= b
            and left <= link.start < link.end <= right
            and max(link.start, row["start"]) < min(link.end, row["end"])
        )
    return review["evidence"] == [evidence] and (a, b) == (
        row["start"],
        row["end"],
    ) == (link.start, link.end)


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
                result[link.qid] = dict(
                    row_index=link.row, start=link.start, end=link.end, duration=link.duration
                )
        except (LookupError, TypeError, ValueError, AttributeError):
            # Absent/ambiguous evidence cannot disable an otherwise valid manual review.
            continue
    return result


def attach(data, task, row, source, prepared, projected):
    """Called after ordinary admission, attempt/version checks and desktop redaction."""
    records = (
        current_app.extensions.get("desktop_listening_approvals") if current_app.testing else None
    )
    reviewed = row.material_version == _VERSION
    if not reviewed and not records:
        return projected
    profile = practice_access.account_profile()
    scope = desk.scope(task)
    if (
        not getattr(request, "desktop_admitted", False)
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
        digest, prefix = media.source_identity(path)
    except (OSError, ValueError, RuntimeError):
        data["review_unavailable"] = "material_changed"
        return None
    if reviewed:
        try:
            records = _original_links(original, digest, prefix)
        except (LookupError, TypeError, ValueError, AttributeError, OverflowError):
            return projected
    if type(records) is tuple:
        clips = _candidates(records, original, section, projected, digest, data)
        if clips:
            data["answer_clips"] = clips
    return projected
