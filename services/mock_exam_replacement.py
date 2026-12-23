"""Replacing the mock exam of one student: all of it in one transaction, or nothing.

The old sitting becomes void and read only. A new exam, reserved for this student, and its
sitting take over from the preparation page on. Nobody else's sitting is touched, and neither is
the exam which the class shares.
"""

import hashlib
import json
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from flask import current_app
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from models import MockExamReplacement, MockExamSession, StudentProfile, db
from services import desktop_exam_guard as desktop_guard
from services import desktop_exam_paper as desktop_papers
from services import exam_integrity as integrity
from services import mock_exam_arrangement as arrangement
from services import mock_exam_arrivals as arrivals
from services import mock_exam_paper_copy as papers
from services import mock_exam_recordings as recordings
from services import mock_exam_setup as setups
from services import mock_exam_sitting as sitting
from services import practice_channel
from services.exam_sprint_papers import SprintPaperError
from services.exam_sprint_store import SprintStoreError

HAND_IN = timedelta(minutes=2)
KEEPS = "原场继续，没有任何改动。"
REFUSALS = {
    "disabled": (403, "换卷功能没有开启。" + KEEPS),
    "not_installed": (503, "换卷所需的数据表还没有建立，请联系技术人员。" + KEEPS),
    "unbound": (409, "这个场次没有绑定学生档案，不能确认是谁的考试。" + KEEPS),
    "submitted": (409, "学生已经整场交卷，不能再换卷。"),
    "time_up": (409, "最后一科的时间已到，按已保存的答案收卷，不能再换卷。"),
    "collecting": (409, "写作时间刚到，学生端正在交卷。请过两分钟刷新，看结果再决定。"),
    "already_replaced": (409, "这场刚刚已经换过卷。请刷新后查看最新安排。"),
    "void": (409, "这一场是重复场次，已经作废，不能换卷。请刷新后查看保留的那一场。"),
    "several": (
        409,
        "系统不能判断哪一场算数，所以不能换卷。"
        "请先核对重复场次，选定保留哪一场。系统不会自动作废或删除任何一场。" + KEEPS,
    ),
    "changed": (409, "学生的考试进度刚刚有变化。请重新打开换卷面板，看过最新进度后再决定。"),
    "sections": (409, "新卷的科目要和原场一致。" + KEEPS),
    "same_papers": (409, "新卷和原卷是同一套。请至少换掉一科。" + KEEPS),
    "not_ready": (503, "保存试卷所需的数据表还没有建立，新卷不能开考。请联系技术人员。" + KEEPS),
    "paper": (409, "新卷的题目或录音不完整，暂时不能使用。请换一套。" + KEEPS),
    "channel": (409, "这名学生用桌面端考试，这套卷在桌面端打不开。请换一套。" + KEEPS),
    "mode": (
        409,
        "这名学生用桌面端考试，桌面端只在“警告并锁定”下开考。请先在监考页恢复，再换卷。" + KEEPS,
    ),
    "locked": (409, "这名学生的考试已锁定。请先在监考页处理，再换卷。" + KEEPS),
    "device": (409, "这名学生有未处理的设备冲突。请先在监考页处理，再换卷。" + KEEPS),
    "gap": (409, "这名学生有待核实的中断记录。请先在监考页核实，再换卷。" + KEEPS),
    "request_used": (409, "这次提交的编号已用于另一场换卷。请重新打开换卷面板。"),
    "not_saved": (503, "换卷没有保存成功。" + KEEPS + "可以再试一次。"),
}


class Refused(Exception):
    def __init__(self, code, message=None):
        super().__init__(code)
        self.code = code
        self.status, text = REFUSALS[code]
        self.message = message or text


@dataclass(frozen=True)
class Order:
    """What a teacher confirmed: the paper, and the progress of the student on that panel."""

    setup: setups.Setup
    name: str
    version: str
    request_id: str
    actor: int
    reason: str = ""
    template: int | None = None  # the exam whose papers and rules are copied


def new_request():
    """Names one confirmation of a teacher. Sent twice, it still replaces the paper once."""
    return secrets.token_hex(16)


def version(row):
    """Changes with every step of the student which the teacher should have seen."""
    facts = [row.id, row.status, row.current_section]
    for section in papers.SECTIONS:
        facts += [bool(getattr(row, f"{section}_{step}_at")) for step in ("started", "submitted")]
    return hashlib.sha256(json.dumps(facts).encode()).hexdigest()[:24]


