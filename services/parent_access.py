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

    def feedback(self):
        """A filter for the feedback on the classes of this child only."""
        number = ClassFeedback.scheduler_student_id
        named = ClassFeedback.student_name == self.name
        numbers = db.session.query(number).filter(named, number.isnot(None)).distinct()
        others = [found for (found,) in numbers if not self.fits(found)]
        return and_(named, or_(number.is_(None), number.not_in(others)))

    def fits(self, number):
        """The scheduler tells namesakes apart by its own number, which a profile may lack."""
        if not number:
            return True
        if self.profile and self.profile.scheduler_student_id:
            return str(number) == str(self.profile.scheduler_student_id)
        return not StudentProfile.query.filter_by(scheduler_student_id=number).first()

    def openids(self):
        links = (
            db.session.query(User.wechat_openid)
            .join(ParentStudentLink, ParentStudentLink.parent_id == User.id)
            .filter(ParentStudentLink.student_name == self.name, ParentStudentLink.is_active)
            .order_by(ParentStudentLink.id)
        )
        return list(dict.fromkeys(openid for (openid,) in links if openid))


def child(name, number=None):
    """The student meant by a name, and by the scheduler's number if there is one, or None."""
    if not name or not practice_access.parent_visible(name):
        return None
    found = Child(name, practice_access.unique_profile(name))
    return found if found.fits(number) else None


def _names(parent):
    links = ParentStudentLink.query.filter_by(parent_id=parent.id, is_active=True)
    return [link.student_name for link in links]


def child_of(parent, name):
    return child(name) if name in _names(parent) else None


def profile_of(parent, number):
    """The profile with this number, if it is a child of this parent."""
    profiles = (practice_access.unique_profile(name) for name in _names(parent))
    return next((p for p in profiles if p and str(p.id) == str(number)), None)


def may_see(parent, task):
    return any(practice_access.parent_visible(name, task) for name in _names(parent))
