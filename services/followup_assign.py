"""Assign a day's work from the follow-up board.

For each student on the board this lists what the day already has, then what the
assistant may tick:

- 补做: an unfinished task the student never started (or one a teacher's review sent
  back) is offered as a full redo. The original stays "未完成" on its own day.
- 做了一部分: a task the student started but did not finish is not offered for redo;
  its learning line moves on and the next item is suggested instead. A task opened
  only briefly (recorded time under 2 minutes and completion under 10%) still counts
  as not started.
- 下一份: for each learning line used in the last two weeks, the next unassigned item
  in textbook order (shared with the daily desk's suggestion engine).

Nothing is written here. Publishing goes through the daily desk's preview/commit, so
duplicate checks, idempotency and the audit trail are the same as 今日处理.
"""

from __future__ import annotations

from datetime import timedelta

from flask import current_app

from models import db
from models_followup import FollowupStudent
from models_task_planner import TaskPlannerEntry
from services import followup_board as board
from services import task_batch_matching as matching
from services import task_batch_progress as progress
from services import task_daily_desk as desk
from services import task_daily_suggestions as suggestions
from services import task_planner as planner
from services.task_daily_history import ancestors, parent_graph
from services.task_date_gate import task_date_access

LOOKBACK_DAYS = 14
MAX_STUDENTS = 60
ACTIONS = {"makeup", "new"}
REDO_REVIEW = {"partial", "rejected"}
# An accidental open is not "做了一部分": below both thresholds the task can be redone.
MIN_SECONDS = 120
MIN_COMPLETION = 10  # percent
SUBMIT_ONLY_NOTE = "阅读/听力套题只在提交时记录：做了一半没提交也会显示没开始，请按实际情况判断"


def _title(task):
    return task.detail or task.category or f"任务 #{task.id}"


def _seconds(task):
    """Recorded time; mini-program timer sessions may only roll up to the PlanItem."""
    item = getattr(task, "plan_item", None)
    return max(int(task.actual_seconds or 0), int(getattr(item, "actual_seconds", 0) or 0))


def _barely_touched(task):
    return _seconds(task) < MIN_SECONDS and (task.completion_rate or 0) < MIN_COMPLETION


def _submit_only(task):
    """Reading / Cambridge and 机经 listening pages record nothing until submission."""
    return bool(task.reading_test_id) or (
        bool(task.listening_exercise_id)
        and task.listening_resource_type in {"cambridge_test", "jijing"}
    )


def _progress_text(task):
    parts = []
    if task.completion_rate:
        parts.append(f"完成约 {round(task.completion_rate)}%")
    if _seconds(task):
        parts.append(f"用时 {max(1, round(_seconds(task) / 60))} 分钟")
    return "，".join(parts) or "已开始作答"


def classify(task, profile, now=None):
    """How a past, unsettled task is handled: done / open / makeup / partial."""
    state, label = desk.workflow(task, profile)
    if state in board.DONE:
        return "done", label
    if task_date_access(task, now).can_write:
        return "open", label
    if state in REDO_REVIEW:
        return "makeup", label
    if _barely_touched(task):
        if _seconds(task) or task.completion_rate or state == "in_progress":
            return "makeup", "只打开过（记录的用时不到2分钟），按没开始处理"
        return "makeup", "没开始做"
    return "partial", label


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


def _student_plan(profile, day, shared, now):
    iso, floor = day.isoformat(), (day - timedelta(days=LOOKBACK_DAYS)).isoformat()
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
    today = [
        {"task_id": t.id, "title": _title(t), "label": desk.workflow(t, profile)[1]}
        for t in reversed(state.tasks)
        if t.date == iso
    ] + [{"entry_id": e.id, "title": e.title, "label": "自动安排待发"} for e in pending_entries]
    past = [t for t in state.tasks if t.date and t.date < iso and t.id not in redone]
    last_day = past[0].date if past else None
    makeup, partial, still_open, older = [], [], [], 0
    handled = {}
    for task in past:
        kind, label = classify(task, profile, now)
        handled[task.id] = kind
        if kind == "done":
            continue
        if task.date < floor:
            older += kind == "makeup"
            continue
        item = {"task_id": task.id, "date": task.date, "title": _title(task), "label": label}
        if kind == "open":
            still_open.append(item)
        elif kind == "partial":
            partial.append(dict(item, progress=_progress_text(task)))
        else:
            line = desk._line_for(task.id)
            makeup.append(
                dict(
                    item,
                    minutes=task.planned_minutes or 20,
                    suggested=task.date == last_day,
                    note=SUBMIT_ONLY_NOTE if _submit_only(task) else "",
                    blocked=(
                        f"属于自动安排「{line.name}」：请先在任务管理「今日处理」改为人工，再补做"
                        if line
                        else ""
                    ),
                )
            )
    nexts, skipped = _next_items(profile, state, shared, day, handled, pending_entries, now)
    return {
        "student_id": profile.id,
        "name": profile.full_name,
        "today": today,
        "makeup": makeup,
        "partial": partial,
        "open": still_open,
        "older_unfinished": older,
        "next": nexts,
        "skipped": skipped,
    }


def _next_items(profile, state, shared, day, handled, pending_entries, now):
    """One suggestion per recent learning line whose latest task is settled or partly done."""
    iso, floor = day.isoformat(), (day - timedelta(days=LOOKBACK_DAYS)).isoformat()
    auto_kinds = {e.kind for e in pending_entries}
    seen, out, skipped = set(), [], []
    for task in state.tasks:
        if not task.date or task.date < floor:
            continue
        try:
            key, original, normalized, relevant = suggestions.line_of(
                task, state, shared.seqs, shared.vocab
            )
        except (ValueError, planner.TaskPlannerError):
            continue
        if key in seen:
            continue
        seen.add(key)
        latest = relevant[0] if relevant else task
        name = _title(latest)
        if latest.date >= iso:
            continue
        status = handled.get(latest.id) or classify(latest, profile, now)[0]
        if status == "makeup":
            continue
        if status == "open":
            skipped.append(f"「{name}」还在作答时间内（截至次日03:00），先不排下一份")
            continue
        line = desk._line_for(latest.id)
        if line or normalized["kind"] in auto_kinds:
            skipped.append(f"「{name}」由自动安排续排，这里不重复建议")
            continue
        try:
            form, title = suggestions.next_form(
                state, normalized, original, shared.index, cursor=len(seen)
            )
        except (ValueError, planner.TaskPlannerError) as exc:
            skipped.append(f"「{name}」之后：{exc}")
            continue
        out.append(
            {
                "kind_label": progress.KIND_LABELS.get(normalized["kind"], "练习"),
                "title": title,
                "form": form,
                "minutes": latest.planned_minutes or 20,
                "basis": f"接着 {latest.date[5:]}「{name}」"
                + ("（做了一部分，按规则不补做）" if status == "partial" else ""),
            }
        )
    return out, skipped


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
