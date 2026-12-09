"""Shared daily follow-up board: auto status from tasks, one-click marks, handover notes.

Everything a teacher can derive (completion, weekly counts, speaking records,
class schedule) is computed; only reminders, attendance, offline speaking and
notes are stored. Each edit names its author and refuses to overwrite a newer
edit by someone else (per-field compare against what the editor last saw).
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy.exc import SQLAlchemyError

from models import SpeakingSession, StudentProfile, Task, User, db, utcnow_naive
from models_followup import (
    FollowupDay,
    FollowupLog,
    FollowupRoutine,
    FollowupRoutineCheck,
    FollowupStudent,
)
from services import followup_schedule as schedule
from services import task_planner as planner
from services.task_assignment_duplicates import begin_assignment_transaction
from services.task_daily_desk import workflow
from services.task_date_gate import SHANGHAI, beijing_now

PROFILE_FIELDS = {
    "rule_text": ("今日任务", 2000),
    "long_note": ("备注", 2000),
    "goal": ("学生目标", 200),
    "exam_note": ("考试大概日期", 200),
    "weak_points": ("薄弱项及重点练习", 2000),
    "interests": ("兴趣", 1000),
}
DAY_FLAGS = {"reminded": "盯催", "came": "来机构", "speaking": "口语"}
FIELD_LABELS = {
    **{k: v[0] for k, v in PROFILE_FIELDS.items()},
    **DAY_FLAGS,
    "note": "特殊备注",
    "exam_date": "考试日期",
    "roster_add": "加入跟进名单",
    "roster_remove": "移出跟进名单",
    "roster_move": "调整顺序",
    "assign": "布置任务",
}
DONE = {"completed", "submitted"}
CATEGORY_ORDER = ("词汇", "听力", "精听", "阅读", "精读", "写作", "口语", "其他")
SEEN_REFRESH = timedelta(minutes=10)
VIEW_BACK, VIEW_AHEAD, EDIT_BACK, EDIT_AHEAD = 60, 7, 7, 7


class FollowupError(ValueError):
    def __init__(self, message, *, status=400, code="invalid_request", current=None):
        super().__init__(message)
        self.message, self.status, self.code, self.current = message, status, code, current


def _iso(value):
    return value.isoformat() + "Z" if value else None


def _today(now=None):
    return beijing_now(now).date()


def parse_day(value, now=None, *, editing=False):
    today = _today(now)
    if value in (None, ""):
        return today
    try:
        day = date.fromisoformat(str(value))
    except ValueError:
        raise FollowupError("日期格式不正确") from None
    back, ahead = (EDIT_BACK, EDIT_AHEAD) if editing else (VIEW_BACK, VIEW_AHEAD)
    if not today - timedelta(days=back) <= day <= today + timedelta(days=ahead):
        raise FollowupError(f"只能{'修改' if editing else '查看'}前{back}天到后{ahead}天的记录")
    return day


def _names(user_ids):
    ids = {i for i in user_ids if i}
    if not ids:
        return {}
    return {u.id: u.display_name or u.username for u in User.query.filter(User.id.in_(ids)).all()}


def category(task):
    """Coarse subject for weekly counts; uses resource fields before free text."""
    text = f"{task.category or ''} {task.detail or ''}"
    if task.grading_mode == "reading_study":
        return "精读"
    if task.grading_mode == "question_type_practice":
        try:
            subject = json.loads(task.question_ids or "{}").get("subject")
        except (TypeError, ValueError):
            subject = None
        return "听力" if subject == "listening" else "阅读"
    if task.dictation_book_id or task.vocabulary_goal:
        return "词汇"
    if task.reading_test_id:
        return "阅读"
    # listening_resource_type defaults to "intensive" on every Task row; only an
    # exercise id makes it a listening task.
    if task.listening_exercise_id:
        return "精听" if task.listening_resource_type in (None, "", "intensive") else "听力"
    if task.grading_mode == "writing_practice":
        return "写作"
    if task.speaking_book_id:
        return "口语"
    for keyword, name in (
        ("精听", "精听"),
        ("听力", "听力"),
        ("阅读", "阅读"),
        ("作文", "写作"),
        ("写作", "写作"),
        ("口语", "口语"),
        ("词汇", "词汇"),
        ("单词", "词汇"),
    ):
        if keyword in text:
            return name
    return "其他"


def summarize(entries):
    """entries: [(task, status, label)] for one day -> label + drill-down."""
    if not entries:
        return {"label": "无任务", "done": 0, "total": 0, "tasks": []}
    done = sum(1 for _task, status, _label in entries if status in DONE)
    started = any(
        status in {"in_progress", "partial", "rejected", "unsettled"} for _t, status, _l in entries
    )
    label = "完成" if done == len(entries) else "部分完成" if done or started else "未完成"
    return {
        "label": label,
        "done": done,
        "total": len(entries),
        "tasks": [
            {
                "id": t.id,
                "title": t.detail or t.category or "学习任务",
                "category": category(t),
                "status": status,
                "status_label": label_text,
            }
            for t, status, label_text in entries
        ],
    }


def _seen(record):
    if record is None or record.seen_label is None:
        return None
    return {
        "label": record.seen_label,
        "done": record.seen_done,
        "total": record.seen_total,
        "at": _iso(record.seen_at),
    }


def day_status(entries, record, live):
    """Live status for today/future; for a past day also what the board showed that
    day ("seen") and whether it changed afterwards ("later", e.g. 后来补完)."""
    summary = summarize(entries)
    if live:
        return summary
    seen = _seen(record)
    summary["seen"] = seen
    summary["later"] = None
    if seen and (seen["label"], seen["done"], seen["total"]) != (
        summary["label"],
        summary["done"],
        summary["total"],
    ):
        summary["later"] = "后来补完" if summary["label"] == "完成" else "后来有变化"
    return summary


def _naive_utc(now=None):
    if now is None:
        return utcnow_naive()
    return now.astimezone(timezone.utc).replace(tzinfo=None)  # noqa: UP017 (Python 3.10)


def _remember_seen(day, current, now=None):
    """Keep today's status per student (only on change or every 10 minutes).
    Best effort: a busy database must never stop the board from loading."""
    if not current:
        return
    stamp = _naive_utc(now)

    def stale(record, summary):
        return (
            record is None
            or record.seen_at is None
            or (record.seen_label, record.seen_done, record.seen_total)
            != (summary["label"], summary["done"], summary["total"])
            or stamp - record.seen_at >= SEEN_REFRESH
        )

    def load():
        return {
            r.student_id: r
            for r in FollowupDay.query.filter(
                FollowupDay.student_id.in_(list(current)), FollowupDay.day == day
            )
        }

    if not any(stale(load().get(sid), summary) for sid, summary in current.items()):
        return
    try:
        begin_write()
        records = load()
        for sid, summary in current.items():
            record = records.get(sid)
            if not stale(record, summary):
                continue
            if record is None:
                record = FollowupDay(student_id=sid, day=day, note="")
                db.session.add(record)
            record.seen_label, record.seen_done = summary["label"], summary["done"]
            record.seen_total, record.seen_at = summary["total"], stamp
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        logging.getLogger(__name__).warning("followup: status snapshot skipped", exc_info=True)


def _week(entries):
    counts = {name: [0, 0] for name in CATEGORY_ORDER}
    for task, status, _label in entries:
        bucket = counts[category(task)]
        bucket[1] += 1
        bucket[0] += status in DONE
    return [{"name": name, "done": d, "total": t} for name, (d, t) in counts.items() if t]


def _roster():
    rows = (
        db.session.query(FollowupStudent, StudentProfile)
        .join(StudentProfile, StudentProfile.id == FollowupStudent.student_id)
        .filter(FollowupStudent.active.is_(True), StudentProfile.is_deleted.is_(False))
        .order_by(FollowupStudent.position, FollowupStudent.id)
        .all()
    )
    return rows


def _utc_bounds(day):
    """Naive-UTC [start, end) of one Beijing calendar day (legacy DateTime columns)."""
    utc = timezone.utc  # noqa: UP017 (production runs Python 3.10)
    start = datetime.combine(day, time.min, tzinfo=SHANGHAI).astimezone(utc).replace(tzinfo=None)
    return start, start + timedelta(days=1)


def _speaking_hints(student_ids, day):
    start, end = _utc_bounds(day)
    return {
        sid
        for (sid,) in db.session.query(SpeakingSession.student_id)
        .filter(
            SpeakingSession.student_id.in_(student_ids),
            SpeakingSession.created_at >= start,
            SpeakingSession.created_at < end,
        )
        .distinct()
    }


def _task_entries(profiles, first_day, last_day):
    by_name = {p.full_name: p for p in profiles}
    tasks = (
        Task.query.filter(
            Task.student_name.in_(list(by_name)),
            Task.date >= first_day.isoformat(),
            Task.date <= last_day.isoformat(),
        )
        .order_by(Task.date, Task.id)
        .all()
    )
    grouped = defaultdict(lambda: defaultdict(list))
    for task in tasks:
        if task.cancelled_at or task.status == Task.STATUS_CANCELLED:
            continue
        profile = by_name[task.student_name]
        status, label = workflow(task, profile)
        grouped[profile.id][task.date].append((task, status, label))
    return grouped


def _flag(record, key, names):
    if record is None or getattr(record, key) is None:
        return None
    return {
        "value": getattr(record, key),
        "by": names.get(getattr(record, f"{key}_by")),
        "at": _iso(getattr(record, f"{key}_at")),
    }


def _note(record, names):
    if record is None or not record.note:
        return {"text": "", "by": None, "at": None}
    return {"text": record.note, "by": names.get(record.note_by), "at": _iso(record.note_at)}


def _routines(day, names_cache):
    items = (
        FollowupRoutine.query.filter_by(active=True)
        .order_by(FollowupRoutine.position, FollowupRoutine.id)
        .all()
    )
    checks = {c.routine_id: c for c in FollowupRoutineCheck.query.filter_by(day=day).all()}
    names_cache.update(_names([c.done_by for c in checks.values()]))
    tasks, guides, links = [], [], []
    for item in items:
        weekdays = [int(x) for x in item.weekdays.split(",") if x.strip().isdigit()]
        payload = {
            "id": item.id,
            "kind": item.kind,
            "title": item.title,
            "url": item.url,
            "time_label": item.time_label,
            "weekdays": weekdays,
        }
        if item.kind in {"link", "guide"}:
            (links if item.kind == "link" else guides).append(payload)
            continue
        payload["today"] = not weekdays or day.weekday() in weekdays
        check = checks.get(item.id)
        payload["done"] = (
            {"by": names_cache.get(check.done_by), "at": _iso(check.done_at)} if check else None
        )
        tasks.append(payload)
    tasks.sort(key=lambda row: (not row["today"], row["time_label"] or "99:99"))
    return tasks, guides, links


def board(day_value, actor_id, now=None):
    planner._actor(actor_id)
    day = parse_day(day_value, now)
    today = _today(now)
    roster = _roster()
    profiles = [p for _row, p in roster]
    ids = [p.id for p in profiles]
    week_start = day - timedelta(days=day.weekday())
    yesterday = day - timedelta(days=1)
    entries = _task_entries(profiles, min(week_start, yesterday), day) if profiles else {}
    by_day = defaultdict(dict)
    if ids:
        for r in FollowupDay.query.filter(
            FollowupDay.student_id.in_(ids), FollowupDay.day.in_([yesterday, day])
        ):
            by_day[r.day][r.student_id] = r
    records = by_day[day]
    previous = {}
    if ids:
        for record in FollowupDay.query.filter(
            FollowupDay.student_id.in_(ids),
            FollowupDay.day < day,
            FollowupDay.day >= day - timedelta(days=14),
            FollowupDay.note != "",
        ).order_by(FollowupDay.day.desc()):
            previous.setdefault(record.student_id, record)
    speaking = _speaking_hints(ids, day) if ids else set()
    lessons_today = schedule.for_profiles(day, profiles)
    lessons_tomorrow = schedule.for_profiles(day + timedelta(days=1), profiles)
    user_ids = [row.updated_by for row, _p in roster]
    for record in list(records.values()) + list(previous.values()):
        user_ids += [record.reminded_by, record.came_by, record.speaking_by, record.note_by]
    names = _names(user_ids)
    rows = []
    for row, profile in roster:
        days = entries.get(profile.id, {})
        week_entries = [
            e
            for d, items in days.items()
            if week_start.isoformat() <= d <= day.isoformat()
            for e in items
        ]
        record = records.get(profile.id)
        prior = previous.get(profile.id)
        rows.append(
            {
                "student_id": profile.id,
                "name": profile.full_name,
                "position": row.position,
                "profile": {key: getattr(row, key) for key in PROFILE_FIELDS}
                | {
                    "exam_date": row.exam_date.isoformat() if row.exam_date else "",
                    "exam_days_left": (row.exam_date - day).days if row.exam_date else None,
                    "updated_by": names.get(row.updated_by),
                    "updated_at": _iso(row.updated_at),
                },
                "yesterday": day_status(
                    days.get(yesterday.isoformat(), []),
                    by_day[yesterday].get(profile.id),
                    yesterday >= today,
                ),
                "today": day_status(days.get(day.isoformat(), []), record, day >= today),
                "week": _week(week_entries),
                "reminded": _flag(record, "reminded", names),
                "came": _flag(record, "came", names),
                "speaking": _flag(record, "speaking", names),
                "speaking_in_system": profile.id in speaking,
                "note": _note(record, names),
                "previous_note": (
                    {
                        "day": prior.day.isoformat(),
                        "text": prior.note,
                        "by": names.get(prior.note_by),
                    }
                    if prior
                    else None
                ),
                "lessons_today": (lessons_today or {}).get(profile.id, []),
                "lessons_tomorrow": (lessons_tomorrow or {}).get(profile.id, []),
            }
        )
    routines, guides, links = _routines(day, names)
    open_rows = [r for r in rows if r["today"]["label"] in {"未完成", "部分完成"}]
    if day == today:
        _remember_seen(day, {r["student_id"]: r["today"] for r in rows}, now)
    return {
        "date": day.isoformat(),
        "today": today.isoformat(),
        "weekday": day.weekday(),
        "editable": today - timedelta(days=EDIT_BACK) <= day <= today + timedelta(days=EDIT_AHEAD),
        "rows": rows,
        "routines": routines,
        "guides": guides,
        "links": links,
        "schedule_available": lessons_today is not None,
        "schedule_tomorrow_available": lessons_tomorrow is not None,
        "alerts": {
            # Reminding is not resolving: reminded-but-unfinished stays listed so the
            # next shift keeps following up.
            "unfinished_not_reminded": [
                r["name"] for r in open_rows if not (r["reminded"] or {}).get("value")
            ],
            "unfinished_reminded": [
                {"name": r["name"], "by": r["reminded"]["by"], "at": r["reminded"]["at"]}
                for r in open_rows
                if (r["reminded"] or {}).get("value")
            ],
            "classes_tomorrow": (
                None
                if lessons_tomorrow is None
                else [
                    {"name": r["name"], "lessons": r["lessons_tomorrow"]}
                    for r in rows
                    if r["lessons_tomorrow"]
                ]
            ),
            "exams_soon": [
                {
                    "name": r["name"],
                    "date": r["profile"]["exam_date"],
                    "days_left": r["profile"]["exam_days_left"],
                }
                for r in rows
                if r["profile"]["exam_days_left"] is not None
                and 0 <= r["profile"]["exam_days_left"] <= 15
            ],
        },
        "summary": {
            "students": len(rows),
            "done": sum(r["today"]["label"] == "完成" for r in rows),
            "unfinished": sum(r["today"]["label"] in {"未完成", "部分完成"} for r in rows),
            "reminded": sum(bool((r["reminded"] or {}).get("value")) for r in rows),
            "came": sum(bool((r["came"] or {}).get("value")) for r in rows),
        },
    }


def _log(student_id, day, field, old, new, actor_id):
    db.session.add(
        FollowupLog(
            student_id=student_id,
            day=day,
            field=field,
            old_value=str(old or ""),
            new_value=str(new or ""),
            actor_id=actor_id,
        )
    )


def _roster_row(student_id):
    row = FollowupStudent.query.filter_by(student_id=planner._integer(student_id, "学生")).first()
    if not row or not row.active:
        raise FollowupError("该学生不在跟进名单中", status=404)
    return row


def _conflict(field, current, by=None, at=None):
    who = f"{by} " if by else ""
    raise FollowupError(
        f"{who}刚刚修改了这一格，请看最新内容后再改",
        status=409,
        code="conflict",
        current={"field": field, "value": current, "by": by, "at": at},
    )


def begin_write():
    """Serialize read-check-write: without the SQLite writer lock two saves of the
    same cell can both pass the compare and the later one silently overwrites."""
    begin_assignment_transaction()


def update_profile(student_id, field, value, expected, actor_id):
    begin_write()
    planner._actor(actor_id)
    if field not in PROFILE_FIELDS and field != "exam_date":
        raise FollowupError("不能修改这一项")
    row = _roster_row(student_id)
    if field == "exam_date":
        old = row.exam_date.isoformat() if row.exam_date else ""
        new = str(value or "").strip()
        if new:
            try:
                parsed = date.fromisoformat(new)
            except ValueError:
                raise FollowupError("考试日期格式不正确") from None
    else:
        label, limit = PROFILE_FIELDS[field]
        old, new = getattr(row, field) or "", str(value or "").strip()
        if len(new) > limit:
            raise FollowupError(f"{label}不能超过{limit}字")
    if str(expected or "") != old:
        _conflict(field, old, _names([row.updated_by]).get(row.updated_by), _iso(row.updated_at))
    if new == old:
        db.session.rollback()
        return row
    if field == "exam_date":
        row.exam_date = parsed if new else None
    else:
        setattr(row, field, new)
    row.updated_by, row.updated_at = actor_id, utcnow_naive()
    _log(row.student_id, None, field, old, new, actor_id)
    db.session.commit()
    return row


def update_day(student_id, day_value, field, value, expected, actor_id, now=None):
    begin_write()
    planner._actor(actor_id)
    row = _roster_row(student_id)
    day = parse_day(day_value, now, editing=True)
    record = FollowupDay.query.filter_by(student_id=row.student_id, day=day).first()
    if field in DAY_FLAGS:
        if value not in (True, False, None) or expected not in (True, False, None):
            raise FollowupError("标记值无效")
        old = getattr(record, field) if record else None
        if old != expected:
            _conflict(
                field,
                old,
                _names([getattr(record, f"{field}_by")]).get(getattr(record, f"{field}_by")),
                _iso(getattr(record, f"{field}_at")),
            )
        new = value
        if field == "reminded" and new is True and old is True:
            # 再提醒: the next shift records its own reminder (who/when) on the same day.
            record.reminded_by, record.reminded_at = actor_id, utcnow_naive()
            _log(row.student_id, day, field, "已提醒", "再次提醒", actor_id)
            db.session.commit()
            return record
    elif field == "note":
        old, new = (record.note if record else ""), str(value or "").strip()
        if len(new) > 2000:
            raise FollowupError("特殊备注不能超过2000字")
        if str(expected or "") != old:
            _conflict(
                field,
                old,
                _names([record.note_by]).get(record.note_by) if record else None,
                _iso(record.note_at) if record else None,
            )
    else:
        raise FollowupError("不能修改这一项")
    if new == old:
        db.session.rollback()
        return record
    if record is None:
        record = FollowupDay(student_id=row.student_id, day=day, note="")
        db.session.add(record)
    setattr(record, field, new)
    setattr(record, f"{field}_by", actor_id)
    setattr(record, f"{field}_at", utcnow_naive())
    if field in DAY_FLAGS:
        old, new = ("已标记" if old else ""), ("已标记" if new else "")
    _log(row.student_id, day, field, old, new, actor_id)
    db.session.commit()
    return record


def roster_change(action, student_id, actor_id, position=None):
    begin_write()
    planner._actor(actor_id)
    profile = planner._student(student_id)
    row = FollowupStudent.query.filter_by(student_id=profile.id).first()
    if action == "add":
        if row is None:
            last = db.session.query(db.func.max(FollowupStudent.position)).scalar() or 0
            row = FollowupStudent(student_id=profile.id, position=last + 1, updated_by=actor_id)
            db.session.add(row)
        row.active = True
    elif action == "remove":
        if row is None:
            raise FollowupError("该学生不在跟进名单中", status=404)
        row.active = False
    elif action == "move":
        if row is None:
            raise FollowupError("该学生不在跟进名单中", status=404)
        row.position = planner._integer(position, "位置", 0, 100000)
    else:
        raise FollowupError("操作无效")
    row.updated_by, row.updated_at = actor_id, utcnow_naive()
    _log(profile.id, None, f"roster_{action}", "", "", actor_id)
    db.session.commit()
    return row


def save_routine(data, actor_id):
    begin_write()
    planner._actor(actor_id)
    routine_id = data.get("id")
    row = (
        db.session.get(FollowupRoutine, planner._integer(routine_id, "事项"))
        if routine_id
        else None
    )
    if routine_id and (row is None or not row.active):
        raise FollowupError("事项不存在", status=404)
    if data.get("remove"):
        row.active = False
        row.updated_by, row.updated_at = actor_id, utcnow_naive()
        db.session.commit()
        return row
    title = str(data.get("title") or "").strip()
    if not title or len(title) > 1000:
        raise FollowupError("请填写事项内容（1000字以内）")
    kind = data.get("kind") if data.get("kind") in {"link", "guide"} else "task"
    url = str(data.get("url") or "").strip()
    if kind == "link" and not url.startswith(("http://", "https://")):
        raise FollowupError("链接须以 http:// 或 https:// 开头")
    weekdays = sorted({planner._integer(x, "星期", 0, 6) for x in (data.get("weekdays") or [])})
    if row is None:
        last = db.session.query(db.func.max(FollowupRoutine.position)).scalar() or 0
        row = FollowupRoutine(position=last + 1)
        db.session.add(row)
    row.kind, row.title, row.url = kind, title, url if kind == "link" else ""
    row.time_label = str(data.get("time_label") or "").strip()[:10]
    row.weekdays = ",".join(str(x) for x in weekdays)
    row.updated_by, row.updated_at = actor_id, utcnow_naive()
    db.session.commit()
    return row


def check_routine(routine_id, day_value, done, actor_id, now=None):
    begin_write()
    planner._actor(actor_id)
    day = parse_day(day_value, now, editing=True)
    row = db.session.get(FollowupRoutine, planner._integer(routine_id, "事项"))
    if row is None or not row.active or row.kind != "task":
        raise FollowupError("事项不存在", status=404)
    check = FollowupRoutineCheck.query.filter_by(routine_id=row.id, day=day).first()
    if done and check is None:
        db.session.add(FollowupRoutineCheck(routine_id=row.id, day=day, done_by=actor_id))
    elif not done and check is not None:
        db.session.delete(check)
    db.session.commit()


def history(student_id, actor_id, days=7, now=None):
    planner._actor(actor_id)
    row = _roster_row(student_id)
    profile = db.session.get(StudentProfile, row.student_id)
    last = _today(now)
    first = last - timedelta(days=planner._integer(days, "天数", 1, 30) - 1)
    entries = _task_entries([profile], first, last).get(profile.id, {})
    records = {
        r.day: r
        for r in FollowupDay.query.filter(
            FollowupDay.student_id == profile.id, FollowupDay.day.between(first, last)
        )
    }
    logs = (
        FollowupLog.query.filter(
            FollowupLog.student_id == profile.id, FollowupLog.created_at >= _utc_bounds(first)[0]
        )
        .order_by(FollowupLog.created_at.desc())
        .limit(100)
        .all()
    )
    user_ids = [log.actor_id for log in logs]
    for record in records.values():
        user_ids += [record.reminded_by, record.came_by, record.speaking_by, record.note_by]
    names = _names(user_ids)
    result = []
    for offset in range((last - first).days + 1):
        day = last - timedelta(days=offset)
        record = records.get(day)
        result.append(
            {
                "date": day.isoformat(),
                "tasks": day_status(entries.get(day.isoformat(), []), record, day >= last),
                "reminded": _flag(record, "reminded", names),
                "came": _flag(record, "came", names),
                "speaking": _flag(record, "speaking", names),
                "note": _note(record, names),
            }
        )
    changes = [
        {
            "field": log.field,
            "label": FIELD_LABELS.get(log.field, log.field),
            "day": log.day.isoformat() if log.day else None,
            "old": log.old_value,
            "new": log.new_value,
            "by": names.get(log.actor_id),
            "at": _iso(log.created_at),
        }
        for log in logs
    ]
    return {"student_id": profile.id, "name": profile.full_name, "days": result, "changes": changes}
