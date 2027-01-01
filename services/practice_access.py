"""Account and task ownership for ordinary reading/listening, including native requests."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from functools import wraps

from flask import current_app, g, jsonify, request, session
from flask_login import current_user
from sqlalchemy import Integer, and_, false, inspect, or_, select, text, type_coerce, union_all

from models import (
    ListeningTestSubmission,
    PlanItem,
    PracticeRound,
    PracticeSubmissionAttempt,
    StudentProfile,
    StudyPlan,
    StudySession,
    Task,
    User,
    db,
)
from services.homework_policy import assignment_group


def account_profile():
    """No display-name fallback. A stale login, invalid bearer or removed binding fails closed."""
    if hasattr(request, "paper_profile"):
        return request.paper_profile
    user = getattr(request, "current_api_user", current_user)
    profile = None
    if not hasattr(request, "current_api_user") and classroom():
        return None
    if getattr(user, "is_active", False) and getattr(user, "role", None) == User.ROLE_STUDENT:
        profile = StudentProfile.query.filter_by(user_id=user.id, is_deleted=False).one_or_none()
    request.paper_profile = profile
    return profile


def desk_user_ids() -> frozenset[str]:
    """User IDs the server selected for the study desk pilot; empty when off or malformed."""
    if current_app.config.get("PRACTICE_DESK_ENABLED") is not True:
        return frozenset()
    return pilot_ids("PRACTICE_DESK_USER_IDS")


def pwa_user_ids() -> frozenset[str]:
    """Additional app-only audience. No effect on W5 web layout or QR eligibility."""
    if any(
        current_app.config.get(key) is not True
        for key in ("PRACTICE_DESK_ENABLED", "PRACTICE_INSTALL_ENABLED", "PRACTICE_APP_UI_V2_ENABLED")
    ):
        return frozenset()
    if (
        "miniprogram" in request.user_agent.string.lower()
        or "Authorization" in request.headers
        or hasattr(request, "current_api_user")
    ):
        return frozenset()
    return pilot_ids("PRACTICE_PWA_USER_IDS")


def pilot_ids(key: str) -> frozenset[str]:
    raw = current_app.config.get(key)
    if not isinstance(raw, str) or not raw:
        return frozenset()
    ids = frozenset(value.strip() for value in raw.split(","))
    if any(not v.isascii() or not v.isdecimal() or v.startswith("0") for v in ids):
        return frozenset()
    return ids


def classroom():
    check = current_app.config.get("PRACTICE_CLASSROOM_CHECK")
    return check() if check else False


def legacy_classroom():
    """A device unlocked before classroom rooms existed (180-day cookie or session flag).

    It no longer opens any material, but it must not act as a student either: shared
    classroom computers fail closed until /classroom or /logout clears the old marker.
    """
    return bool(
        request.cookies.get("classroom_unlocked") == "1" or session.get("classroom_unlocked")
    )


def can_use_name():
    return (
        not session.get("_user_id")
        and getattr(current_user, "is_anonymous", True)
        and not classroom()
        and not legacy_classroom()
    )


def unique_profile(name):
    # A deleted namesake still makes an unlinked historical assignment ambiguous.
    matches = StudentProfile.query.filter_by(full_name=name).limit(2).all()
    return matches[0] if len(matches) == 1 and not matches[0].is_deleted else None


def owner_key():
    profile = account_profile()
    if not profile:
        return ""
    key = current_app.secret_key
    data = f"ordinary-paper:{profile.user_id}:{profile.id}".encode()
    return hmac.new(
        key.encode() if isinstance(key, str) else key, data, hashlib.sha256
    ).hexdigest()[:32]


OWNER_INDEX = "ix_task_practice_student_id"
# Ownership only. The caller's query hides cancelled tasks; repeating that rule here
# would steer SQLite onto the cancelled_at index of the whole table.
_OWNED = Task.__table__.alias("owned_task")


def _not_indexed(column):
    """The same value, but SQLite will not drive the lookup from this column's index.

    Without ANALYZE statistics SQLite picks the soft-delete and plan_item_id IS NULL
    indexes, which walk every student's rows, over the student's own selective ones.
    """
    return type_coerce(column, Integer) + 0


def _jijing_conflicts(candidate_ids, profile_id):
    """Restrict the check to the indexed candidate tasks, never all students' attempts."""
    task = _OWNED.c
    attempt = PracticeSubmissionAttempt.__table__.alias("jijing_attempt")
    claim = PracticeRound.__table__.alias("jijing_claim")
    summary = ListeningTestSubmission.__table__.alias("jijing_summary")
    return (
        select(task.id)
        .outerjoin(attempt, attempt.c.task_id == task.id)
        .outerjoin(claim, claim.c.attempt_id == attempt.c.id)
        .outerjoin(summary, summary.c.task_id == task.id)
        .where(
            task.id.in_(candidate_ids),
            task.listening_resource_type == "jijing",
            or_(
                claim.c.student_id != profile_id,
                # Legacy summary without a verified round or direct binding: a changed
                # name is conflicting evidence, never authority to transfer the answers.
                and_(
                    task.practice_student_id.is_(None),
                    claim.c.student_id.is_(None),
                    summary.c.student_name != "",
                    summary.c.student_name != task.student_name,
                ),
            ),
        )
        .correlate(None)
    )


