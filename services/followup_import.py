"""Import the online follow-up sheet (exported .xlsx or pasted rows) into the board.

Read the newest daily sheet: student rows (rule, notes, goal, exam, weak points,
interests), the numbered routine checklist under them and the useful links.
Names only match existing student profiles; nothing is written until a preview
with the same content hash is confirmed.
"""

from __future__ import annotations

import base64
import binascii
import csv
import hashlib
import io
import json
import re
from datetime import date

from models import StudentProfile, db, utcnow_naive
from models_followup import FollowupDay, FollowupLog, FollowupRoutine, FollowupStudent
from services import task_planner as planner
from services.followup_board import EDIT_BACK, FollowupError, _today, begin_write

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 400
COLUMNS = {
    "name": ("学生",),
    "rule_text": ("今日任务",),
    "day_note": ("特殊备注",),
    "long_note": ("备注",),
    "goal": ("学生目标",),
    "exam_note": ("考试大概日期", "考试日期"),
    "weak_points": ("薄弱项及重点练习", "薄弱项"),
    "interests": ("兴趣",),
}
PROFILE_KEYS = ("rule_text", "long_note", "goal", "exam_note", "weak_points", "interests")
_NUMBERED = re.compile(r"^\s*(\d{1,2})\s*[.、．]\s*(.+)$", re.S)


def _compact(value):
    return re.sub(r"\s+", "", str(value or "")).casefold()


def _cell(value):
    text = "" if value is None else str(value).strip()
    return "" if text.startswith("=") else text  # formulas (e.g. WPS cell images) carry no text


def _xlsx_rows(raw):
    from openpyxl import load_workbook

    try:
        book = load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
    except Exception as exc:  # openpyxl raises many types for bad files
        raise FollowupError("无法读取这个 Excel 文件，请重新导出 .xlsx 或直接粘贴表格内容") from exc
    for sheet in book.worksheets:
        rows = [
            [_cell(v) for v in row] for row in sheet.iter_rows(values_only=True, max_row=MAX_ROWS)
        ]
        if _header_index(rows) is not None:
            return sheet.title.strip(), rows
    raise FollowupError("没找到带「学生」「今日任务」表头的工作表")


def read_source(data):
    if not isinstance(data, dict):
        raise FollowupError("请求格式无效")
    if data.get("file_b64"):
        try:
            raw = base64.b64decode(str(data["file_b64"]), validate=True)
        except (binascii.Error, ValueError):
            raise FollowupError("文件内容无效，请重新选择") from None
        if len(raw) > MAX_FILE_BYTES:
            raise FollowupError("文件超过5MB，请只导出当天的工作表")
        return _xlsx_rows(raw)
    text = str(data.get("text") or "")
    if not text.strip():
        raise FollowupError("请上传导出的 .xlsx，或把表格全选复制后粘贴进来")
    rows = [[_cell(v) for v in row] for row in csv.reader(io.StringIO(text), delimiter="\t")][
        :MAX_ROWS
    ]
    return "", rows


def _header_index(rows):
    for index, row in enumerate(rows[:10]):
        cells = {_compact(c) for c in row}
        if "学生" in cells and "今日任务" in cells:
            return index
    return None


def _columns(header):
    lookup = {_compact(alias): key for key, aliases in COLUMNS.items() for alias in aliases}
    return {lookup[_compact(c)]: i for i, c in enumerate(header) if _compact(c) in lookup}


def routine_time(text):
    found = re.search(r"(\d{1,2})\s*[:：]\s*(\d{2})", text)
    if found:
        return f"{int(found.group(1)):02d}:{found.group(2)}"
    found = re.search(r"(\d{1,2})\s*点(半)?", text)
    if found and int(found.group(1)) <= 23:
        return f"{int(found.group(1)):02d}:{'30' if found.group(2) else '00'}"
    return ""


def routine_weekdays(text):
    if "每天" in text or "平常" in text or "平时" in text:
        return []
    if re.search(r"周五(到|至|-|—)周末", text):
        return [4, 5, 6]
    if "周末" in text:
        return [5, 6]
    return []


def _sheet_day(title):
    found = re.search(r"(\d{4})\D(\d{1,2})\D(\d{1,2})", title or "")
    try:
        return date(*(int(x) for x in found.groups())) if found else None
    except ValueError:
        return None


