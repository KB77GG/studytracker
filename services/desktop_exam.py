"""Two objective sections on the existing, personally bound mock session."""

import hashlib
import json
import re
from contextlib import contextmanager, suppress
from datetime import datetime, timedelta

from flask import current_app
from itsdangerous import BadData, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload

from models import MockExamSession, StudentProfile, db
from services import desktop_exam_guard as integrity
from services import desktop_exam_paper as papers
from services import exam_integrity
from services import mock_exam_arrangement as arrangement
from services import mock_exam_arrivals as arrivals
from services import mock_exam_library as library
from services import mock_exam_paper_copy as copies
from services import mock_exam_review as review
from services import mock_exam_review_workflow as workflow
from services import mock_exam_runtime as runtime
from services import mock_exam_saves as saves
from services.exam_integrity_rules import timestamp

LISTENING_END = ("submit", "listening")
ANSWER_KEY = re.compile(r"[\w.,-]{1,256}")


def place(row):
    """The section at which this sitting is, or "finished". None: it is not one for the app."""
    if (
        not row
        or not papers.supported(row.exam)
        or any((row.writing_started_at, row.writing_deadline_at, row.writing_submitted_at))
    ):
        return None
    for k in runtime.OBJECTIVE_SECTIONS:
        start = getattr(row, k + "_started_at")
        end = getattr(row, k + "_deadline_at")
        if (
            bool(start) != bool(end)
            or (start and end <= start)
            or (not start and getattr(row, k + "_submitted_at"))
        ):
            return None
    if row.status == "submitted":
        if (
            row.current_section == "finished"
            and row.finished_at
            and row.reading_submitted_at
            and row.listening_submitted_at
        ):
            return "finished"
        return None
    if row.status != "in_progress" or row.finished_at or row.reading_submitted_at:
        return None
    if row.listening_submitted_at:
        return "reading" if row.current_section == "reading" else None
    if row.reading_started_at or row.current_section not in {"intro", "listening"}:
        return None
    if row.listening_started_at and row.current_section != "listening":
        return None
    return "listening"


def stopped(row):
    """The teacher has stopped the exam, and the section at which this sitting is has not begun.

    One which runs goes on until it is handed in, as in the browser, see ``mock_exam_web``.
    """
    section = place(row)
    return (
        section in runtime.OBJECTIVE_SECTIONS
        and not row.exam.is_active
        and not getattr(row, section + "_started_at")
    )


def stage(row):
    """What the student can do now: the ``place`` of the sitting, or None."""
    return None if stopped(row) else place(row)


def running(profile_id):
    rows = db.session.scalars(
        select(MockExamSession)
        .options(joinedload(MockExamSession.exam))
        .filter(
            MockExamSession.student_profile_id == profile_id,
            MockExamSession.status == "in_progress",
            MockExamSession.listening_started_at.is_not(None),
        )
        .order_by(MockExamSession.started_at.desc(), MockExamSession.id.desc())
    )
    return next((r.id for r in rows if stage(r)), None)


def holds_login(user_id):
    """Called under the password writer's lock. Do not collect or advance any paper."""
    if not exam_integrity.installed(db.session):
        return False
    rows = db.session.scalars(
        select(MockExamSession)
        .join(StudentProfile, StudentProfile.id == MockExamSession.student_profile_id)
        .options(joinedload(MockExamSession.exam))
        .where(
            StudentProfile.user_id == user_id,
            MockExamSession.status == "in_progress",
            MockExamSession.listening_started_at.is_not(None),
        )
    )
    now = datetime.utcnow()
    for row in rows:
        section = stage(row)
        if section not in runtime.OBJECTIVE_SECTIONS:
            continue
        state = db.session.scalar(exam_integrity._state_query(row.exam_id, row.id))
        if not integrity.on_desktop(state):
            continue
        # A short grace period covers a collection reply or a transition to
        # reading. Abandoned, uncollected papers must not prevent recovery forever.
        until = getattr(row, section + "_deadline_at")
        if until is None:
            until = max(row.listening_submitted_at, state.last_seen_at or row.listening_submitted_at)
        if now < until + integrity.JUDGED:
            return True
    return False


def replaced_exam(profile_id):
    """The void sitting whose address leads on to a new paper which has not arrived yet.

    The app may still hold its window to that address, for example after a lost connection.
    """
    found = arrangement.waiting(profile_id)
    return found[0].old_session_id if found and stage(found[1]) else None


def begun(profile_id, number):
    """Whether this sitting has begun, or was put in the place of one of the student which had."""
    if not re.fullmatch("[1-9][0-9]{0,14}", str(number)):
        return False
    row = db.session.scalar(
        select(MockExamSession).filter_by(id=int(number), student_profile_id=profile_id)
    )
    while row and not row.listening_started_at:
        link = arrangement.before(row)
        row = link and db.session.get(MockExamSession, link.old_session_id)
    return bool(row)


