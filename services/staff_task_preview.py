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

from flask import current_app

from models import ListeningSegmentResult, Task
from services.exam_sprint_store import resolve_listening_part_path
from services.practice_access import staff_can_review
from services.question_type_assignments import TASK_TYPE as QUESTION_TYPE

JIJING = "jijing"
INTENSIVE = "intensive"
QUESTION = "question_type"
_SPRINT_ASSET = re.compile(r"^/practice/sprint/assets/[a-f0-9]{64}\.mp3$")
_PLACEHOLDER = re.compile(r"\$(\d+)\$")
_BREAK = re.compile(r"<\s*(br|divider|/p|/div|/li|/tr)\s*/?\s*>", re.I)
_TAG = re.compile(r"<[^>]+>")


def kind(task: Task) -> str | None:
    if task.grading_mode == QUESTION_TYPE:
        return QUESTION
    if not task.listening_exercise_id:
        return None
    resource = (task.listening_resource_type or INTENSIVE).strip() or INTENSIVE
    return resource if resource in (JIJING, INTENSIVE) else None


def preview_url(task) -> str | None:
    """The staff link for a task button, or None where the button keeps its own target."""
    task_id = task["id"] if isinstance(task, dict) else task.id
    return f"/tasks/{task_id}/preview"


def allowed(task: Task) -> bool:
    return staff_can_review(task)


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


def _groups(unit: dict, submitted: dict) -> list[dict]:
    rows = []
    for group in unit.get("groups") or []:
        items = _items(group)
        numbers = {str(item.get("id")): item.get("number") for item in items}
        collect = _PLACEHOLDER.sub(
            lambda match, numbers=numbers: f"[{numbers.get(match.group(1), '?')}]",
            text(group.get("collect")),
        )
        rows.append(
            dict(
                title=text(group.get("title")),
                desc=text(group.get("desc")),
                collect=collect,
                questions=[
                    dict(
                        number=item.get("number"),
                        title=text(item.get("title")),
                        options=[
                            (str(option.get("key") or ""), text(option.get("text")))
                            for option in item.get("options") or []
                            if isinstance(option, dict)
                        ],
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
    part = json.loads(path.read_text(encoding="utf-8"))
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
    units = [dict(title=title, audio=audio, passage="", groups=_groups(part, answers))]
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
                groups=_groups(unit, {}),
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
