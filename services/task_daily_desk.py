"""Reviewable daily work: history, source-linked makeup and manual takeover."""

from __future__ import annotations

import re

from sqlalchemy.orm import joinedload

from models import AuditLogEntry, PlanItem, StudentProfile, Task, db
from models_task_planner import TaskPlannerEntry, TaskPlannerSeries, TaskPlannerSeriesItem
from services import task_daily_resources as adapters
from services import task_planner as planner
from services import task_planner_resources as resources
from services.task_assignment_duplicates import (
    begin_assignment_transaction,
    write_repeat_audit,
)
from services.task_daily_conflicts import (
    AssignmentConflict,
    expired_unfinished_makeup_overlaps,
    repeat_history,
)
from services.task_date_gate import task_date_access, task_workflow_status
from services.task_planner_history import HistoryIndex

MAX_ROWS = 100
_KEY = re.compile(r"[A-Za-z0-9_-]{12,80}\Z")
PENDING = {"draft", "ready", "blocked", "failed"}


def workflow(task, profile):
    if task.grading_mode == "reading_study":
        from services.reading_study_tasks import task_completion

        try:
            progress = task_completion(task, profile)
        except ValueError:
            return "pending", "精读记录待核查"
        submitted, total = progress["submitted_count"], progress["total_count"]
        if progress["completed"]:
            return "completed", f"精读已完成（{submitted}/{total}句）"
        started = submitted or progress["skipped_count"]
        return "in_progress" if started else "pending", f"精读已提交{submitted}/{total}句"
    review = getattr(task.plan_item, "review_status", None)
    if review in {"partial", "rejected"}:
        return review, "部分通过，需补做" if review == "partial" else "已退回"
    if task.vocabulary_goal:
        if planner._prerequisite_complete(task, profile):
            return "completed", "已完成并结算"
        return "unsettled", "尚未完成有效结算"
    status = task_workflow_status(task)
    return (
        status,
        {
            "completed": "已完成",
            "submitted": "已提交，待批改",
            "in_progress": "进行中",
            "pending": "未完成",
        }[status],
    )


def _source(task_id, profile):
    task = db.session.get(Task, planner._integer(task_id, "原任务"))
    if (
        not task
        or task.cancelled_at
        or task.status == Task.STATUS_CANCELLED
        or task.student_name != profile.full_name
    ):
        raise ValueError("原任务不存在、已取消或不属于该学生")
    if task.plan_item and task.plan_item.plan.student_id != profile.id:
        raise ValueError("任务学生关联不一致，请先核对学生档案")
    return task


def _line_for(task_id):
    return (
        db.session.query(TaskPlannerSeries)
        .join(TaskPlannerSeriesItem, TaskPlannerSeriesItem.series_id == TaskPlannerSeries.id)
        .join(TaskPlannerEntry, TaskPlannerEntry.id == TaskPlannerSeriesItem.entry_id)
        .filter(
            TaskPlannerEntry.published_task_id == task_id, TaskPlannerSeries.status != "cancelled"
        )
        .first()
    )


def _ancestry(task, graph=None):
    from services.task_daily_history import ancestors, parent_graph

    return ancestors(task.id, graph if graph is not None else parent_graph(task.student_name))


def _source_fingerprint(task, profile):
    return resources._digest(
        {
            "form": adapters.form_from_task(task),
            "state": workflow(task, profile),
            "date": task.date,
            "seconds": task.actual_seconds,
            "submitted": str(task.submitted_at),
        }
    )


def _takeover(raw, profile):
    line = db.session.get(TaskPlannerSeries, planner._integer(raw.get("series_id"), "学习安排"))
    if not line or line.student_id != profile.id:
        raise ValueError("学习安排不存在或学生不匹配")
    rows = (
        db.session.query(TaskPlannerEntry)
        .join(TaskPlannerSeriesItem, TaskPlannerSeriesItem.entry_id == TaskPlannerEntry.id)
        .filter(TaskPlannerSeriesItem.series_id == line.id)
        .all()
    )
    pending = [r for r in rows if r.status in PENDING]
    return line, pending


