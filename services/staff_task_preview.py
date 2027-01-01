"""Read-only task previews for staff who may review the task. Nothing here writes.

A teacher opening a student's task from /tasks used to land on the student's answering
page with the student's token, which could start timers and attempts in the student's
name. A preview shows the material, its audio and the student's existing record instead.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from urllib.parse import quote

from flask import current_app
from flask_login import current_user

from models import ListeningSegmentResult, Task, User
from practice_tables import normalize_practice_table, normalize_practice_tables
from services.exam_sprint_store import resolve_listening_part_path
from services.practice_access import is_paper, staff_can_manage, staff_can_view
from services.question_type_assignments import TASK_TYPE as QUESTION_TYPE

JIJING = "jijing"
INTENSIVE = "intensive"
QUESTION = "question_type"
_SPRINT_ASSET = re.compile(r"^/practice/sprint/assets/[a-f0-9]{64}\.mp3$")
_SPRINT_IMAGE = re.compile(
    r"^/practice/sprint/assets/[a-f0-9]{64}\.(png|jpg|jpeg|webp|gif)(\?play=[\w.-]+)?$"
)
_PLACEHOLDER = re.compile(r"\$([^$\s]+)\$")  # Same token as static/js/practice_table.js.
_BREAK = re.compile(r"<\s*(br|divider|/p|/div|/li|/tr)\s*/?\s*>", re.I)
_TAG = re.compile(r"<[^>]+>")


def kind(task: Task) -> str | None:
    if task.grading_mode == QUESTION_TYPE:
        return QUESTION
    if not task.listening_exercise_id:
        return None
    resource = (task.listening_resource_type or INTENSIVE).strip() or INTENSIVE
    return resource if resource in (JIJING, INTENSIVE) else None


def view_only(task: Task) -> bool:
    """Restrict only staff on the practice tasks opened from the task workspace."""
    return bool(
        task
        and current_user.role in (User.ROLE_TEACHER, User.ROLE_ASSISTANT, User.ROLE_ADMIN)
        and (kind(task) or is_paper(task))
        and not staff_can_manage(task)
    )


def can_edit(task: Task) -> bool:
    """Keep existing ownership for other tasks and non-staff personal entries."""
    return not view_only(task) and (
        task.created_by == current_user.id
        or current_user.role in (User.ROLE_ADMIN, User.ROLE_ASSISTANT)
    )


def view_only_plan_items(items) -> set[int]:
    """Linked plans must not offer a second grading path for read-only exercises."""
    if not items or current_user.role != User.ROLE_TEACHER:
        return set()
    tasks = Task.query.filter(Task.plan_item_id.in_([item.id for item in items]))
    return {task.plan_item_id for task in tasks if view_only(task)}


def preview_url(task) -> str | None:
    """The staff link for a task button, or None where the button keeps its own target."""
    task_id = task["id"] if isinstance(task, dict) else task.id
    return f"/tasks/{task_id}/preview"


def listening_paper_url(task) -> str | None:
    """The staff link to a task's Cambridge listening paper: the task number only. The page
    reads the section from the task record, and the student's credential is never part of
    it (see practice_access.assigned_task)."""
    exercise_id = (getattr(task, "listening_exercise_id", "") or "").strip()
    kind = (getattr(task, "listening_resource_type", "") or "").strip()
    if not exercise_id or kind != "cambridge_test":
        return None
    return f"/listening/test/{quote(exercise_id, safe='')}?task_id={task.id}"


def reading_paper_url(task) -> str | None:
    """The staff link to a task's Cambridge reading paper, on the same terms."""
    test_id = (getattr(task, "reading_test_id", "") or "").strip()
    if not test_id:
        return None
    return f"/reading/test/{quote(test_id, safe='')}?task_id={task.id}"


def review_url(task) -> str | None:
    """A reviewing staff member's read-only entry to a task, for their copy of a report.

    None unless the current staff session may review the task; never a student credential.
    """
    if not staff_can_view(task):
        return None
    if kind(task):
        return preview_url(task)
    return listening_paper_url(task) or reading_paper_url(task)


def allowed(task: Task) -> bool:
    return staff_can_view(task)


def text(value) -> str:
    """Source HTML fragments become plain text; the template escapes them again."""
    value = _BREAK.sub("\n", str(value or ""))
    return html.unescape(_TAG.sub("", value)).replace("\xa0", " ").strip()


def _static(*parts: str) -> Path:
    return Path(current_app.static_folder, *parts)


def _items(group: dict) -> list[dict]:
    return group.get("questions") or group.get("items") or []


def _answer(item: dict) -> str:
    answers = item.get("answers")
    if isinstance(answers, list) and answers:
        return " / ".join(str(value) for value in answers)
    return str(item.get("answer") or "")


def _fill(value, numbers: dict) -> str:
    """Plain text with each ``$id$`` blank shown as its question number, e.g. ``[21]``."""
    filled = _PLACEHOLDER.sub(lambda match: f" [{numbers.get(match.group(1), '?')}] ", text(value))
    return "\n".join(re.sub(r"[ \t]{2,}", " ", line).strip() for line in filled.split("\n"))


def _option(option) -> tuple[str, str] | None:
    """Both stored shapes: question-type ``{key, text}`` and jijing ``{title, content}``."""
    if not isinstance(option, dict):
        return None
    key = str(option.get("key") or option.get("title") or "").strip()
    label = text(option.get("text") if "text" in option else option.get("content"))
    if key:  # Same as the student page: "A. A. text" is shown once.
        label = re.sub(rf"^\s*{re.escape(key)}\s*[.．、)]\s*", "", label, flags=re.I)
    return (key, label) if key or label else None


def _options(options) -> list[tuple[str, str]]:
    return [row for row in map(_option, options or []) if row]


