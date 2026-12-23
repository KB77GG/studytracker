"""Desktop writes must decide integrity AND answers in one database transaction."""

import os
import re
from datetime import timedelta

from sqlalchemy import select

from models import ExamIntegrityEvent, ExamIntegrityPolicy, db
from services import exam_integrity as integrity
from services import exam_integrity_rules as rules
from services import mock_exam_paper_copy as copies

ID = re.compile("[a-f0-9]{32}")
PAGE = "sp:"  # marks the pages of the desktop app
JUDGED = timedelta(minutes=5)  # how long a proctor may act on a silence which goes on
SIGNALS = {"copy_blocked": {"cut", "copy"}, "paste_blocked": {"paste", "drop", "beforeinput"}}


def valid_event(data):
    kind = data.get("type")
    if not isinstance(kind, str) or kind not in {
        "heartbeat",
        "hidden",
        "visible",
        "blur",
        *SIGNALS,
    }:
        return False
    if kind in SIGNALS and (
        not isinstance(data.get("signal"), str) or data.get("signal") not in SIGNALS[kind]
    ):
        return False
    return (
        data.keys()
        == ({"page", "type", "client_ts", "queued_ms"} | ({"signal"} if kind in SIGNALS else set()))
        and type(data["client_ts"]) is int
        and 0 <= data["client_ts"] <= 10**15
        and type(data["queued_ms"]) is int
        and 0 <= data["queued_ms"] <= 86400000
    )


def valid_trail(events):
    return (
        isinstance(events, list)
        and 0 < len(events) <= 512
        and all(
            isinstance(e, dict)
            and "page" not in e
            and e.get("type") != "heartbeat"
            and valid_event(dict(page="", **e))
            for e in events
        )
    )


def disabled():
    return os.environ.get("EXAM_INTEGRITY_DISABLED") == "1"


def policy_for(row):
    if disabled():
        return integrity.off_policy()
    policy = db.session.scalar(
        select(ExamIntegrityPolicy)
        .filter_by(exam_kind=integrity.KIND, exam_ref=str(row.exam_id))
        .with_for_update()
    )
    if not policy or policy.mode not in {"enforce", "monitor"}:
        return integrity.off_policy()
    return dict(
        mode=policy.mode, max_leaves=policy.max_leaves, max_hidden_seconds=policy.max_hidden_seconds
    )


def public(status):
    return {
        k: status.get(k)
        for k in (
            "mode",
            "acked",
            "device_bound",
            "device_conflict",
            "is_locked",
            "locked_reason",
            "leave_count",
            "hidden_seconds",
            "exempt",
            "unlock_count",
            "max_leaves",
            "max_hidden_seconds",
            "hidden_at",
        )
    }


def client_clock(row):
    """The latest page time on record. A reopened page continues from it."""
    state = db.session.scalar(integrity._state_query(row.exam_id, row.id))
    times = (state.last_visible_client_ts, state.hidden_client_ts) if state else ()
    return max((int(t) for t in times if t), default=0)


def _noted(state):
    """(record, its end) when ``settle`` noted the silence which is still under way."""
    last = db.session.scalar(
        select(ExamIntegrityEvent)
        .filter_by(state_id=state.id, type="heartbeat_gap")
        .order_by(ExamIntegrityEvent.id.desc())
        .limit(1)
    )
    if last is None or not integrity._detail(last).get("ongoing"):
        return None
    end = integrity._stretch(last)[1]
    return (last, end) if end > state.last_seen_at else None