def consistent_jijing_link(task):
    """A valid no-cookie link still cannot reveal a different student's submission."""
    if score_owner(task):
        return True
    # Unbound legacy links remain usable only when there is no conflicting evidence.
    return db.session.scalar(_jijing_conflicts([task.id], None)) is None


def owner_filter(profile):
    """A linked plan is authoritative. Never guess from a dangling link or a conflicting binding.

    Same rule as owns(). Each branch starts from the student (their plans, the partial
    index on practice_student_id, the legacy name), so the cost follows the student's
    tasks instead of a correlated check of every task in the table.
    """
    if not profile or profile.is_deleted:
        return False
    task = _OWNED.c
    unplanned = _not_indexed(task.plan_item_id).is_(None)
    branches = [
        select(task.id)
        .join(PlanItem, PlanItem.id == task.plan_item_id)
        .join(StudyPlan, StudyPlan.id == PlanItem.plan_id)
        .where(
            StudyPlan.student_id == profile.id,
            _not_indexed(StudyPlan.is_deleted) == 0,
            _not_indexed(PlanItem.is_deleted) == 0,
            or_(task.practice_student_id == profile.id, task.practice_student_id.is_(None)),
        ),
        select(task.id).where(task.practice_student_id == profile.id, unplanned),
    ]
    legacy = unique_profile(profile.full_name)
    if legacy and legacy.id == profile.id:
        branches.append(
            select(task.id).where(
                unplanned,
                task.practice_student_id.is_(None),
                task.student_name == profile.full_name,
            )
        )
    candidates = union_all(*(branch.correlate(None) for branch in branches))
    return and_(
        Task.id.in_(candidates),
        or_(
            Task.listening_resource_type.is_(None),
            Task.listening_resource_type != "jijing",
            Task.id.not_in(_jijing_conflicts(candidates, profile.id)),
        ),
    )


def own_practice(profile):
    """The student's own free practice among the tasks they own: never an assignment.

    A row is marked "self" when free practice creates it. Rows from before that mark carry
    no source: those the student's own account created are their free practice (that is how
    free practice was recorded); a teacher's, or one with no creator, is not. Names, dates,
    notes and titles are never evidence of the source.
    """
    if not profile or profile.is_deleted:
        return False
    sources = [Task.homework_role == "self"]
    if profile.user_id:
        sources.append(and_(Task.homework_role.is_(None), Task.created_by == profile.user_id))
    return and_(owner_filter(profile), or_(*sources))


def ensure_owner_index(engine, logger=None):
    """Existing databases gain the partial index that owner_filter's bound branch uses."""
    try:
        inspector = inspect(engine)
        if not inspector.has_table("task") or "practice_student_id" not in {
            column["name"] for column in inspector.get_columns("task")
        }:
            return
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"CREATE INDEX IF NOT EXISTS {OWNER_INDEX} ON task (practice_student_id) "
                    "WHERE practice_student_id IS NOT NULL"
                )
            )
    except Exception as exc:  # pragma: no cover - best-effort, like the other task indexes
        if logger:
            logger.warning("Failed to ensure %s: %s", OWNER_INDEX, exc)