def last_deadline(row):
    """When the time of the last section is up. None as long as that has not begun."""
    return getattr(row, f"{papers.configured(row.exam)[-1]}_deadline_at")


def over(row, now):
    """The time of the last section is up, but nobody has handed in yet.

    Saved listening and reading answers count from that moment on, whenever they are collected.
    Essays count once the page of the student hands them in, which it does by itself. When that
    fails, for example without a connection, the sitting is not finished and stays replaceable.
    """
    deadline = last_deadline(row)
    if not deadline or now < deadline:
        return None
    if papers.configured(row.exam)[-1] != "writing":
        return "time_up"
    return "collecting" if now < deadline + HAND_IN else None


def closed(row):
    """Why nothing can be arranged for this sitting any more, whatever the time. None when it can."""
    if row.status == MockExamSession.STATUS_SUBMITTED:
        return "submitted"
    if arrangement.replaced(row):
        return "already_replaced" if arrangement.after(row) else "void"
    if row.status != MockExamSession.STATUS_IN_PROGRESS:
        return "changed"
    profile = row.student_profile_id and db.session.get(StudentProfile, row.student_profile_id)
    return "unbound" if not profile or profile.is_deleted else None


def obstacle(row, now=None):
    """Why this sitting cannot be replaced, whatever the new paper is. None when it can."""
    if code := closed(row) or over(row, now or datetime.utcnow()):
        return code
    if len(arrangement.in_force(row)) > 1:
        return "several"
    return integrity.unresolved(db.session, row.exam_id, row.id)


def explain(row, code):
    """The refusal in words. Sittings under different names are hard to find, so name them."""
    text = REFUSALS[code][1]
    if code != "several":
        return text
    states = {MockExamSession.STATUS_SUBMITTED: "已交卷"}
    found = [
        f"{one.student_name}（场次 {one.id}，{states.get(one.status, '进行中')}"
        + ("）" if one.student_profile_id else "，未绑定档案）")
        for one in arrangement.in_force(row)
    ]
    return f"这名学生有 {len(found)} 个有效场次：{'、'.join(found)}。{text}"


def _check(row, order, now):
    if code := obstacle(row, now):
        raise Refused(code, explain(row, code))
    if order.version != version(row):
        raise Refused("changed")
    if order.setup.sections() != papers.configured(row.exam):
        raise Refused("sections")
    if order.setup.ids == setups.of_exam(row.exam).ids:
        raise Refused("same_papers")


def _defective(reason):
    message = f"新卷不能使用：{reason}。请换一套，或先改正题库。{KEEPS}" if reason else None
    return Refused("paper", message)


def _usable(row, exam, library, policy):
    """The papers as they would be fixed now: whole, and ready to start where the student sits."""
    try:
        found = papers.current(exam, library)
    except papers.Unavailable as error:
        raise _defective(error.reason) from error
    if reason := recordings.flaw(found):
        raise _defective(reason)
    if not papers.installed():
        raise Refused("not_ready")
    if integrity.installed(db.session):
        state = db.session.scalar(integrity._state_query(row.exam_id, row.id))
        if _sits_at_desktop(row, state):
            _usable_on_desktop(exam, policy)
    return found


def trouble(link, library):
    """What keeps the new sitting from starting, for the teacher who just arranged it, or None.

    The papers were whole then. The student's page waits without a clock and tries again.
    """
    row = db.session.get(MockExamSession, link.new_session_id)
    if row is None or arrangement.state(link) not in ("waiting", "received"):
        return None
    reason = recordings.obstacle(row.exam, library)
    return reason and (
        f"新卷现在不能正常开考：{reason}。学生还没有开始计时。"
        "请恢复文件或改正题库，学生的页面会自动重试；也可以到新场成绩页再换一套。"
    )


def _sits_at_desktop(row, state):
    """The open page tells. Before there is one, it is possible for users of the desktop app."""
    if state and state.current_page_id:
        return desktop_guard.on_desktop(state)
    return (
        practice_channel.admits(row.student_profile.user_id)
        and desktop_papers.supported(row.exam)
        and desktop_guard.policy_for(row)["mode"] == "enforce"
    )


def _usable_on_desktop(exam, policy):
    if desktop_guard.disabled() or not policy or policy["mode"] != "enforce":
        raise Refused("mode")
    try:
        if not desktop_papers.supported(exam):
            raise desktop_papers.Unavailable
        for section in desktop_papers.PATTERNS:
            desktop_papers.load(exam, section)
    except desktop_papers.Unavailable as error:
        raise Refused("channel") from error


