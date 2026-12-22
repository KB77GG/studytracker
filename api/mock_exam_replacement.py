"""One student gets another mock paper: the teacher's panel, and the way to the open page.

The teacher sends one request. The student's pages ask for the current arrangement themselves,
so no message service is involved. Rules and the transaction are in services/.
"""

import re
from datetime import datetime

from flask import (
    Blueprint,
    abort,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy.orm import joinedload
from werkzeug.datastructures import MultiDict

from api.exam_integrity import _admin_json
from api.mock_exam_admin import _can_manage
from api.mock_exam_student import _navigation_args, _runtime_session
from models import MockExam, MockExamSession, db
from services import desktop_exam
from services import exam_integrity as integrity
from services import mock_exam_arrangement as arrangement
from services import mock_exam_history as history
from services import mock_exam_paper_copy as papers
from services import mock_exam_recordings as recordings
from services import mock_exam_replacement as replacement
from services import mock_exam_review_workflow as workflow
from services import mock_exam_setup as setups
from services.exam_sprint_catalog import load_sprint_catalog
from services.exam_sprint_papers import SprintPaperError
from services.mock_exam_library import load as library
from services.mock_exam_review import local_time_text
from services.web_privacy import no_store

mock_exam_replacement_bp = Blueprint("mock_exam_replacement", __name__)
_ADMIN = "/admin/mock-exams/<int:exam_id>/sessions/<int:session_id>"
_STUDENT = "/api/exam/<int:exam_id>/session/<token>"
_REQUEST = re.compile(r"[a-f0-9]{32}")
_SECTIONS = {"listening": "听力", "reading": "阅读", "writing": "写作"}
_MODES = {"off": "不监考", "monitor": "仅记录", "enforce": "警告并锁定"}
WAITS = " · 录音待核"


@mock_exam_replacement_bp.after_request
def _private(response):
    return no_store(response)


@mock_exam_replacement_bp.errorhandler(replacement.Refused)
def _refused(refusal):
    return jsonify(ok=False, code=refusal.code, error=refusal.message), refusal.status


# ---- Teacher ----


def _sitting(exam_id, session_id):
    if not _can_manage(current_user):
        abort(403)
    return MockExamSession.query.filter_by(id=session_id, exam_id=exam_id).first_or_404()


def delivery(link):
    """What the teacher sees of a replacement. "Received" only ever follows from a receipt."""
    row = db.session.get(MockExamSession, link.new_session_id)
    state = arrangement.state(link)
    result = {
        "state": state,
        "text": arrangement.DELIVERY[state],
        "request_id": link.request_id,
        "sent_at": local_time_text(link.sent_at),
        "sent_count": link.sent_count,
        "received_at": local_time_text(link.received_at),
        "reason": link.reason or "",
    }
    if row is None:
        return result
    return result | {
        "session_id": row.id,
        "exam_id": row.exam_id,
        "exam_name": row.exam.name,
        "pincode": row.exam.pincode,
        "started_at": local_time_text(row.listening_started_at),
        "entry_url": url_for("mock_exam_login", exam_id=row.exam_id),
        "results_url": url_for("mock_exam_admin.exam_sessions", exam_id=row.exam_id),
        "monitor_url": url_for("exam_integrity.dashboard", exam_id=row.exam_id),
    }


def _delivery(link):
    """``delivery`` for the one sitting on the panel, with what keeps it from starting."""
    return delivery(link) | {"trouble": replacement.trouble(link, library)} if link else None


def describe(rows, sessions):
    """Add to each summary of a list which other sittings of the student belong to it."""
    links = arrangement.links(sessions)
    several = arrangement.crowded(sessions, {number for number in links if links[number][1]})
    duplicates = arrangement.duplicates(sessions)
    for row, session in zip(rows, sessions, strict=True):
        after, before = links[session.id]
        row["replacement"] = delivery(after) if after else None
        row["replaces"] = _named(before.old_session_id) if before else None
        row["several"] = session.id in several
        row["duplicate"] = None
        if (record := duplicates.get(session.id)) and not after:
            row["duplicate"] = {"reason": record.reason, "kept": _named(record.kept_session_id)}
            row["status_text"] = "重复场次 · 已作废"
        row["replaceable"] = (
            arrangement.enabled() and session.status == MockExamSession.STATUS_IN_PROGRESS
        )
    return rows


def _named(number):
    row = db.session.get(MockExamSession, number)
    if row is None:
        return None
    return {
        "id": row.id,
        "exam_name": row.exam.name,
        "url": url_for(
            "mock_exam_admin.exam_session_detail", exam_id=row.exam_id, session_id=row.id
        ),
    }


def _options():
    catalog = current_app.extensions["mock_exam_catalog"]
    options = {section: catalog[section]() for section in _SECTIONS}
    for option in options["listening"]:
        if recordings.unchecked(library("listening", option["id"]) or {}):
            option["label"] += WAITS
    return options


def _templates(row, labels):
    """Configured exams with the same sections, except this one and other students' own ones."""
    rows = MockExam.query.order_by(MockExam.created_at.desc()).limit(200).all()
    own = arrangement.reserved_exams()
    sections = papers.configured(row.exam)
    return [
        {
            "id": exam.id,
            "name": exam.name,
            "papers": [
                {
                    "section": section,
                    "id": test_id,
                    "label": labels[section].get(test_id, test_id),
                    "minutes": getattr(exam, f"{section}_minutes"),
                }
                for section, test_id in setups.of_exam(exam).ids.items()
            ],
        }
        for exam in rows
        if exam.id != row.exam_id and exam.id not in own and papers.configured(exam) == sections
    ]


def _catalogs():
    root = current_app.root_path
    return {section: load_sprint_catalog(root, section) for section in ("listening", "reading")}


@mock_exam_replacement_bp.get(_ADMIN + "/replace")
@login_required
def panel(exam_id, session_id):
    """The panel on its own: both the results and the proctoring page put it in a dialog."""
    row = _sitting(exam_id, session_id)
    link = arrangement.after(row)
    code = None if link else replacement.obstacle(row)
    context = {"row": row, "exam": row.exam, "link": _delivery(link)}
    context["refusal"] = replacement.explain(row, code) if code else None
    context["several"] = code == "several" and arrangement.enabled()
    if link or code or not arrangement.enabled():
        return render_template("admin/_mock_exam_replace.html", **context, choices=None)
    options = _options()
    labels = {section: {o["id"]: o["label"] for o in found} for section, found in options.items()}
    policy = integrity.strictest_policy(db.session, [exam_id])
    return render_template(
        "admin/_mock_exam_replace.html",
        **context,
        choices=options,
        catalogs=_catalogs(),
        labels=labels,
        waiting=any(label.endswith(WAITS) for label in labels["listening"].values()),
        section_names=_SECTIONS,
        sections=papers.configured(row.exam),
        current=setups.of_exam(row.exam),
        overdue=bool(row.writing_deadline_at and datetime.utcnow() >= row.writing_deadline_at),
        templates=_templates(row, labels),
        mode=_MODES[policy["mode"] if policy else "off"],
        version=replacement.version(row),
        request_id=replacement.new_request(),
    )


@mock_exam_replacement_bp.get(_ADMIN + "/replace/history")
@login_required
def known_papers(exam_id, session_id):
    """Papers this student is known to have done or opened. A hint only, loaded separately."""
    row = _sitting(exam_id, session_id)
    if not row.student_profile:
        return jsonify(ok=True, papers={})
    return jsonify(ok=True, papers=history.contacts(row.student_profile))


def _form(data):
    fields = data.get("form")
    if not isinstance(fields, dict) or len(fields) > 40:
        abort(400)
    for value in fields.values():
        if not all(isinstance(v, str) for v in (value if isinstance(value, list) else [value])):
            abort(400)
    return MultiDict(fields)


def _setup(row, data):
    """(papers, id of the exam they are copied from)."""
    if data.get("mode") == "template":
        template = data.get("template")
        exam = db.session.get(MockExam, template) if type(template) is int else None
        if exam is None or arrangement.reserved(exam.id):
            raise replacement.Refused("paper", "这份配卷已经不能使用。请重新选择。")
        return setups.of_exam(exam), exam.id
    if data.get("mode") != "choose":
        abort(400)
    try:
        kept = setups.of_exam(row.exam)
        form = _form(data)
        return setups.from_form(form, current_app.root_path, _catalogs(), library, kept), None
    except SprintPaperError as error:
        raise replacement.Refused("paper", str(error) + replacement.KEEPS) from error


@mock_exam_replacement_bp.post(_ADMIN + "/replace")
@login_required
def replace(exam_id, session_id):
    row = _sitting(exam_id, session_id)
    data = _admin_json(limit=16384)
    number, seen = data.get("request_id"), data.get("version")
    reason = data.get("reason", "")
    if not isinstance(number, str) or not _REQUEST.fullmatch(number):
        abort(400)
    if not isinstance(seen, str) or not isinstance(reason, str) or len(reason) > 200:
        abort(400)
    link = arrangement.installed() and replacement.earlier(row, number)
    if not link:
        setup, template = _setup(row, data)
        order = replacement.Order(
            setup=setup,
            name=replacement.name_for(row.exam),
            version=seen,
            request_id=number,
            actor=current_user.id,
            reason=reason.strip(),
            template=template,
        )
        link = replacement.replace(row, order, library)
    return jsonify(ok=True, replacement=_delivery(link))


@mock_exam_replacement_bp.get(_ADMIN + "/replacement")
@login_required
def status(exam_id, session_id):
    """Also the answer to "did my request arrive?" after a timeout."""
    link = arrangement.after(_sitting(exam_id, session_id))
    return jsonify(ok=True, replacement=_delivery(link))


@mock_exam_replacement_bp.post(_ADMIN + "/replacement/resend")
@login_required
def resend(exam_id, session_id):
    row = _sitting(exam_id, session_id)
    _admin_json()
    if not arrangement.resend(row):
        return jsonify(ok=False, error="学生已经收到，或安排刚刚有变化。请刷新后查看。"), 409
    return jsonify(ok=True, replacement=_delivery(arrangement.after(row)))


# ---- Student ----


def void_page(row):
    """Instead of any page of a sitting which was replaced."""
    if arrangement.follow(row):
        return redirect(_onward(row))
    duplicate = arrangement.void_code(row) == "duplicate"
    return no_store(render_template("exam/replaced.html", exam=row.exam, duplicate=duplicate)), 410


def _onward(row):
    return url_for("mock_exam_replacement.current_sitting", session_id=row.id, **_navigation_args())


@mock_exam_replacement_bp.get("/practice/mock-exams/<int:session_id>/current")
def current_sitting(session_id):
    """The way from any earlier sitting to the one in force, for its student alone."""
    row = db.session.get(MockExamSession, session_id)
    current = arrangement.follow(row) if row else None
    if current is None:
        return redirect(url_for("practice_library"))
    page = "mock_exam_process"
    return redirect(
        url_for(page, exam_id=current.exam_id, token=current.access_token, **_navigation_args())
    )


@mock_exam_replacement_bp.get(_STUDENT + "/current")
def ask(exam_id, token):
    """Open exam pages ask this every few seconds, so an ordinary answer is one short read."""
    status = db.session.execute(
        db.select(MockExamSession.status).filter_by(exam_id=exam_id, access_token=token)
    ).scalar()
    if status is None:
        return jsonify(ok=False, error="session_not_found"), 404
    if status != MockExamSession.STATUS_REPLACED:
        return jsonify(ok=True, replaced=False)
    row = MockExamSession.query.filter_by(exam_id=exam_id, access_token=token).one()
    own = arrangement.follow(row)
    page = url_for("mock_exam_process", exam_id=exam_id, token=token, **_navigation_args())
    return jsonify(
        ok=True,
        replaced=True,
        duplicate=arrangement.void_code(row) == "duplicate",
        next_url=_onward(row) if own else page,
    )


@mock_exam_replacement_bp.post(_STUDENT + "/received")
def received(exam_id, token):
    _exam, row, error = _runtime_session(exam_id, token)
    if error:
        return jsonify(ok=False, error=error[0]), error[1]
    if not request.is_json:
        return jsonify(ok=False, error="json_required"), 415
    if not arrangement.confirm(row):
        return jsonify(ok=False, error="not_current"), 409
    return jsonify(ok=True)


def announcement(profile):
    """For the study desks: the new preparation page which this student has not seen yet."""
    found = arrangement.waiting(profile.id)
    if not found:
        return None
    link, row = found
    if getattr(request, "desktop_admitted", False):
        url = url_for("practice_desktop.exam", sid=row.id) if desktop_exam.stage(row) else None
    elif workflow.can_student_view_session(row, profile):
        url = url_for("mock_exam_replacement.current_sitting", session_id=link.old_session_id)
    else:
        url = None
    return {"url": url, "sent": link.sent_count} if url else None


@mock_exam_replacement_bp.app_template_global()
def mock_exam_watch(exam_id=None, token=None, section=None):
    """What a page needs to notice a replacement, or None when it need not look."""
    if token is None:
        return arrangement.enabled()
    row = (
        MockExamSession.query.options(joinedload(MockExamSession.exam))
        .filter_by(exam_id=exam_id, access_token=token)
        .first()
    )
    arrived = bool(row and section == "process" and arrangement.before(row))
    if not row or not (arrangement.enabled() or arrived):
        return None
    return {
        "current_url": url_for(
            "mock_exam_replacement.ask", exam_id=exam_id, token=token, **_navigation_args()
        ),
        "received_url": (
            url_for("mock_exam_replacement.received", exam_id=exam_id, token=token)
            if arrived
            else None
        ),
        "note": arrangement.NOTICE if arrived and not row.listening_started_at else "",
    }