def note_silence(state, row, section, now, **detail):
    """Note a long silence within the exam time of this section. ``review``: a person looks at it.

    What the page reports next may explain it as a departure: see ``integrity._gap_ledger``.
    True when the page had been silent, during the exam time or not.
    """
    seen = state.last_seen_at
    if not seen or (now - seen).total_seconds() <= integrity.SILENCE_SECONDS:
        return False
    start = max(seen, getattr(row, section + "_started_at"))
    if noted := _noted(state):
        start = max(start, noted[1])
    end = min(now, getattr(row, section + "_deadline_at"))
    seconds = (end - start).total_seconds()
    if seconds > integrity.SILENCE_SECONDS:
        gap = dict(
            type="heartbeat_gap",
            section=section,
            duration_seconds=seconds,
            detail_json=integrity.interval(start, end, **detail),
        )
        integrity._append_events(db.session, state, [gap], now)
    return True


def _judged(state, now):
    """Whether a proctor confirmed the silence which is under way, a moment ago."""
    noted = _noted(state) if state.last_seen_at else None
    return noted and db.session.scalar(
        select(ExamIntegrityEvent.id)
        .filter_by(state_id=state.id, type="confirm-gap")
        .where(ExamIntegrityEvent.id > noted[0].id, ExamIntegrityEvent.created_at >= now - JUDGED)
        .limit(1)
    )


def settle(row, now):
    """Bring the record of a running sitting up to date, as at the end of a section.

    A page reports a silence or a departure when it is back, and a replaced sitting will not be.
    What a proctor has to decide first is returned: "locked", "device", "gap" or None.
    """
    if not integrity.installed(db.session):
        return None
    state = db.session.scalar(integrity._state_query(row.exam_id, row.id))
    section = row.current_section
    deadline = getattr(row, section + "_deadline_at", None)
    if state and deadline and on_desktop(state):
        review = {} if _judged(state, now) else {"review": True}
        note_silence(state, row, section, now, **review, ongoing=True)
    if code := integrity.unresolved(db.session, row.exam_id, row.id):
        return code
    if state and deadline:
        end = min(now, deadline)
        integrity.finish_departure(db.session, state, policy_for(row), section, end, now)
    return integrity.unresolved(db.session, row.exam_id, row.id)


def on_desktop(state):
    return bool(state and (state.current_page_id or "").startswith(PAGE))


def allowed(row, section, page, device, at):
    """Whether answers which met a busy database at this moment would have been taken.

    For that the record must still be the one of that moment. The first request which gets through
    asks before it reports anything of its own, and what a teacher allows holds from then on.
    """
    policy = policy_for(row)
    state = db.session.scalar(integrity._state_query(row.exam_id, row.id))
    if policy["mode"] != "enforce" or not state:
        return False
    guard = Guard(row, section, page, device, policy, at, state)
    status = guard.status()
    if not guard.known(status) or status["is_locked"] or status["hidden_at"]:
        return False
    changed = select(ExamIntegrityEvent.id).where(
        ExamIntegrityEvent.state_id == state.id,
        ExamIntegrityEvent.type.in_(("unlock", "reset-device", "exempt")),
        ExamIntegrityEvent.created_at > at,
    )
    return db.session.scalar(changed.limit(1)) is None