def owns(task, profile):
    if not task or not profile or profile.is_deleted:
        return False
    if task.practice_student_id is not None and task.practice_student_id != profile.id:
        return False
    if (
        task.listening_resource_type == "jijing"
        and task.id
        and db.session.scalar(_jijing_conflicts([task.id], profile.id)) is not None
    ):
        return False
    if task.plan_item_id is not None:
        item = task.plan_item
        plan = item and item.plan
        return bool(
            plan and not item.is_deleted and not plan.is_deleted and plan.student_id == profile.id
        )
    if task.practice_student_id is not None:
        return True
    return task.student_name == profile.full_name and unique_profile(task.student_name) == profile


def is_paper(task):
    return bool(task.reading_test_id or task.listening_resource_type == "cambridge_test")


def visible_tasks(profile):
    """Keep the lightweight name path for other modules, never for ordinary account papers."""
    personal = owner_filter(profile)
    if account_profile() is not None:
        return personal
    return and_(
        personal,
        Task.reading_test_id.is_(None),
        or_(
            Task.listening_resource_type.is_(None), Task.listening_resource_type != "cambridge_test"
        ),
    )


def owned_attempt(profile, attempt_id):
    from services.practice_feedback import reviewable

    attempt = (
        PracticeSubmissionAttempt.query.join(Task, Task.id == PracticeSubmissionAttempt.task_id)
        .filter(PracticeSubmissionAttempt.id == attempt_id, owner_filter(profile))
        .first()
    )
    return attempt if attempt and reviewable(attempt.submitted_at) else None


def owned_summary(profile, kind, task_id, number):
    """Bind an old summary link to its owner and exact sitting, never the next one."""
    from services.practice_feedback import reviewable
    from services.practice_legacy import before_versions

    if (
        not profile
        or kind not in ("reading", "listening")
        or not all(type(i) is int and 0 < i < 2**63 for i in (task_id, number))
    ):
        return None
    task = db.session.get(Task, task_id)
    if not owns(task, profile):
        return None
    if kind == "listening" and task.listening_resource_type != "cambridge_test":
        return None
    test_id = task.reading_test_id if kind == "reading" else task.listening_exercise_id
    record = PracticeSubmissionAttempt.query.filter_by(
        task_id=task_id, kind=kind, attempt_number=number
    ).one_or_none()
    if record:
        if (record.scope_number or 0) != (task_scope(task, kind) or 0):
            return None
    else:
        record = getattr(task, kind + "_test_submission")
        if not record or record.attempt_count != number:
            return None
    if not test_id or record.test_id != test_id or not before_versions(record.submitted_at):
        return None
    return record if reviewable(record.submitted_at) else None


def _web_staff():
    return (
        not hasattr(request, "current_api_user")
        and getattr(current_user, "is_active", False)
        and current_user.role in (User.ROLE_TEACHER, User.ROLE_ASSISTANT, User.ROLE_ADMIN)
    )


def staff_can_view(task):
    """Any web staff member may read a task, including a student's own practice."""
    return task is not None and request.method in ("GET", "HEAD") and _web_staff()


def paper_access(task, access):
    """A staff receipt must report the same read-only state as the paper."""
    fields = access.as_dict()
    if staff_can_view(task):
        fields.update(read_only=True, can_write=False, can_start=False)
    return fields


def staff_can_manage(task):
    """Reassignment and repushing remain limited to the assigning teacher or supervisors."""
    if task is None or not _web_staff():
        return False
    if current_user.role in (User.ROLE_ADMIN, User.ROLE_ASSISTANT):
        return True
    # Self-selected question sets can borrow a teacher's ID as their database creator.
    return (
        task.created_by == current_user.id and assignment_group(task, current_user.role) != "self"
    )


def deny(code="forbidden", status=403, **more):
    return jsonify(ok=False, error=code, **more), status


