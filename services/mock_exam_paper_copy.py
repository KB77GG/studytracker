"""The papers a mock sitting started with, for the web and the desktop alike.

One database row per sitting names the revision of each section. It is written in the same
transaction that starts the clock, so a sitting is in one of three states per section:

* open: not started. Every opening shows the newest library papers and stores nothing.
* fixed: started with a recorded revision. Marking, review and marking by a teacher use only that.
* unproven: started without a record (before records existed, or the record is gone). The library
  paper may still be shown, but nothing is marked against it until a teacher vouches for it.
"""

import hashlib
import json
from datetime import datetime
from typing import NamedTuple

from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError

from models import MockExamBinding, MockExamPaperCopy, db
from services import mock_exam_media as media
from services import mock_exam_paper_check as check
from services.cambridge_answer_corrections import freeze_listening_answers

SECTIONS = ("listening", "reading", "writing")


class Unavailable(ValueError):
    """The papers cannot be opened or kept. ``code`` tells the pages which message to show.

    ``reason`` is for teachers and the log. Students only learn that the paper is not whole.
    """

    def __init__(self, code="paper_unavailable", reason=""):
        super().__init__(f"{code}: {reason}" if reason else code)
        self.code = code
        self.reason = reason


class Paper(NamedTuple):
    content: dict | None
    proven: bool  # known to be what the student saw


def digest(paper):
    return hashlib.sha256(json.dumps(paper, sort_keys=True).encode()).hexdigest()


def set_version(papers):
    """One revision for all sections of the exam together."""
    return digest({section: digest(paper) for section, paper in papers.items()})


def freeze(section, paper):
    """The paper with the answers it will always be marked with. None when it is no paper."""
    if not isinstance(paper, dict):
        return None
    try:
        return freeze_listening_answers(paper) if section == "listening" else paper
    except (AttributeError, LookupError, TypeError, ValueError):
        return paper  # damaged, and refused as such wherever that matters


def inspect_paper(section, paper, test_id, code="paper_unavailable"):
    """Before any clock: refuse a paper which cannot be shown whole or marked."""
    if reason := check.problem(section, paper, test_id) or media.lost_image(section, paper):
        raise Unavailable(code, reason)


def obstacle(section, paper, test_id):
    """Why this section would not start, for teachers. None when it would.

    The start itself looks at the recordings last and apart, since its page waits for them.
    """
    try:
        inspect_paper(section, paper, test_id)
    except Unavailable as refusal:
        return refusal.reason
    return media.lost_sound(paper) if section == "listening" else None


def readiness(section, test_id, library):
    """(why this section would not start, what a person has to look at first), for teachers."""
    paper = freeze(section, library(section, test_id))
    if not paper:
        return f"找不到{check.NAMES[section]}试卷 {test_id}", []
    reason = obstacle(section, paper, test_id)
    return reason, [] if reason else media.unknown(section, paper)


def obstacles(exam, library, look=readiness):
    """The same for a whole exam: ([reason], [what to look at])."""
    found = [look(k, getattr(exam, f"{k}_test_id"), library) for k in configured(exam)]
    return [why for why, _ in found if why], [what for _, unknown in found for what in unknown]


def begun(row, section=None):
    sections = [section] if section else SECTIONS
    return any(
        getattr(row, f"{k}_started_at") or getattr(row, f"{k}_submitted_at") for k in sections
    )


def _key(row):
    return hashlib.sha256(row.access_token.encode()).hexdigest()


def installed():
    """Whether sittings can start at all, which needs a place for their papers."""
    tables = inspect(db.session.connection())
    return all(tables.has_table(m.__tablename__) for m in (MockExamBinding, MockExamPaperCopy))


def _get(model, key):
    """None without the tables: old sittings stay readable, new ones cannot start."""
    try:
        return db.session.get(model, key)
    except OperationalError as error:
        if "no such table" in str(error.orig):
            return None
        raise  # a busy database must not pass for a sitting without a record


def binding(row):
    record = _get(MockExamBinding, row.id)
    return record if record and record.session_key == _key(row) else None


def versions(row):
    record = binding(row)
    named = {k: getattr(record, f"{k}_version") for k in SECTIONS} if record else {}
    return {section: version for section, version in named.items() if version}