class Guard:
    def __init__(self, row, section, page, device, policy, now, state=None):
        self.row, self.section, self.device, self.policy, self.now = (
            row,
            section,
            device,
            policy,
            now,
        )
        self.page = PAGE + page
        self.state = state or integrity._get_or_create(db.session, row.exam_id, row.id)

    def status(self):
        return public(
            rules.serialize(
                self.state, self.policy, device_id=self.device, section=self.section, now=self.now
            )
        )

    def known(self, status):
        """Whether this is the page and the device which this section is taken on."""
        return (
            not status["device_conflict"]
            and status["acked"]
            and (status["exempt"] or status["device_bound"])
            and self.state.current_page_id == self.page
            and self.state.current_section == self.section
        )

    def record(self, kind, data=None, sent=None):
        state = self.state
        data = data or {}
        active = bool(getattr(self.row, self.section + "_started_at"))
        payload = dict(
            type=kind,
            device_id=self.device,
            page_id=self.page,
            section=self.section if active else "intro",
        )
        if data:
            payload.update(client_ts=data["client_ts"], queued_ms=data["queued_ms"])
            if kind in SIGNALS:
                payload["detail"] = dict(signal=data["signal"], blocked=not state.exempt)
            duplicate = db.session.scalar(
                select(ExamIntegrityEvent.id)
                .filter_by(
                    state_id=state.id,
                    section=payload["section"],
                    type=kind,
                    client_ts=str(data["client_ts"]),
                )
                .limit(1)
            )
            if duplicate:
                return
            self._rebase(sent)
        logs = rules.transition(
            state,
            self.policy,
            payload,
            now=self.now,
            current_section=self.row.current_section,
            active_sections=[self.section] if active else [],
        )
        back = self.now - timedelta(milliseconds=data["queued_ms"] if kind == "visible" else 0)
        for log in logs:
            if log["type"] == "leave":
                left = back - timedelta(seconds=log["duration_seconds"])
                log["detail_json"] = integrity.interval(left, back)
        integrity._append_events(db.session, state, logs, self.now)
        db.session.flush()

    def _rebase(self, sent):
        """A page that now reads earlier than its own past has restarted its clock."""
        state = self.state
        if state.last_visible_client_ts and sent < state.last_visible_client_ts:
            state.last_visible_client_ts = None
        if state.hidden_client_ts and sent < state.hidden_client_ts:
            state.hidden_client_ts = None

    def _gap(self):
        """hello, blur and visible also advance last_seen_at, so this comes first."""
        if note_silence(self.state, self.row, self.section, self.now, review=True):
            self.state.last_seen_at = self.now
            db.session.flush()

    def replay(self, action, data):
        start = getattr(self.row, self.section + "_started_at")
        if not start:
            return
        deadline = getattr(self.row, self.section + "_deadline_at")
        events = ([data] if action == "event" else []) + data.get("trail", [])
        for event in events:
            occurred = self.now - timedelta(milliseconds=event["queued_ms"])
            if occurred >= deadline:
                continue
            sent = event["client_ts"] + event["queued_ms"]
            # A client clock jump cannot put an interval before the subject.
            # Preserve microseconds so an exact 60 s cutoff stays 60 s.
            if occurred < start:
                event = dict(event, queued_ms=max(0, (self.now - start).total_seconds() * 1000))
            self.record(event["type"], event, sent)

    def at_deadline(self, action, data):
        if not self.known(self.status()):
            return
        self._gap()
        self.replay(action, data)
        end = getattr(self.row, self.section + "_deadline_at")
        integrity.finish_departure(db.session, self.state, self.policy, self.section, end, self.now)

    def check(self, action, data):
        status = self.status()
        if status["device_conflict"]:
            if action != "event" or not self.state.device_conflict_at:
                self.record("hello")
            return "device_conflict"
        start = getattr(self.row, self.section + "_started_at")
        if start:
            self._gap()
        if action == "prepare":
            self.record("hello")
            self.record("ack")
        else:
            if not status["acked"] or not (status["exempt"] or status["device_bound"]):
                return "prepare_required"
            if action == "resume":
                self.record("hello")
            elif self.state.current_page_id != self.page:
                return "page_changed"
            self.replay(action, data)
        status = self.status()
        if status["is_locked"] and action != "event":
            return "locked"
        if status["hidden_at"] and action in {"save", "submit", "start"}:
            return "away"
        return None

    def pin(self, version):
        # For the record only, without answers or device content. The papers themselves are
        # fixed in the sitting's own record, which the web exam uses as well.
        db.session.add(
            ExamIntegrityEvent(
                state_id=self.state.id,
                exam_kind=integrity.KIND,
                exam_ref=str(self.row.exam_id),
                type="desktop_start",
                section=self.section,
                question_ref=version,
                created_at=self.now,
            )
        )


def pinned(row, section):
    """The one paper revision of this sitting, whichever channel it started in."""
    return copies.versions(row).get(section)
