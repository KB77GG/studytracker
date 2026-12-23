"""Several sittings of one student which all count: a teacher compares them and voids the extra ones.

They stem from the time when entering under a new name opened a second sitting. Only a person can
tell which one the student really sat, so nothing here chooses or guesses, and nothing is deleted.
A void sitting keeps its answers and its proctoring record, see ``MockExamDuplicate``.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from flask import current_app
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from models import MockExamDuplicate, MockExamReview, MockExamSession, User, db
from services import desktop_exam_guard as desktop_guard
from services import exam_integrity as integrity
from services import mock_exam_arrangement as arrangement
from services import mock_exam_arrivals as arrivals
from services import mock_exam_paper_copy as papers
from services import mock_exam_replacement as replacement
from services import mock_exam_runtime as runtime
from services import mock_exam_saves as saves
from services import mock_exam_sitting as sitting
from services.mock_exam_review import local_time_text

NOTHING = "没有作废任何场次。"
NAMES = {"listening": "听力", "reading": "阅读", "writing": "写作"}
MODES = {"off": "不监考", "monitor": "仅记录", "enforce": "警告并锁定"}
PENDING = {"locked": "已锁定", "device": "设备冲突待处理", "gap": "中断待核实"}
WHY_NOT = {
    "submitted": "已经交卷",
    "changed": "状态刚刚有变化",
    "already_replaced": "已经换过卷",
    "void": "已经作废",
    "unbound": "没有绑定学生档案，不能确认是谁的考试",
    "time_up": "最后一科的时间已到，按考完处理",
    "locked": "考试已锁定，要先在监考页处理",
    "device": "有未处理的设备冲突，要先在监考页处理",
    "gap": "有待核实的中断记录，要先在监考页核实",
}
WRITTEN = (
    "listening_answers_json",
    "reading_answers_json",
    "writing_essay_task1",
    "writing_essay_task2",
)
RECENT = timedelta(minutes=5)
NEWS = "这名学生的场次刚刚有变化，请看过最新情况后再决定。"


@dataclass(frozen=True)
class Order:
    """What a teacher confirmed: the sitting to keep, and one reason for each to declare void."""

    keep: int
    version: str
    reasons: dict
    actor: int


def obstacle(row, now):
    """Why this sitting cannot be declared void here, or None.

    With the time of the last section it is over, whether or not the essays were handed in. That
    is stricter than for a new paper, see ``replacement.over``: this sitting may be the one which
    the student really sat.
    """
    deadline = replacement.last_deadline(row)
    return (
        replacement.closed(row)
        or ("time_up" if deadline and now >= deadline else None)
        or integrity.unresolved(db.session, row.exam_id, row.id)
    )


def version(found, keep):
    """Changes with everything the teacher compared.

    The student may go on writing in the sitting to keep: a page which saves every few seconds
    would let no teacher finish, and nothing is lost there. In any other one each save is news,
    even if the answers read the same again in the end.
    """
    facts = [keep]
    for row in found:
        facts += [replacement.version(row), row.student_profile_id, row.student_name]
        if row.id != keep:
            facts += [saves.of(row)[0], *(getattr(row, name) for name in WRITTEN)]
    return hashlib.sha256(json.dumps(facts).encode()).hexdigest()[:24]


# ---- What the teacher compares ----


def compare(row, now=None):
    """The facts about each sitting which counts for this student, for the panel."""
    now = now or datetime.utcnow()
    found = arrangement.in_force(row)
    return [_facts(one, now) | {"version": version(found, one.id)} for one in found]


def _facts(row, now):
    state = policy = None
    if integrity.installed(db.session):
        state = db.session.scalar(integrity._state_query(row.exam_id, row.id))
        policy = db.session.scalar(integrity._policy_query(row.exam_id))
    did, seen = _did(row), state.last_seen_at if state else None
    begun = [getattr(row, f"{section}_started_at") for section in NAMES]
    code = obstacle(row, now)
    running = row.status == MockExamSession.STATUS_IN_PROGRESS
    return {
        "id": row.id,
        "exam_id": row.exam_id,
        "exam": row.exam.name + ("" if row.exam.is_active else "（已停用）"),
        "moved": arrangement.before(row) is not None,
        "name": row.student_name,
        "profile": row.student_profile.full_name if row.student_profile_id else "",
        "stage": _stage(row),
        "entered": local_time_text(row.started_at),
        "begun": local_time_text(min(filter(None, begun), default=None)),
        "did": f"{local_time_text(did[0])} {did[1]}" if did else "",
        "seen": local_time_text(seen),
        "progress": [_progress(row, section, now) for section in papers.configured(row.exam)],
        "proctoring": _proctoring(row, state, policy),
        "in_use": running and any(at and now - at < RECENT for at in (did and did[0], seen)),
        "keepable": bool(row.student_profile_id),
        "why_not": WHY_NOT[code] if code else "",
        "running": running,
    }


def _stage(row):
    if row.status != MockExamSession.STATUS_SUBMITTED:
        return f"进行中 · {NAMES.get(row.current_section, '章节页')}"
    published = row.review and row.review.status == MockExamReview.STATUS_PUBLISHED
    return "已交卷 · 成绩已发布" if published else "已交卷"


def _amount(row, section):
    """What has been saved of a section: answers, or the words of both essays."""
    if section == "writing":
        return row.writing_task1_words or 0, row.writing_task2_words or 0
    return (sum(map(bool, runtime.parse_draft(row, section).values())),)


def _did(row):
    """The last thing on record which the student did in this sitting: (when, what), or None."""
    found = [(saves.of(row)[1], "保存答案")]
    for section, name in NAMES.items():
        later = "，之后保存过答案，时间没有记录" if any(_amount(row, section)) else ""
        found.append((getattr(row, f"{section}_started_at"), f"开始{name}{later}"))
        found.append((getattr(row, f"{section}_submitted_at"), f"交{name}"))
    return max(((at, what) for at, what in found if at), default=None)


def _progress(row, section, now):
    name, deadline = NAMES[section], getattr(row, f"{section}_deadline_at")
    if not getattr(row, f"{section}_started_at"):
        return f"{name}未开始"
    handed_in = getattr(row, f"{section}_submitted_at")
    if section == "writing":
        amount = "{} + {} 词".format(*_amount(row, section))
    elif not handed_in:
        amount = "已填 {} 处".format(*_amount(row, section))
    elif getattr(row, f"{section}_total") is None:
        amount = "待核对判分"
    else:
        amount = f"{getattr(row, f'{section}_correct')}/{getattr(row, f'{section}_total')}"
    if handed_in:
        return f"{name}已交，{amount}"
    return f"{name}{'时间已到' if deadline and deadline <= now else '进行中'}，{amount}"


def _proctoring(row, state, policy):
    parts = [MODES[policy.mode if policy else "off"]]
    if state:
        parts.append(f"离开 {state.leave_count} 次")
        if state.exempt:
            parts.append("本场豁免")
        if code := integrity.unresolved(db.session, row.exam_id, row.id):
            parts.append(PENDING[code])
    return " · ".join(parts)


def voided(row):
    """[(record, sitting, name of the teacher)] declared void earlier in favour of the same one."""
    if not arrangement.installed(MockExamDuplicate):
        return []
    current = {one.id for one in arrangement.in_force(row)}
    found = db.session.execute(
        select(MockExamDuplicate, MockExamSession, User)
        .join(MockExamSession, MockExamSession.id == MockExamDuplicate.void_session_id)
        .outerjoin(User, User.id == MockExamDuplicate.created_by)
        .where(MockExamDuplicate.student_profile_id == row.student_profile_id)
        .order_by(MockExamDuplicate.created_at.desc())
    )
    return [
        (record, one, (user.display_name or user.username) if user else "")
        for record, one, user in found
        if (last := arrangement.latest(one)) and last.id in current
    ]


# ---- What the teacher confirms ----


def _refused(code, text):
    return replacement.Refused(code, text + NOTHING)


def void(row, order):
    """Declare these sittings of one student void, all of them or none."""
    if not arrangement.enabled():
        raise _refused("disabled", "换卷功能没有开启，不能作废场次。")
    if not (arrangement.installed(MockExamDuplicate) and saves.installed()):
        raise _refused("not_installed", "作废场次所需的数据表还没有建立，请联系技术人员。")
    try:
        with arrivals.line_up(arrangement.in_force(row)) as first:
            if not first:
                raise _refused("not_saved", "学生刚发来的答案还没有保存完，请过几秒再试。")
            _carry_out(sitting.locked(row), order)
            db.session.commit()
    except replacement.Refused:
        db.session.rollback()
        raise
    except SQLAlchemyError as error:
        db.session.rollback()
        current_app.logger.exception("Duplicate mock exam sittings were not declared void")
        raise _refused("not_saved", "没有保存成功，可以再试一次。") from error


def _carry_out(row, order):
    now = datetime.utcnow()
    found = {one.id: one for one in arrangement.in_force(row)}
    if any([arrivals.complete(found[number]) for number in order.reasons if number in found]):
        db.session.commit()  # they belong to the record, and the teacher has not seen them yet
        raise _refused("changed", NEWS)
    _check(found, order, now)
    for number in order.reasons:
        if code := desktop_guard.settle(found[number], now):
            db.session.commit()  # the sitting goes on, and the proctor finds this on record
            raise _not_void(number, code)
    for number, reason in order.reasons.items():
        _retire(found[number], order, reason, now)


def _not_void(number, code):
    return _refused(code, f"场次 {number} 不能作废：{WHY_NOT[code]}。")


def _check(found, order, now):
    if version(found.values(), order.keep) != order.version:
        raise _refused("changed", NEWS)
    kept = found.get(order.keep)
    if kept is None or order.keep in order.reasons or not order.reasons.keys() <= found.keys():
        raise _refused("changed", "要保留或作废的场次对不上，请重新核对。")
    if not kept.student_profile_id:
        raise _refused("unbound", f"场次 {kept.id} 不能保留：{WHY_NOT['unbound']}。")
    for number in order.reasons:
        if code := obstacle(found[number], now):
            raise _not_void(number, code)


def _retire(row, order, reason, now):
    integrity.retire(
        db.session, row.exam_id, row.id, row.current_section, order.actor, now, "duplicate"
    )
    row.status = MockExamSession.STATUS_REPLACED
    db.session.merge(
        MockExamDuplicate(
            void_session_id=row.id,
            kept_session_id=order.keep,
            student_profile_id=row.student_profile_id,
            created_by=order.actor,
            reason=reason,
            created_at=now,
        )
    )