def _draft(raw, actor_id, now, excluded_entries=()):
    if not isinstance(raw, dict) or not _KEY.fullmatch(str(raw.get("id") or "")):
        raise ValueError("草稿标识无效，请重新添加")
    profile = planner._student(raw.get("student_id"))
    action = raw.get("action")
    out = {
        "id": raw["id"],
        "student_id": profile.id,
        "student_name": profile.full_name,
        "action": action,
        "status": "ok",
        "message": "",
        "_profile": profile,
    }
    if action == "manual":
        line, entries = _takeover(raw, profile)
        out.update(
            title=f"改为人工安排：{line.name}",
            date="",
            impacts=[
                {
                    "id": e.id,
                    "date": e.target_date.isoformat(),
                    "title": e.title,
                    "status": e.status,
                }
                for e in entries
            ],
            _line=line,
            _entries=entries,
            status="done" if line.status == "cancelled" else "ok",
        )
        out["_fingerprint"] = resources._digest(
            [line.id, line.version, [(e.id, e.version, e.status) for e in entries]]
        )
        return out
    if action == "cancel_entry":
        entry = planner._entry(raw.get("entry_id"))
        if entry.student_id != profile.id or planner._series_item(entry.id):
            raise ValueError("请选择独立待发安排；连续安排请使用改为人工")
        if entry.status not in PENDING | {"cancelled"}:
            raise ValueError("该安排已发布，不能作为待发安排取消")
        out.update(
            title=f"取消待发：{entry.title}",
            date=entry.target_date.isoformat(),
            _entries=[entry],
            status="done" if entry.status == "cancelled" else "ok",
            impacts=[],
        )
        out["_fingerprint"] = resources._digest([entry.id, entry.version, entry.status])
        return out
    if action not in {"makeup", "new"}:
        raise ValueError("处理方式无效")
    target = planner._date(raw.get("date"), now).isoformat()
    task = None
    if action == "makeup":
        task = _source(raw.get("source_task_id"), profile)
        key = f"daily:makeup:{task.id}:{target}"
        form = adapters.form_from_task(task)
    else:
        form = raw.get("form")
        key = f"daily:new:{profile.id}:{raw['id']}"
    request_hash = resources._digest(
        {
            k: v
            for k, v in raw.items()
            if k not in {"manual_series_confirmed", "title", "student_name"}
        }
    )
    existing = (
        Task.query.execution_options(include_cancelled_tasks=True)
        .filter_by(assignment_idempotency_key=key)
        .first()
    )
    if existing:
        if action == "new":
            receipt = AuditLogEntry.query.filter_by(
                entity_type="task", entity_id=existing.id, field="daily_desk"
            ).first()
            if not receipt or (receipt.metadata_payload or {}).get("request_hash") != request_hash:
                raise ValueError("这份草稿已发布且内容不同，请核对已发布任务，不会覆盖或追加")
        if existing.cancelled_at or existing.status == Task.STATUS_CANCELLED:
            raise ValueError("该草稿曾发布后被取消，请核对历史后重新安排")
        out.update(
            status="done", task_id=existing.id, title=existing.detail, date=existing.date, _key=key
        )
        return out
    source_hash, excluded_tasks = None, set()
    if task:
        state, _label = workflow(task, profile)
        if state in {"completed", "submitted"}:
            raise ValueError("原任务已完成或待批改，不属于未完成补做；复训请原位选题并确认")
        access = task_date_access(task, now)
        if access.can_write:
            raise ValueError("原任务仍可继续，无需重建；请使用原任务入口")
        if not task.date or task.date >= target:
            raise ValueError("补做日期须晚于原任务日期")
        line = _line_for(task.id)
        if line:
            _line, pending = _takeover({"series_id": line.id}, profile)
            if line.status != "cancelled" and not raw.get("manual_series_confirmed"):
                # The flag is never sufficient; the batch must also contain its explicit takeover.
                raise ValueError(f"原任务属于「{line.name}」，请先将该安排加入“改为人工”确认清单")
            if any(e.id not in excluded_entries for e in pending):
                raise ValueError("原学习安排仍有待发任务，请先核对改为人工的影响")
        excluded_tasks = _ancestry(task)
        source_hash = _source_fingerprint(task, profile)
    prepared = adapters.prepare_from_task(task) if task else adapters.prepare_form(form)
    covered_history = (
        expired_unfinished_makeup_overlaps(
            prepared, profile, task, workflow, now=now, excluded_tasks=excluded_tasks
        )
        if task
        else []
    )
    excluded_tasks.update(history.id for history in covered_history)
    covered_fingerprints = [
        (history.id, _source_fingerprint(history, profile)) for history in covered_history
    ]
    repeat_form = raw if action == "makeup" else form
    repeat_reason = str(repeat_form.get("force_reason") or "").strip()
    repeat_ids = repeat_history(
        prepared,
        profile,
        workflow,
        excluded_tasks=excluded_tasks,
        excluded_entries=excluded_entries,
        confirmed=(
            repeat_form.get("confirm_repeat") in {True, "1", "true", "on"}
            and len(repeat_reason) >= 2
        ),
    )
    if (
        prepared["kind"] == "daily_generic"
        and prepared["duplicate_payload"].get("source") == "custom"
    ):
        if Task.query.filter(
            Task.student_name == profile.full_name,
            Task.date == target,
            Task.detail == prepared["title"],
            Task.category == prepared["fields"]["category"],
        ).first():
            raise ValueError("当天已有相同自定义任务")
    minutes = planner._integer(
        raw.get("minutes") or form.get("planned_minutes") or 20, "计划分钟", 1, 180
    )
    note = str(raw.get("note") if raw.get("note") is not None else form.get("note") or "").strip()
    if len(note) > 200:
        raise ValueError("任务说明最多200字")
    out.update(
        title=prepared["title"],
        date=target,
        minutes=minutes,
        note=note,
        message="完整补做；原答案、成绩与进度保留，新任务从头开始" if task else "新任务",
        _prepared=prepared,
        _key=key,
        _source=task,
        _repeat_ids=repeat_ids,
        _repeat_reason=repeat_reason,
        _expired_unfinished_overlap_task_ids=[history.id for history in covered_history],
        _request_hash=request_hash,
    )
    out["_fingerprint"] = resources._digest(
        [
            profile.id,
            target,
            prepared,
            minutes,
            note,
            source_hash,
            repeat_ids,
            repeat_reason,
            covered_fingerprints,
        ]
    )
    return out


