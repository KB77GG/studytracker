"""Desktop access to one assigned Cambridge section, including its versioned audio."""

import re
from dataclasses import dataclass

from flask import g, render_template, request

from models import Task, db
from services import (
    desktop_listening as listening,
)
from services import (
    desktop_listening_audio,
    desktop_listening_images,
    desktop_listening_template,
    desktop_paper,
    practice_feedback,
    practice_materials,
    practice_versions,
)
from services import practice_access as access
from services.ielts_exam_payload import build_simulation_payload

PATH = "/listening/<task_id>/<test_id>/<section>"


@dataclass(frozen=True)
class _Assignment(desktop_paper.Assignment):
    version: str | None
    audio_stamp: tuple | None
    figure: desktop_listening_images.Figure | None


def _keys(payload, n):
    units = payload.get("sections")
    if not isinstance(units, list) or not n <= len(units) <= 4:
        return None
    seen = set()
    for i, unit in enumerate(units, 1):
        if (
            not isinstance(unit, dict)
            or type(unit.get("section")) is not int
            or unit["section"] != i
        ):
            return None
        for group in unit.get("groups") or []:
            for q in group.get("questions") or []:
                key = str(q.get("id") or q.get("number") or "")
                if not re.fullmatch(r"[A-Za-z0-9_-]+", key) or key in seen:
                    return None
                seen.add(key)
    # Use the same response layout as the renderer, including a single "id1,id2"
    # value for a shared checkbox group. Never accept a made-up combination.
    safe = build_simulation_payload({"sections": [units[n - 1]]}, "listening")
    keys = set()
    for group in safe["sections"][0].get("groups") or []:
        ids = [str(q.get("id") or q["number"]) for q in group.get("questions", [])]
        if group.get("response_layout") == "combined_multi" and ids:
            keys.add(",".join(ids))
        else:
            keys.update(ids)
    return frozenset(keys)


def _assignment(task):
    n = listening.scope(task)
    profile = access.account_profile()
    if not n or not desktop_paper.eligible(task, profile, task.listening_test_submission):
        return None
    material = task.listening_exercise_id
    receipt = None
    if task.status in {"done", "completed", "finished"}:
        receipt = desktop_paper.latest(task, profile, "listening", material, n)
        if not receipt or not practice_feedback.reviewable(receipt.attempt.submitted_at):
            return None
    loaded = _material(material, n)
    if not loaded and not receipt:
        return None
    payload, keys, version, stamp, figure = loaded or ({}, frozenset(), None, None, None)
    return _Assignment(
        task,
        payload,
        keys,
        receipt,
        "listening",
        material,
        n,
        version=version,
        audio_stamp=stamp,
        figure=figure,
    )


def _material(material, n):
    payload = desktop_paper.readable("listening", material)
    if not payload or payload.get("source") != "idictation_xyy":
        return None
    try:
        keys = _keys(payload, n)
        if not keys:
            return None
        figure = desktop_listening_images.assigned(payload, n)
        path = listening.audio_path(payload["sections"][n - 1])
        if not path:
            return None
        # Streaming must verify the file seen before computing this version.
        stamp = desktop_listening_audio.source_stamp(path)
    except (
        LookupError,
        AttributeError,
        ValueError,
        TypeError,
        OSError,
        RuntimeError,
        OverflowError,
    ):
        return None
    data, version = practice_versions.desktop_listening_section(payload, n)
    return (data, keys, version, stamp, figure) if data else None


def summary(task):
    # A display hint only: earlier desktop policies cannot open these four paths.
    match = listening.TEST.fullmatch(task.listening_exercise_id or "")
    if match and match["extra"] and request.headers.get("X-StudyTracker-Listening") != "1":
        return {}
    item = _assignment(task)
    return item.summary(item.version) if item else {}


def _resolve(task_id, test_id, section):
    if not getattr(request, "desktop_admitted", False) or not re.fullmatch(
        r"[1-9][0-9]{0,14}", task_id
    ):
        return None
    # The desktop window uses only canonical ASCII paths. Reject encoded
    # aliases too when the WSGI server supplies the original request target.
    raw = request.environ.get("RAW_URI", request.path)
    if raw.partition("?")[0] != request.path:
        return None
    task = db.session.get(Task, int(task_id))
    if not task or task.listening_exercise_id != test_id or str(listening.scope(task)) != section:
        return None
    return _assignment(task)


def page(task_id, test_id, section):
    item = _resolve(task_id, test_id, section)
    if not item or request.query_string:
        return render_template("practice/desktop_closed.html", reason="listening_unavailable"), 403
    if not item.payload:
        return desktop_paper.closed(item)
    test = practice_materials.paper(item.payload, "listening", scope=item.scope)
    version = test["material_version"]
    if item.receipt and item.receipt.material_version != version:
        return desktop_paper.closed(item)
    try:
        path = listening.audio_path(item.payload["sections"][item.scope - 1])
        g.desktop_cadence = desktop_listening_audio.player_options(path, version)
    except (OSError, ValueError, RuntimeError):
        # Keep the paper available. The canonical media endpoint still fails closed.
        g.desktop_cadence = None
    listening.project(test, item.task, item.scope, version)
    if item.figure:
        item.figure.embed(test)
    return desktop_paper.page(item, desktop_listening_template.template(), test)


def audio(task_id, test_id, section, version):
    item = _resolve(task_id, test_id, section)
    if (
        not item
        or not item.payload
        or request.query_string
        or not re.fullmatch("[a-f0-9]{64}", version)
    ):
        return access.deny()
    try:
        path = listening.audio_path(item.payload["sections"][item.scope - 1])
        if not path:
            return access.deny()
        if item.receipt and item.receipt.material_version != item.version:
            return access.deny()
        return desktop_listening_audio.response(path, item.audio_stamp, item.version, version)
    except (OSError, ValueError, RuntimeError):
        return access.deny()


def submission(task_id, test_id, section):
    item = _resolve(task_id, test_id, section)
    if item and not item.payload:
        g.desktop_material_unavailable = True
    return desktop_paper.submission(item)


def submit(task_id, test_id, section):
    item = _resolve(task_id, test_id, section)
    return desktop_paper.submit(item if item and item.payload else None)
