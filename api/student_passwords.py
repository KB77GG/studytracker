"""Authenticated web forms for a student's password and a teacher's reset."""

import secrets
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required
from itsdangerous import BadData, URLSafeTimedSerializer
from sqlalchemy.exc import SQLAlchemyError

from models import StudentProfile, User, db
from services import student_passwords as passwords
from services import web_login

passwords_bp = Blueprint("student_passwords", __name__)


@passwords_bp.after_request
def private_page(response):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
    )
    return response


def _require(*roles):
    if not current_user.is_active or current_user.role not in roles:
        abort(403)


@passwords_bp.get("/teacher/student-passwords")
@login_required
def roster():
    _require(User.ROLE_ADMIN, User.ROLE_TEACHER)
    students = (
        passwords.eligible_profiles(current_user, roster=True)
        .order_by(StudentProfile.full_name, StudentProfile.id)
        .all()
    )
    return render_template("passwords/roster.html", students=students)


@passwords_bp.route("/student/password", methods=["GET", "POST"])
@login_required
def change():
    return student_form()


def student_form(*, desktop_home=None):
    _require(User.ROLE_STUDENT)
    profile = passwords.eligible_profiles(current_user).first()
    return _form(profile, reset=False, desktop_home=desktop_home)


@passwords_bp.route("/teacher/student-passwords/<int:student_id>/reset", methods=["GET", "POST"])
@login_required
def reset(student_id):
    _require(User.ROLE_ADMIN, User.ROLE_TEACHER)
    profiles = passwords.eligible_profiles(current_user)
    return _form(profiles.filter(StudentProfile.id == student_id).first(), reset=True)


def _valid(signer, binding):
    try:
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc != request.host:
            abort(403)
        return signer.loads(request.form.get("csrf_token", ""), max_age=900) == binding
    except (BadData, ValueError):
        return False


def _form(profile, *, reset, desktop_home=None):
    practice = not reset and not desktop_home and request.args.get("source") == "practice"
    back = desktop_home or url_for("practice_library" if practice else "student_today")

    def expired():
        return render_template(
            "passwords/form.html", reset=reset, expired=True, back=back, practice=practice,
            desktop_home=desktop_home,
        ), 409

    if profile is None:
        if request.method == "POST":
            return expired()
        abort(404)

    # Bind a form to this browser, action and exact account assignment.
    signer = URLSafeTimedSerializer(current_app.secret_key, salt="student-password-form")
    nonce = session.setdefault("password_form_id", secrets.token_urlsafe(32))
    revision, _ = passwords.latest(profile.user_id)
    # A commit expires ORM relationships. Never look the recipient up again for the receipt.
    recipient = dict(full_name=profile.full_name, username=profile.user.username) if reset else None
    # Existing web forms must survive a rollout or rollback. The desktop form
    # has its own purpose, distinct from both web actions.
    purpose = request.endpoint if desktop_home else reset
    binding = [nonce, current_user.id, profile.id, profile.user_id, revision, purpose, recipient]

    def render(error=None, status=200):
        return render_template(
            "passwords/form.html",
            recipient=recipient,
            reset=reset,
            desktop_home=desktop_home,
            error=error,
            back=back,
            practice=practice,
            csrf_token=signer.dumps(binding),
            minimum=passwords.MIN_LENGTH,
            maximum=passwords.MAX_LENGTH,
        ), status

    if request.method != "POST":
        return render()
    if not _valid(signer, binding):
        return expired()
    account, retry = web_login.authenticate(
        current_user.username, request.form.get("current_password", ""), by_name=False
    )
    if retry:
        page, status = render(f"请在 {retry} 秒后再试。", 429)
        return page, status, {"Retry-After": str(retry)}
    if not account or account.id != current_user.id:
        return render("当前网页密码不正确，请重新输入。", 400)

    if reset:
        new = passwords.temporary_password()
    else:
        new = request.form.get("new_password", "")
        error = passwords.new_password_error(
            profile.user, new, request.form.get("confirm_password")
        )
        if error:
            return render(error, 400)
    try:
        saved = passwords.replace_password(current_user, profile, new)
    except passwords.ExamInProgress as error:
        return render(error.message, 409)
    except SQLAlchemyError:
        db.session.rollback()
        return render("暂时无法保存，请稍后重试。", 503)
    if not saved:
        return expired()
    if reset:
        return render_template("passwords/receipt.html", recipient=recipient, temporary=new)
    if desktop_home:
        flash("密码已修改。下次登录学习桌或网页时，请使用新密码。", "desktop_password")
    else:
        flash("网页密码已修改。下次登录请使用新密码。")
    return redirect(back)
