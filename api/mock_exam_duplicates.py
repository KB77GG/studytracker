"""The teacher's panel for a student with several sittings which count. Rules are in services/."""

import re

from flask import Blueprint, abort, jsonify, render_template, request, url_for
from flask_login import current_user, login_required

from api.exam_integrity import _admin_json
from api.mock_exam_replacement import _refused, _sitting
from services import mock_exam_arrangement as arrangement
from services import mock_exam_arrivals as arrivals
from services import mock_exam_duplicates as duplicates
from services import mock_exam_replacement as replacement
from services.mock_exam_review import local_time_text
from services.web_privacy import no_store

mock_exam_duplicates_bp = Blueprint("mock_exam_duplicates", __name__)
_PATH = "/admin/mock-exams/<int:exam_id>/sessions/<int:session_id>/duplicates"
_ANSWERS = re.compile(r".+/(?:draft|save|submit)[-/\w]*")
_VERSION = re.compile(r"[a-f0-9]{24}")

mock_exam_duplicates_bp.register_error_handler(replacement.Refused, _refused)


@mock_exam_duplicates_bp.after_request
def _private(response):
    return no_store(response)


@mock_exam_duplicates_bp.after_app_request
def _note_answers(response):
    """Every page of an exam sends its answers through the line of arrivals."""
    place = request.environ.get(arrivals.PLACE)
    if place and place.at and response.status_code == 200 and _ANSWERS.fullmatch(request.path):
        for number in filter(str.isdecimal, place.names):
            duplicates.note(int(number), place.at)
    return response


def _detail(row):
    page = "mock_exam_admin.exam_session_detail"
    return url_for(page, exam_id=row["exam_id"], session_id=row["id"])


@mock_exam_duplicates_bp.get(_PATH)
@login_required
def panel(exam_id, session_id):
    row = _sitting(exam_id, session_id)
    found = duplicates.compare(row) if row.student_profile_id else []
    return render_template(
        "admin/_mock_exam_duplicates.html",
        row=row,
        sittings=[one | {"url": _detail(one)} for one in found],
        voided=[
            {
                "id": one.id,
                "exam": one.exam.name,
                "url": _detail({"id": one.id, "exam_id": one.exam_id}),
                "kept": record.kept_session_id,
                "reason": record.reason,
                "by": teacher,
                "at": local_time_text(record.created_at),
            }
            for record, one, teacher in (duplicates.voided(row) if found else [])
        ],
        enabled=arrangement.enabled(),
    )


def _reasons(rows):
    """{sitting: reason}. Each one is confirmed on its own, and none without a reason."""
    if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
        abort(400)
    reasons = {}
    for row in rows:
        number = row.get("id") if isinstance(row, dict) else None
        reason = row.get("reason") if type(number) is int and number not in reasons else None
        if not isinstance(reason, str) or not 0 < len(reason.strip()) <= 200:
            abort(400)
        reasons[number] = reason.strip()
    return reasons


@mock_exam_duplicates_bp.post(_PATH)
@login_required
def void(exam_id, session_id):
    row = _sitting(exam_id, session_id)
    data = _admin_json(limit=16384)
    keep, seen = data.get("keep"), data.get("version")
    if type(keep) is not int or not isinstance(seen, str) or not _VERSION.fullmatch(seen):
        abort(400)
    order = duplicates.Order(keep, seen, _reasons(data.get("void")), current_user.id)
    duplicates.void(row, order)
    return jsonify(ok=True)
