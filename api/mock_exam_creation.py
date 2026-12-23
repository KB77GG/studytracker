"""Teacher mock creation, including immutable weekly sprint composition."""

from flask import current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from models import MockExam, db
from services import mock_exam_library as library
from services import mock_exam_paper_copy as copies
from services import mock_exam_setup as setups
from services.exam_sprint_catalog import load_sprint_catalog
from services.exam_sprint_papers import SprintPaperError
from services.mock_exam_sitting import begin_write

TRY = "无法由系统核对。开考前请在浏览器里打开，确认能播放或显示。"


def _pincode(form, generate):
    pincode = form.get("pincode", "").strip().upper() or generate()
    if len(pincode) > 16 or not pincode.isascii() or not pincode.isalnum():
        raise SprintPaperError("Pincode须为1至16位字母或数字。")
    return pincode


def _create(setup, name, pincode):
    """Papers and exam under one writer slot, see ``mock_exam_setup.discard``."""
    begin_write()
    if MockExam.query.filter_by(pincode=pincode).first():
        raise SprintPaperError("Pincode已使用，请换一个。")
    setup.store(current_app.root_path)
    exam = setup.exam(name, pincode, current_user.id)
    db.session.add(exam)
    db.session.commit()
    return exam


def back_in_use(exam):
    """What to tell the teacher who has switched this exam on or off.

    It is on in any case: students who sit it already may have to get back in.
    """
    found, unknown = copies.obstacles(exam, library.load) if exam.is_active else ([], [])
    if found:
        return {"notice": f"已启用，但现在还不能开考：{'；'.join(found)}。"}
    return {"notice": f"已启用。{'、'.join(unknown)}{TRY}"} if unknown else {}


def create_mock_exam():
    from app import (
        _generate_mock_exam_pincode,
        _load_listening_test_payload,
        _load_reading_test_payload,
        _load_writing_test_payload,
        _mock_exam_listening_options,
        _mock_exam_reading_options,
        _mock_exam_writing_options,
    )

    loaders = {
        "listening": _load_listening_test_payload,
        "reading": _load_reading_test_payload,
        "writing": _load_writing_test_payload,
    }
    catalogs = {s: load_sprint_catalog(current_app.root_path, s) for s in ("listening", "reading")}
    if request.method == "POST":
        try:
            name = request.form.get("name", "").strip()
            if not name:
                raise SprintPaperError("请填写模考名称。")
            setup = setups.from_form(
                request.form,
                current_app.root_path,
                catalogs,
                lambda section, test_id: loaders[section](test_id)[0],
            )
            exam = _create(setup, name, _pincode(request.form, _generate_mock_exam_pincode))
            for what in setup.unknown:
                flash(what + TRY)
            flash(f"模考「{exam.name}」已创建，pincode：{exam.pincode}")
            return redirect(url_for("admin_mock_exams_index"))
        except SprintPaperError as exc:
            db.session.rollback()
            flash(str(exc))
    return render_template(
        "admin/mock_exams_form.html",
        exam=None,
        sprint_catalogs=catalogs,
        listening_options=_mock_exam_listening_options(),
        reading_options=_mock_exam_reading_options(),
        writing_options=_mock_exam_writing_options(),
        suggested_pincode=_generate_mock_exam_pincode(),
    )