def public(row):
    return {k: v for k, v in row.items() if not k.startswith("_")}


def preview(rows, actor_id, now=None):
    planner._actor(actor_id)
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError(f"请选择1至{MAX_ROWS}项处理")
    if any(not isinstance(r, dict) or not _KEY.fullmatch(str(r.get("id") or "")) for r in rows):
        raise ValueError("草稿格式或标识无效")
    if len({str(r.get("id")) for r in rows if isinstance(r, dict)}) != len(rows):
        raise ValueError("草稿标识重复")
    checked, excluded, confirmed_lines = {}, set(), set()
    for raw in rows:
        if raw.get("action") not in {"manual", "cancel_entry"}:
            continue
        try:
            row = _draft(raw, actor_id, now)
            excluded.update(e.id for e in row.get("_entries", []))
            if row.get("_line"):
                confirmed_lines.add(row["_line"].id)
            checked[raw["id"]] = row
        except (ValueError, planner.TaskPlannerError) as exc:
            checked[raw["id"]] = {"id": raw["id"], "status": "error", "message": str(exc)}
    reservations, conflict_candidates = {}, {}
    for raw in rows:
        if raw["id"] in checked:
            continue
        try:
            raw = dict(raw)
            raw.pop("manual_series_confirmed", None)
            if raw.get("source_task_id"):
                line = _line_for(raw["source_task_id"])
                raw["manual_series_confirmed"] = bool(line and line.id in confirmed_lines)
            row = _draft(raw, actor_id, now, excluded)
            if row["status"] == "ok":
                index = reservations.setdefault(row["student_id"], HistoryIndex())
                if index.reason(row["_prepared"]):
                    raise AssignmentConflict(
                        "与本批已选内容重叠，请移除重复项",
                        row["_prepared"],
                        code="batch_overlap",
                    )
                index.reserve(row["_prepared"])
            checked[raw["id"]] = row
        except (ValueError, planner.TaskPlannerError) as exc:
            checked[raw["id"]] = {"id": raw["id"], "status": "error", "message": str(exc)}
            if isinstance(exc, AssignmentConflict):
                checked[raw["id"]].update(exc.public())
                conflict_candidates[raw["id"]] = (int(raw["student_id"]), exc.prepared)
    # Check both orders: a repeat candidate may occur before the successful pick
    # occupying the same content. Never offer a confirmation that cannot succeed.
    for row_id, (student_id, prepared) in conflict_candidates.items():
        index = reservations.get(student_id)
        if index and index.reason(prepared):
            checked[row_id].update(
                code="batch_overlap",
                can_repeat=False,
                message="与本批已选内容重叠，请移除重复项",
            )
    result = [checked[r["id"]] for r in rows]
    return result


