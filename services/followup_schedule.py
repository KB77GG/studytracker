"""Class schedule hints for the follow-up board (read-only, cached briefly)."""

from __future__ import annotations

import re
import time

from services.scheduler_client import coerce_schedule_list, fetch_range_schedules_by_dates

_CACHE: dict = {}
_TTL_OK, _TTL_FAILED = 300, 60


def _first(item, *keys):
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def _clock(value):
    found = re.search(r"(\d{1,2}):(\d{2})", str(value or ""))
    return f"{int(found.group(1)):02d}:{found.group(2)}" if found else ""


def _names(item):
    names = []
    for entry in item.get("student_profiles") or []:
        if isinstance(entry, dict):
            names.extend(_split(_first(entry, "name", "student_name", "full_name")))
    names.extend(_split(_first(item, "student_name", "student", "studentName")))
    return list(dict.fromkeys(names))


def _split(value):
    return [part.strip() for part in re.split(r"[/／]", str(value or "")) if part.strip()]


def _scheduler_ids(item):
    ids = [
        _first(entry, "scheduler_student_id", "student_id", "id")
        for entry in item.get("student_profiles") or []
        if isinstance(entry, dict)
    ]
    ids.append(_first(item, "student_id", "scheduler_student_id", "studentId"))
    return {str(value) for value in ids if value not in (None, "")}


def lessons(day):
    """List of {start, course, names, scheduler_ids} for one day, or None if unavailable."""
    cached = _CACHE.get(day)
    if cached and cached[0] > time.monotonic():
        return cached[1]
    payload, error = fetch_range_schedules_by_dates(day, day)
    result = None
    if not error:
        result = []
        for item in coerce_schedule_list(payload):
            if not isinstance(item, dict):
                continue
            date_text = str(
                _first(item, "schedule_date", "scheduleDate", "date", "start_time") or ""
            )[:10]
            if date_text and date_text != day.isoformat():
                continue
            result.append(
                {
                    "start": _clock(_first(item, "start_time", "start_at", "startTime", "startAt")),
                    "course": str(_first(item, "course_name", "courseName", "name") or "课程"),
                    "names": _names(item),
                    "scheduler_ids": _scheduler_ids(item),
                }
            )
        result.sort(key=lambda row: row["start"] or "99:99")
    _CACHE[day] = (time.monotonic() + (_TTL_OK if result is not None else _TTL_FAILED), result)
    return result


def for_profiles(day, profiles):
    """{student_id: [{"start", "course"}]} for the given profiles, or None if unavailable."""
    rows = lessons(day)
    if rows is None:
        return None
    by_scheduler = {str(p.scheduler_student_id): p.id for p in profiles if p.scheduler_student_id}
    by_name = {re.sub(r"\s+", "", p.full_name).casefold(): p.id for p in profiles}
    result = {}
    for row in rows:
        matched = {by_scheduler[i] for i in row["scheduler_ids"] if i in by_scheduler}
        matched |= {
            by_name[n]
            for n in (re.sub(r"\s+", "", name).casefold() for name in row["names"])
            if n in by_name
        }
        for student_id in matched:
            result.setdefault(student_id, []).append(
                {"start": row["start"], "course": row["course"]}
            )
    return result
