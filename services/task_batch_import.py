"""Paste-a-table batch assignment: check every row, then publish real tasks.

Each table row becomes at most one Task through the planner's resource
adapter, history/overlap checks and idempotency-key column. Nothing waits for
the overnight planner runner: future dates rely on the existing student date
gate (visible as not-yet-open until that day). No WeChat message is sent.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import date, timedelta

from flask import current_app

from models import StudentProfile, Task, db
from models_task_planner import TaskPlannerEntry
from services import task_batch_matching as matching
from services import task_planner as planner
from services import task_planner_resources as resources
from services.task_assignment_duplicates import (
    begin_assignment_transaction,
    validate_publish_conflicts,
)
from services.task_date_gate import beijing_now

MAX_ROWS = 200
DEFAULT_MINUTES = 20
COLUMNS = ("student", "date", "kind", "content", "minutes", "note", "mode")
_HEADERS = {
    "student": ("学生", "姓名", "学生姓名", "名字"),
    "date": ("日期", "布置日期", "任务日期", "时间"),
    "kind": ("类型", "任务类型", "练习类型", "科目"),
    "content": ("内容", "练习内容", "任务内容", "题目"),
    "minutes": ("分钟", "预计分钟", "时长", "用时", "预计用时"),
    "note": ("备注", "说明", "给学生的说明"),
    "mode": ("方式", "训练方式", "模式"),
}
_KINDS = {
    "reading_passage": ("阅读", "阅读整篇", "整篇阅读", "阅读篇章", "篇章", "reading"),
    "listening_test": ("听力", "听力整套", "整套听力", "听力section", "听力part", "listening"),
    "intensive": ("精听",),
    "dictation": ("词汇", "单词", "背词", "背单词", "词书", "听写", "vocab", "vocabulary"),
    "question_type": ("题型", "题型专项", "专项"),
}
_SUBJECT_KINDS = {
    "reading": ("阅读题型", "阅读专项", "阅读题型专项"),
    "listening": ("听力题型", "听力专项", "听力题型专项"),
}
KIND_LABELS = {"reading_passage": "阅读整篇", "listening_test": "听力整套/Section",
               "intensive": "精听", "dictation": "词汇", "question_type": "题型专项"}
_KEY = re.compile(r"^[A-Za-z0-9_-]{16,48}$")
_FULL_DATE = re.compile(r"^(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?$")
_SHORT_DATE = re.compile(r"^(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?$")


class PreviewChanged(planner.TaskPlannerError):
    def __init__(self, preview):
        super().__init__("表格内容或题库状态在检查后有变化，请看最新检查结果后再布置",
                         code="preview_changed", status=409)
        self.preview = preview


def _compact(value):
    return re.sub(r"\s+", "", matching.clean(value)).casefold()


def _split(line):
    if "\t" in line:
        return line.split("\t")
    if "|" in line or "｜" in line:
        return re.split(r"[|｜]", line)
    return next(csv.reader([line]))


def _header_map(cells):
    lookup = {_compact(alias): column for column, names in _HEADERS.items() for alias in names}
    mapping = {index: lookup.get(_compact(cell)) for index, cell in enumerate(cells)}
    found = set(mapping.values())
    return mapping if {"student", "content"} <= found else None


def parse_table(text):
    """Return rows of {row_no, cells}; row_no is the pasted line number."""
    lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    rows, mapping = [], None
    for line_no, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        cells = [cell.strip() for cell in _split(line)]
        if not any(cells):
            continue
        if mapping is None and not rows:
            mapping = _header_map(cells)
            if mapping is not None:
                continue
        column_map = mapping or dict(enumerate(COLUMNS))
        values = dict.fromkeys(COLUMNS, "")
        for index, cell in enumerate(cells):
            column = column_map.get(index)
            if column:
                values[column] = cell
        rows.append({"row_no": line_no, "cells": values})
    if len(rows) > MAX_ROWS:
        raise planner.TaskPlannerError(f"一次最多{MAX_ROWS}行，请分批粘贴")
    return rows


def parse_kind(value):
    text = _compact(value)
    if not text:
        raise ValueError("请填写类型：阅读、听力、精听、词汇或题型")
    for subject, names in _SUBJECT_KINDS.items():
        if text in names:
            return "question_type", subject
    for kind, names in _KINDS.items():
        if text in names:
            return kind, None
    raise ValueError(f"类型「{matching.clean(value)}」无法识别，可填：阅读、听力、精听、词汇、题型")


def parse_date(value, default, today):
    text = _compact(value)
    if not text:
        if default is None:
            raise ValueError("请填写日期，或在页面上方设置默认日期")
        return default
    relative = {"今天": 0, "今日": 0, "明天": 1, "明日": 1, "后天": 2}
    if text in relative:
        return today + timedelta(days=relative[text])
    try:
        if found := _FULL_DATE.match(text):
            return date(*(int(part) for part in found.groups()))
        if found := _SHORT_DATE.match(text):
            result = date(today.year, int(found.group(1)), int(found.group(2)))
            return result if result >= today else date(today.year + 1, result.month, result.day)
    except ValueError:
        pass
    raise ValueError(f"日期「{matching.clean(value)}」无法识别，请写成 2026-12-03 或 12/3")


def _minutes(value):
    text = matching.clean(value)
    if not text:
        return DEFAULT_MINUTES
    if not text.isdigit() or not 1 <= int(text) <= 180:
        raise ValueError("分钟须为1到180之间的整数")
    return int(text)


def _note(value):
    text = matching.clean(value)
    if len(text) > 200:
        raise ValueError("备注不能超过200字")
    return text


class _Students:
    def __init__(self):
        self.by_name = {}
        for row in StudentProfile.query.filter_by(is_deleted=False).all():
            self.by_name.setdefault(_compact(row.full_name), []).append(row)

    def find(self, value):
        name = _compact(value)
        if not name:
            raise ValueError("请填写学生姓名")
        rows = self.by_name.get(name)
        if not rows:
            similar = [items[0].full_name for key, items in self.by_name.items()
                       if name in key or key in name][:3]
            hint = f"，是否是：{'、'.join(similar)}" if similar else ""
            raise ValueError(f"找不到学生「{matching.clean(value)}」{hint}")
        return planner._student(rows[0].id)


def conflict_reason(profile, prepared, target, tasks, batch_prior=()):
    """Same overlap policy as planner confirm/publish, plus earlier batch rows."""
    payload = dict(prepared["duplicate_payload"], due_date=target.isoformat())
    result = validate_publish_conflicts([profile.full_name], payload, tasks=tasks)
    if not result["can_publish"]:
        matches = (result.get("students") or [{}])[0].get("matches") or []
        if matches:
            first = matches[0]
            return f"该学生 {first.get('assigned_date')} 已布置过这项内容（{first.get('status_label')}）"
        return "该学生已布置过这项内容"
    for task in tasks:
        if resources.overlaps_task(prepared, task):
            return f"与该学生 {task.date} 的任务「{task.detail}」内容重叠"
    for entry in TaskPlannerEntry.query.filter(
        TaskPlannerEntry.student_id == profile.id,
        TaskPlannerEntry.status.in_(["ready", "blocked", "failed"]),
    ).all():
        if resources.resource_overlap(prepared, json.loads(entry.prepared_json)):
            return (f"自动推送里已排了相同内容（{entry.target_date.isoformat()}，安排#{entry.id}），"
                    "请先在任务安排页取消那条，或删掉本行")
    for row_no, student_id, other in batch_prior:
        if student_id == profile.id and resources.resource_overlap(prepared, other):
            return f"与第{row_no}行内容重复"
    return ""


def _digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def _resolve_content(index, kind, subject, cells, choice):
    items = index.items(kind, subject)
    if kind == "dictation":
        result = matching.resolve_dictation(items, cells["content"])
    else:
        result = matching.resolve(items, cells["content"])
    if result["status"] == "choose" and isinstance(choice, dict):
        if matching.clean(choice.get("content")) == matching.clean(cells["content"]):
            picked = [row for row in result["candidates"] if row["id"] == str(choice.get("id"))]
            if picked:
                return {"status": "ok", "candidates": picked, "message": "", "chosen": True}
    return result


class _Preview:
    def __init__(self, request_key, actor_id, now):
        if not _KEY.match(str(request_key or "")):
            raise planner.TaskPlannerError("批次标识无效，请刷新页面")
        planner._actor(actor_id)
        self.key, self.now = request_key, now
        self.today = beijing_now(now).date()
        self.students, self.index = _Students(), matching.CatalogIndex()
        self.tasks, self.prior = {}, []

    def student_tasks(self, profile):
        if profile.id not in self.tasks:
            self.tasks[profile.id] = Task.query.filter_by(student_name=profile.full_name).all()
        return self.tasks[profile.id]

    def fields(self, cells, default):
        out, errors = {}, []
        for name, parse in (("profile", lambda: self.students.find(cells["student"])),
                            ("target", lambda: planner._date(parse_date(cells["date"], default, self.today).isoformat(), self.now)),
                            ("kind", lambda: parse_kind(cells["kind"])),
                            ("minutes", lambda: _minutes(cells["minutes"])),
                            ("note", lambda: _note(cells["note"]))):
            try:
                out[name] = parse()
            except ValueError as exc:
                errors.append(str(exc))
        return out, errors

    def row(self, parsed, default, choice):
        cells = parsed["cells"]
        row = {"row_no": parsed["row_no"], "cells": cells, "status": "error", "messages": [],
               "candidates": [], "title": "", "kind_label": "", "student_name": "", "date": ""}
        fields, row["messages"] = self.fields(cells, default)
        if "profile" in fields:
            row["student_name"] = fields["profile"].full_name
        if "target" in fields:
            row["date"] = fields["target"].isoformat()
        if "kind" not in fields:
            return row
        kind, subject = fields["kind"]
        row["kind_label"] = KIND_LABELS[kind]
        try:
            resolved = _resolve_content(self.index, kind, subject, cells, choice)
        except ValueError as exc:
            row["messages"].append(str(exc))
            return row
        if resolved["status"] != "ok":
            row["candidates"] = resolved["candidates"]
            row["messages"].append(resolved["message"])
            if resolved["status"] == "choose" and len(row["messages"]) == 1:
                row["status"] = "choose"
            return row
        if row["messages"]:
            row["title"] = resolved["candidates"][0]["label"]
            return row
        row["chosen_id"] = resolved["candidates"][0]["id"] if resolved.get("chosen") else None
        self._check(row, fields, kind, resolved["candidates"][0])
        return row

    def _check(self, row, fields, kind, candidate):
        profile, target = fields["profile"], fields["target"]
        try:
            selection = matching.apply_mode(kind, candidate["selection"], row["cells"]["mode"])
            prepared = resources.prepare_resource(kind, selection)
        except ValueError as exc:
            row["title"] = candidate["label"]
            row["messages"].append(str(exc))
            return
        # Staff verify against the full catalog name; question-type task titles
        # alone ("阅读 · 判断题 · 1组") do not say which Test/Passage matched.
        row["title"] = candidate["label"]
        spec = {"student_id": profile.id, "date": target.isoformat(), "kind": kind,
                "selection": prepared["selection"], "minutes": fields["minutes"], "note": fields["note"]}
        row["_spec"] = spec
        row["_key"] = f"batch:{self.key}:{row['row_no']}:{_digest(spec)[:12]}"
        if Task.query.filter_by(assignment_idempotency_key=row["_key"]).first():
            row["status"] = "done"
            row["messages"] = ["本批次已布置过这一行"]
            return
        reason = conflict_reason(profile, prepared, target, self.student_tasks(profile), self.prior)
        if reason:
            row["messages"].append(reason)
            return
        self.prior.append((row["row_no"], profile.id, prepared))
        row["status"] = "ok"


def _public_row(row):
    return {key: value for key, value in row.items() if not key.startswith("_")}


def build_preview(text, default_date, choices, request_key, actor_id, now=None):
    """Read-only check of the whole table; returns public rows plus internals."""
    state = _Preview(request_key, actor_id, now)
    default = None
    if default_date:
        default = parse_date(default_date, None, state.today)
    choices = choices if isinstance(choices, dict) else {}
    rows = [state.row(parsed, default, choices.get(str(parsed["row_no"])))
            for parsed in parse_table(text)]
    if not rows:
        raise planner.TaskPlannerError("没有读到任何表格行，请粘贴后再检查")
    summary = {key: sum(1 for row in rows if row["status"] == key)
               for key in ("ok", "choose", "error", "done")}
    summary["total"] = len(rows)
    publishable = [[row["row_no"], row["_spec"]] for row in rows if row["status"] in {"ok", "done"}]
    students = {row["_spec"]["student_id"] for row in rows if row["status"] == "ok"}
    dates = sorted({row["_spec"]["date"] for row in rows if row["status"] == "ok"})
    summary.update(students=len(students), first_date=dates[0] if dates else None,
                   last_date=dates[-1] if dates else None)
    return {"rows": rows, "summary": summary, "preview_hash": _digest(publishable),
            "request_key": request_key}


def public_preview(preview):
    return dict(preview, rows=[_public_row(row) for row in preview["rows"]])


def _publish_row(row, actor_id, now):
    spec, key = row["_spec"], row["_key"]
    result = {"row_no": row["row_no"], "student_name": row["student_name"],
              "date": spec["date"], "title": row["title"], "cells": row["cells"]}
    begin_assignment_transaction()
    try:
        existing = Task.query.filter_by(assignment_idempotency_key=key).first()
        if existing:
            db.session.commit()
            return dict(result, status="done", task_id=existing.id, message="本批次已布置过这一行")
        profile = planner._student(spec["student_id"])
        target = planner._date(spec["date"], now)
        prepared = resources.prepare_resource(spec["kind"], spec["selection"])
        tasks = Task.query.filter_by(student_name=profile.full_name).all()
        reason = conflict_reason(profile, prepared, target, tasks)
        if reason:
            db.session.rollback()
            return dict(result, status="failed", message=reason)
        task = resources.create_resource_task(
            profile, prepared, creator_id=actor_id, due_date=spec["date"],
            planned_minutes=spec["minutes"], note=spec["note"], idempotency_key=key,
        )
        db.session.commit()
        return dict(result, status="published", task_id=task.id, message="已布置")
    except ValueError as exc:
        db.session.rollback()
        return dict(result, status="failed", message=str(exc))
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Batch assignment failed for row %s", row["row_no"])
        return dict(result, status="failed", message="系统错误，本行未布置；可以稍后重试")


def commit(text, default_date, choices, request_key, preview_hash, actor_id, now=None):
    """Re-check the table, refuse if it changed, then publish row by row."""
    preview = build_preview(text, default_date, choices, request_key, actor_id, now)
    db.session.rollback()
    if preview["preview_hash"] != str(preview_hash or ""):
        raise PreviewChanged(public_preview(preview))
    results = []
    for row in preview["rows"]:
        if row["status"] == "ok":
            results.append(_publish_row(row, actor_id, now))
        elif row["status"] == "done":
            results.append({"row_no": row["row_no"], "student_name": row["student_name"],
                            "date": row["date"], "title": row["title"], "cells": row["cells"],
                            "status": "done", "message": "本批次已布置过这一行"})
    summary = {key: sum(1 for row in results if row["status"] == key)
               for key in ("published", "failed", "done")}
    summary["skipped"] = sum(1 for row in preview["rows"] if row["status"] in {"error", "choose"})
    return {"results": results, "summary": summary}