def _settled_elsewhere(raw, actor_id, now):
    """An unlocked pre-check can observe a concurrent publish of this same row
    half-way (no idempotent task yet, but already in history). Re-read under the
    writer lock: if that request finished the row, report it as done; any other
    error, including batch overlap found by preview, stands unchanged."""
    try:
        begin_assignment_transaction()
        row = _draft(raw, actor_id, now)
        return row if row["status"] == "done" else None
    except (ValueError, planner.TaskPlannerError):
        return None
    finally:
        db.session.rollback()


def commit(rows, expected, actor_id, now=None):
    """Each item has a writer transaction and a fresh preview; successful items survive retry."""
    checked = preview(rows, actor_id, now)
    supplied = expected if isinstance(expected, dict) else {}
    result = []
    ordered = sorted(
        zip(rows, checked, strict=True),
        key=lambda pair: pair[0].get("action") not in {"manual", "cancel_entry"},
    )
    for raw, initial in ordered:
        if initial["status"] == "error":
            result.append(public(_settled_elsewhere(raw, actor_id, now) or initial))
            continue
        try:
            begin_assignment_transaction()
            # Takeovers from this batch are now persisted before dependent makeup.
            row = _draft(raw, actor_id, now)
            if row["status"] == "done":
                db.session.rollback()
                result.append(public(row))
                continue
            if supplied.get(raw["id"]) != row["_fingerprint"]:
                raise ValueError("内容或学生状态已变化，请重新检查后确认")
            if raw["action"] in {"manual", "cancel_entry"}:
                for entry in row["_entries"]:
                    entry.status, entry.last_error = "cancelled", ""
                    entry.version += 1
                    entry.updated_by = actor_id
                    planner._event(
                        entry,
                        "cancel",
                        actor_id,
                        "每日处理台：明确改为人工/取消待发，已发布任务保留",
                    )
                if row.get("_line"):
                    line = row["_line"]
                    line.status, line.updated_by = "cancelled", actor_id
                    line.version += 1
                row["status"] = "published"
            else:
                task = adapters.create(
                    row["_profile"],
                    row["_prepared"],
                    actor_id,
                    row["date"],
                    row["minutes"],
                    row["note"],
                    row["_key"],
                )
                if row["_source"]:
                    write_repeat_audit(
                        [task],
                        actor_id=actor_id,
                        reason="未完成补做（完整原内容）",
                        source_task_id=row["_source"].id,
                        mode="daily_makeup",
                    )
                if row["_repeat_ids"]:
                    write_repeat_audit(
                        [task],
                        actor_id=actor_id,
                        reason=row["_repeat_reason"],
                        source_task_ids_by_student={task.student_name: row["_repeat_ids"]},
                        mode="daily_review",
                    )
                db.session.add(
                    AuditLogEntry(
                        entity_type="task",
                        entity_id=task.id,
                        action="create",
                        field="daily_desk",
                        actor_id=actor_id,
                        metadata_payload={
                            "fingerprint": row["_fingerprint"],
                            "draft_id": raw["id"],
                            "request_hash": row["_request_hash"],
                            "expired_unfinished_overlap_task_ids": row[
                                "_expired_unfinished_overlap_task_ids"
                            ],
                        },
                    )
                )
                row.update(status="published", task_id=task.id)
            db.session.commit()
            result.append(public(row))
        except (ValueError, planner.TaskPlannerError) as exc:
            db.session.rollback()
            error = {"id": raw["id"], "status": "error", "message": str(exc)}
            if isinstance(exc, AssignmentConflict):
                error.update(exc.public())
            result.append(error)
        except Exception:
            db.session.rollback()
            from flask import current_app

            current_app.logger.exception("Daily desk row failed")
            result.append(
                {
                    "id": raw["id"],
                    "status": "error",
                    "message": "本项未完成，请检查后重试；已成功项不会重复",
                }
            )
    return result


