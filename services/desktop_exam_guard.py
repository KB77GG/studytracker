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


def policy_for(row):
    if os.environ.get("EXAM_INTEGRITY_DISABLED") == "1":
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


def note_silence(state, row, section, now):
    """Note a long silence within the exam time of this section, for a person to look at.

    What the page reports next may explain it as a departure: see ``integrity._gap_ledger``.
    True when the page had been silent, during the exam time or not.
    """
    seen = state.last_seen_at
    if not seen or (now - seen).total_seconds() <= integrity.SILENCE_SECONDS:
        return False
    start = max(seen, getattr(row, section + "_started_at"))
    end = min(now, getattr(row, section + "_deadline_at"))
    seconds = (end - start).total_seconds()
    if seconds > integrity.SILENCE_SECONDS:
        gap = dict(
            type="heartbeat_gap",
            section=section,
            duration_seconds=seconds,
            detail_json=integrity.interval(start, end, review=True),
        )
        integrity._append_events(db.session, state, [gap], now)
    return True


def retire(row, now):
    """A desktop page reports a silence when it is back, and this sitting will not be."""
    if not integrity.installed(db.session):
        return
    state = db.session.scalar(integrity._state_query(row.exam_id, row.id))
    section = row.current_section
    if on_desktop(state) and getattr(row, section + "_deadline_at", None):
        note_silence(state, row, section, now)


def on_desktop(state):
    return bool(state and (state.current_page_id or "").startswith(PAGE))


class Guard:
    def __init__(self, row, section, page, device, policy, now):
        self.row, self.section, self.device, self.policy, self.now = (
            row,
            section,
            device,
            policy,
            now,
        )
        self.page = PAGE + page
        self.state = integrity._get_or_create(db.session, row.exam_id, row.id)

    def status(self):
        return public(
            rules.serialize(
                self.state, self.policy, device_id=self.device, section=self.section, now=self.now
            )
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
        if note_silence(self.state, self.row, self.section, self.now):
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
        state, status = self.state, self.status()
        if (
            status["device_conflict"]
            or not status["acked"]
            or not (status["exempt"] or status["device_bound"])
            or state.current_page_id != self.page
            or state.current_section != self.section
        ):
            return
        self._gap()
        self.replay(action, data)
        if state.hidden_at and state.hidden_section == self.section:
            # End the observation at the server cutoff. Don't invent a return.
            end = getattr(self.row, self.section + "_deadline_at")
            duration = rules._finish_hidden(state, end, 2, self.section)
            if duration >= 2:
                logs = [
                    dict(
                        type="leave",
                        section=self.section,
                        duration_seconds=duration,
                        detail_json=integrity.interval(end - timedelta(seconds=duration), end),
                    )
                ]
                if rules.maybe_lock(state, self.policy, self.section, end):
                    logs.append(dict(type="locked", section=self.section))
                integrity._append_events(db.session, state, logs, self.now)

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
