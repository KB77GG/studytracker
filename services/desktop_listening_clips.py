"""Post-submission desktop clips from the same aligned questions as web practice."""

import json
import math
import re
from collections import Counter
from pathlib import Path

from flask import current_app, request

from services import desktop_listening as desk
from services import desktop_listening_audio as media
from services import desktop_paper, practice_access, practice_feedback
from services.ielts_practice_scoring import _answer_for_unit, _listening_units

MAX_SECONDS = 60
SMALL = "zero one two three four five six seven eight nine ten eleven twelve".split()
NUMBERS = {word: str(number) for number, word in enumerate(SMALL)}
INVALID = (LookupError, TypeError, ValueError, AttributeError, OverflowError)


def _seconds(value):
    return type(value) in (int, float) and 0 <= value < math.inf


def _positive(value):
    return type(value) is int and value > 0


def _questions(section):
    return [q for group in section["groups"] for q in group["questions"]]


def _plain(text):
    text = re.sub(r"(?<=\d),(?=\d)", "", str(text).lower().replace("’", "'"))
    return " ".join(NUMBERS.get(word, word) for word in re.findall(r"[a-z0-9']+", text))


def _answers(question):
    raw = [*(question.get("answers") or []), *re.split(r"\s*/\s*", str(question["answer"]))]
    optional = {_plain(re.sub(r"\([^)]*\)", "", str(a))) for a in raw}
    return (optional | {_plain(re.sub(r"[()]", "", str(a))) for a in raw}) - {""}


def _locate(question, rows, inside):
    if len(inside) == 1:
        return inside[0]
    # Never interpret a choice letter as a spoken answer, even for a checkbox set.
    letters = re.fullmatch(r"[A-Z]([,/ ]+[A-Z])*", str(question["answer"]).strip())
    if question.get("options") or letters:
        return None
    wanted = _answers(question)
    said = []
    for i in inside:
        line = f" {_plain(rows[i]['en'])} "
        if any(f" {answer} " in line for answer in wanted):
            said.append(i)
    return said[0] if len(said) == 1 else None


def _submitted_ids(projected, submission, number):
    """Match immutable scoring units, then address each question by its own ID."""
    results = submission["results"]
    counts = Counter(qid for result in results for qid in result["ids"])
    by_key = {result["answer_key"]: result for result in results}
    units = _listening_units(projected)
    if len(by_key) != len(results) or len(units) != len(results):
        return set()
    valid = set()
    for unit in units:
        result = by_key.get(unit["answer_key"])
        if not result or any(counts[qid] != 1 for qid in unit["ids"]):
            continue
        if any(result[k] != unit[k] for k in ("ids", "numbers", "answer", "marks")):
            continue
        marks, awarded = result["marks"], result["awarded"]
        if not (
            type(result["section"]) is int
            and result["section"] == number - 1
            and all(map(_positive, result["numbers"]))
            and _positive(marks)
            and type(awarded) is int
            and 0 <= awarded <= marks
            and result["correct"] is (awarded == marks)
            and result["status"]
            == ("correct" if awarded == marks else "partial" if awarded else "incorrect")
            and result["value"] == _answer_for_unit(unit, submission["answers"])
            and (not awarded or result["value"].strip())
            and isinstance(result["answer"], str)
            and result["answer"].strip()
        ):
            continue
        valid.update(unit["ids"])
    return valid


def _duration(section, digest, inventory):
    axis = section["audio_timeline"]
    record = inventory[section["audio"]]
    seconds = record["duration"]
    expected = axis.get("expected_duration")
    if (
        axis["available"] is True
        and type(axis["version"]) is int
        and axis["version"] == 1
        and axis["basis"] in {"source_original", "sidecar_current"}
        and re.fullmatch("[0-9a-f]{64}", digest)
        and re.fullmatch("[0-9a-f]{64}", axis["fingerprint"])
        and record["sha256"] == digest
        and record["timeline"] == axis["fingerprint"]
        and _seconds(seconds)
        and seconds > 0
        # The web override may include the MP3 encoder delay and end padding.
        and (expected is None or (_seconds(expected) and abs(expected - seconds) <= 0.1))
    ):
        return seconds
    return None


