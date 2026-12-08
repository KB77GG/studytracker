"""Read-only calendar eligibility for ordinary v2 error review.

Keep stored mastery timestamps intact. Existing +24-hour errors become due on
the next Beijing date, while successful and untested abilities keep their dates.
The opt-in policy scheduler retains its own dates and ordering.
"""

from datetime import datetime, time, timedelta

from sqlalchemy import and_, or_


def review_day_start(now):
    """UTC-naive start of the Beijing date containing a UTC-naive instant."""
    return datetime.combine((now + timedelta(hours=8)).date(), time.min) - timedelta(hours=8)


def effective_due_at(stage, last_answered_at, scheduled_due_at, *, calendar_errors=True):
    if not calendar_errors or int(stage or 0) != 0 or not last_answered_at or not scheduled_due_at:
        return scheduled_due_at
    next_date = review_day_start(last_answered_at) + timedelta(days=1)
    return min(scheduled_due_at, next_date)


def due_condition(model, dimension, now, *, calendar_errors=True):
    due = getattr(model, f"{dimension}_next_due_at")
    if not calendar_errors:
        return due <= now
    return or_(
        due <= now,
        and_(
            getattr(model, f"{dimension}_stage") == 0,
            getattr(model, f"{dimension}_last_answered_at") < review_day_start(now),
            due.is_not(None),
        ),
    )


def recent_error_priority(stage, last_answered_at, now, *, calendar_errors=True):
    today = review_day_start(now)
    return int(
        calendar_errors
        and int(stage or 0) == 0
        and last_answered_at is not None
        and today - timedelta(days=1) <= last_answered_at < today
    )


def priority_key(candidate, *, calendar_errors=True):
    if calendar_errors:
        return (
            -candidate["recent_error_priority"],
            -candidate["error_priority"],
            -candidate["remediation_priority"],
            -candidate["untested_priority"],
        )
    return (
        -candidate["remediation_priority"],
        -candidate["error_priority"],
        -candidate["untested_priority"],
    )
