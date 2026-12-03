"""Staff student directory with pinyin search keys and "my students" flags."""

from __future__ import annotations

from models import StudentProfile, TeacherStudentLink, db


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