def board(student_ids, actor_id, target, now=None):
    planner._actor(actor_id)
    day = planner._date(target, now).isoformat()
    if not isinstance(student_ids, list) or len(student_ids) > 30:
        raise ValueError("每次最多查看30名学生")
    output = []
    for student_id in student_ids:
        try:
            profile = planner._student(student_id)
        except (ValueError, planner.TaskPlannerError) as exc:
            profile = (
                db.session.get(StudentProfile, student_id) if isinstance(student_id, int) else None
            )
            output.append(
                {
                    "id": student_id,
                    "name": profile.full_name if profile else "学生档案异常",
                    "error": str(exc),
                    "today": [],
                    "pending": [],
                    "pending_count": 0,
                    "recent": [],
                    "entries": [],
                    "series": [],
                }
            )
            continue
        tasks = (
            Task.query.options(joinedload(Task.plan_item).joinedload(PlanItem.plan))
            .filter_by(student_name=profile.full_name)
            .order_by(Task.date.desc(), Task.id.desc())
            .all()
        )
        tasks = [t for t in tasks if not t.cancelled_at and t.status != Task.STATUS_CANCELLED]
        from services.task_daily_history import parent_graph

        graph = parent_graph(profile.full_name, tasks)
        ancestors = set()
        for task in tasks:
            ancestors.update(_ancestry(task, graph) - {task.id})
        today, pending, recent = [], [], []
        for task in tasks:
            state, label = workflow(task, profile)
            access = task_date_access(task, now)
            item = {
                "id": task.id,
                "date": task.date,
                "title": task.detail or task.category,
                "category": task.category,
                "status": state,
                "label": label,
                "minutes": task.planned_minutes,
                "progress": {
                    "completion": task.completion_rate,
                    "accuracy": (
                        task.accuracy
                        if state in {"completed", "submitted", "partial", "rejected"}
                        else None
                    ),
                    "seconds": task.actual_seconds or 0,
                    "submitted_at": str(task.submitted_at or ""),
                    "feedback": task.feedback_text or "",
                    "note": task.note or "",
                },
                "can_continue": access.can_write,
                "makeup": task.date
                and task.date < day
                and state not in {"completed", "submitted"}
                and not access.can_write,
                "repeat": adapters.form_from_task(task),
            }
            if task.date == day:
                today.append(item)
            elif task.date and task.date < day:
                if state not in {"completed", "submitted"} and task.id not in ancestors:
                    pending.append(item)
                elif len(recent) < 5 and task.id not in ancestors:
                    recent.append(item)
        entries = (
            TaskPlannerEntry.query.filter(
                TaskPlannerEntry.student_id == profile.id, TaskPlannerEntry.status.in_(PENDING)
            )
            .order_by(TaskPlannerEntry.target_date)
            .all()
        )
        lines = {
            line.id: line
            for line in TaskPlannerSeries.query.filter(
                TaskPlannerSeries.student_id == profile.id, TaskPlannerSeries.status != "cancelled"
            )
        }
        entry_items = []
        for entry in entries:
            link = planner._series_item(entry.id)
            entry_items.append(
                {
                    "id": entry.id,
                    "date": entry.target_date.isoformat(),
                    "title": entry.title,
                    "series_id": link.series_id if link else None,
                    "status": entry.status,
                }
            )
        output.append(
            {
                "id": profile.id,
                "name": profile.full_name,
                "today": today,
                "pending": pending[:30],
                "pending_count": len(pending),
                "recent": recent,
                "entries": entry_items,
                "series": [{"id": line.id, "name": line.name} for line in lines.values()],
            }
        )
    return {"date": day, "students": output}