def next_paper(profile_id):
    """The new paper of a student who was in an exam, as long as it has not been begun."""
    found = arrangement.waiting(profile_id, seen=True)
    return found[1].id if found and stage(found[1]) and begun(profile_id, found[1].id) else None


def playable(row):
    """Whether this app may run the exam: only with rules which it can enforce."""
    return integrity.policy_for(row)["mode"] == "enforce"


def clock(row, section, now):
    return {
        "section": section,
        "server": timestamp(now),
        "started": timestamp(getattr(row, section + "_started_at", None)),
        "deadline": timestamp(getattr(row, section + "_deadline_at", None)),
    }


def receipt(row):
    result = {}
    for k in ("listening", "reading"):
        try:
            results = json.loads(getattr(row, k + "_results_json") or "[]")
            checks = [
                {f: item.get(f) for f in ("q", "value", "answer", "marks", "awarded")}
                for item in results
            ]
        except (ValueError, TypeError, AttributeError):
            checks = []
        result[k] = dict(
            correct=getattr(row, k + "_correct"),
            total=getattr(row, k + "_total"),
            auto=getattr(row, k + "_auto_submitted"),
            band=getattr(row, k + "_ielts_score"),
            checks=checks,
        )
    result["overall"] = review.overall_band(row.listening_ielts_score, row.reading_ielts_score)
    return result


def _set(row, section, paper):
    """What starting this section fixes: listening takes the reading paper along."""
    if section == "listening":
        return {section: paper.raw, "reading": papers.load(row.exam, "reading").raw}
    return {section: paper.raw}


def _proof(row, section, guard, paper):
    snapshot = [
        row.id,
        row.student_profile_id,
        section,
        guard.page,
        guard.state.device_hash,
        timestamp(guard.state.acked_at),
        copies.set_version(_set(row, section, paper)),
        paper.durations,
    ]
    return hashlib.sha256(json.dumps(snapshot).encode()).hexdigest()


def _prepare(row, section, guard, paper):
    return {
        "proof": URLSafeTimedSerializer(current_app.secret_key, salt="desktop-exam").dumps(
            _proof(row, section, guard, paper)
        )
    }


def _start(row, section, guard, paper, proof):
    try:
        value = URLSafeTimedSerializer(current_app.secret_key, salt="desktop-exam").loads(
            proof, max_age=300
        )
    except BadData:
        return False
    if value != _proof(row, section, guard, paper):
        return False
    if section in copies.versions(row):
        copies.keep(section, paper.raw)
    else:
        copies.bind(row, _set(row, section, paper), guard.now)
    if section == "listening":
        seconds = runtime.listening_runtime_seconds(
            row.exam.listening_minutes, sum(paper.durations)
        )
        runtime.start_section_seconds(row, section, seconds, guard.now)
        # The verified local timeline also bounds the review window if the
        # last media request, the renderer or its completion callback is lost.
        runtime.close_listening_to_review_window(
            row, guard.now + timedelta(seconds=sum(paper.durations))
        )
    else:
        runtime.start_section(row, section, row.exam.reading_minutes, guard.now)
    guard.pin(paper.version)
    guard.record("hello")
    return True


def _finish(row, section, paper, now, answers=None):
    """``paper`` is the proven raw paper. Without one the answers are kept for a teacher."""
    if runtime.deadline_expired(row, section, now):
        runtime.finalize_expired_section(row, row.exam, section, paper, now)
    else:
        grade = runtime.grade_objective_section(paper, answers, section) if paper else {}
        elapsed = (now - getattr(row, section + "_started_at")).total_seconds()
        runtime.persist_section_grade(row, section, grade, answers, int(elapsed), False, now=now)
    if row.status == "submitted":
        workflow.ensure_review_draft(row)
    return {"next": place(row), "auto": getattr(row, section + "_auto_submitted")}


def _acceptable(answers, paper):
    known = answers.keys() <= paper.keys if paper else all(ANSWER_KEY.fullmatch(k) for k in answers)
    return known and all(isinstance(v, str) and len(v) <= 1024 for v in answers.values())


def listen_through(row, section):
    """Read the recordings ahead of the writer slot. The result is remembered for ``act``."""
    if section == "listening" == stage(row) and not row.listening_started_at:
        with suppress(papers.Unavailable):  # ``act`` finds the same and answers in its turn
            papers.load(row.exam, section, version=integrity.pinned(row, section))


