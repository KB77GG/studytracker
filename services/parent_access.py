"""Which student a parent may look at."""

from models import ParentStudentLink, StudentProfile


def profile_of(parent, number):
    """The profile with this number, if it is a child of this parent.

    Parents are linked to a name. Where two students have it, nobody can tell whose parent this
    is. A deleted one counts as well: the link may be from its time.
    """
    for link in ParentStudentLink.query.filter_by(parent_id=parent.id, is_active=True):
        found = StudentProfile.query.filter_by(full_name=link.student_name).limit(2).all()
        if len(found) == 1 and not found[0].is_deleted and str(found[0].id) == str(number):
            return found[0]
    return None
