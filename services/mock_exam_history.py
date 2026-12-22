"""Which papers a student is known to have met, as a hint while a teacher picks another one.

Only what this system recorded: an empty answer means "no record", never "not done before".
"""

from datetime import timedelta

from models import MockExamSession
from services.followup_catalog import StudentHistory


def contacts(profile):
    """{"listening": {test id: hint}, "reading": {...}} for whole papers and parts of them."""
    known = StudentHistory(profile)
    result = {"listening": {}, "reading": {}}
    for subject, test_id in sorted({k[:2] for k in known.marks if k[0] in result and k[1]}):
        source = {"source": subject}
        if subject == "listening":
            source |= {
                "listening_resource_type": "cambridge_test",
                "listening_exercise_id": test_id,
            }
        else:
            source |= {"reading_test_id": test_id}
        if hint := known.annotate(subject, {}, _marks(known, source, subject, test_id))["mark"]:
            result[subject][test_id] = hint
    for subject, test_id, day in _opened(profile):
        result[subject].setdefault(known.canon._canonical_id(subject, test_id), f"曾打开 · {day}")
    return result


def _marks(known, source, subject, test_id):
    marks = known._form_marks(source)
    if subject == "reading":  # single passages, as the listening form already does for sections
        for number in range(1, 4):
            marks += [
                mark._replace(whole=False, note=f"Passage {number}")
                for mark in known.marks.get((subject, test_id, number), [])
            ]
    return sorted(marks, key=lambda mark: mark.day, reverse=True)


def _opened(profile):
    """Sections which a mock exam started and nobody handed in, such as a replaced one."""
    for row in MockExamSession.query.filter_by(student_profile_id=profile.id):
        for subject in ("listening", "reading"):
            started = getattr(row, f"{subject}_started_at")
            if started and not getattr(row, f"{subject}_submitted_at"):
                day = (started + timedelta(hours=8)).date().isoformat()  # Beijing
                yield subject, getattr(row.exam, f"{subject}_test_id"), day