def _would_count(section, page, device, at):
    """For ``mock_exam_arrivals``: may these answers count, now that the database can be read?"""

    def allowed(row, answers):
        version = integrity.pinned(row, section)
        paper = None
        with suppress(papers.Unavailable):
            paper = papers.load(row.exam, section, media=False, version=version, running=True)
        return _acceptable(answers, paper if version else None) and integrity.allowed(
            row, section, page, device, at
        )

    return allowed


@contextmanager
def receiving(row, section, data, device):
    """Answers which arrived in time are not lost when the database is too busy to take them.

    Yields the moment of their arrival, and what to call with the result once that is stored.
    """
    paper = row.access_token, section
    deadline = getattr(row, section + "_deadline_at", None)
    at, sent = arrivals.arrived(), arrivals.number(data)

    def stored(result):
        if "next" in result:
            arrivals.forget(*paper)
        else:
            arrivals.written(*paper, at, sent if "saved" in result else None)

    try:
        yield at, stored
    except (SQLAlchemyError, OSError):
        if "answers" in data and deadline and at < deadline:
            with suppress(ValueError):
                runtime.draft_payload(data["answers"])
                allowed = _would_count(section, data["page"], device, at)
                arrivals.remember(*paper, data["answers"], at, sent, allowed)
        raise


def act(row, section, action, data, device, arrived=None):
    """``arrived``: answers count which were there before the deadline, however long they waited
    for the writer slot. Every other moment, the start of a clock included, is the present one.
    """
    now = datetime.utcnow()
    sent = min(arrived or now, now) if action in {"save", "submit"} else now
    current = place(row)
    if current != section:
        if (
            current
            and getattr(row, section + "_submitted_at")
            and action in {"submit", "expire", "resume", "event", "save", "complete"}
        ):
            return {"next": current}
        return {"error": "wrong_section"}
    if stopped(row):
        return {"error": "exam_inactive"}
    active = bool(getattr(row, section + "_started_at"))
    if active:  # before anything is recorded: these answers were here first
        arrivals.catch_up(row, section)
    if active and runtime.deadline_expired(row, section, sent):
        policy = integrity.policy_for(row)
        if policy["mode"] == "enforce":
            guard = integrity.Guard(row, section, data["page"], device, policy, now)
            guard.at_deadline(action, data)
        return _finish(row, section, copies.marking(row, section, library.load), now)
    if action == "expire":
        return dict(clock(row, section, now), error="not_expired")
    if not active and action not in {"prepare", "start"}:
        return {"error": "not_started"}
    policy = integrity.policy_for(row)
    if policy["mode"] != "enforce":
        return {"error": policy["mode"]}
    guard = integrity.Guard(row, section, data["page"], device, policy, now)
    error = guard.check(action, data)
    info = dict(clock(row, section, now), guard=guard.status())
    if error:
        return dict(info, error=error)
    if action == "event":
        return info
    version = integrity.pinned(row, section)
    try:
        paper = papers.load(
            row.exam, section, media=action != "save", version=version, running=active
        )
    except papers.Unavailable:
        # Nothing to show, but what was written counts. A listening hand-in needs the length of
        # the recording, so it waits for the deadline.
        if not active or action not in {"save", "submit"} or (action, section) == LISTENING_END:
            raise
        paper = None
    if (
        section == "listening"
        and action in {"submit", "complete"}
        and (now - row.listening_started_at).total_seconds() < sum(paper.durations)
    ):
        return dict(info, error="audio_in_progress")
    if action == "complete":
        runtime.close_listening_to_review_window(row, now)
        return dict(clock(row, section, now), guard=guard.status())
    if action == "prepare":
        return dict(info, **_prepare(row, section, guard, paper)) if not active else info
    if action == "start" and not active:
        if not _start(row, section, guard, paper, data["proof"]):
            return dict(info, error="prepare_required")
    if action in {"start", "resume"}:
        return dict(
            clock(row, section, now),
            guard=guard.status(),
            units=paper.units,
            durations=paper.durations,
            answers=runtime.parse_draft(row, section),
        )
    answers = data["answers"]
    # Without the record, the library may hold other questions than those which were answered.
    if not _acceptable(answers, paper if version else None):
        return dict(info, error="invalid_answers")
    if action == "save" and arrivals.overtaken(row.access_token, section, arrivals.number(data)):
        return dict(info, saved=timestamp(now))  # what the page sent later is there already
    try:
        saved = runtime.save_draft(row, section, answers, sent)
    except ValueError:
        return dict(info, error="invalid_answers")
    if not saved or action == "submit":
        return _finish(row, section, paper.raw if paper and version else None, sent, answers)
    saves.add(row, sent)
    return dict(info, saved=timestamp(now))
