"""模考成绩 / 逐题复盘（教师后台）。

配卷和学生答题流程在 app.py 的模考路由里；这里只加教师侧的"看谁考了、逐题看错在哪"，
判分结果直接读交卷时写入的 ``*_results_json``，题目取自本场开考时固定的试卷。例外有两种：
没有试卷记录的旧场次里可明确识别的 ``NOT``/``NOT GIVEN`` 误判，会按已保存答案重算一次；
无法证实试卷的科目先不判分，由老师核对后再判。
"""

from __future__ import annotations

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from models import MockExam, MockExamSession, User, db
from services import mock_exam_arrangement as arrangement
from services import mock_exam_media as media
from services import mock_exam_paper_copy as papers
from services import mock_exam_review as review
from services import mock_exam_review_papers as review_papers
from services import mock_exam_runtime as runtime
from services.mock_exam_library import load as _load_payload

mock_exam_admin_bp = Blueprint("mock_exam_admin", __name__, url_prefix="/admin/mock-exams")


def _can_manage(user) -> bool:
    return bool(
        user.is_authenticated
        and user.role in (User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
    )


@mock_exam_admin_bp.route("/<int:exam_id>/sessions")
@login_required
def exam_sessions(exam_id):
    if not _can_manage(current_user):
        flash("无权限查看模考成绩。")
        return redirect(url_for("index"))
    exam = MockExam.query.get_or_404(exam_id)
    sessions = (
        MockExamSession.query.filter_by(exam_id=exam.id)
        .order_by(MockExamSession.started_at.desc())
        .all()
    )
    # 换卷作废的场次只读留存，不再改动它的判分。
    if [sess for sess in sessions if _repaired(sess)]:
        db.session.commit()
    from api.mock_exam_replacement import describe

    return render_template(
        "admin/mock_exam_sessions.html",
        exam=exam,
        rows=describe([review.summarize_session(sess) for sess in sessions], sessions),
        replacing=arrangement.enabled(),
    )


def _repaired(sess):
    return not arrangement.replaced(sess) and review_papers.repair_legacy_grade(sess, _load_payload)


@mock_exam_admin_bp.route("/<int:exam_id>/sessions/<int:session_id>")
@login_required
def exam_session_detail(exam_id, session_id):
    if not _can_manage(current_user):
        flash("无权限查看模考成绩。")
        return redirect(url_for("index"))
    exam = MockExam.query.get_or_404(exam_id)
    sess = MockExamSession.query.filter_by(id=session_id, exam_id=exam.id).first_or_404()

    if _repaired(sess):
        db.session.commit()
    from api.mock_exam_replacement import describe

    objective = review_papers.objective(sess, _load_payload)
    prompts = review_papers.load(sess, "writing", _load_payload)
    record = papers.binding(sess)
    replaced, missing = media.differences(record.media_json if record else None)
    return render_template(
        "admin/mock_exam_session_detail.html",
        exam=exam,
        session=sess,
        summary=describe([review.summarize_session(sess)], [sess])[0],
        listening_units=objective["listening"][1],
        reading_units=objective["reading"][1],
        paper_notes={
            **{section: paper.note for section, (paper, _) in objective.items()},
            "writing": prompts.note,
        },
        paper_checks=_paper_checks(sess),
        media_replaced=replaced,
        media_missing=missing,
        writing_tasks=review.build_writing_review_tasks(prompts.content),
        has_writing=bool(exam.writing_test_id),
    )


def _paper_checks(sess):
    """交了卷但没有判分的科目，连同老师要核对的试卷版本。"""
    return [
        {
            "section": section,
            "answers": runtime.parse_draft(sess, section),
            "version": review_papers.candidate(sess, section, _load_payload)[1],
        }
        for section in runtime.OBJECTIVE_SECTIONS
        if runtime.awaits_check(sess, section)
    ]


@mock_exam_admin_bp.post("/<int:exam_id>/sessions/<int:session_id>/papers/<section>/confirm")
@login_required
def confirm_section_paper(exam_id, session_id, section):
    """老师确认这一版就是学生考的试卷，再按它给已保存的答案判分。"""
    if not _can_manage(current_user):
        return jsonify(ok=False, error="forbidden"), 403
    if not request.is_json:
        return jsonify(ok=False, error="json_required"), 415
    if section not in runtime.OBJECTIVE_SECTIONS:
        return jsonify(ok=False, error="unsupported_section"), 404
    sess = MockExamSession.query.filter_by(id=session_id, exam_id=exam_id).first_or_404()
    data = request.get_json(silent=True) or {}
    who = {"by": current_user.id, "name": current_user.display_name or current_user.username}
    grade = review_papers.confirm_objective(sess, section, data.get("version"), who, _load_payload)
    if grade is None:
        return jsonify(ok=False, error="页面已过期，试卷或成绩有变化。请刷新后重新核对。"), 409
    db.session.commit()
    return jsonify(ok=True, correct=grade["correct"], total=grade["total"])
