"""One assigned Cambridge passage on the admitted desktop. No web links or free mode."""

import re

from flask import g, render_template, request

from models import Task, db
from services import (
    desktop_paper,
    desktop_reading_template,
    practice_feedback,
    practice_materials,
    practice_versions,
)
from services import practice_access as access

PATH = "/reading/<task_id>/<test_id>/<passage>"
TEST = re.compile(r"ielts[1-9][0-9]?_test[1-4]_reading")


def _reading_assignment(task):
    if task.grading_mode == "reading_test":
        return True
    # Earlier teacher mini-program assignments kept the image default. Accept
    # only a published reading link with no competing assignment or photo work.
    return (
        task.grading_mode == "image"
        and task.homework_role == "teacher"
        and bool(task.reading_access_token)
        and not (task.material_id or task.dictation_book_id or task.speaking_book_id)
        and not task.evidence_photos
    )


def _eligible(task, profile):
    if (
        not task
        or not _reading_assignment(task)
        or task.listening_exercise_id
        or not TEST.fullmatch(task.reading_test_id or "")
        or not access.valid_scope(task.reading_passage_number, "reading")
    ):
        return False
    return desktop_paper.eligible(task, profile, task.reading_test_submission)


def _material(test_id, n):
    payload = desktop_paper.readable("reading", test_id)
    if not payload or payload.get("source") != "idictation_reading":
        return {}, frozenset()
    try:
        units = payload["passages"]
        if len(units) < n or any(str(p.get("passage")) != str(i) for i, p in enumerate(units, 1)):
            return {}, frozenset()
        keys = [str(q.get("id") or "") for g in units[n - 1]["groups"] for q in g["questions"]]
        if not keys or not all(keys) or len(set(keys)) != len(keys):
            return {}, frozenset()
    except (LookupError, AttributeError, TypeError):
        return {}, frozenset()
    return payload, frozenset(keys)


def _assignment(task):
    profile = access.account_profile()
    if not _eligible(task, profile):
        return None
    receipt = None
    if task.reading_test_submission or task.status in {"done", "completed", "finished"}:
        receipt = desktop_paper.latest(
            task, profile, "reading", task.reading_test_id, task.reading_passage_number
        )
        if not receipt or not practice_feedback.reviewable(receipt.attempt.submitted_at):
            return None
    test_id, n = task.reading_test_id, task.reading_passage_number
    payload, keys = _material(test_id, n)
    if not payload and not receipt:
        return None
    return desktop_paper.Assignment(task, payload, keys, receipt, "reading", test_id, n)


def summary(task):
    item = _assignment(task)
    if not item:
        return {}
    if not item.payload:
        return item.summary()
    return item.summary(practice_versions.version(item.payload, "reading", item.scope))


def _resolve(task_id, test_id, passage):
    if not getattr(request, "desktop_admitted", False) or not re.fullmatch(
        r"[1-9][0-9]{0,14}", task_id
    ):
        return None
    task = db.session.get(Task, int(task_id))
    if not task or task.reading_test_id != test_id or str(task.reading_passage_number) != passage:
        return None
    return _assignment(task)


def page(task_id, test_id, passage):
    item = _resolve(task_id, test_id, passage)
    if not item or request.query_string:
        return render_template("practice/desktop_closed.html", reason="reading_unavailable"), 403
    if not item.payload:
        return desktop_paper.closed(item)
    test = practice_materials.paper(item.payload, "reading", scope=item.scope)
    if item.receipt and item.receipt.material_version != test["material_version"]:
        return desktop_paper.closed(item)
    return desktop_paper.page(item, desktop_reading_template.template(), test)


def submission(task_id, test_id, passage):
    item = _resolve(task_id, test_id, passage)
    if item and not item.payload:
        g.desktop_material_unavailable = True
    return desktop_paper.submission(item)


def submit(task_id, test_id, passage):
    item = _resolve(task_id, test_id, passage)
    return desktop_paper.submit(item if item and item.payload else None)