def read(version):
    """The kept paper of this revision, or None when it is missing or damaged."""
    kept = _get(MockExamPaperCopy, version)
    try:
        paper = json.loads(kept.content) if kept else None
    except (ValueError, TypeError):
        return None
    return paper if isinstance(paper, dict) and digest(paper) == version else None


def keep(section, paper):
    """The revision of this paper, stored whole. A missing or damaged copy is written again."""
    version = digest(paper)
    if read(version) is None:
        content = json.dumps(paper, ensure_ascii=False)
        db.session.merge(MockExamPaperCopy(version=version, section=section, content=content))
    return version


def configured(exam):
    return [k for k in SECTIONS if getattr(exam, f"{k}_test_id")]


def current(exam, library, sections=None):
    """The newest papers of the exam, whole or not at all. ``library(section, test_id)`` reads one."""
    papers = {}
    for section in sections or configured(exam):
        test_id = getattr(exam, f"{section}_test_id")
        paper = freeze(section, library(section, test_id))
        if not paper:
            raise Unavailable
        inspect_paper(section, paper, test_id)
        papers[section] = paper
    return papers


def bind(row, papers, now=None):
    """Fix these sections. Belongs in the transaction which starts the clock."""
    record = binding(row)
    if record is None:
        record = db.session.merge(MockExamBinding(session_id=row.id, session_key=_key(row)))
        for section in SECTIONS:  # a leftover of another sitting under the same id
            setattr(record, f"{section}_version", None)
        record.media_json = record.confirmed_json = None
        record.bound_at = now or datetime.utcnow()
    for section, paper in papers.items():
        if getattr(record, f"{section}_version"):
            raise Unavailable("paper_already_fixed")
        setattr(record, f"{section}_version", keep(section, paper))
    known = json.loads(record.media_json or "{}")
    record.media_json = json.dumps({**known, **media.fingerprint(papers)})
    db.session.flush()
    return record


def load(row, section, library):
    """What the student is, or was, sitting.

    A fixed paper whose copy is damaged is replaced by the library paper only while that is
    provably the same revision.
    """
    version = versions(row).get(section)
    paper = read(version) if version else None
    if paper:
        return Paper(paper, True)
    paper = freeze(section, library(section, getattr(row.exam, f"{section}_test_id")))
    if not version:
        return Paper(paper, False)
    return Paper(paper, True) if paper and digest(paper) == version else Paper(None, False)


def secure(row, section, library):
    """Before the clock of a fixed section starts: its paper can be shown, now and later on."""
    paper = load(row, section, library)
    if not paper.proven:
        raise Unavailable("paper_damaged")
    # A record made before papers were inspected may name one which cannot be sat.
    inspect_paper(section, paper.content, getattr(row.exam, f"{section}_test_id"), "paper_damaged")
    keep(section, paper.content)


def marking(row, section, library):
    """The paper to mark with, or None: then the answers wait for a teacher."""
    paper = load(row, section, library)
    return paper.content if paper.proven else None


def confirm(row, section, paper, who, now=None):
    """A teacher vouches that this was the paper. ``paper`` is None when it only exists elsewhere."""
    if paper is not None and section not in versions(row):
        record = bind(row, {section: paper}, now)
    else:
        record = binding(row) or bind(row, {}, now)
    confirmed = json.loads(record.confirmed_json or "{}")
    confirmed[section] = {**who, "at": (now or datetime.utcnow()).isoformat()}
    record.confirmed_json = json.dumps(confirmed, ensure_ascii=False)
    db.session.flush()


def confirmed(row, section):
    record = binding(row)
    return bool(record and section in json.loads(record.confirmed_json or "{}"))


def fixed_apart(row):
    """Sections which fixed their own paper, because the record of the whole set had gone missing.

    What was shown and marked is one and the same revision, but maybe not the one of the set.
    """
    record = binding(row)
    starts = [getattr(row, f"{section}_started_at") for section in SECTIONS]
    first = min(filter(None, starts), default=None)
    if not record or not first or not record.bound_at or record.bound_at <= first:
        return []
    return [section for section in versions(row) if not confirmed(row, section)]
