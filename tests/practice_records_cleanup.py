"""Shared fixture cleanup for tests that submit practice through the app.

SQLite reuses the highest freed row id. A round claim or attempt left behind by one test
would then belong to (or collide with) the next test's task or attempt, so every practice
record of a test's students goes with them.
"""

from sqlalchemy import or_

from models import PracticeRound, PracticeSubmissionAttempt, Task, db


def remove_practice_records(task_ids, profile_ids):
    """Delete the attempts and round claims of these tasks and students, and the students'
    own free-practice tasks; the caller removes the rest of its fixture."""
    profile_ids = list(profile_ids)
    task_ids = set(task_ids) | {
        task_id
        for (task_id,) in db.session.query(Task.id).filter(
            Task.practice_student_id.in_(profile_ids)
        )
    }
    attempt_ids = [
        attempt_id
        for (attempt_id,) in db.session.query(PracticeSubmissionAttempt.id).filter(
            PracticeSubmissionAttempt.task_id.in_(task_ids)
        )
    ]
    PracticeRound.query.filter(
        or_(PracticeRound.student_id.in_(profile_ids), PracticeRound.attempt_id.in_(attempt_ids))
    ).delete(synchronize_session=False)
    PracticeSubmissionAttempt.query.filter(PracticeSubmissionAttempt.task_id.in_(task_ids)).delete(
        synchronize_session=False
    )
    return task_ids
