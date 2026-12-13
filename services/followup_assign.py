"""Assign a day's work from the follow-up board.

For each student this shows what the day already has, the previous day's tasks with
their progress, and the next item of each learning line. A previous-day task the
student did not start at all can be ticked for 补做: a full redo, while the original
stays "未完成" on its own day. Older days are viewed by switching the board date or
in task management.

Nothing is written here. Publishing goes through the daily desk's preview/commit, so
duplicate checks, idempotency and the audit trail are the same as 今日处理.
"""

from __future__ import annotations

from datetime import timedelta

from flask import current_app

from models import db
from models_followup import FollowupStudent
from models_task_planner import TaskPlannerEntry, TaskPlannerStudent
from services import followup_board as board
from services import task_batch_matching as matching
from services import task_batch_progress as progress
from services import task_daily_desk as desk
from services import task_daily_suggestions as suggestions
from services import task_planner as planner
from services.task_daily_history import ancestors, parent_graph
from services.task_date_gate import task_date_access

LINE_DAYS = 14  # learning lines used within this window get a 下一份
MAX_STUDENTS = 60
ACTIONS = {"makeup", "new"}
REDO_REVIEW = {"partial", "rejected"}


def _title(task):
    return task.detail or task.category or f"任务 #{task.id}"


def _seconds(task):
    """Recorded time; mini-program timer sessions may only roll up to the PlanItem."""
    item = getattr(task, "plan_item", None)
    return max(int(task.actual_seconds or 0), int(getattr(item, "actual_seconds", 0) or 0))


def _progress_text(task):
    parts = []
    if task.completion_rate:
        parts.append(f"完成约 {round(task.completion_rate)}%")
    if _seconds(task):
        parts.append(f"用时 {max(1, round(_seconds(task) / 60))} 分钟")
    return "，".join(parts) or "已开始"


def classify(task, profile, now=None):
    """done / open (still writable) / makeup (not started at all, or sent back) / partial."""
    state, label = desk.workflow(task, profile)
    if state in board.DONE:
        return "done", label
    access = task_date_access(task, now)
    if access.can_write:
        deadline = access.cutoff_at.strftime("%m月%d日 %H:%M") if access.cutoff_at else ""
        return "open", f"还能继续做（{deadline} 截止）" if deadline else "还能继续做"
    if state in REDO_REVIEW:
        return "makeup", label
    if state == "in_progress" or _seconds(task) or task.completion_rate:
        return "partial", f"做了一部分（{_progress_text(task)}）"
    return "makeup", "没做"


def _roster_ids(student_ids):
    if not isinstance(student_ids, list) or not 1 <= len(student_ids) <= MAX_STUDENTS:
        raise board.FollowupError(f"每次为1至{MAX_STUDENTS}名学生准备布置")
    ids = [planner._integer(value, "学生") for value in student_ids]
    active = {
        sid
        for (sid,) in db.session.query(FollowupStudent.student_id).filter(
            FollowupStudent.student_id.in_(ids), FollowupStudent.active.is_(True)
        )
    }
    if set(ids) - active:
        raise board.FollowupError("有学生不在跟进名单中，请刷新页面")
    return list(dict.fromkeys(ids))


def _day(value, now):
    day = board.parse_day(value, now, editing=True)
    if day < board._today(now):
        raise board.FollowupError("只能给今天或以后布置任务")
    return day


class _Shared:
    """Catalog and sequence caches reused across the students of one request."""

    def __init__(self):
        self.seqs, self.vocab = progress.Sequences(), progress._Vocabulary()
        self.index = matching.CatalogIndex()


def plan(student_ids, actor_id, day_value, now=None):
    planner._actor(actor_id)
    day = _day(day_value, now)
    ids = _roster_ids(student_ids)
    shared = _Shared()
    return {"date": day.isoformat(), "students": [_student(sid, day, shared, now) for sid in ids]}


def _student(student_id, day, shared, now):
    try:
        profile = planner._student(student_id)
    except (ValueError, planner.TaskPlannerError) as exc:
        return {"student_id": student_id, "error": str(exc)}
    try:
        return _student_plan(profile, day, shared, now)
    except (ValueError, planner.TaskPlannerError) as exc:
        return {"student_id": profile.id, "name": profile.full_name, "error": str(exc)}
    except Exception:  # one student's odd data must not blank the other rows
        db.session.rollback()
        current_app.logger.exception("Follow-up assign plan failed for student %s", profile.id)
        return {
            "student_id": profile.id,
            "name": profile.full_name,
            "error": "读取布置建议出错，请稍后重试",
        }