def _valid_rows(rows, displayed, duration):
    if not rows or len(rows) != len(displayed):
        return False
    last = 0
    for i, (row, shown) in enumerate(zip(rows, displayed, strict=True)):
        a, b = row["start"], row["end"]
        if not (
            type(row["order"]) is int
            and row["order"] == i
            and _seconds(a)
            and _seconds(b)
            and last <= a < b <= duration
            and row["en"] == shown["en"]
            and row["en"].strip()
            and row.get("cn", "") == shown.get("cn", "")
        ):
            return False
        # Short overlaps between consecutive speakers are legitimate.
        last = a
    return True


def _clip(question, rows, axis, duration):
    review = question.get("audio_review") or {}
    if review.get("available") is not True:
        return None
    start, end = review["answer_start"], review["answer_end"]
    left, right = review["start"], review["end"]
    if not (
        review["timeline_fingerprint"] == axis["fingerprint"]
        and review["basis"] == axis["basis"]
        and review.get("expected_duration") == axis.get("expected_duration")
        and all(map(_seconds, (left, start, end, right)))
        and left <= start < end <= right <= duration
    ):
        return None
    inside = [
        i
        for i, row in enumerate(rows)
        if row["start"] >= start - 0.002 and row["end"] <= end + 0.002
    ]
    if not inside or rows[inside[0]]["start"] != start or rows[inside[-1]]["end"] != end:
        return None
    evidence = review["evidence"]
    mapped = {(rows[i]["en"], rows[i].get("cn", "")) for i in inside}
    if not evidence or any((e["text"], e["translation"]) not in mapped for e in evidence):
        return None
    hit = _locate(question, rows, inside)
    if hit is None:
        first, last, kind = inside[0], inside[-1], "passage"
    else:
        first = last = hit
        start, end, kind = rows[hit]["start"], rows[hit]["end"], "sentence"
    if end - start > MAX_SECONDS:
        return None
    # Web line boundaries are rounded and sometimes lie just inside a word.
    # Keep a short lead and tail, never drop part of the mapped answer to fit.
    room = (MAX_SECONDS - (end - start)) / 2
    # An already-open pre-upgrade page only understands row_index. Withhold
    # that field on passages so the page keeps manual review, never a false sentence.
    clip = dict(
        kind=kind,
        end_row_index=last,
        duration=duration,
        start=max(0, round(start - min(1.2, room), 6)),
        end=min(duration, round(end + min(0.9, room), 6)),
    )
    clip["row_index" if kind == "sentence" else "start_row_index"] = first
    return clip


def candidates(section, projected, submission, digest, inventory):
    """An unusable mapping must not remove the transcript or manual player."""
    duration = _duration(section, digest, inventory)
    rows = section["transcript"]
    if not duration or not _valid_rows(rows, projected["transcript"], duration):
        return {}
    valid = _submitted_ids(projected, submission, section["section"])
    questions = _questions(section)
    shown = _questions(projected)
    if len(questions) != len(shown):
        return {}
    clips = {}
    for question, display in zip(questions, shown, strict=True):
        try:
            qid = str(question["id"])
            if (
                qid not in valid
                or not re.fullmatch("[A-Za-z0-9_-]+", qid)
                or not (type(question["id"]) is str or _positive(question["id"]))
                or not _positive(question["number"])
                or any(question[k] != display[k] for k in ("id", "number"))
            ):
                continue
            clip = _clip(question, rows, section["audio_timeline"], duration)
            if clip:
                clips[qid] = clip
        except INVALID:
            continue
    return clips


def attach(data, task, row, source, prepared, projected):
    """Only called after admission, attempt/version checks and desktop redaction."""
    profile = practice_access.account_profile()
    scope = desk.scope(task)
    if (
        not getattr(request, "desktop_admitted", False)
        or not profile
        or not scope
        or data.get("synced") is not True
        or row.student_id != profile.id
        or row.attempt_id != data["attempt_id"]
        or row.material_version != data["material_version"]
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
        or section["audio"] != original["audio"]
        or projected["id"] != task.listening_exercise_id
        or projected["source"] != "idictation_xyy"
    ):
        return None
    try:
        path = desk.audio_path(section)
        if not path:
            raise ValueError("missing media")
        digest = media.source_identity(path)
    except (OSError, ValueError, RuntimeError):
        data["review_unavailable"] = "material_changed"
        return None
    try:
        index = Path(current_app.static_folder).parent / "data/desktop_listening_media.json"
        inventory = json.loads(index.read_bytes())
        clips = candidates(section, projected["sections"][0], data["submission"], digest, inventory)
        if clips:
            data["answer_clips"] = clips
    except (OSError, *INVALID):
        pass
    return projected