def earlier(row, request_id):
    """The outcome of the same request, sent before. Reading it twice changes nothing."""
    link = db.session.scalar(select(MockExamReplacement).filter_by(request_id=request_id))
    if link and link.old_session_id != row.id:
        raise Refused("request_used")
    return link


def _rules(row, order):
    sources = [row.exam_id, *([order.template] if order.template else [])]
    return integrity.strictest_policy(db.session, sources)


def replace(row, order, library):
    """Retire this sitting in favour of a new one, once. The record is returned."""
    if not arrangement.enabled():
        raise Refused("disabled")
    if not arrangement.installed():
        raise Refused("not_installed")
    if link := earlier(row, order.request_id):
        return link
    root, created = current_app.root_path, []
    try:
        _check(row, order, datetime.utcnow())
        # Slow reads, such as the length of recordings, belong before the student has to wait.
        created = order.setup.store(root)
        exam = order.setup.exam(order.name, "", order.actor)
        _usable(row, exam, library, _rules(row, order))
        with arrivals.line_up([row]) as first:
            if not first:
                raise Refused("not_saved")
            link = _in_turn(sitting.locked(row), order, library)
            db.session.commit()
        return link
    except (SprintPaperError, SprintStoreError) as error:
        _undo(created)
        raise Refused("paper") from error
    except Refused:
        _undo(created)
        raise
    except (SQLAlchemyError, OSError) as error:
        _undo(created)
        current_app.logger.exception("Mock exam sitting was not replaced")
        raise Refused("not_saved") from error


def _in_turn(row, order, library):
    """Under the writer slot, and after everything which the student sent before."""
    if link := earlier(row, order.request_id):
        return link
    now = datetime.utcnow()  # waiting for the slot may have taken the rest of the exam time
    arrivals.complete(row)
    _check(row, order, now)
    if code := desktop_guard.settle(row, now):
        db.session.commit()  # the sitting goes on, and the proctor finds this on record
        raise Refused(code)
    order.setup.store(current_app.root_path)  # a failed attempt may have cleared it meanwhile
    return _carry_out(row, order, library, now)


def _undo(created):
    db.session.rollback()
    try:
        if created:
            sitting.begin_write()
            setups.discard(created)
    except (SQLAlchemyError, OSError):  # a paper nobody refers to does no harm
        current_app.logger.warning("Unused composed papers were left behind")
    finally:
        db.session.rollback()


def _carry_out(row, order, library, now):
    old = {"exam": row.exam_id, "ids": setups.of_exam(row.exam).ids, "papers": papers.versions(row)}
    exam = order.setup.exam(order.name, setups.unused_pincode(), order.actor)
    policy = _rules(row, order)
    found = _usable(row, exam, library, policy)
    db.session.add(exam)
    db.session.flush()
    if policy:
        integrity.add_policy(db.session, exam.id, policy, order.actor, now)
    successor = MockExamSession(
        exam_id=exam.id,
        student_name=row.student_profile.full_name,
        student_profile_id=row.student_profile_id,
        access_token=secrets.token_urlsafe(24),
        current_section=MockExamSession.SECTION_INTRO,
        started_at=now,
    )
    db.session.add(successor)
    integrity.retire(db.session, row.exam_id, row.id, row.current_section, order.actor, now)
    row.status = MockExamSession.STATUS_REPLACED
    db.session.flush()
    new = {
        "exam": exam.id,
        "ids": order.setup.ids,
        "papers": {section: papers.digest(paper) for section, paper in found.items()},
    }
    link = MockExamReplacement(
        old_session_id=row.id,
        new_session_id=successor.id,
        student_profile_id=row.student_profile_id,
        request_id=order.request_id,
        created_by=order.actor,
        reason=order.reason or None,
        papers_json=json.dumps({"old": old, "new": new}, ensure_ascii=False),
        created_at=now,
        sent_at=now,
    )
    db.session.add(link)
    db.session.flush()
    return link


def name_for(exam):
    """What the student reads: the same exam, marked once as replaced, however often it was."""
    base = re.sub(r"（换卷(?: \d+)?）$", "", exam.name)
    again = re.search(r"（换卷(?: (\d+))?）$", exam.name)
    suffix = f"（换卷 {int(again[1] or 1) + 1}）" if again else "（换卷）"
    return base[: 120 - len(suffix)] + suffix
