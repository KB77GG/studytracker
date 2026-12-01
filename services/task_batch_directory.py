"""Lookup data for the batch grid: students (with pinyin) and content search."""

from __future__ import annotations

from models import StudentProfile, TeacherStudentLink, db
from services import task_batch_matching as matching
from services import task_batch_progress as progress
from services import task_planner as planner
from services import task_planner_resources as resources
from services.task_batch_import import KIND_LABELS, parse_kind
from services.task_planner_history import HistoryIndex


def _pinyin(name):
    try:
        from pypinyin import Style, lazy_pinyin
    except ImportError:  # pragma: no cover - production and CI install pypinyin
        return "", ""
    full = "".join(lazy_pinyin(name)).casefold()
    initials = "".join(lazy_pinyin(name, style=Style.FIRST_LETTER)).casefold()
    return full, initials


def students(actor_id):
    """Active student profiles; `mine` marks the staff member's linked students."""
    mine = {student_id for (student_id,) in db.session.query(TeacherStudentLink.student_id)
            .filter(TeacherStudentLink.teacher_id == actor_id)}
    rows = StudentProfile.query.filter_by(is_deleted=False).order_by(StudentProfile.full_name).all()
    result = []
    for row in rows:
        if row.user and not row.user.is_active:
            continue
        full, initials = _pinyin(row.full_name)
        result.append({"id": row.id, "name": row.full_name, "pinyin": full, "initials": initials,
                       "mine": row.id in mine or row.primary_teacher_id == actor_id})
    return result


def options():
    return {
        "kinds": [{"id": key, "label": label} for key, label in KIND_LABELS.items()],
        "modes": matching.MODE_OPTIONS,
        "units": {kind: [{"id": key, "label": label} for key, label in units]
                  for kind, units in progress.UNIT_OPTIONS.items()},
        "count_units": progress.COUNT_UNITS,
    }


def search(kind, text, student_id=None, limit=20):
    """Type-ahead candidates; with a student, mark content already used."""
    kind, subject = parse_kind(kind)
    limit = planner._integer(limit, "数量", 1, 50)
    index = matching.CatalogIndex()
    items = matching.search(index.items(kind, subject), text, limit)
    if student_id in (None, "") or kind == "dictation":
        return items
    history = HistoryIndex(planner._student(student_id))
    for item in items:
        try:
            item["used"] = history.reason(resources.prepare_resource(kind, item["selection"])) or ""
        except ValueError as exc:
            item["used"] = str(exc)
    return items
