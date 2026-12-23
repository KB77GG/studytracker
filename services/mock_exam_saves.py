"""How often answers were stored for a sitting, and when the last of them arrived.

A teacher who compares several sittings of one student has to notice every save since then, also
when the answers read the same again in the end, see ``mock_exam_duplicates``.

Counted only where sittings can be declared void: without the switch or without the table,
answers are stored as ever, and no sitting is declared void.
"""

from models import MockExamSaveCount, db
from services import mock_exam_arrangement as arrangement


def installed():
    return arrangement.installed(MockExamSaveCount)


def add(row, at):
    """Answers which arrived at this moment are in the row now. The caller has the writer slot."""
    if not arrangement.enabled() or not installed():
        return
    found = db.session.get(MockExamSaveCount, row.id)
    if found is None:
        found = MockExamSaveCount(session_id=row.id, saves=0)
        db.session.add(found)
    found.saves += 1
    found.last_at = at


def of(row):
    """(how many, when the last answers arrived), as far as they were counted."""
    found = db.session.get(MockExamSaveCount, row.id) if installed() else None
    if found is None or found.last_at < row.started_at:  # a deleted sitting had the same number
        return 0, None
    return found.saves, found.last_at
