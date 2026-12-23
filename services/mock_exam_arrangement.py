"""Which sitting of a student counts, and whether its new preparation page has arrived.

A void sitting keeps its row with the status "replaced". ``MockExamReplacement`` names the one
which follows with another paper, ``MockExamDuplicate`` the one which a teacher kept. The status
alone decides that a sitting is void, so that stays true with new replacements switched off. The
tables are read only once a void sitting is known or searched for.
"""

import weakref
from collections import Counter
from datetime import datetime

from flask import current_app
from sqlalchemy import inspect, select

from models import MockExamDuplicate, MockExamReplacement, MockExamSession, db
from services import mock_exam_review_workflow as workflow
from services import mock_exam_sitting as sitting

NOTICE = "老师已为你更换试卷，原场不计成绩。准备好后再开始。"
DELIVERY = {
    "waiting": "已换卷，等待学生接收",
    "received": "学生已收到",
    "started": "已开始",
    "finished": "已交卷",
    "replaced": "已再次换卷",
    "void": "新场是重复场次，已作废",
}
_INSTALLED = weakref.WeakKeyDictionary()  # {engine: the tables found there}


def enabled():
    return current_app.config.get("MOCK_EXAM_REPLACEMENT_ENABLED") is True


def installed(model=MockExamReplacement):
    """False before the migration: there are no such records then, and exams work as before."""
    found = _INSTALLED.setdefault(db.engine, set())
    if model not in found and inspect(db.session.connection()).has_table(model.__tablename__):
        found.add(model)
    return model in found


def replaced(row):
    return row.status == MockExamSession.STATUS_REPLACED


def _link(**where):
    return (
        db.session.scalar(select(MockExamReplacement).filter_by(**where)) if installed() else None
    )


def after(row):
    """The record of how this sitting was replaced."""
    return _link(old_session_id=row.id)


def before(row):
    """The record of how this sitting came about, or None for an ordinary one."""
    return _link(new_session_id=row.id)


def duplicate(row):
    """The record of how this sitting was found to be one too many, or None."""
    return db.session.get(MockExamDuplicate, row.id) if installed(MockExamDuplicate) else None


def void_code(row):
    """What the pages of a void sitting are told: another paper, or one sitting too many."""
    return "duplicate" if after(row) is None and duplicate(row) else "replaced"


def latest(row):
    """The sitting which counts now: the end of the chain. None when it cannot be told."""
    while row is not None and replaced(row):
        if link := after(row):
            number = link.new_session_id
        else:
            record = duplicate(row)
            number = record.kept_session_id if record else None
        row = db.session.get(MockExamSession, number) if number else None
    return row


def in_force(row):
    """Every sitting which counts for this student in the same arrangement, ``row`` included.

    More than one means that a new name once opened a second sitting. Which of them the student
    really sat is for a person to decide, and so is a sitting without a profile under this name.
    """
    if row.student_profile is None:  # taken away meanwhile: whose others are is unknown
        return [row]
    exams, first = {row.exam_id}, row
    while first is not None and (link := before(first)):
        first = db.session.get(MockExamSession, link.old_session_id)
        exams |= {first.exam_id} if first else set()
    table, profile = MockExamSession, row.student_profile
    own = db.or_(
        table.student_profile_id == profile.id,
        db.and_(table.student_profile_id.is_(None), table.student_name == profile.full_name),
    )
    held = db.session.scalars(select(table).where(table.exam_id.in_(exams), own))
    found = {current.id: current for current in map(latest, held) if current is not None}
    return [found[number] for number in sorted(found)]


def crowded(rows, moved):
    """The ids among these whose student has more than one sitting which counts, see ``in_force``.

    ``moved``: ids of those which replaced another one, so the others may be in another exam.
    """
    own = Counter(row.student_profile_id for row in rows)
    loose = {row.student_name for row in rows if row.student_profile_id is None}
    return {
        row.id
        for row in rows
        if row.student_profile_id
        and not replaced(row)
        and (
            own[row.student_profile_id] > 1
            or row.id in moved
            or (loose and row.student_profile.full_name in loose)
        )
        and len(in_force(row)) > 1
    }


def reserved(exam_id):
    """The only student profile which may sit this exam, or None when it is an ordinary one."""
    if not installed():
        return None
    return db.session.scalar(
        select(MockExamReplacement.student_profile_id)
        .join(MockExamSession, MockExamSession.id == MockExamReplacement.new_session_id)
        .where(MockExamSession.exam_id == exam_id)
    )


def reserved_exams():
    """{exam id: name of the student it is for}."""
    if not installed():
        return {}
    return dict(
        db.session.execute(
            select(MockExamSession.exam_id, MockExamSession.student_name).join(
                MockExamReplacement, MockExamSession.id == MockExamReplacement.new_session_id
            )
        ).all()
    )


