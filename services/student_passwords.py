"""Student web credentials. Neither the mini-program identity nor its tokens change."""

import secrets

from flask import g, session
from sqlalchemy import or_, select, update
from sqlalchemy.orm import aliased, contains_eager
from werkzeug.security import generate_password_hash

from models import AuditLogEntry, StudentProfile, TeacherStudentLink, User, db

MIN_LENGTH = 15
MAX_LENGTH = 128
_ENTITY = "student_web_password"
_VERSION = "student_password_version"
_ACCOUNT = "student_account_created"


class ExamInProgress(Exception):
    message = "学习桌模考正在进行或等待收卷。密码未修改，请在收卷后重试。"


def latest(user_id):
    # SQLite can reuse the ID of a deleted account. Keep its audit history
    # but never apply its reminders to the next account with that ID.
    event = (
        db.session.query(AuditLogEntry.id, AuditLogEntry.action)
        .join(User, User.id == AuditLogEntry.entity_id)
        .filter(
            AuditLogEntry.entity_type == _ENTITY,
            User.id == user_id,
            AuditLogEntry.created_at >= User.created_at,
        )
        .order_by(AuditLogEntry.id.desc())
        .first()
    )
    return event if event else (0, None)


def end_login():
    session.pop("password_form_id", None)
    session.pop(_VERSION, None)
    session.pop(_ACCOUNT, None)


def begin_login(user):
    if user.role != User.ROLE_STUDENT:
        end_login()
        return True
    version, _ = latest(user.id)
    # A concurrent reset must not issue a new session for the old password.
    saved = db.session.scalar(
        select(User.password_hash).where(
            User.id == user.id, User.is_active, User.role == User.ROLE_STUDENT
        )
    )
    if saved != user.password_hash:
        return False
    end_login()
    session[_VERSION] = version
    session[_ACCOUNT] = user.created_at.isoformat()
    return True


def session_current(user):
    if user.role != User.ROLE_STUDENT:
        return True
    version, action = latest(user.id)
    if not user.is_active:
        return False
    if session.get(_VERSION, 0) != version or (
        _ACCOUNT in session and session[_ACCOUNT] != user.created_at.isoformat()
    ):
        # A password change ends the browser identity, not its local drafts.
        g.student_password_expired = True
        return False
    g.student_password_action = action
    return True


def _scope(actor):
    valid = StudentProfile.is_deleted.is_(False)
    if actor.role == User.ROLE_ADMIN:
        return valid
    if actor.role == User.ROLE_STUDENT:
        return valid & (StudentProfile.user_id == actor.id)
    if actor.role != User.ROLE_TEACHER:
        return False
    coached = select(TeacherStudentLink.student_id).where(
        TeacherStudentLink.teacher_id == actor.id, TeacherStudentLink.role == "coach"
    )
    return valid & or_(
        StudentProfile.primary_teacher_id == actor.id, StudentProfile.id.in_(coached)
    )


def eligible_profiles(actor, *, roster=False):
    account = contains_eager(StudentProfile.user)
    if roster:
        account = account.load_only(User.id, User.username)
    return (
        StudentProfile.query.join(User, User.id == StudentProfile.user_id)
        .filter(_scope(actor), User.role == User.ROLE_STUDENT, User.is_active)
        .options(account)
    )


def new_password_error(user, password, confirmation):
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH or not password.strip():
        return f"新密码请使用 {MIN_LENGTH} 至 {MAX_LENGTH} 个字符，不能全是空格。"
    if password != confirmation:
        return "两次输入的新密码不一致，请重新输入。"
    if user.check_password(password):
        return "新密码不能和当前密码相同。"
    return None


def temporary_password():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(18))


def record(account_id, actor_id, action):
    from services.desktop_exam import holds_login

    # Both reset paths and self-service have now written the new hash.
    # Lock order is the same as for an exam start, including the legacy admin form.
    db.session.flush()
    if holds_login(account_id):
        db.session.rollback()
        raise ExamInProgress
    event = AuditLogEntry(
        entity_type=_ENTITY, entity_id=account_id, actor_id=actor_id, action=action
    )
    db.session.add(event)
    return event


def replace_password(actor, profile, password):
    """Recheck assignment, binding and previous credential in the write itself."""
    user = profile.user
    author = aliased(User)
    authorized = (
        select(author.id)
        .where(
            author.id == actor.id,
            author.is_active,
            author.role == actor.role,
            author.password_hash == actor.password_hash,
        )
        .exists()
    )
    allowed = select(StudentProfile.user_id).where(
        StudentProfile.id == profile.id,
        StudentProfile.full_name == profile.full_name,
        _scope(actor),
    )
    result = db.session.execute(
        update(User)
        .where(
            authorized,
            User.id == user.id,
            User.username == user.username,
            User.id.in_(allowed),
            User.is_active,
            User.role == User.ROLE_STUDENT,
            User.password_hash == user.password_hash,
        )
        .values(password_hash=generate_password_hash(password))
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.session.rollback()
        return False

    own = actor.id == user.id
    event = record(user.id, actor.id, "change" if own else "reset")
    db.session.flush()
    version, created = event.id, user.created_at.isoformat()
    db.session.commit()
    if own:
        session[_VERSION] = version
        session[_ACCOUNT] = created
    session.pop("password_form_id", None)
    return True