def parse(rows):
    header_at = _header_index(rows)
    if header_at is None:
        raise FollowupError("没找到「学生」「今日任务」表头，请确认粘贴或导出的是跟进表")
    cols = _columns(rows[header_at])

    def get(row, key):
        return row[cols[key]].strip() if key in cols and cols[key] < len(row) else ""

    students, routines, links, ignored = [], [], [], []
    for offset, row in enumerate(rows[header_at + 1 :], start=header_at + 2):
        name, rule = get(row, "name"), get(row, "rule_text")
        if not name and not rule:
            continue
        if name and re.match(r"https?://", rule):
            links.append({"row": offset, "title": name, "url": rule})
        elif name:
            students.append(
                {
                    "row": offset,
                    "name": name,
                    **{k: get(row, k) for k in PROFILE_KEYS},
                    "day_note": get(row, "day_note"),
                }
            )
        elif numbered := _NUMBERED.match(rule):
            text = numbered.group(2).strip()
            time_label, weekdays = routine_time(text), routine_weekdays(text)
            daily = bool(time_label or weekdays or "每天" in text)
            routines.append(
                {
                    "row": offset,
                    "title": text,
                    "time_label": time_label,
                    "weekdays": weekdays,
                    "kind": "task" if daily else "guide",
                }
            )
        else:
            ignored.append({"row": offset, "text": (name or rule)[:60]})
    return students, routines, links, ignored


def _profiles():
    found = {}
    for profile in StudentProfile.query.filter_by(is_deleted=False).all():
        found.setdefault(_compact(profile.full_name), []).append(profile)
    return found


