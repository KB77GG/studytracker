"""D5.24 thought experiment on server records only. No request or database.

None = withheld, {} = authorized manual review, nonempty = one candidate.
This does not authenticate users, grade work, verify media or infer semantics.
"""

import math
import re
from typing import NamedTuple

from existing import desk, timeline


class Revision(NamedTuple):
    test: str
    section: int
    version: str
    audio: str
    media_digest: str


class Binding(NamedTuple):
    # Personal and rechecked on each read.
    owner: str
    task: int
    attempt: int
    revision: Revision


class Approval(NamedTuple):
    # One independently reviewed link per material revision, reusable across learners.
    revision: Revision
    qid: str
    basis: str
    fingerprint: str
    duration: float
    row: int
    start: float
    end: float


def positive(value):
    return type(value) is int and value > 0


def seconds(value):
    return type(value) in (float, int) and 0 <= value < math.inf


def digest(value):
    return type(value) is str and re.fullmatch("[a-f0-9]{64}", value) is not None


def revision_ok(r):
    return (
        type(r) is Revision
        and type(r.test) is str
        and desk.TEST.fullmatch(r.test)
        and positive(r.section)
        and r.section <= 4
        and digest(r.version)
        and type(r.audio) is str
        and desk.AUDIO.fullmatch(r.audio)
        and digest(r.media_digest)
    )


def bound(b):
    return (
        type(b) is Binding
        and type(b.owner) is str
        and bool(b.owner.strip())
        and positive(b.task)
        and positive(b.attempt)
        and revision_ok(b.revision)
    )


def matches_unit(unit, section, qid):
    if (
        type(qid) is not str
        or not re.fullmatch("[A-Za-z0-9_-]+", qid)
        or unit.get("ids") != [qid]
        or unit.get("answer_key") != qid
        or type(unit.get("section")) is not int
        or unit["section"] != section["section"] - 1
    ):
        return None
    matches = [
        (g, q)
        for g in section.get("groups") or []
        if isinstance(g, dict)
        for q in g.get("questions") or []
        if isinstance(q, dict)
        if (type(q.get("id")) is str or positive(q.get("id"))) and str(q["id"]) == qid
    ]
    if len(matches) != 1 or matches[0][0].get("response_layout") == "combined_multi":
        return None
    q = matches[0][1]
    numbers = unit.get("numbers")
    if not positive(q.get("number")) or numbers != [q["number"]] or not positive(numbers[0]):
        return None
    return q


def consistent(axis, review, link):
    if (
        axis.get("available") is not True
        or review.get("available") is not True
        or type(axis.get("version")) is not int
        or axis["version"] != 1
        or link.basis not in ("source_original", "sidecar_current")
        or not (link.basis == axis.get("basis") == review.get("basis"))
        or not digest(link.fingerprint)
        or not (link.fingerprint == axis.get("fingerprint") == review.get("timeline_fingerprint"))
        or not seconds(link.duration)
        or link.duration == 0
    ):
        return False
    for item in (axis, review):
        expected = item.get("expected_duration")
        if expected is not None and (not seconds(expected) or expected != link.duration):
            return False
    return True


def candidate(receipt, live, approval, unit, section):
    # live is absent on any admission, ownership, review, latest-round, exam,
    # scope, source or actual-media failure. No browser assertion can create it.
    if (
        not bound(live)
        or not bound(receipt)
        or receipt != live
        or not isinstance(section, dict)
        or not positive(section.get("section"))
        or section["section"] != live.revision.section
        or section.get("audio") != live.revision.audio
    ):
        return None
    if (
        type(approval) is not Approval
        or not revision_ok(approval.revision)
        or approval.revision != live.revision
    ):
        return {}
    if not isinstance(unit, dict):
        return {}
    q = matches_unit(unit, section, approval.qid)
    if not q:
        return {}
    axis = section.get("audio_timeline")
    review = q.get("audio_review")
    if (
        not isinstance(axis, dict)
        or not isinstance(review, dict)
        or not consistent(axis, review, approval)
    ):
        return {}
    rows = section.get("transcript") or []
    if (
        not isinstance(rows, list)
        or type(approval.row) is not int
        or not 0 <= approval.row < len(rows)
    ):
        return {}
    last_end = 0
    for row in rows:
        if not isinstance(row, dict):
            return {}
        a, b = row.get("start"), row.get("end")
        if not seconds(a) or not seconds(b) or not last_end <= a < b <= approval.duration:
            return {}
        last_end = b
    row = rows[approval.row]
    text = row.get("en")
    normalize = timeline._normalized_spoken_text
    if (
        not isinstance(text, str)
        or not normalize(text)
        or sum(normalize(r.get("en")) == normalize(text) for r in rows) != 1
        or review.get("evidence") != [{"text": text, "translation": row.get("cn", "")}]
    ):
        return {}
    a, b = review.get("answer_start"), review.get("answer_end")
    left, right = review.get("start"), review.get("end")
    if (
        not all(map(seconds, (a, b, left, right, approval.start, approval.end)))
        or not left <= a < b <= right <= approval.duration
        or (a, b) != (row["start"], row["end"])
        or (a, b) != (approval.start, approval.end)
    ):
        return {}
    return {approval.qid: {"row_index": approval.row, "start": a, "end": b}}
