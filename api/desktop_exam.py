"""Dedicated desktop routes. No exam access token, PIN or ordinary exam links."""

import re
from datetime import datetime

from flask import jsonify, make_response, redirect, render_template, request, send_file
from flask_login import current_user
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from models import MockExamSession, db
from services import desktop_exam as exam
from services import desktop_exam_guard as guard
from services import desktop_exam_paper as papers
from services import (
    exam_integrity,
    practice_channel,
    student_passwords,
)
from services import (
    mock_exam_arrangement as arrangement,
)
from services import (
    mock_exam_arrivals as arrivals,
)
from services import (
    mock_exam_runtime as runtime,
)
from services import (
    practice_access as access,
)
from services.mock_exam_sitting import begin_write

BASE = "/exams/<sid>"
PATH = BASE + "/<section>"
ACTIONS = {
    "prepare": {"pledge", "sound"},
    "start": {"proof"},
    "resume": set(),
    "expire": set(),
    "complete": set(),
    "submit": {"answers"},
    "save": {"answers"},
    "event": set(),
}
NUMBER = {"browser", "save"}


def register(desktop):
    desktop.add_url_rule(BASE, "exam", page)
    desktop.add_url_rule(PATH + "/<action>", "exam_post", post, methods=["POST"])
    desktop.add_url_rule(PATH + "/<kind>/<number>", "exam_asset", asset)


class Replaced(Exception):
    """This student's own sitting, void by now. ``row`` is that sitting."""

    def __init__(self, row):
        super().__init__("replaced")
        self.row = row


def _device():
    return request.headers.get("X-Desktop-Device", "")


def _resolve(sid, write=False):
    if (
        not re.fullmatch("[1-9][0-9]{0,14}", sid)
        or request.query_string
        or request.environ.get("RAW_URI", request.path) != request.path
        or not getattr(request, "desktop_admitted", False)
        or not guard.ID.fullmatch(_device())
    ):
        return None
    if write:
        # Before reading either exam or integrity state, even across processes.
        begin_write()
        if hasattr(request, "paper_profile"):
            del request.paper_profile
        # A reset may have completed while this request waited for the writer.
        if practice_channel.denial() or not student_passwords.session_current(current_user):
            return None
    profile = access.account_profile()
    row = db.session.scalar(
        select(MockExamSession)
        .filter_by(id=int(sid), student_profile_id=profile.id)
        .with_for_update()
    )
    if row and arrangement.replaced(row):
        raise Replaced(row)
    if not exam.place(row) or exam.running(profile.id) not in (None, row.id):
        return None
    return row


def _bound(response, row):
    """The app holds its window to a running exam, but not while a stopped one waits."""
    if row.status == "submitted" or exam.stopped(row):
        response.headers["X-Desktop-Exam"] = "finished"
    elif row.listening_started_at and row.status == "in_progress":
        response.headers["X-Desktop-Exam"] = "active"
    return response


def _onward(row):
    """Hand the window over to the new preparation page, or to the desk without one.

    The app holds the window to a running exam. The old address answers that this one is
    finished, which is the only way out, and it leads to the student's own new sitting.
    """
    current = arrangement.latest(row)
    target = "/practice/desktop/" + (f"exams/{current.id}" if exam.stage(current) else "")
    response = redirect(target)
    response.headers["X-Desktop-Exam"] = "finished"
    return response


def page(sid):
    try:
        row = _resolve(sid)
    except Replaced as replaced:
        return _onward(replaced.row)
    if not row:
        return access.deny()
    section = exam.place(row)
    data = exam.clock(row, section, datetime.utcnow())
    data.update(
        stopped=exam.stopped(row),
        mark=f"SP · {row.exam_id} / {row.id}",
        name=row.exam.name,
        owner=access.owner_key(),
        listening=runtime.listening_runtime_minutes(row.exam.listening_minutes),
        reading=row.exam.reading_minutes,
    )
    if section == "finished":
        data["receipt"] = exam.receipt(row)
    else:
        state = exam_integrity.student_state(row.exam_id, row.id, _device(), section)
        data.update(_arrival(row, section))
        data["guard"] = guard.public(state)
        data["clock"] = guard.client_clock(row) if state.get("acked") else 0
    response = make_response(render_template("practice/desktop_exam.html", data=data))
    response.headers["X-Desktop-Exam-Scope"] = f"{data['owner']}/{section}"
    return _bound(response, row)