def assigned_task(kind, test_id, fields, *, write=False):
    """All three entry points validate the same task, credential, student and material."""
    if any(
        key in fields and key in request.args and str(fields[key]) != request.args[key]
        for key in ("task_id", "token")
    ):
        return None, deny("task_mismatch", 409)
    raw = fields.get("task_id", request.args.get("task_id"))
    token = fields.get("token", request.args.get("token"))
    if raw is None:
        return (None, deny("missing_task_id", 400)) if token else (None, None)
    if isinstance(raw, (bool, float)):
        return None, deny("invalid_task_id", 400)
    try:
        task = Task.query.filter_by(id=int(raw)).one_or_none()
    except (ValueError, TypeError):
        return None, deny("invalid_task_id", 400)
    reading = kind == "reading"
    if (
        not task
        or (task.reading_test_id if reading else task.listening_exercise_id) != test_id
        or (not reading and task.listening_resource_type != "cambridge_test")
    ):
        return None, deny("task_not_found", 404)
    if not (owns(task, account_profile()) or (not write and staff_can_view(task))):
        return None, deny()
    expected = task.reading_access_token if reading else task.listening_access_token
    if token is None and not write and staff_can_view(task):
        # Staff who may review the task read it with their own session; the student's
        # credential is never needed in a teacher's link. Students still need it.
        pass
    elif (
        not isinstance(token, str)
        or not token
        or not expected
        or not hmac.compare_digest(expected.encode(), token.encode())
    ):
        return None, deny("invalid_token")
    scope_key = "passage" if reading else "section"
    if scope_key in request.args and request.args.get(scope_key, type=int) != (
        task_scope(task, kind) or 0
    ):
        return None, deny("scope_mismatch", 409)
    return task, None


def task_scope(task, kind):
    if kind == "reading":
        return task.reading_passage_number
    try:
        return (
            int(json.loads(task.question_ids or "{}").get("listening_section_number") or 0) or None
        )
    except (AttributeError, ValueError, TypeError):
        return None


def valid_scope(value, kind):
    return type(value) is int and 1 <= value <= (3 if kind == "reading" else 4)


def check_page():
    """Hook only regular paper routes. A missing/invalid link must not become free practice."""
    kind = {
        "api_reading_test_practice": "reading",
        "api_listening_test_practice": "listening",
        "reading_test_practice": "reading",
        "listening_test_practice": "listening",
        "reading_jijing_practice": "reading",
        "exam_sprint.reading_practice": "reading",
    }.get(request.endpoint)
    if not kind:
        return None
    test_id = request.view_args["test_id"]
    task, error = assigned_task(kind, test_id, request.args)
    if error:
        return error
    scope_name = "passage" if kind == "reading" else "section"
    if scope_name in request.args and not valid_scope(request.args.get(scope_name, type=int), kind):
        return deny("invalid_scope", 400)
    if "history_summary" in request.args or "history_number" in request.args:
        if (
            task
            or "history_attempt" in request.args
            or any(
                len(request.args.getlist(name)) != 1
                for name in ("history_summary", "history_number")
            )
        ):
            return deny("attempt_not_found", 404)
        record = owned_summary(
            account_profile(),
            kind,
            request.args.get("history_summary", type=int),
            request.args.get("history_number", type=int),
        )
        if not record or record.test_id != test_id:
            return deny("attempt_not_found", 404)
        g.paper_scope = task_scope(record.task, kind) or 0
    elif "history_attempt" in request.args:
        attempt = owned_attempt(account_profile(), request.args.get("history_attempt", type=int))
        if (
            not attempt
            or attempt.kind != kind
            or attempt.test_id != test_id
            or (task and attempt.task_id != task.id)
        ):
            return deny("attempt_not_found", 404)
        g.paper_scope = attempt.scope_number or 0
    elif task:
        from services.task_date_gate import task_date_access

        if task_date_access(task).state in ("future", "expired") and not staff_can_view(task):
            return deny("task_unavailable")
        g.paper_scope = task_scope(task, kind) or 0
    else:
        g.paper_scope = request.args.get(scope_name, 0, type=int)
    if (
        hasattr(g, "paper_scope")
        and scope_name in request.args
        and request.args.get(scope_name, type=int) != g.paper_scope
    ):
        return deny("scope_mismatch", 409)
    return None


def with_native_identity(fn):
    """Use the same signed, active bearer accounts as existing native detail endpoints."""

    @wraps(fn)
    def wrapped(*args, **kwargs):
        if "Authorization" in request.headers:
            from api.auth_utils import require_api_user

            return require_api_user(User.ROLE_STUDENT)(fn)(*args, **kwargs)
        return fn(*args, **kwargs)

    return wrapped


