"""What the parents of a student may see, and which parents a message about a student reaches.

Parents are linked to a name. A name can stand for two students, or for one who had it before. So
no entry for parents goes by the name alone: where nobody can tell whose work it is, nothing is
shown until an admin has found out.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import and_, or_

from models import ClassFeedback, ParentStudentLink, StudentProfile, User, db
from services import practice_access


@dataclass(frozen=True)
class Child:
    name: str
    profile: StudentProfile | None  # None: a name with homework which never had a profile

    def tasks(self):
        """A filter for the homework of this child only."""
        if self.profile:
            return practice_access.owner_filter(self.profile)
        return practice_access.name_only(self.name)

    def _scheduler_numbers(self):
        """An explicit mapping wins. Otherwise two unclaimed IDs make the name ambiguous."""
        if self.profile and self.profile.scheduler_student_id is not None:
            return {self.profile.scheduler_student_id}
        number = ClassFeedback.scheduler_student_id
        claimed = StudentProfile.query.filter(
            StudentProfile.scheduler_student_id == number
        ).exists()
        rows = db.session.query(number).filter(
            ClassFeedback.student_name == self.name, number.isnot(None), ~claimed
        )
        return {found for (found,) in rows.distinct().limit(2)}

    def feedback(self):
        """A filter for the feedback on the classes of this child only."""
        candidates = self._scheduler_numbers()
        if len(candidates) > 1:
            return False
        number = ClassFeedback.scheduler_student_id
        return and_(
            ClassFeedback.student_name == self.name, or_(number.is_(None), number.in_(candidates))
        )

    def fits(self, number):
        """The scheduler tells namesakes apart by its own number, which a profile may lack."""
        candidates = self._scheduler_numbers()
        if len(candidates) > 1:
            return False
        if number is None:
            return True
        if candidates:
            return str(number) == str(next(iter(candidates)))
        # A notification for a lesson may precede the first feedback.
        return not StudentProfile.query.filter_by(scheduler_student_id=number).first()

    def openids(self):
        links = (
            db.session.query(User.wechat_openid)
            .join(ParentStudentLink, ParentStudentLink.parent_id == User.id)
            .filter(
                ParentStudentLink.student_name == self.name,
                ParentStudentLink.is_active,
                User.role == User.ROLE_PARENT,
                User.is_active,
            )
            .order_by(ParentStudentLink.id)
        )
        return list(dict.fromkeys(openid for (openid,) in links if openid))


def _by_name(name):
    if not name or not practice_access.parent_visible(name):
        return None
    return Child(name, practice_access.unique_profile(name))


def child(name, number=None):
    """The student meant by a name, and by the scheduler's number if there is one, or None."""
    found = _by_name(name)
    return found if found and found.fits(number) else None


def _names(parent):
    links = ParentStudentLink.query.filter_by(parent_id=parent.id, is_active=True)
    return [link.student_name for link in links]


def child_of(parent, name):
    return _by_name(name) if name in _names(parent) else None


def profile_of(parent, number):
    """The profile with this number, if it is a child of this parent."""
    profiles = (practice_access.unique_profile(name) for name in _names(parent))
    return next((p for p in profiles if p and str(p.id) == str(number)), None)


def may_see(parent, task):
    return any(practice_access.parent_visible(name, task) for name in _names(parent))
