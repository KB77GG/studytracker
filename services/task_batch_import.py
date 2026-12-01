"""Batch assignment grid: check every row, then publish real tasks.

Rows come from the staff grid (student/content picked by id) or from a pasted
table (names and keywords resolved here). Each row becomes at most one Task
through the planner's resource adapter, history/overlap checks and
idempotency-key column. Nothing waits for the overnight planner runner: future
dates rely on the existing student date gate. No WeChat message is sent.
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
KIND_LABELS = {"reading_passage": "阅读", "listening_test": "听力",
               "intensive": "精听", "dictation": "词汇", "question_type": "题型"}
_KEY = re.compile(r"^[A-Za-z0-9_-]{16,48}$")
_FULL_DATE = re.compile(r"^(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?$")
_SHORT_DATE = re.compile(r"^(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?$")
_ROW_FIELDS = ("student", "date", "kind", "content", "minutes", "note", "mode")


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


def rows_from_text(text):
    """Pasted table -> grid rows with free-text cells (nothing resolved yet)."""
    return [{"row_no": row["row_no"], **row["cells"]} for row in parse_table(text)]


def parse_kind(value):
    text = _compact(value)
    if text in _KINDS:
        return text, None
    if not text:
        raise ValueError("请选择类型：阅读、听力、精听、词汇或题型")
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
            raise ValueError("请填写日期")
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


def _optional_int(value, label):
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not str(value).strip().isdigit():
        raise ValueError(f"{label}须为正整数")
    return int(str(value).strip())


class _Students:
    def __init__(self):
        self.by_name = {}
        for row in StudentProfile.query.filter_by(is_deleted=False).all():
            self.by_name.setdefault(_compact(row.full_name), []).append(row)

    def find(self, student_id, value):
        if student_id not in (None, ""):
            return planner._student(student_id)
        name = _compact(value)
        if not name:
            raise ValueError("请选择学生")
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


def resolve_content(index, kind, subject, row):
    """Picked catalog id wins; otherwise resolve the typed keywords."""
    items = index.items(kind, subject)
    content_id = matching.clean(row.get("content_id"))
    if content_id:
        found = index.by_id(kind, subject, content_id)
        if not found:
            return {"status": "error", "candidates": [], "message": "所选内容已不存在或与类型不符，请重新选择"}
        result = {"status": "ok", "candidates": [found], "message": ""}
    elif kind == "dictation":
        result = matching.resolve_dictation(items, row.get("content"))
    else:
        result = matching.resolve(items, row.get("content"))
    if kind == "dictation" and result["status"] == "ok":
        start = _optional_int(row.get("word_start"), "起始词序")
        end = _optional_int(row.get("word_end"), "结束词序")
        if start is not None or end is not None:
            selection = result["candidates"][0]["selection"]
            start = selection["word_start"] if start is None else start
            end = selection["word_end"] if end is None else end
            if start > end:
                raise ValueError("起始词序不能大于结束词序")
            result = matching.with_range(result, start, end)
    return result


def _normalize_rows(rows):
    if not isinstance(rows, list):
        raise planner.TaskPlannerError("表格行格式不正确")
    if not rows:
        raise planner.TaskPlannerError("表格里还没有任何行")
    if len(rows) > MAX_ROWS:
        raise planner.TaskPlannerError(f"一次最多{MAX_ROWS}行，请分批布置")
    result, seen = [], set()
    for row in rows:
        if not isinstance(row, dict):
            raise planner.TaskPlannerError("表格行格式不正确")
        row_no = planner._integer(row.get("row_no"), "行号", 1, 10**6)
        if row_no in seen:
            raise planner.TaskPlannerError("行号重复，请刷新页面")
        seen.add(row_no)
        clean = {key: matching.clean(row.get(key)) for key in _ROW_FIELDS}
        clean.update(row_no=row_no, student_id=row.get("student_id"), content_id=row.get("content_id"),
                     word_start=row.get("word_start"), word_end=row.get("word_end"))
        result.append(clean)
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

    def fields(self, row):
        out, errors = {}, []
        for name, parse in (("profile", lambda: self.students.find(row["student_id"], row["student"])),
                            ("target", lambda: planner._date(parse_date(row["date"], None, self.today).isoformat(), self.now)),
                            ("kind", lambda: parse_kind(row["kind"])),
                            ("minutes", lambda: _minutes(row["minutes"])),
                            ("note", lambda: _note(row["note"]))):
            try:
                out[name] = parse()
            except ValueError as exc:
                errors.append(str(exc))
        return out, errors

    def row(self, raw):
        out = {"row_no": raw["row_no"], "status": "error", "messages": [], "candidates": [],
               "student_id": None, "student_name": "", "date": "", "kind": "", "kind_label": "",
               "content_id": None, "title": "", "word_start": None, "word_end": None,
               "mode": raw["mode"], "minutes": raw["minutes"] or str(DEFAULT_MINUTES), "note": raw["note"]}
        fields, out["messages"] = self.fields(raw)
        if "profile" in fields:
            out["student_id"], out["student_name"] = fields["profile"].id, fields["profile"].full_name
        if "target" in fields:
            out["date"] = fields["target"].isoformat()
        if "kind" not in fields:
            return out
        kind, subject = fields["kind"]
        out["kind"], out["kind_label"] = kind, KIND_LABELS[kind]
        try:
            resolved = resolve_content(self.index, kind, subject, raw)
        except ValueError as exc:
            out["messages"].append(str(exc))
            return out
        if resolved["status"] != "ok":
            out["candidates"] = resolved["candidates"]
            out["messages"].append(resolved["message"])
            if resolved["status"] == "choose" and len(out["messages"]) == 1:
                out["status"] = "choose"
            return out
        candidate = resolved["candidates"][0]
        out["content_id"], out["title"] = candidate["id"], candidate["label"]
        if kind == "dictation":
            out["word_start"] = candidate["selection"]["word_start"]
            out["word_end"] = candidate["selection"]["word_end"]
        if not out["messages"]:
            self._check(out, fields, kind, candidate)
        return out

    def _check(self, row, fields, kind, candidate):
        profile, target = fields["profile"], fields["target"]
        try:
            selection = matching.apply_mode(kind, candidate["selection"], row["mode"])
            prepared = resources.prepare_resource(kind, selection)
        except ValueError as exc:
            row["messages"].append(str(exc))
            return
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


def build_preview(rows, request_key, actor_id, now=None):
    """Read-only check of every row; returns public rows plus internals."""
    state = _Preview(request_key, actor_id, now)
    with resources.payload_memo():
        checked = [state.row(raw) for raw in _normalize_rows(rows)]
    summary = {key: sum(1 for row in checked if row["status"] == key)
               for key in ("ok", "choose", "error", "done")}
    summary["total"] = len(checked)
    publishable = [[row["row_no"], row["_spec"]] for row in checked if row["status"] in {"ok", "done"}]
    students = {row["_spec"]["student_id"] for row in checked if row["status"] == "ok"}
    dates = sorted({row["_spec"]["date"] for row in checked if row["status"] == "ok"})
    summary.update(students=len(students), first_date=dates[0] if dates else None,
                   last_date=dates[-1] if dates else None)
    return {"rows": checked, "summary": summary, "preview_hash": _digest(publishable),
            "request_key": request_key}


def public_preview(preview):
    return dict(preview, rows=[_public_row(row) for row in preview["rows"]])


def _publish_row(row, actor_id, now):
    spec, key = row["_spec"], row["_key"]
    result = {"row_no": row["row_no"], "student_name": row["student_name"],
              "date": spec["date"], "title": row["title"]}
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


def commit(rows, request_key, preview_hash, actor_id, now=None):
    """Re-check the rows, refuse if anything changed, then publish row by row."""
    preview = build_preview(rows, request_key, actor_id, now)
    db.session.rollback()
    if preview["preview_hash"] != str(preview_hash or ""):
        raise PreviewChanged(public_preview(preview))
    results = []
    for row in preview["rows"]:
        if row["status"] == "ok":
            results.append(_publish_row(row, actor_id, now))
        elif row["status"] == "done":
            results.append({"row_no": row["row_no"], "student_name": row["student_name"],
                            "date": row["date"], "title": row["title"],
                            "status": "done", "message": "本批次已布置过这一行"})
    summary = {key: sum(1 for row in results if row["status"] == key)
               for key in ("published", "failed", "done")}
    summary["skipped"] = sum(1 for row in preview["rows"] if row["status"] in {"error", "choose"})
    return {"results": results, "summary": summary}