PAPER_ENDPOINTS = {
    "practice_library",
    "listening_index",
    "reading_test_practice",
    "reading_jijing_practice",
    "listening_test_practice",
    "reading_test_index",
    "listening_test_index",
    "reading_jijing_index",
    "exam_sprint.reading_practice",
    "login",
    "student_today",
}


def score_owner(task):
    if task.practice_student_id:
        profile = db.session.get(StudentProfile, task.practice_student_id)
    elif task.plan_item and task.plan_item.plan:
        profile = task.plan_item.plan.student
    else:
        profile = unique_profile(task.student_name)
    return profile if owns(task, profile) else None


def parent_visible(name, task=None):
    # Old links carry only a name. Preserve legacy reports without a profile, but
    # never expose a named account's work when a parent link is ambiguous.
    profiles = StudentProfile.query.filter_by(full_name=name).limit(2).all()
    if not profiles:
        return not task or (
            task.student_name == name
            and task.practice_student_id is None
            and task.plan_item_id is None
        )
    if len(profiles) != 1 or profiles[0].is_deleted:
        return False
    return not task or owns(task, profiles[0])


def name_only(name):
    """A filter for tasks that say whose they are by a name and nothing else."""
    return and_(
        Task.student_name == name, Task.practice_student_id.is_(None), Task.plan_item_id.is_(None)
    )


def unclear(profile):
    """A filter for tasks that may be this student's or a namesake's. Staff have to find out."""
    return false() if unique_profile(profile.full_name) else name_only(profile.full_name)


def owned_items(items, profile):
    """The plan items of this student, without those that hold somebody else's paper."""
    if not profile or profile.is_deleted:
        return []
    mine = [
        item
        for item in items
        if not item.is_deleted
        and item.plan
        and not item.plan.is_deleted
        and item.plan.student_id == profile.id
    ]
    linked = Task.query.filter(Task.plan_item_id.in_([item.id for item in mine]))
    others = {t.plan_item_id for t in linked if is_paper(t) and not owns(t, profile)}
    return [item for item in mine if item.id not in others]


def owns_item(item, profile):
    return bool(item and owned_items([item], profile))


def reassign(task, name, ensure_plan):
    """Only unstarted papers can move. A submitted paper's owner is immutable."""
    # Jijing shares the edit guard, not Cambridge routing, timers or scoring.
    if not (is_paper(task) or task.listening_resource_type == "jijing"):
        return None
    if not name or name == task.student_name:
        return None
    if not staff_can_manage(task):
        return deny()
    target = unique_profile(name)
    if not target:
        return (
            jsonify(
                ok=False,
                error="ambiguous_student",
                message="无法唯一确认学生档案，请核实后重新布置。",
            ),
            409,
        )
    # Acquire the same SQLite write lock as submission before checking progress.
    Task.query.filter_by(id=task.id).update(
        {Task.practice_student_id: Task.practice_student_id}, synchronize_session=False
    )
    db.session.refresh(task)
    source = score_owner(task)
    item = task.plan_item
    if (
        not owns(task, source)
        or task.status != "pending"
        or task.started_at
        or task.submitted_at
        or task.student_submitted
        or task.actual_seconds
        or task.completion_rate
        or task.student_note
        or task.evidence_photos
        or task.feedback_text
        or task.feedback_audio
        or task.feedback_image
        or task.reading_test_submission
        or task.listening_test_submission
        or PracticeSubmissionAttempt.query.filter_by(task_id=task.id).first()
        or StudySession.query.filter_by(task_id=task.id).first()
        or (
            item
            and (
                item.student_status != PlanItem.STUDENT_PENDING
                or item.sessions
                or item.evidences
                or item.actual_seconds
                or item.manual_minutes
                or item.submitted_at
                or item.locked
                or item.student_comment
                or item.review_comment
                or item.review_at
            )
        )
    ):
        db.session.rollback()
        return (
            jsonify(
                ok=False,
                error="paper_reassignment_blocked",
                message="作业归属待核实或已有学习记录。请保留原作业，为新学生另行布置。",
            ),
            409,
        )
    if item:
        item.plan = ensure_plan(
            target.full_name, task.date, task.created_by or current_user.id, target
        )
    task.practice_student_id = target.id
    task.student_name = target.full_name
    if task.reading_test_id:
        task.reading_access_token = secrets.token_urlsafe(16)
    else:
        task.listening_access_token = secrets.token_urlsafe(16)
    return None
