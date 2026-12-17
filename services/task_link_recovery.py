"""A student who reopens an old jijing task link is told so before answering anything.

Signed in as the task's owner, the account may open the task page, but the page would
still read back and submit with the stale token and only fail after the student had
answered. Instead the owner sees a recovery page whose button carries the task's current
link, offered only after the material, dates and writable state are checked again.
Stale tokens stay refused by the read-back and submit APIs.
"""

from __future__ import annotations

import secrets

from flask import render_template, request, url_for

from models import Task, db
from services import practice_access as access
from services.task_date_gate import task_date_access

ENDPOINT = "listening_jijing_part"
MY_TASKS = "/student/today"


def _current(task: Task, token: str) -> bool:
    expected = task.listening_access_token or ""
    return bool(expected) and secrets.compare_digest(expected.encode(), token.encode())


def _offer(task: Task, part_id: str) -> tuple[str, str | None]:
    """The message and, where the task may still be opened, its current link."""
    if (task.listening_resource_type or "") != "jijing" or task.listening_exercise_id != part_id:
        return "这份作业的内容已经调整，请从我的任务重新打开。", None
    if not task.listening_access_token:
        return "这份作业暂时无法打开，请从我的任务重新打开。", None
    state = task_date_access(task).state
    if state in ("future", "expired"):
        return "这份作业当前不在可做时间内，请从我的任务查看。", None
    link = url_for(ENDPOINT, part_id=part_id, task_id=task.id, token=task.listening_access_token)
    if state == "completed":
        return "这份作业已经提交，可以打开查看你的提交和复盘。", link
    return "作业本身仍然有效，请从下面的按钮重新打开后再作答。", link


def stale_link_page(profile):
    """Render the recovery page for the owner of a task opened with an old token, else None."""
    if request.endpoint != ENDPOINT or request.method not in ("GET", "HEAD") or not profile:
        return None
    token = request.args.get("token") or ""
    task_id = request.args.get("task_id", type=int)
    if not token or not task_id:
        return None
    task = db.session.get(Task, task_id)
    if task is None or not access.owns(task, profile) or _current(task, token):
        return None
    message, link = _offer(task, (request.view_args or {}).get("part_id", ""))
    page = render_template(
        "practice/link_expired.html",
        message=message,
        current_link=link,
        completed=task_date_access(task).state == "completed",
        my_tasks=MY_TASKS,
    )
    return page, 200, {"Cache-Control": "private, no-store", "Referrer-Policy": "same-origin"}