def _student_plan(profile, day, shared, now):
    iso, prev = day.isoformat(), (day - timedelta(days=1)).isoformat()
    state = progress._StudentState(profile, [], shared.seqs, shared.vocab, shared.index)
    graph = parent_graph(profile.full_name, state.tasks)
    redone = set()
    for task in state.tasks:
        redone.update(ancestors(task.id, graph) - {task.id})
    pending_entries = (
        TaskPlannerEntry.query.filter(
            TaskPlannerEntry.student_id == profile.id,
            TaskPlannerEntry.status.in_(desk.PENDING),
            TaskPlannerEntry.target_date == day,
        )
        .order_by(TaskPlannerEntry.id)
        .all()
    )
    # Pausing auto-publish only flips the student's switch; ready entries stay but never send.
    setting = db.session.get(TaskPlannerStudent, profile.id)
    auto_on = bool(setting and setting.enabled)
    entry_label = "自动安排待发" if auto_on else "自动安排已暂停，不会发"
    today = [
        {"task_id": t.id, "title": _title(t), "label": desk.workflow(t, profile)[1]}
        for t in reversed(state.tasks)
        if t.date == iso
    ] + [{"entry_id": e.id, "title": e.title, "label": entry_label} for e in pending_entries]
    previous = []
    for task in reversed(state.tasks):
        if task.date != prev:
            continue
        kind, label = classify(task, profile, now)
        if kind != "done" and task.id in redone:
            kind, label = "redone", "已补做"
        line = desk._line_for(task.id) if kind == "makeup" else None
        previous.append(
            {
                "task_id": task.id,
                "date": task.date,
                "title": _title(task),
                "status": kind,
                "label": f"{label}（自动安排，补做请到任务管理）" if line else label,
                "minutes": task.planned_minutes or 20,
                "can_makeup": kind == "makeup" and not line,
            }
        )
    return {
        "student_id": profile.id,
        "name": profile.full_name,
        "today": today,
        "previous": {"date": prev, "tasks": previous},
        "next": _next_items(profile, state, shared, day, pending_entries if auto_on else [], now),
    }


def _next_items(profile, state, shared, day, pending_entries, now):
    """One 下一份 per recent learning line.

    Offered when the line's latest task is done, partly done or still within its answer
    window (planning tomorrow in the evening). Not offered when the line already has work
    on or after the day, its latest task was not started at all (that one is 补做), or the
    automatic planner runs the line.
    """
    iso, floor = day.isoformat(), (day - timedelta(days=LINE_DAYS)).isoformat()
    auto_kinds = {e.kind for e in pending_entries}
    seen, out = set(), []
    for task in state.tasks:
        if not task.date or task.date < floor:
            continue
        try:
            item = _next_for(task, profile, state, shared, iso, auto_kinds, seen, now)
        except (ValueError, planner.TaskPlannerError):
            continue
        except Exception:  # one odd task must not hide the other suggestions
            current_app.logger.exception("Follow-up next item failed for task %s", task.id)
            continue
        if item:
            out.append(item)
    return out


def _next_for(task, profile, state, shared, iso, auto_kinds, seen, now):
    key, original, normalized, relevant = suggestions.line_of(
        task, state, shared.seqs, shared.vocab
    )
    if key in seen:
        return None
    seen.add(key)
    latest = relevant[0] if relevant else task
    if not latest.date or latest.date >= iso or classify(latest, profile, now)[0] == "makeup":
        return None
    if desk._line_for(latest.id) or normalized["kind"] in auto_kinds:
        return None
    form, title = suggestions.next_form(state, normalized, original, shared.index, cursor=len(seen))
    return {
        "kind_label": progress.KIND_LABELS.get(normalized["kind"], "练习"),
        "title": title,
        "form": form,
        "minutes": latest.planned_minutes or 20,
        "basis": f"接着 {latest.date[5:]}「{_title(latest)}」",
    }


# ---- publishing (daily desk preview/commit) ----


def _rows(rows, now):
    if not isinstance(rows, list) or not 1 <= len(rows) <= desk.MAX_ROWS:
        raise board.FollowupError(f"请勾选1至{desk.MAX_ROWS}项")
    if any(not isinstance(raw, dict) or raw.get("action") not in ACTIONS for raw in rows):
        raise board.FollowupError("这里只能布置补做或新任务")
    _roster_ids(list({raw.get("student_id") for raw in rows}))
    for raw in rows:
        _day(raw.get("date"), now)
    return [{k: v for k, v in raw.items() if k != "manual_series_confirmed"} for raw in rows]


def check(rows, actor_id, now=None):
    checked = desk.preview(_rows(rows, now), actor_id, now)
    return [dict(desk.public(row), fingerprint=row.get("_fingerprint")) for row in checked]


def publish(rows, fingerprints, actor_id, now=None):
    rows = _rows(rows, now)
    results = desk.commit(rows, fingerprints, actor_id, now)
    by_student = {}
    sent = {raw["id"]: raw for raw in rows}
    for result in results:
        raw = sent.get(result.get("id"))
        if raw and result.get("status") == "published":
            by_student.setdefault((raw["student_id"], raw["date"]), []).append(result["title"])
    if by_student:
        try:
            board.begin_write()
            for (student_id, day), titles in by_student.items():
                text = f"布置 {len(titles)} 项：" + "；".join(titles)
                board._log(
                    int(student_id), board.parse_day(day, now), "assign", "", text[:1000], actor_id
                )
            db.session.commit()
        except Exception:  # tasks are already published; the log line is best effort
            db.session.rollback()
            current_app.logger.exception("Follow-up assign log failed")
    return results