def _arrival(row, section):
    """``watch``: ask for the arrangement before the clock runs, a running exam always does."""
    arrived = section == "listening" and arrangement.before(row)
    return {
        "note": arrangement.NOTICE if arrived and not row.listening_started_at else "",
        "watch": bool(arrived or arrangement.enabled()),
    }


def _valid(section, action, data):
    if (
        section not in runtime.OBJECTIVE_SECTIONS
        or action not in ACTIONS
        or request.headers.get("Origin") != request.host_url.rstrip("/")
        or request.headers.get("X-Practice-Owner") != access.owner_key()
        or not isinstance(data, dict)
        or not isinstance(data.get("page"), str)
        or not guard.ID.fullmatch(data["page"])
    ):
        return False
    if "trail" in data:
        if action not in {"expire", "resume", "event"} or not guard.valid_trail(data["trail"]):
            return False
        data = {k: v for k, v in data.items() if k != "trail"}
    if data.keys() & NUMBER:  # which save of the page this is
        if "answers" not in ACTIONS[action] or not arrivals.number(data):
            return False
        data = {k: v for k, v in data.items() if k not in NUMBER}
    if action == "complete" and section != "listening":
        return False
    if action == "event":
        return guard.valid_event(data)
    if data.keys() != {"page"} | ACTIONS[action]:
        return False
    if action == "prepare":
        return data["pledge"] is True and data["sound"] is (section == "listening")
    if action == "start":
        return isinstance(data["proof"], str) and len(data["proof"]) <= 2048
    return action not in {"save", "submit"} or isinstance(data["answers"], dict)


def post(sid, section, action):
    if not request.is_json or not 0 < (request.content_length or 0) <= 120000:
        return access.deny("invalid_request", 400)
    data = request.get_json(silent=True)
    if not _valid(section, action, data):
        return access.deny("invalid_request", 400)
    try:
        row = _resolve(sid)
        if not row:
            return access.deny()
        if action in {"prepare", "start"}:
            exam.listen_through(row, section)
        with exam.receiving(row, section, data, _device()) as (arrived, stored):
            if not arrivals.turn(row):
                raise TimeoutError
            row = _resolve(sid, True)
            if not row:
                db.session.rollback()
                return access.deny()
            result = exam.act(row, section, action, data, _device(), arrived)
            error = result.get("error")
            if action == "event" and error == "not_started" and exam.playable(row):
                arrangement.receive(row)  # only an open and visible preparation page asks
            response = _bound(jsonify(ok=not error, **result), row)
            db.session.commit()
            stored(result)
        return response, 409 if error else 200
    except Replaced as refusal:
        db.session.rollback()
        return access.deny(arrangement.void_code(refusal.row), 409)
    except papers.Unavailable:
        db.session.rollback()
        return access.deny("material_unavailable", 409)
    except (SQLAlchemyError, OSError, ValueError):
        db.session.rollback()
        return access.deny("integrity_unavailable", 503)


def asset(sid, section, kind, number):
    try:
        row = _resolve(sid)
    except Replaced:
        return access.deny()
    if (
        not row
        or section not in runtime.OBJECTIVE_SECTIONS
        or exam.stage(row) != section
        or not getattr(row, section + "_started_at")
        or kind not in {"audio", "image"}
        or not re.fullmatch("[1-9][0-9]?", number)
        or runtime.deadline_expired(row, section)
    ):
        return access.deny()
    state = exam_integrity.student_state(row.exam_id, row.id, _device(), section)
    if (
        state.get("mode") != "enforce"
        or not state["acked"]
        or state["device_conflict"]
        or state["is_locked"]
        or not (state["device_bound"] or state["exempt"])
    ):
        return access.deny()
    try:
        paper = papers.load(row.exam, section, version=guard.pinned(row, section), running=True)
        i = int(number) - 1
        if kind == "audio":
            if section != "listening" or i >= len(paper.clips):
                return access.deny()
            elapsed = (datetime.utcnow() - row.listening_started_at).total_seconds()
            if not sum(paper.durations[:i]) - 0.5 <= elapsed < sum(paper.durations[: i + 1]):
                return access.deny()
            path = paper.clips[i]
        else:
            path = paper.images[i]
            if not path:
                return access.deny()
        response = send_file(path, conditional=True, etag=False, download_name=kind + path.suffix)
        response.headers["Accept-Ranges"] = "bytes"
        response.headers.pop("Last-Modified", None)
        return response
    except (IndexError, papers.Unavailable, OSError, SQLAlchemyError):
        return access.deny()