class NotAdmitted(Exception):
    """Name and passcode are right, but do not lead into a sitting here."""


def _own(exam, profile):
    """This student's sitting of the exam. The profile decides, names may change or repeat.

    Of several from before, one which is void in favour of another exam leads on, and otherwise
    the present name decides among those which count.
    """
    found = MockExamSession.query.filter_by(exam_id=exam.id)
    own = (
        found.filter_by(student_profile_id=profile.id)
        .order_by(MockExamSession.student_name != profile.full_name, MockExamSession.id)
        .all()
    )
    for row in filter(replaced, own):
        current = latest(row)
        if current is None or current.exam_id != exam.id:
            return row
    row = next((row for row in own if not replaced(row)), None)
    if row is None:
        # Older sittings carry the name only. A name can be on record once per exam.
        row = found.filter_by(student_name=profile.full_name).first()
        if row and row.student_profile_id is not None:
            raise NotAdmitted("student_name_taken")
    return row


def admit(exam, profile):
    """The sitting to continue after name and passcode, or None for a first entry.

    Takes the writer slot, so two first entries at the same time cannot both find nothing. A passcode is shared with the class, so it neither opens an exam which belongs to one other
    student nor hands out the new sitting to a browser which never proved to be the student's.
    """
    sitting.begin_write()
    if reserved(exam.id) not in (None, profile.id):
        raise NotAdmitted("exam_reserved")
    row = _own(exam, profile)
    if row is None or not replaced(row):
        return row
    if current := follow(row):
        return current
    raise NotAdmitted("exam_replaced")


def follow(row):
    """The sitting which replaced this one, for the student it belongs to and nobody else.

    Knowing the address of the old sitting proves nothing. The account does, and so does the
    signed cookie of the browser which entered the old sitting with name and passcode.
    """
    profile = workflow.current_student_profile()
    current = latest(row)
    if profile and current is not None and workflow.can_student_view_session(current, profile):
        return current
    return None


def waiting(profile_id, seen=False):
    """The newest replacement which this student has not begun: (record, sitting) or None.

    Only one which has not been seen yet, unless ``seen``.
    """
    if not installed():
        return None
    new = [] if seen else [MockExamReplacement.received_at.is_(None)]
    found = db.session.execute(
        select(MockExamReplacement, MockExamSession)
        .join(MockExamSession, MockExamSession.id == MockExamReplacement.new_session_id)
        .where(
            MockExamReplacement.student_profile_id == profile_id,
            *new,
            MockExamSession.status == MockExamSession.STATUS_IN_PROGRESS,
            MockExamSession.listening_started_at.is_(None),
        )
        .order_by(MockExamReplacement.id.desc())
        .limit(1)
    ).first()
    return tuple(found) if found else None


def receive(row, now=None):
    """The preparation page of this sitting is open and visible. Once is enough.

    Only the sitting in force can report that. Belongs in the transaction of the caller.
    """
    link = None if replaced(row) else before(row)
    if link and link.received_at is None:
        link.received_at = now or datetime.utcnow()
    return bool(link)


def confirm(row):
    """``receive`` on its own. Repeated reports of an open page stay reads."""
    link = before(row)
    if link and link.received_at is None:
        receive(sitting.locked(row))
        db.session.commit()
    return bool(link)


def resend(row, now=None):
    """Announce the same new sitting once more. None unless it is still waiting."""
    row = sitting.locked(row)
    link = after(row)
    if link and state(link) == "waiting":
        link.sent_at = now or datetime.utcnow()
        link.sent_count += 1
        db.session.commit()
        return link
    db.session.rollback()
    return None


def state(link):
    row = db.session.get(MockExamSession, link.new_session_id)
    if row is None or replaced(row):
        return "void" if row and not after(row) else "replaced"
    if row.status == MockExamSession.STATUS_SUBMITTED:
        return "finished"
    if row.listening_started_at:
        return "started"
    return "received" if link.received_at else "waiting"


def links(rows):
    """{sitting id: (record which replaced it, record which brought it about)} for a list."""
    ids = [row.id for row in rows]
    found = {number: [None, None] for number in ids}
    if ids and installed():
        table = MockExamReplacement
        for link in db.session.scalars(
            select(table).where(
                db.or_(table.old_session_id.in_(ids), table.new_session_id.in_(ids))
            )
        ):
            if link.old_session_id in found:
                found[link.old_session_id][0] = link
            if link.new_session_id in found:
                found[link.new_session_id][1] = link
    return found


def duplicates(rows):
    """{sitting id: record} of those in a list which a teacher declared void as one too many."""
    ids = [row.id for row in rows if replaced(row)]
    if not ids or not installed(MockExamDuplicate):
        return {}
    table = MockExamDuplicate
    found = db.session.scalars(select(table).where(table.void_session_id.in_(ids)))
    return {record.void_session_id: record for record in found}
