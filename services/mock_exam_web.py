"""Opening, starting and handing in the sections of a web mock exam.

Routes check who is asking and turn the outcome into a response. Every change of a sitting is
decided here on its row as it stands under the writer slot, see ``mock_exam_sitting``, after all
requests for the same sitting which arrived earlier, see ``mock_exam_arrivals``.

Waiting is not the student's time: a clock starts once the slot is held, and what the student
sends is late only when it arrived after the deadline.
"""

from contextlib import contextmanager, suppress
from datetime import datetime, timedelta

from flask import current_app
from sqlalchemy.exc import SQLAlchemyError

from models import MockExamSession, db
from services import mock_exam_arrangement as arrangement
from services import mock_exam_arrivals as arrivals
from services import mock_exam_media as media
from services import mock_exam_paper_check as check
from services import mock_exam_paper_copy as papers
from services import mock_exam_review_workflow as workflow
from services import mock_exam_runtime as runtime
from services import mock_exam_saves as saves
from services import mock_exam_sitting as sitting
from services import mock_exam_writing as writing

# The exam pages show ``error`` as it comes, so it says what to do next.
REFUSALS = {
    "exam_inactive": (403, "老师已暂停本场模考，暂时不能开始这一科。请联系老师。"),
    "paper_unavailable": (404, "本场试卷目前不完整，还没有开始计时。请联系老师。"),
    "paper_changed": (409, "试卷刚刚更新，还没有开始计时。请刷新页面，看到新试卷后再开始。"),
    "page_outdated": (409, "本场已经在别处开始，这个页面的试卷已过期。请刷新页面继续作答。"),
    "recording_missing": (
        503,
        "听力录音暂时不能播放，还没有开始计时。请告诉老师，恢复后再点重新检查。",
    ),
    "paper_not_kept": (503, "本场试卷暂时无法保存，还没有开始计时。请稍后重试。"),
    "paper_damaged": (503, "本场试卷暂时无法读取，这一科还没有开始计时。请联系老师。"),
    "paper_unreadable": (
        503,
        "本场试卷暂时无法读取。已保存的答案和截止时间不变，请联系老师。",
    ),
    "not_saved": (503, "暂时无法保存，答案还在这个页面上。请稍后重试。"),
    "replaced": (409, "老师已为你更换试卷，这一场不计成绩，也不再保存。请等待页面跳转。"),
    "duplicate": (409, "这一场是重复的，老师已停用，不计成绩，也不再保存。请等待页面跳转。"),
    "section_already_submitted": (409, "这一科已经交卷。"),
    "section_not_available": (409, "现在还不能开始这一科。"),
    "section_not_active": (409, "这一科没有在进行。请返回模考首页查看进度。"),
}