def _digest(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def preview(data, actor_id, now=None):
    planner._actor(actor_id)
    title, rows = read_source(data)
    students, routines, links, ignored = parse(rows)
    overwrite = bool(data.get("overwrite", True))
    sheet_day = _sheet_day(title) or _today(now)
    today = _today(now)
    notes_allowed = today.toordinal() - EDIT_BACK <= sheet_day.toordinal() <= today.toordinal()
    profiles = _profiles()
    roster = {row.student_id: row for row in FollowupStudent.query.all()}
    day_notes = {r.student_id: r.note for r in FollowupDay.query.filter_by(day=sheet_day)}
    seen = set()
    for item in students:
        matches = profiles.get(_compact(item["name"]), [])
        item["student_id"] = matches[0].id if len(matches) == 1 else None
        if not matches:
            item["status"], item["message"] = (
                "unmatched",
                "系统里没有这个学生档案，先在学生管理中建档或核对姓名",
            )
            continue
        if len(matches) > 1:
            item["status"], item["message"] = "ambiguous", "有同名学生档案，请先在学生管理中区分"
            continue
        if item["student_id"] in seen:
            item["status"], item["message"] = "duplicate", "表格里重复出现，只导入第一行"
            continue
        seen.add(item["student_id"])
        current = roster.get(item["student_id"])
        if current is None or not current.active:
            item["status"], item["changes"] = "new", [k for k in PROFILE_KEYS if item[k]]
        else:
            item["changes"] = [
                k
                for k in PROFILE_KEYS
                if item[k] != (getattr(current, k) or "") and (overwrite or not getattr(current, k))
            ]
            item["status"] = "update" if item["changes"] else "unchanged"
        item["note_import"] = bool(item["day_note"]) and notes_allowed
        # What the system holds now: part of the hash, so a colleague's edit after
        # preview makes the old preview unusable instead of being overwritten.
        item["current"] = (
            dict({k: getattr(current, k) or "" for k in PROFILE_KEYS}, active=current.active)
            if current
            else None
        )
        item["current_note"] = day_notes.get(item["student_id"], "")
    active_routines = FollowupRoutine.query.filter_by(active=True).order_by(FollowupRoutine.id)
    existing = {(_compact(r.title), r.kind) for r in active_routines}
    for item in routines:
        item["status"] = "exists" if (_compact(item["title"]), item["kind"]) in existing else "new"
    for item in links:
        item["status"] = "exists" if (_compact(item["title"]), "link") in existing else "new"
    plan = {
        "sheet": title,
        "sheet_day": sheet_day.isoformat(),
        "overwrite": overwrite,
        "notes_allowed": notes_allowed,
        "students": students,
        "current_routines": [
            [r.id, r.kind, r.title, r.url, r.time_label, r.weekdays] for r in active_routines
        ],
        "routines": routines,
        "links": links,
    }
    summary = {
        "students": len(students),
        "matched": sum(s["status"] in {"new", "update", "unchanged"} for s in students),
        "new": sum(s["status"] == "new" for s in students),
        "update": sum(s["status"] == "update" for s in students),
        "problems": sum(s["status"] in {"unmatched", "ambiguous", "duplicate"} for s in students),
        "routines_new": sum(r["status"] == "new" for r in routines),
        "links_new": sum(r["status"] == "new" for r in links),
        "ignored": len(ignored),
    }
    return dict(plan, ignored=ignored, summary=summary, preview_hash=_digest(plan))


def _selection(value, importable):
    """None = everyone importable; otherwise only the ticked students (trial subset)."""
    if value is None:
        return None
    if not isinstance(value, list):
        raise FollowupError("勾选的学生格式无效")
    chosen = {planner._integer(item, "学生") for item in value}
    if not chosen <= importable:
        raise FollowupError("勾选的学生不在本次可导入名单中，请重新预览")
    return chosen


def commit(data, expected_hash, actor_id, now=None):
    begin_write()
    result = preview(data, actor_id, now)
    if result["preview_hash"] != str(expected_hash or ""):
        raise FollowupError(
            "表格内容或系统名单在预览后有变化，请重新预览", status=409, code="preview_changed"
        )
    stamp, overwrite = utcnow_naive(), result["overwrite"]
    sheet_day = date.fromisoformat(result["sheet_day"])
    importable = {
        s["student_id"] for s in result["students"] if s["status"] in {"new", "update", "unchanged"}
    }
    only = _selection(data.get("only"), importable)
    roster = {row.student_id: row for row in FollowupStudent.query.all()}
    applied = {"students": 0, "notes": 0, "routines": 0, "links": 0}
    for position, item in enumerate(result["students"], start=1):
        if item["student_id"] not in importable or (
            only is not None and item["student_id"] not in only
        ):
            continue
        row = roster.get(item["student_id"])
        if row is None:
            row = FollowupStudent(student_id=item["student_id"])
            db.session.add(row)
        row.active, row.position = True, position
        for key in PROFILE_KEYS:
            old = getattr(row, key) or ""
            if item[key] != old and (overwrite or not old):
                setattr(row, key, item[key])
                db.session.add(
                    FollowupLog(
                        student_id=item["student_id"],
                        field=key,
                        old_value=old,
                        new_value=item[key],
                        actor_id=actor_id,
                    )
                )
        row.updated_by, row.updated_at = actor_id, stamp
        applied["students"] += 1
        if item.get("note_import"):
            record = FollowupDay.query.filter_by(
                student_id=item["student_id"], day=sheet_day
            ).first()
            if record is None:
                record = FollowupDay(student_id=item["student_id"], day=sheet_day, note="")
                db.session.add(record)
            if item["day_note"] != record.note and (overwrite or not record.note):
                db.session.add(
                    FollowupLog(
                        student_id=item["student_id"],
                        day=sheet_day,
                        field="note",
                        old_value=record.note,
                        new_value=item["day_note"],
                        actor_id=actor_id,
                    )
                )
                record.note, record.note_by, record.note_at = item["day_note"], actor_id, stamp
                applied["notes"] += 1
    keep = set()
    for items in (result["routines"], [dict(link, kind="link") for link in result["links"]]):
        for position, item in enumerate(items, start=1):
            kind = item["kind"]
            keep.add((_compact(item["title"]), kind))
            if item["status"] == "exists":
                continue
            db.session.add(
                FollowupRoutine(
                    kind=kind,
                    title=item["title"],
                    url=item.get("url", ""),
                    time_label=item.get("time_label", ""),
                    weekdays=",".join(str(d) for d in item.get("weekdays", [])),
                    position=position,
                    updated_by=actor_id,
                    updated_at=stamp,
                )
            )
            applied["links" if kind == "link" else "routines"] += 1
    if overwrite and (result["routines"] or result["links"]):
        for routine in FollowupRoutine.query.filter_by(active=True).all():
            if (_compact(routine.title), routine.kind) not in keep:
                routine.active, routine.updated_by, routine.updated_at = False, actor_id, stamp
    db.session.commit()
    return {"applied": applied, "summary": result["summary"]}