def _image(url) -> str:
    """The student page's rule: a sprint asset, or a web image other than a bare bucket."""
    url = str(url or "").strip()
    if _SPRINT_IMAGE.match(url):
        return url
    if re.match(r"^https?://", url) and not re.search(r"aliyuncs\.com/?$", url):
        return url
    return ""


def _table(table, numbers: dict) -> dict | None:
    if not isinstance(table, dict):
        return None
    render = table.get("render") or normalize_practice_table(table).get("render") or {}
    rows = [
        [
            dict(
                tag="th" if cell.get("is_header") else "td",
                scope=cell.get("scope") or "",
                rowspan=int(cell.get("rowspan") or 1),
                colspan=int(cell.get("colspan") or 1),
                text=_fill(cell.get("text"), numbers),
            )
            for cell in row
        ]
        for row in render.get("rows") or []
    ]
    if not any(rows):
        return None
    return dict(title=text(table.get("title")), rows=rows)


def groups(unit: dict, submitted: dict) -> list[dict]:
    """Every part of each question group the student page shows, as escaped-later text."""
    rows = []
    for group in unit.get("groups") or []:
        items = _items(group)
        numbers = {str(item.get("id")): item.get("number") for item in items}
        title = text(group.get("title"))
        question_title = text(group.get("question_title"))
        bank = (
            group.get("collect_options") if isinstance(group.get("collect_options"), dict) else {}
        )
        bank_title = text(bank.get("title"))
        rows.append(
            dict(
                kind=text(group.get("type_name")),
                title=title,
                question_title="" if question_title == title else question_title,
                desc=text(group.get("desc")),
                image=_image(group.get("img_url")),
                collect=_fill(group.get("collect"), numbers),
                bank_title="" if bank_title == title else bank_title,
                bank=_options(bank.get("list")),
                table=_table(group.get("table"), numbers),
                questions=[
                    dict(
                        number=item.get("number"),
                        title=text(item.get("title")),
                        options=_options(item.get("options")),
                        answer=_answer(item),
                        given=submitted.get(
                            str(item.get("id")), submitted.get(str(item.get("number")))
                        ),
                        analysis=text(item.get("analysis")),
                    )
                    for item in items
                ],
            )
        )
    return rows


def _json_object(value) -> dict:
    try:
        data = json.loads(value or "{}")
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _jijing(task: Task) -> dict | None:
    path = resolve_listening_part_path(
        current_app.root_path, _static("listening_jijing"), task.listening_exercise_id
    )
    if path is None or not path.exists():
        return None
    part = normalize_practice_tables(json.loads(path.read_text(encoding="utf-8")))
    submission = task.listening_test_submission
    answers = {
        str(k): v for k, v in _json_object(submission.answers_json if submission else None).items()
    }
    local = str((part.get("audio") or {}).get("local_path") or "")
    audio = (
        local
        if _SPRINT_ASSET.match(local)
        else (f"/static/listening_jijing/{local}" if local else "")
    )
    record = None
    if submission:
        record = dict(
            score=f"{submission.correct_count}/{submission.total_count}",
            accuracy=submission.accuracy,
            submitted_at=submission.submitted_at,
            attempts=submission.attempt_count,
        )
    title = " · ".join(
        str(part.get(key) or "") for key in ("test_name", "part_title") if part.get(key)
    )
    units = [dict(title=title, audio=audio, passage="", groups=groups(part, answers))]
    return dict(units=units, record=record)


def _intensive(task: Task) -> dict | None:
    path = _static("listening", f"{Path(task.listening_exercise_id).name}.json")
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    results = ListeningSegmentResult.query.filter_by(task_id=task.id).all()
    done = [row for row in results if row.is_completed]
    segments = [
        dict(
            part=part.get("name") or "",
            text=seg.get("text") or "",
            translation=seg.get("translation") or "",
        )
        for part in payload.get("parts") or []
        for seg in part.get("segments") or []
    ]
    audio = payload.get("audio") or ""
    record = dict(completed=len(done), total=len(segments)) if results else None
    return dict(
        units=[
            dict(
                title=payload.get("title") or "",
                audio=f"/static/listening/{audio}" if audio else "",
                segments=segments,
            )
        ],
        record=record,
        detail_url=f"/tasks/{task.id}/listening",
    )


def _question_type(task: Task) -> dict | None:
    from api.question_type_practice import _authorized_review_snapshot
    from services.question_type_practice import snapshot_from_task

    snapshot = snapshot_from_task(task)
    if not snapshot:
        return None
    payload = _authorized_review_snapshot(snapshot)["payload"]
    units = []
    for unit in payload.get("sections") or payload.get("passages") or []:
        # Same rule as listening/test_practice.html: site paths stay, names live in /static/listening/.
        audio = str(unit.get("audio") or "").strip() if isinstance(unit.get("audio"), str) else ""
        if audio and not (audio.startswith("/") and not audio.startswith("//")):
            audio = "" if ":" in audio or audio.startswith("//") else f"/static/listening/{audio}"
        units.append(
            dict(
                title=text(unit.get("title")),
                audio=audio,
                passage=text(unit.get("content")) if isinstance(unit.get("content"), str) else "",
                groups=groups(unit, {}),
            )
        )
    return dict(units=units, record=None, result_url=f"/tasks/question-types/{task.id}/result")


def build(task: Task) -> dict | None:
    """The page context for a task this staff member may review, or None if unsupported."""
    loaders = {JIJING: _jijing, INTENSIVE: _intensive, QUESTION: _question_type}
    task_kind = kind(task)
    if task_kind is None:
        return None
    context = loaders[task_kind](task)
    if context is None:
        return None
    context.update(kind=task_kind, task=task)
    return context