class Refused(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code if code in REFUSALS else "paper_unavailable"
        self.status, self.message = REFUSALS[self.code]

    def json(self):
        return {"ok": False, "error": self.message, "code": self.code}


def _refused(refusal):
    if reason := getattr(refusal, "reason", ""):
        current_app.logger.warning("Mock exam paper cannot be used: %s", reason)
    return Refused(refusal.code)


@contextmanager
def _writing(row, failure):
    """All or nothing. What the clock and the papers have in common is one transaction."""
    if not arrivals.turn(row):
        raise Refused(failure)
    try:
        yield
    except (papers.Unavailable, Refused) as refusal:
        db.session.rollback()
        raise _refused(refusal) from refusal
    except ValueError:
        db.session.rollback()
        raise
    except (SQLAlchemyError, OSError) as error:
        db.session.rollback()
        current_app.logger.exception("Mock exam sitting was not changed")
        raise Refused(failure) from error


def _draft(section, answers):
    """As it may be stored, which also limits its size. ValueError for unusable answers."""
    if section not in runtime.OBJECTIVE_SECTIONS:
        return [writing.clean_essay(essay) for essay in answers]
    runtime.draft_payload(answers)
    return answers


@contextmanager
def _receiving(row, section, answers, sent):
    """Answers which arrived in time are not lost when the database is too busy to take them."""
    token, arrived = row.access_token, arrivals.arrived()
    deadline = getattr(row, f"{section}_deadline_at")
    try:
        with _writing(row, "not_saved"):
            yield arrived
    except Refused as refusal:
        if refusal.code == "not_saved" and deadline and arrived < deadline:
            with suppress(ValueError):
                arrivals.remember(token, section, _draft(section, answers), arrived, sent)
        raise


def refuse_void(row):
    if arrangement.replaced(row):
        raise Refused(arrangement.void_code(row))


def _locked(row):
    row = sitting.locked(row)
    refuse_void(row)
    return row


def open_section(row, section, library):
    """(paper, version of the set) to show, or (None, None) once the section has been collected.

    Listening starts later, by its own request, so its page only displays a candidate. The other
    sections start their clock by opening.
    """
    if not getattr(row, f"{section}_started_at"):
        if section == "listening" and not papers.begun(row):
            return _candidate(row, library)
        row = _begin(row, section, library)
    elif section in runtime.OBJECTIVE_SECTIONS and collect_expired(row, section, library):
        return None, None
    paper = papers.load(row, section, library).content
    if not paper or not check.opens(section, paper):
        raise Refused("paper_unreadable")
    return paper, None


def _require_open_exam(row):
    """A session link outlives admission. Recheck under the writer slot before a new clock."""
    if not row.exam.is_active:
        raise Refused("exam_inactive")


def _candidate(row, library):
    _require_open_exam(row)
    try:
        found = papers.current(row.exam, library)
    except papers.Unavailable as refusal:
        raise _refused(refusal) from refusal
    return found["listening"], papers.set_version(found)


def _begin(row, section, library):
    with _writing(row, "paper_not_kept"):
        row = _locked(row)
        if not getattr(row, f"{section}_started_at"):
            _require_open_exam(row)
            if section not in papers.versions(row):
                papers.bind(row, papers.current(row.exam, library, [section]))
            papers.secure(row, section, library)
            now = datetime.utcnow()
            if section == "writing":
                row.writing_started_at = now
                row.writing_deadline_at = now + timedelta(minutes=row.exam.writing_minutes)
                row.current_section = section
            else:
                runtime.start_section(row, section, getattr(row.exam, f"{section}_minutes"), now)
        db.session.commit()
    return row


def start_listening(row, version, audio_seconds, library):
    """Start the clock for exactly the papers which the page displays."""
    with _writing(row, "paper_not_kept"):
        row = _locked(row)
        if row.listening_submitted_at:
            raise Refused("section_already_submitted")
        if row.current_section not in {"intro", "listening"}:
            raise Refused("section_not_available")
        if not row.listening_started_at or not row.listening_deadline_at:
            _require_open_exam(row)
        if row.listening_started_at:
            bound = papers.versions(row)
            if bound and version != papers.digest(bound):
                raise Refused("page_outdated")
        else:
            newest = papers.current(row.exam, library)
            if version != papers.set_version(newest):
                raise Refused("paper_changed")
            if media.lost_sound(newest["listening"]):
                raise Refused("recording_missing")
            papers.bind(row, newest)
        seconds = runtime.listening_runtime_seconds(row.exam.listening_minutes, audio_seconds)
        clock = runtime.start_section_seconds(row, "listening", seconds)
        db.session.commit()
    return clock


def close_audio(row):
    with _writing(row, "not_saved"):
        row = _locked(row)
        if row.listening_submitted_at:
            raise Refused("section_already_submitted")
        if row.current_section != "listening" or not row.listening_started_at:
            raise Refused("section_not_active")
        deadline = runtime.close_listening_to_review_window(row)
        db.session.commit()
    return deadline


def _active(row, section):
    row = _locked(row)
    if getattr(row, f"{section}_submitted_at"):
        raise Refused("section_already_submitted")
    if not getattr(row, f"{section}_started_at") or row.current_section != section:
        raise Refused("section_not_active")
    return row


def collect_expired(row, section, library):
    """Take what was saved in time. True when the section is, or already was, handed in."""
    if not runtime.deadline_expired(row, section):
        return False
    with _writing(row, "not_saved"):
        row = _locked(row)
        arrivals.catch_up(row, section)
        paper = papers.marking(row, section, library)
        runtime.finalize_expired_section(row, row.exam, section, paper)
        _finish(row, section)
    return True


def _finish(row, section):
    if row.status == MockExamSession.STATUS_SUBMITTED:
        workflow.ensure_review_draft(row)
    token = row.access_token
    db.session.commit()
    arrivals.forget(token, section)


def read_draft(row, section):
    """(answers, whether they are stored): what counts as long as nothing else is sent."""
    if not arrivals.turn(row):
        raise Refused("not_saved")
    db.session.refresh(row)
    if (newest := arrivals.unsaved(row, section)) is not None:
        return newest, False
    return runtime.parse_draft(row, section), True


def save_draft(row, section, answers, library, sent=None):
    """(row, saved). An expired section is handed in instead. ValueError for unusable answers.

    ``sent``: its number, see ``mock_exam_arrivals``. What was overtaken by something newer is
    done with once that is stored.
    """
    with _receiving(row, section, answers, sent) as arrived:
        row = _active(row, section)
        token = row.access_token
        if arrivals.overtaken(token, section, sent):
            arrivals.catch_up(row, section)
            saved = not runtime.deadline_expired(row, section, arrived)
        else:
            saved = runtime.save_draft(row, section, answers, arrived)
            if saved:
                saves.add(row, arrived)
        if saved:
            db.session.commit()
            arrivals.written(token, section, arrived, sent)
        else:
            db.session.rollback()
    if not saved:
        collect_expired(row, section, library)
    return row, saved


def submit_objective(row, section, answers, seconds, library, sent=None):
    """Mark the answers, or keep them for a teacher when the paper cannot be proven."""
    with _receiving(row, section, answers, sent) as arrived:
        row = _locked(row)
        if getattr(row, f"{section}_submitted_at"):
            db.session.rollback()
            return {"already_submitted": True}
        row = _active(row, section)
        arrivals.catch_up(row, section)
        answers, late = runtime.submission_answers(row, section, answers, arrived)
        paper = papers.marking(row, section, library)
        grade = runtime.grade_objective_section(paper, answers, section) if paper else {}
        writes = bool(row.exam.writing_test_id)
        runtime.persist_section_grade(
            row, section, grade, answers, seconds, late, has_writing=writes, now=arrived
        )
        _finish(row, section)
    return {"result": grade, "auto_submitted": late, "pending_check": not paper}


def save_writing(row, essays, sent=None):
    token = row.access_token
    with _receiving(row, "writing", essays, sent) as arrived:
        row = _locked(row)
        if row.writing_submitted_at:
            db.session.rollback()
            return {"already_submitted": True}
        row = _active(row, "writing")
        if arrivals.overtaken(token, "writing", sent):
            arrivals.catch_up(row, "writing")
        else:
            writing.apply_writing_draft(row, *essays)
            saves.add(row, arrived)
        counts = {"task1_words": row.writing_task1_words, "task2_words": row.writing_task2_words}
        db.session.commit()
        arrivals.written(token, "writing", arrived, sent)
    return counts


def submit_writing(row, essays, seconds):
    """The essays are not marked here: a teacher reviews them."""
    with _receiving(row, "writing", essays, None) as now:
        row = _locked(row)
        if row.writing_submitted_at:
            db.session.rollback()
            return {"already_submitted": True}
        row = _active(row, "writing")
        late = writing.is_auto_submitted(row.writing_deadline_at, now)
        counts = writing.finalize_writing_submission(row, *essays, seconds, late, now=now)
        row.current_section = MockExamSession.SECTION_FINISHED
        row.status = MockExamSession.STATUS_SUBMITTED
        row.finished_at = now
        _finish(row, "writing")
    return {"result": counts, "auto_submitted": late}
