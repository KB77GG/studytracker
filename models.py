from datetime import datetime, timedelta, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event, text
from sqlalchemy.orm import Session, with_loader_criteria
from werkzeug.security import check_password_hash, generate_password_hash

from services.vocabulary_checkpoint_identity import checkpoint_selection_default

db = SQLAlchemy()


def utcnow_naive() -> datetime:
    """Return UTC without tzinfo for the repository's legacy DateTime columns."""

    # Production still runs Python 3.10, where datetime.UTC is unavailable.
    return datetime.now(timezone.utc).replace(tzinfo=None)  # noqa: UP017


class TimestampMixin:
    """Add created_at / updated_at columns to track record lifecycle."""

    created_at = db.Column(
        db.DateTime, default=datetime.utcnow, nullable=False, index=True
    )
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
        index=True,
    )


class SoftDeleteMixin:
    """Optional soft-delete flag for business records."""

    is_deleted = db.Column(db.Boolean, default=False, nullable=False, index=True)


class User(db.Model, UserMixin, TimestampMixin):
    """Unified user table with role-based access."""

    __tablename__ = "user"

    ROLE_ADMIN = "admin"
    ROLE_TEACHER = "teacher"
    ROLE_ASSISTANT = "assistant"
    ROLE_STUDENT = "student"
    ROLE_PARENT = "parent"
    ROLE_COURSE_PLANNER = "course_planner"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True)
    display_name = db.Column(db.String(64))
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), default=ROLE_ASSISTANT, nullable=False, index=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    auth_token_hash = db.Column(db.String(128))
    wechat_openid = db.Column(db.String(64), index=True)
    wechat_unionid = db.Column(db.String(64), index=True)
    wechat_nickname = db.Column(db.String(64))
    scheduler_teacher_id = db.Column(db.Integer, unique=True, index=True)

    # Relationships populated further down the file (e.g., student_profile, plans).

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def get_id(self) -> str:
        return str(self.id)

    def set_api_token(self, token_hash: str) -> None:
        self.auth_token_hash = token_hash
        self.token_issued_at = datetime.utcnow()

    def clear_api_token(self) -> None:
        self.auth_token_hash = None
        self.token_issued_at = None


class StudentProfile(db.Model, TimestampMixin, SoftDeleteMixin):
    """Master data for each student; optionally linked to a user login."""

    __tablename__ = "student_profile"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), unique=True)
    full_name = db.Column(db.String(64), nullable=False, index=True)
    nickname = db.Column(db.String(64))
    grade_level = db.Column(db.String(32))
    exam_target = db.Column(db.String(32))  # 基础 / 雅思 / 托福 / 其他
    guardian_name = db.Column(db.String(64))
    guardian_contact = db.Column(db.String(64))
    guardian_view_token = db.Column(db.String(64), unique=True, index=True)
    notes = db.Column(db.Text)
    primary_teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    primary_parent_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    
    wechat_openid = db.Column(db.String(64), index=True)
    scheduler_student_id = db.Column(db.Integer, unique=True, index=True)

    user = db.relationship(
        "User",
        foreign_keys=[user_id],
        backref=db.backref("student_profile", uselist=False),
    )
    primary_teacher = db.relationship(
        "User",
        foreign_keys=[primary_teacher_id],
        backref=db.backref("primary_students", lazy="dynamic"),
    )
    primary_parent = db.relationship(
        "User",
        foreign_keys=[primary_parent_id],
        backref=db.backref("linked_children", lazy="dynamic"),
    )


class ParentStudentLink(db.Model, TimestampMixin):
    """Link between a parent (User) and a student (by name string)."""
    
    __tablename__ = "parent_student_link"
    
    id = db.Column(db.Integer, primary_key=True)
    parent_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    student_name = db.Column(db.String(64), nullable=False)
    relation = db.Column(db.String(32))  # 父亲/母亲/其他
    is_active = db.Column(db.Boolean, default=True)
    
    parent = db.relationship(
        "User",
        backref=db.backref("student_links_as_parent", lazy="dynamic")
    )
    
    __table_args__ = (
        db.UniqueConstraint("parent_id", "student_name", name="uq_parent_student"),
    )


class TeacherStudentLink(db.Model, TimestampMixin):
    """Junction table to manage teacher → student assignments."""

    __tablename__ = "teacher_student_link"

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=False
    )
    role = db.Column(db.String(32), default="coach", nullable=False)  # coach / reviewer
    is_primary = db.Column(db.Boolean, default=False, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    teacher = db.relationship(
        "User",
        foreign_keys=[teacher_id],
        backref=db.backref("student_links", lazy="dynamic"),
    )
    student = db.relationship(
        "StudentProfile",
        backref=db.backref("teacher_links", lazy="dynamic", cascade="all, delete-orphan"),
    )
    creator = db.relationship("User", foreign_keys=[created_by])

    __table_args__ = (
        db.UniqueConstraint("teacher_id", "student_id", name="uq_teacher_student"),
    )


class TaskCatalog(db.Model, TimestampMixin, SoftDeleteMixin):
    """
    Reference list of granular tasks (三级分类：考试体系 / 模块 / 具体任务).
    Used by计划和模板，确保统计口径统一。
    """

    __tablename__ = "task_catalog"

    id = db.Column(db.Integer, primary_key=True)
    exam_system = db.Column(db.String(32), nullable=False, index=True)  # 基础/雅思/托福...
    module = db.Column(db.String(32), nullable=False, index=True)  # 听力/阅读/口语/写作/词汇/语法
    task_name = db.Column(db.String(64), nullable=False, index=True)
    description = db.Column(db.Text)
    default_minutes = db.Column(db.Integer, default=0, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    creator = db.relationship("User", backref=db.backref("created_tasks", lazy="dynamic"))

    __table_args__ = (
        db.UniqueConstraint(
            "exam_system",
            "module",
            "task_name",
            name="uq_task_catalog_unique",
        ),
    )


class PlanTemplate(db.Model, TimestampMixin, SoftDeleteMixin):
    """Reusable task bundle (e.g., 雅思听力日常包)."""

    __tablename__ = "plan_template"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    description = db.Column(db.Text)
    creator_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    default_recurrence = db.Column(
        db.String(32), default="once", nullable=False
    )  # once / daily / weekdays / custom

    creator = db.relationship(
        "User", backref=db.backref("plan_templates", lazy="dynamic")
    )


class PlanTemplateItem(db.Model, TimestampMixin, SoftDeleteMixin):
    """Items under a plan template, preserving order and defaults."""

    __tablename__ = "plan_template_item"

    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(db.Integer, db.ForeignKey("plan_template.id"), nullable=False)
    catalog_id = db.Column(db.Integer, db.ForeignKey("task_catalog.id"))
    exam_system = db.Column(db.String(32), nullable=False)
    module = db.Column(db.String(32), nullable=False)
    task_name = db.Column(db.String(64), nullable=False)
    instructions = db.Column(db.Text)
    default_minutes = db.Column(db.Integer, default=0, nullable=False)
    order_index = db.Column(db.Integer, default=0, nullable=False)

    template = db.relationship(
        "PlanTemplate",
        backref=db.backref(
            "items", lazy="dynamic", cascade="all, delete-orphan", order_by="PlanTemplateItem.order_index"
        ),
    )
    catalog = db.relationship("TaskCatalog", backref="template_items")


class StudyPlan(db.Model, TimestampMixin, SoftDeleteMixin):
    """A daily plan for a student, authored by a teacher."""

    __tablename__ = "study_plan"

    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"
    STATUS_LOCKED = "locked"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profile.id"), nullable=False)
    plan_date = db.Column(db.Date, nullable=False, index=True)
    window_start = db.Column(db.Time)
    window_end = db.Column(db.Time)
    status = db.Column(db.String(20), default=STATUS_DRAFT, nullable=False, index=True)
    notes = db.Column(db.Text)
    template_id = db.Column(db.Integer, db.ForeignKey("plan_template.id"))
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    published_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    published_at = db.Column(db.DateTime)
    finalized_at = db.Column(db.DateTime)

    student = db.relationship(
        "StudentProfile",
        backref=db.backref("study_plans", lazy="dynamic", cascade="all, delete-orphan"),
    )
    template = db.relationship("PlanTemplate", backref="instantiated_plans")
    creator = db.relationship("User", foreign_keys=[created_by], backref="authored_plans")
    publisher = db.relationship("User", foreign_keys=[published_by])

    __table_args__ = (
        db.UniqueConstraint("student_id", "plan_date", name="uq_plan_student_date"),
    )


class PlanItem(db.Model, TimestampMixin, SoftDeleteMixin):
    """Specific task scheduled within a study plan."""

    __tablename__ = "plan_item"

    EVIDENCE_OPTIONAL = "optional"
    EVIDENCE_TEXT = "text"
    EVIDENCE_IMAGE = "image"
    EVIDENCE_AUDIO = "audio"
    EVIDENCE_REQUIRED = "required"

    REVIEW_PENDING = "pending"
    REVIEW_APPROVED = "approved"
    REVIEW_PARTIAL = "partial"
    REVIEW_REJECTED = "rejected"

    STUDENT_PENDING = "pending"
    STUDENT_IN_PROGRESS = "in_progress"
    STUDENT_SUBMITTED = "submitted"

    RESOURCE_CAMBRIDGE_LISTENING_TEST = "cambridge_listening_test"
    RESOURCE_QUESTION_TYPE_PRACTICE = "question_type_practice"
    RESOURCE_INTENSIVE_LISTENING = "intensive_listening"
    RESOURCE_DICTATION = "dictation"
    RESOURCE_SPEAKING = "speaking"
    RESOURCE_MATERIAL = "material"
    RESOURCE_FREEFORM = "freeform"

    id = db.Column(db.Integer, primary_key=True)
    # Publication snapshot. NULL preserves the original next-day cutoff.
    homework_role = db.Column(db.String(12), nullable=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("study_plan.id"), nullable=False, index=True)
    template_item_id = db.Column(db.Integer, db.ForeignKey("plan_template_item.id"))
    catalog_id = db.Column(db.Integer, db.ForeignKey("task_catalog.id"))

    exam_system = db.Column(db.String(32), nullable=False, index=True)
    module = db.Column(db.String(32), nullable=False, index=True)
    task_name = db.Column(db.String(64), nullable=False)
    custom_title = db.Column(db.String(128))
    instructions = db.Column(db.Text)
    order_index = db.Column(db.Integer, default=0, nullable=False)

    resource_type = db.Column(db.String(32), index=True)
    resource_id = db.Column(db.String(120), index=True)
    access_token = db.Column(db.String(64), index=True)
    resource_metadata = db.Column(db.Text)

    planned_minutes = db.Column(db.Integer, default=0, nullable=False)
    planned_start = db.Column(db.Time)
    planned_end = db.Column(db.Time)

    student_status = db.Column(db.String(20), default=STUDENT_PENDING, nullable=False)
    student_comment = db.Column(db.String(255))
    submitted_at = db.Column(db.DateTime)

    actual_seconds = db.Column(db.Integer, default=0, nullable=False)
    manual_minutes = db.Column(db.Integer, default=0, nullable=False)

    review_status = db.Column(db.String(20), default=REVIEW_PENDING, nullable=False, index=True)
    review_comment = db.Column(db.String(255))
    review_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    review_at = db.Column(db.DateTime)
    locked = db.Column(db.Boolean, default=False, nullable=False)
    student_reset_count = db.Column(db.Integer, default=0, nullable=False)
    evidence_policy = db.Column(
        db.String(20),
        default=EVIDENCE_OPTIONAL,
        nullable=False,
        index=True,
        doc="optional/text/image/audio/required（任意类型）",
    )

    plan = db.relationship(
        "StudyPlan",
        backref=db.backref("items", lazy="selectin", cascade="all, delete-orphan"),
    )
    template_item = db.relationship("PlanTemplateItem")
    catalog = db.relationship("TaskCatalog")
    reviewer = db.relationship("User", foreign_keys=[review_by])


class PlanItemSession(db.Model, TimestampMixin, SoftDeleteMixin):
    """Timer segments recorded by students, later rolled up to PlanItem.actual_seconds."""

    __tablename__ = "plan_item_session"

    id = db.Column(db.Integer, primary_key=True)
    plan_item_id = db.Column(db.Integer, db.ForeignKey("plan_item.id"), nullable=False, index=True)
    started_at = db.Column(db.DateTime, nullable=False)
    ended_at = db.Column(db.DateTime)
    duration_seconds = db.Column(db.Integer, default=0, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    source = db.Column(db.String(32), default="manual", nullable=False)  # manual / timer
    device_info = db.Column(db.String(128))

    plan_item = db.relationship(
        "PlanItem",
        backref=db.backref("sessions", lazy="selectin", cascade="all, delete-orphan"),
    )
    creator = db.relationship("User", backref=db.backref("plan_sessions", lazy="dynamic"))

    def close(self, ended_at: datetime) -> None:
        if self.ended_at:
            return
        self.ended_at = ended_at
        self.duration_seconds = max(
            0, int((self.ended_at - self.started_at).total_seconds())
        )


class PlanEvidence(db.Model, TimestampMixin, SoftDeleteMixin):
    """Evidence uploaded by students (photos, audio, documents)."""

    __tablename__ = "plan_evidence"

    id = db.Column(db.Integer, primary_key=True)
    plan_item_id = db.Column(db.Integer, db.ForeignKey("plan_item.id"), nullable=False, index=True)
    uploader_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    file_type = db.Column(db.String(20), nullable=False)  # image / audio / doc / other
    storage_path = db.Column(db.String(256), nullable=False)
    preview_path = db.Column(db.String(256))
    original_filename = db.Column(db.String(128))
    file_size = db.Column(db.Integer, default=0, nullable=False)
    note = db.Column(db.String(255))
    sha256 = db.Column(db.String(64))
    text_content = db.Column(db.Text)

    plan_item = db.relationship(
        "PlanItem",
        backref=db.backref("evidences", lazy="selectin", cascade="all, delete-orphan"),
    )
    uploader = db.relationship("User", backref=db.backref("uploaded_evidence", lazy="dynamic"))


class PlanReviewLog(db.Model, TimestampMixin):
    """Audit trail for teacher reviews (通过 / 部分 / 未完成)."""

    __tablename__ = "plan_review_log"

    id = db.Column(db.Integer, primary_key=True)
    plan_item_id = db.Column(db.Integer, db.ForeignKey("plan_item.id"), nullable=False)
    reviewer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    from_status = db.Column(db.String(20))
    to_status = db.Column(db.String(20), nullable=False)
    comment = db.Column(db.String(255))
    decided_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    originated_from = db.Column(db.String(32), default="manual", nullable=False)  # manual / bulk / api

    plan_item = db.relationship(
        "PlanItem",
        backref=db.backref("review_logs", lazy="selectin", cascade="all, delete-orphan"),
    )
    reviewer = db.relationship("User", backref=db.backref("review_logs", lazy="dynamic"))


class ScoreRecord(db.Model, TimestampMixin, SoftDeleteMixin):
    """Assessment scores to correlate投入-产出."""

    __tablename__ = "score_record"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profile.id"), nullable=False, index=True)
    exam_system = db.Column(db.String(32), nullable=False, index=True)
    assessment_name = db.Column(db.String(128), nullable=False)
    taken_on = db.Column(db.Date, nullable=False, index=True)
    total_score = db.Column(db.Float)
    component_scores = db.Column(db.JSON)  # {"listening": 6.5, "reading": 7.0, ...}
    notes = db.Column(db.Text)
    recorded_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

    student = db.relationship(
        "StudentProfile",
        backref=db.backref("score_records", lazy="dynamic", cascade="all, delete-orphan"),
    )
    recorder = db.relationship("User", backref=db.backref("score_entries", lazy="dynamic"))


class AuditLogEntry(db.Model):
    """Generic audit log for critical mutations across the system."""

    __tablename__ = "audit_log_entry"

    id = db.Column(db.Integer, primary_key=True)
    entity_type = db.Column(db.String(64), nullable=False, index=True)
    entity_id = db.Column(db.Integer, nullable=False, index=True)
    action = db.Column(db.String(32), nullable=False)  # create / update / delete / review
    field = db.Column(db.String(64))
    old_value = db.Column(db.Text)
    new_value = db.Column(db.Text)
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    metadata_payload = db.Column(db.JSON)

    actor = db.relationship("User", backref=db.backref("audit_logs", lazy="dynamic"))


class QuestionTypePracticeAttempt(db.Model, TimestampMixin):
    """Server-owned draft and result for one frozen question-group task.

    The assignment itself remains the existing ``Task``/``PlanItem`` pair.
    This additive table only retains resumable answers, the exam deadline, and
    immutable post-submit feedback for that assignment.
    """

    __tablename__ = "question_type_practice_attempt"

    STATUS_PENDING = "pending"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_SUBMITTED = "submitted"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, unique=True, index=True)
    student_name = db.Column(db.String(64), nullable=False, index=True)
    subject = db.Column(db.String(20), nullable=False, index=True)
    standard_type = db.Column(db.String(64), nullable=False, index=True)
    pace = db.Column(db.String(20), nullable=False)
    snapshot_hash = db.Column(db.String(64), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default=STATUS_PENDING, index=True)
    answers_json = db.Column(db.Text)
    results_json = db.Column(db.Text)
    wrong_group_ids_json = db.Column(db.Text)
    started_at = db.Column(db.DateTime, index=True)
    deadline_at = db.Column(db.DateTime, index=True)
    submitted_at = db.Column(db.DateTime, index=True)
    correct_count = db.Column(db.Integer, nullable=False, default=0)
    total_count = db.Column(db.Integer, nullable=False, default=0)
    accuracy = db.Column(db.Float, nullable=False, default=0.0)
    duration_seconds = db.Column(db.Integer, nullable=False, default=0)

    task = db.relationship(
        "Task",
        backref=db.backref(
            "question_type_attempt",
            uselist=False,
            cascade="all, delete-orphan",
        ),
    )


# ---- Legacy models (kept temporarily for compatibility with existing views) ----


class Task(db.Model):
    """Legacy task entity used by当前页面；后续将由 PlanItem 取代。"""

    STATUS_CANCELLED = "cancelled"

    id = db.Column(db.Integer, primary_key=True)
    # Publication snapshot. NULL preserves the original next-day cutoff.
    homework_role = db.Column(db.String(12), nullable=True)
    date = db.Column(db.String(10), index=True)  # YYYY-MM-DD
    student_name = db.Column(db.String(64), index=True)
    category = db.Column(db.String(32))
    detail = db.Column(db.String(200))
    status = db.Column(db.String(12), default="pending")  # pending / progress / done
    # Independent tombstone for staff-cancelled assignments.  This must not be
    # derived from ``status``: a delayed learner request may still update the
    # legacy status column after cancellation, but it must never make the task
    # visible again.
    cancelled_at = db.Column(db.DateTime, nullable=True, index=True)
    note = db.Column(db.String(200))
    accuracy = db.Column(db.Float, default=0.0)
    completion_rate = db.Column(db.Float)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    planned_minutes = db.Column(db.Integer, default=0)
    actual_seconds = db.Column(db.Integer, default=0)
    started_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)
    
    # Material Bank Fields
    material_id = db.Column(db.Integer, db.ForeignKey("material_bank.id"), index=True)
    question_ids = db.Column(db.Text)  # JSON list of selected question IDs
    dictation_book_id = db.Column(db.Integer, db.ForeignKey("dictation_book.id"), index=True)
    # Non-empty only for the four-dimension vocabulary v2 flow. Existing tasks
    # deliberately remain NULL and continue using dictation_mode.
    vocabulary_goal = db.Column(db.String(32), nullable=True, index=True)
    dictation_mode = db.Column(db.String(20), default="audio_to_en")
    dictation_order = db.Column(db.String(20), default="sequence")
    dictation_word_start = db.Column(db.Integer, default=1)  # 1-based index
    dictation_word_end = db.Column(db.Integer)              # Inclusive
    speaking_book_id = db.Column(db.Integer, db.ForeignKey("speaking_book.id"), index=True)
    speaking_phrase_start = db.Column(db.Integer, default=1)
    speaking_phrase_end = db.Column(db.Integer)
    grading_mode = db.Column(db.String(50), default="image")  # image/material/hybrid
    
    # Mini Program Fields
    student_submitted = db.Column(db.Boolean, default=False)
    submitted_at = db.Column(db.DateTime)
    evidence_photos = db.Column(db.Text)  # JSON array of URLs
    student_note = db.Column(db.Text)
    
    # Teacher Feedback
    feedback_text = db.Column(db.Text)  # Teacher's written feedback
    feedback_audio = db.Column(db.String(200))
    feedback_image = db.Column(db.String(200))

    # Nullable on legacy assignments. A name is not a profile identifier.
    practice_student_id = db.Column(db.Integer, db.ForeignKey("student_profile.id"))
    # Listening Exercise
    plan_item_id = db.Column(db.Integer, db.ForeignKey("plan_item.id"), index=True)
    listening_resource_type = db.Column(db.String(32), default="intensive", index=True)
    listening_exercise_id = db.Column(db.String(120), index=True)
    listening_access_token = db.Column(db.String(64), index=True)  # 精听任务访问令牌
    # NULL means a legacy task whose student-choice behaviour must be kept.
    # New intensive-listening assignments explicitly store one of
    # system/review/basic/standard/challenge.
    listening_training_mode = db.Column(db.String(24), nullable=True)
    reading_test_id = db.Column(db.String(120), index=True)
    reading_passage_number = db.Column(db.Integer)
    reading_access_token = db.Column(db.String(64), index=True)
    # One publish request can create several Tasks, so the caller stores a
    # request key namespaced by student.  The unique index makes a browser
    # retry safe even when two handlers reach the insert path together.
    assignment_idempotency_key = db.Column(db.String(128), unique=True, index=True)

    creator = db.relationship("User", backref=db.backref("legacy_tasks", lazy="dynamic"))
    material = db.relationship("MaterialBank", backref=db.backref("tasks", lazy="dynamic"))
    plan_item = db.relationship("PlanItem", backref=db.backref("legacy_tasks", lazy="dynamic"))

    def __repr__(self) -> str:
        return f"<Task {self.student_name} {self.category} {self.status}>"


# owner_filter's bound branch. Legacy tasks (NULL) stay out of the index; existing
# databases get it from practice_access.ensure_owner_index at startup.
db.Index(
    "ix_task_practice_student_id",
    Task.practice_student_id,
    sqlite_where=Task.practice_student_id.isnot(None),
)


@event.listens_for(Session, "do_orm_execute")
def _hide_cancelled_tasks(execute_state) -> None:
    """Keep soft-cancelled legacy tasks out of normal application reads."""

    if not execute_state.is_select or execute_state.execution_options.get(
        "include_cancelled_tasks"
    ):
        return
    execute_state.statement = execute_state.statement.options(
        with_loader_criteria(
            Task,
            lambda task: task.cancelled_at.is_(None),
            include_aliases=True,
        )
    )


class ListeningSegmentResult(db.Model):
    """每句精听听写的提交结果。"""

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    student_name = db.Column(db.String(64), nullable=False, index=True)
    segment_index = db.Column(db.Integer, nullable=False)
    segment_text = db.Column(db.Text)
    hidden_word_indices = db.Column(db.Text)   # JSON list
    answers_json = db.Column(db.Text)          # JSON list
    correct_words = db.Column(db.Integer, default=0, nullable=False)
    total_words = db.Column(db.Integer, default=0, nullable=False)
    accuracy = db.Column(db.Float, default=0.0, nullable=False)
    is_completed = db.Column(db.Boolean, default=False, nullable=False)
    attempt_count = db.Column(db.Integer, default=0, nullable=False)
    # review marks a completion-only listening check; the other values record
    # the immutable first-attempt difficulty for later rendering and audit.
    training_level = db.Column(db.String(16), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    task = db.relationship("Task", backref=db.backref("listening_results", lazy="dynamic", cascade="all, delete"))

    __table_args__ = (
        db.UniqueConstraint("task_id", "segment_index", name="uq_task_segment"),
    )


class ListeningRepeatResult(db.Model):
    """每句精听跟读评测结果。"""

    __tablename__ = "listening_repeat_result"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    student_name = db.Column(db.String(64), nullable=False, index=True)
    segment_index = db.Column(db.Integer, nullable=False)
    segment_text = db.Column(db.Text)
    audio_url = db.Column(db.String(500))
    overall_score = db.Column(db.Float, default=0.0, nullable=False)
    pron_accuracy = db.Column(db.Float, default=0.0, nullable=False)
    pron_fluency = db.Column(db.Float, default=0.0, nullable=False)
    pron_completion = db.Column(db.Float, default=0.0, nullable=False)
    suggested_score_100 = db.Column(db.Float, default=0.0, nullable=False)
    words_json = db.Column(db.Text)
    is_passed = db.Column(db.Boolean, default=False, nullable=False)
    attempt_count = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    task = db.relationship("Task", backref=db.backref("listening_repeat_results", lazy="dynamic", cascade="all, delete"))

    __table_args__ = (
        db.UniqueConstraint("task_id", "segment_index", name="uq_task_repeat_segment"),
    )


class ListeningTestSubmission(db.Model):
    """剑桥雅思听力整套 Test 的自动判分结果。"""

    __tablename__ = "listening_test_submission"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, unique=True, index=True)
    student_name = db.Column(db.String(64), nullable=False, index=True)
    test_id = db.Column(db.String(120), nullable=False, index=True)
    test_title = db.Column(db.String(200))
    correct_count = db.Column(db.Integer, default=0, nullable=False)
    total_count = db.Column(db.Integer, default=0, nullable=False)
    accuracy = db.Column(db.Float, default=0.0, nullable=False)
    ielts_score = db.Column(db.Float)
    completion_rate = db.Column(db.Float, default=100.0, nullable=False)
    duration_seconds = db.Column(db.Integer, default=0, nullable=False)
    answers_json = db.Column(db.Text)
    results_json = db.Column(db.Text)
    wrong_numbers_json = db.Column(db.Text)
    attempt_count = db.Column(db.Integer, default=1, nullable=False)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    task = db.relationship("Task", backref=db.backref("listening_test_submission", uselist=False, cascade="all, delete"))


class ReadingTestSubmission(db.Model):
    """剑桥雅思阅读整套 Test 的自动判分结果。"""

    __tablename__ = "reading_test_submission"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, unique=True, index=True)
    student_name = db.Column(db.String(64), nullable=False, index=True)
    test_id = db.Column(db.String(120), nullable=False, index=True)
    test_title = db.Column(db.String(200))
    correct_count = db.Column(db.Integer, default=0, nullable=False)
    total_count = db.Column(db.Integer, default=0, nullable=False)
    accuracy = db.Column(db.Float, default=0.0, nullable=False)
    ielts_score = db.Column(db.Float)
    completion_rate = db.Column(db.Float, default=100.0, nullable=False)
    duration_seconds = db.Column(db.Integer, default=0, nullable=False)
    answers_json = db.Column(db.Text)
    results_json = db.Column(db.Text)
    wrong_numbers_json = db.Column(db.Text)
    attempt_count = db.Column(db.Integer, default=1, nullable=False)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    task = db.relationship("Task", backref=db.backref("reading_test_submission", uselist=False, cascade="all, delete"))


class PracticeSubmissionAttempt(db.Model):
    """Append-only snapshot for each IELTS listening/reading submission."""

    __tablename__ = "practice_submission_attempt"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    student_name = db.Column(db.String(64), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False, index=True)
    test_id = db.Column(db.String(120), nullable=False, index=True)
    test_title = db.Column(db.String(200))
    scope_number = db.Column(db.Integer)
    attempt_number = db.Column(db.Integer, default=1, nullable=False)
    correct_count = db.Column(db.Integer, default=0, nullable=False)
    total_count = db.Column(db.Integer, default=0, nullable=False)
    accuracy = db.Column(db.Float, default=0.0, nullable=False)
    ielts_score = db.Column(db.Float)
    completion_rate = db.Column(db.Float, default=100.0, nullable=False)
    duration_seconds = db.Column(db.Integer, default=0, nullable=False)
    answers_json = db.Column(db.Text)
    results_json = db.Column(db.Text)
    wrong_numbers_json = db.Column(db.Text)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    task = db.relationship(
        "Task",
        backref=db.backref("practice_submission_attempts", lazy="dynamic", cascade="all, delete"),
    )

    __table_args__ = (
        db.UniqueConstraint(
            "kind",
            "task_id",
            "attempt_number",
            name="uq_practice_submission_attempt",
        ),
    )


class ClassroomGrant(db.Model):
    """Revocable classroom session. Only the digest is persisted."""

    __tablename__ = "classroom_grant"
    key = db.Column(db.String(64), primary_key=True)
    expires = db.Column(db.Integer, nullable=False, index=True)


class PracticeRound(db.Model):
    """One transactional claim per student + material + task/scope + client round."""

    __tablename__ = "practice_round"
    key = db.Column(db.String(64), primary_key=True)
    canonical_key = db.Column(db.String(64), unique=True)
    material_version = db.Column(db.String(64))
    student_id = db.Column(db.Integer, db.ForeignKey("student_profile.id"), nullable=False)
    fingerprint = db.Column(db.String(64), nullable=False)
    attempt_id = db.Column(db.Integer, db.ForeignKey("practice_submission_attempt.id"), unique=True)
    attempt = db.relationship("PracticeSubmissionAttempt")


class ToeflTestSubmission(db.Model):
    """One retained TOEFL practice attempt for a verified student."""

    __tablename__ = "toefl_test_submission"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=False, index=True
    )
    student_name = db.Column(db.String(64), nullable=False, index=True)
    exam_id = db.Column(db.String(64), nullable=False, index=True)
    exam_title = db.Column(db.String(200))
    subject = db.Column(db.String(20), nullable=False, index=True)
    attempt_number = db.Column(db.Integer, default=1, nullable=False)
    status = db.Column(db.String(24), default="submitted", nullable=False, index=True)
    correct_count = db.Column(db.Integer, default=0, nullable=False)
    auto_total = db.Column(db.Integer, default=0, nullable=False)
    accuracy = db.Column(db.Float, default=0.0, nullable=False)
    practice_score = db.Column(db.Float)
    score_max = db.Column(db.Float)
    duration_seconds = db.Column(db.Integer, default=0, nullable=False)
    responses_json = db.Column(db.Text)
    results_json = db.Column(db.Text)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    student = db.relationship(
        "StudentProfile",
        backref=db.backref(
            "toefl_test_submissions", lazy="dynamic", cascade="all, delete-orphan"
        ),
    )
    responses = db.relationship(
        "ToeflQuestionResponse",
        backref="submission",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "exam_id",
            "subject",
            "attempt_number",
            name="uq_toefl_submission_attempt",
        ),
    )


class ToeflQuestionResponse(db.Model):
    """Retained answer, recording, transcript, and review state for one item."""

    __tablename__ = "toefl_question_response"

    id = db.Column(db.Integer, primary_key=True)
    submission_id = db.Column(
        db.Integer,
        db.ForeignKey("toefl_test_submission.id"),
        nullable=False,
        index=True,
    )
    question_id = db.Column(db.String(100), nullable=False, index=True)
    question_number = db.Column(db.String(20))
    response_type = db.Column(db.String(20), nullable=False)
    task_type = db.Column(db.String(40))
    response_text = db.Column(db.Text)
    audio_url = db.Column(db.String(500))
    transcript = db.Column(db.Text)
    machine_score = db.Column(db.Float)
    teacher_score = db.Column(db.Float)
    final_score = db.Column(db.Float)
    score_max = db.Column(db.Float)
    status = db.Column(db.String(24), default="submitted", nullable=False, index=True)
    grading_engine = db.Column(db.String(80))
    result_json = db.Column(db.Text)
    teacher_feedback = db.Column(db.Text)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    reviewed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    reviewer = db.relationship("User", foreign_keys=[reviewed_by])

    __table_args__ = (
        db.UniqueConstraint(
            "submission_id",
            "question_id",
            name="uq_toefl_submission_question",
        ),
    )


class ToeflMockAttempt(db.Model):
    """Server-owned state for one spec-driven TOEFL v2 mock attempt."""

    __tablename__ = "toefl_mock_attempt"

    id = db.Column(db.String(36), primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=True, index=True
    )
    actor_key = db.Column(db.String(64), nullable=False, index=True)
    exam_id = db.Column(db.String(80), nullable=False, index=True)
    sections_json = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(24), default="in_progress", nullable=False, index=True)
    is_preview = db.Column(db.Boolean, default=False, nullable=False)
    current_phase = db.Column(db.String(80))
    remaining_seconds = db.Column(db.Integer)
    state_json = db.Column(db.Text, nullable=False, default="{}")
    routes_json = db.Column(db.Text, nullable=False, default="{}")
    started_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    completed_at = db.Column(db.DateTime)
    review_status = db.Column(
        db.String(24), default="not_started", nullable=False, index=True
    )
    review_version = db.Column(db.Integer, default=1, nullable=False)
    review_reviewer_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=True, index=True
    )
    review_updated_at = db.Column(db.DateTime)
    review_published_at = db.Column(db.DateTime)
    review_reopened_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False
    )

    student = db.relationship("StudentProfile", foreign_keys=[student_id])

    responses = db.relationship(
        "ToeflMockResponse",
        backref="attempt",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    review_reviewer = db.relationship(
        "User", foreign_keys=[review_reviewer_id]
    )


class ToeflMockResponse(db.Model):
    """Incrementally persisted response for a TOEFL v2 mock attempt."""

    __tablename__ = "toefl_mock_response"

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(
        db.String(36),
        db.ForeignKey("toefl_mock_attempt.id"),
        nullable=False,
        index=True,
    )
    question_id = db.Column(db.String(120), nullable=False, index=True)
    response_json = db.Column(db.Text, nullable=False, default="null")
    recording_token = db.Column(db.String(500))
    review_status = db.Column(
        db.String(24), default="pending", nullable=False, index=True
    )
    teacher_score = db.Column(db.Float)
    # Kept for backwards-compatible reads, but TOEFL v2 task scoring always
    # uses the fixed ETS task-level maximum of 5.
    score_max = db.Column(db.Float, default=5.0)
    rubric_code = db.Column(db.String(64))
    rubric_version = db.Column(db.String(24))
    teacher_feedback = db.Column(db.Text)
    reviewed_by = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=True, index=True
    )
    reviewed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=utcnow_naive, onupdate=utcnow_naive, nullable=False
    )

    reviewer = db.relationship("User", foreign_keys=[reviewed_by])

    __table_args__ = (
        db.UniqueConstraint(
            "attempt_id",
            "question_id",
            name="uq_toefl_mock_attempt_question",
        ),
    )


# ---- Class Feedback (Scheduler) ----

class ClassFeedback(db.Model, TimestampMixin):
    """Teacher feedback for a scheduled class (external scheduler)."""

    __tablename__ = "class_feedback"

    id = db.Column(db.Integer, primary_key=True)
    schedule_uid = db.Column(db.String(64), unique=True, nullable=False, index=True)
    schedule_id = db.Column(db.String(64), index=True)
    scheduler_student_id = db.Column(db.Integer, index=True)
    student_name = db.Column(db.String(64), index=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    teacher_name = db.Column(db.String(64))
    course_name = db.Column(db.String(128))
    start_time = db.Column(db.String(32))
    end_time = db.Column(db.String(32))
    schedule_date = db.Column(db.String(10), index=True)
    feedback_text = db.Column(db.Text, nullable=False)
    feedback_image = db.Column(db.String(200))
    pushed_at = db.Column(db.DateTime)
    push_success = db.Column(db.Boolean, default=False, nullable=False)

    teacher = db.relationship("User", backref=db.backref("class_feedback", lazy="dynamic"))

    def __repr__(self) -> str:
        return f"<ClassFeedback {self.schedule_uid}>"


class ScheduleSnapshot(db.Model, TimestampMixin):
    """Snapshot of schedules for change detection."""

    __tablename__ = "schedule_snapshot"

    id = db.Column(db.Integer, primary_key=True)
    schedule_uid = db.Column(db.String(64), unique=True, nullable=False, index=True)
    schedule_id = db.Column(db.String(64), index=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    scheduler_teacher_id = db.Column(db.Integer, index=True)
    student_id = db.Column(db.Integer, index=True)
    student_name = db.Column(db.String(64), index=True)
    course_name = db.Column(db.String(128))
    start_time = db.Column(db.String(32))
    end_time = db.Column(db.String(32))
    schedule_date = db.Column(db.String(10), index=True)
    status = db.Column(db.String(16), default="active", nullable=False)
    last_seen = db.Column(db.DateTime, index=True)

    teacher = db.relationship("User", backref=db.backref("schedule_snapshots", lazy="dynamic"))

    def __repr__(self) -> str:
        return f"<ScheduleSnapshot {self.schedule_uid} {self.status}>"

# ============================================================================
# Material Bank System (Structured Questions)
# ============================================================================

class MaterialBank(db.Model, TimestampMixin, SoftDeleteMixin):
    """Material bank for structured learning materials."""
    
    __tablename__ = "material_bank"
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    type = db.Column(db.String(50), nullable=False, index=True)  # grammar/translation/speaking/writing
    description = db.Column(db.Text)  # Knowledge points explanation
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)
    
    # Relationships
    creator = db.relationship("User", backref=db.backref("materials", lazy="dynamic"))
    questions = db.relationship("Question", backref="material", lazy="dynamic", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<MaterialBank {self.id}: {self.title}>"


class Question(db.Model, TimestampMixin):
    """Individual question within a material."""
    
    __tablename__ = "question"
    
    id = db.Column(db.Integer, primary_key=True)
    material_id = db.Column(db.Integer, db.ForeignKey("material_bank.id"), nullable=False, index=True)
    sequence = db.Column(db.Integer, nullable=False)  # Order in material (1, 2, 3...)
    question_type = db.Column(db.String(50), nullable=False)  # text/audio/choice
    content = db.Column(db.Text, nullable=False)  # Question text
    reference_answer = db.Column(db.Text)  # Reference answer (for teacher)
    hint = db.Column(db.Text)  # Optional hint for students
    explanation = db.Column(db.Text)  # Grammar explanation for translation exercises
    points = db.Column(db.Integer, default=1)  # Points for this question
    
    # Relationships
    options = db.relationship("QuestionOption", backref="question", lazy="dynamic", cascade="all, delete-orphan")
    answers = db.relationship("StudentAnswer", backref="question", lazy="dynamic")
    
    def __repr__(self):
        return f"<Question {self.id}: {self.sequence}. {self.content[:30]}...>"


class QuestionOption(db.Model):
    """Multiple choice options for questions."""
    
    __tablename__ = "question_option"
    
    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), nullable=False, index=True)
    option_key = db.Column(db.String(10), nullable=False)  # A, B, C, D
    option_text = db.Column(db.Text, nullable=False)
    
    def __repr__(self):
        return f"<QuestionOption {self.option_key}: {self.option_text[:20]}...>"


class StudentAnswer(db.Model, TimestampMixin):
    """Student answers to questions."""
    
    __tablename__ = "student_answer"
    
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    
    # Answer content
    answer_type = db.Column(db.String(50), nullable=False)  # text/audio/choice
    text_answer = db.Column(db.Text)  # For text/choice questions
    audio_url = db.Column(db.String(500))  # For audio questions
    submitted_at = db.Column(db.DateTime)
    
    # Grading
    reviewed = db.Column(db.Boolean, default=False, nullable=False, index=True)
    is_correct = db.Column(db.Boolean)  # Optional: correct/incorrect
    is_uncertain = db.Column(db.Boolean, default=False, nullable=False, index=True)
    teacher_comment = db.Column(db.Text)  # Teacher's feedback
    reviewed_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    reviewed_at = db.Column(db.DateTime)
    
    # Relationships
    task = db.relationship("Task", backref=db.backref("student_answers", lazy="dynamic", cascade="all, delete"))
    student = db.relationship("User", foreign_keys=[student_id], backref=db.backref("my_answers", lazy="dynamic"))
    reviewer = db.relationship("User", foreign_keys=[reviewed_by], backref=db.backref("reviewed_answers", lazy="dynamic"))
    
    def __repr__(self):
        return f"<StudentAnswer task={self.task_id} q={self.question_id} student={self.student_id}>"


class StudySession(db.Model):
    """Legacy timer segments; superseded by PlanItemSession."""

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"))
    started_at = db.Column(db.DateTime, nullable=False)
    ended_at = db.Column(db.DateTime)
    seconds = db.Column(db.Integer, default=0)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    task = db.relationship("Task", backref=db.backref("sessions", lazy="dynamic"))
    creator = db.relationship("User", backref=db.backref("legacy_sessions", lazy="dynamic"))

    def close(self, ended_at: datetime) -> None:
        if self.ended_at:
            return
        self.ended_at = ended_at
        delta = (self.ended_at - self.started_at).total_seconds()
        self.seconds = max(0, int(delta))

    def __repr__(self) -> str:
        return f"<StudySession id={self.id} task={self.task_id} sec={self.seconds}>"

class CoursePlan(db.Model, TimestampMixin, SoftDeleteMixin):
    """Stores generated IELTS/TOEFL study plans."""

    __tablename__ = "course_plan"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=False
    )
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

    # Store the full JSON structure from the frontend
    # { student: {...}, phases: [...], pricing: [...] }
    plan_data = db.Column(db.JSON, nullable=False)

    # Metadata for easier querying
    title = db.Column(db.String(200))  # e.g. "张三 - 2025雅思规划"
    
    # Relationships
    student = db.relationship("StudentProfile", backref="course_plans")
    creator = db.relationship("User", backref="created_course_plans")

    def __repr__(self):
        return f"<CoursePlan {self.title}>"


class StageReport(db.Model, TimestampMixin, SoftDeleteMixin):
    """Stores editable phase/stage study reports for each student."""

    __tablename__ = "stage_report"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=False, index=True
    )
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    start_date = db.Column(db.Date, nullable=False, index=True)
    end_date = db.Column(db.Date, nullable=False, index=True)
    title = db.Column(db.String(200))
    report_data = db.Column(db.JSON, nullable=False)

    student = db.relationship("StudentProfile", backref="stage_reports")
    creator = db.relationship("User", backref="created_stage_reports")

    def __repr__(self):
        return f"<StageReport {self.title}>"


# ============================================================================
# Dictation System (Listening Practice)
# ============================================================================

class DictationBook(db.Model, TimestampMixin, SoftDeleteMixin):
    """Word book/list for dictation practice."""
    
    __tablename__ = "dictation_book"
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    word_count = db.Column(db.Integer, default=0, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)
    # 'dictation' = hear word, type spelling; 'translation' = see Chinese, type English
    book_type = db.Column(db.String(20), default='dictation', nullable=False)
    # Teacher-facing default for newly created v2 tasks. Nullable books keep
    # the legacy behavior when no catalog mapping is known.
    default_vocabulary_goal = db.Column(db.String(32), nullable=True, index=True)
    # Independent curriculum axis used for catalog/reporting; it does not
    # select the four-dimension training behavior.
    course_system = db.Column(db.String(32), nullable=True, index=True)

    # Relationships
    creator = db.relationship("User", backref=db.backref("dictation_books", lazy="dynamic"))
    words = db.relationship("DictationWord", backref="book", lazy="dynamic", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<DictationBook {self.title}>"


class VocabularySense(db.Model, TimestampMixin):
    """A stable meaning shared by word entries from multiple books.

    The v2 mastery key is (student, sense), never (student, spelling). A
    catalog/importer may provide a stronger ``canonical_key`` later; the v2
    service also derives a conservative key from lemma + meaning for legacy
    word rows. Different translations therefore remain different senses.
    """

    __tablename__ = "vocabulary_sense"
    __table_args__ = (
        db.UniqueConstraint("canonical_key", name="uq_vocabulary_sense_canonical_key"),
    )

    id = db.Column(db.Integer, primary_key=True)
    canonical_key = db.Column(db.String(255), nullable=False, index=True)
    lemma = db.Column(db.String(100), nullable=False, index=True)
    meaning_zh = db.Column(db.Text)
    part_of_speech = db.Column(db.String(32))
    definition_en = db.Column(db.Text)

    words = db.relationship(
        "DictationWord",
        backref=db.backref("sense", lazy="joined"),
        lazy="dynamic",
    )


class DictationWord(db.Model, TimestampMixin):
    """Individual word entry in a dictation book."""
    
    __tablename__ = "dictation_word"
    
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey("dictation_book.id"), nullable=False, index=True)
    sense_id = db.Column(db.Integer, db.ForeignKey("vocabulary_sense.id"), nullable=True, index=True)
    sequence = db.Column(db.Integer, nullable=False)  # Order in book (1, 2, 3...)
    word = db.Column(db.String(100), nullable=False)
    # JSON array of teacher-approved alternative English answers.
    accepted_answers = db.Column(db.Text)
    phonetic = db.Column(db.String(100))  # IPA phonetic notation
    translation = db.Column(db.Text)  # Chinese translation/meaning
    audio_us = db.Column(db.String(200))  # American English audio path
    audio_uk = db.Column(db.String(200))  # British English audio path
    core_meaning_zh = db.Column(db.Text)  # Short, teaching-focused Chinese meaning
    usage_pattern = db.Column(db.Text)  # Common collocation or sentence pattern
    usage_pattern_glosses_json = db.Column(db.Text)  # Reviewed display-only translations
    example_en = db.Column(db.Text)  # Example sentence
    example_zh = db.Column(db.Text)  # Chinese translation of example sentence
    usage_note = db.Column(db.Text)  # Short usage/collocation note
    usage_note_audited = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        server_default="0",
        index=True,
    )  # True = reviewer audited; either filled or intentionally blank
    vocab_ai_status = db.Column(db.String(20), default="empty", nullable=False, index=True)
    vocab_ai_model = db.Column(db.String(100))
    vocab_ai_generated_at = db.Column(db.DateTime)
    vocab_reviewed_at = db.Column(db.DateTime, index=True)
    vocab_report_count = db.Column(db.Integer, default=0, nullable=False, index=True)
    
    def __repr__(self):
        return f"<DictationWord {self.word}>"


class DictationRecord(db.Model, TimestampMixin):
    """Student's dictation answer record."""
    
    __tablename__ = "dictation_record"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "attempt_id",
            name="uq_dictation_record_student_attempt",
        ),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), index=True)  # Optional: linked task
    book_id = db.Column(db.Integer, db.ForeignKey("dictation_book.id"), nullable=False, index=True)
    word_id = db.Column(db.Integer, db.ForeignKey("dictation_word.id"), nullable=False, index=True)
    student_answer = db.Column(db.String(100))
    is_correct = db.Column(db.Boolean, nullable=False)
    # Explicit action on a submitted answer. Historical rows are ordinary answers.
    response_kind = db.Column(
        db.String(16), nullable=False, default="answer", server_default="answer"
    )
    # Current clients use native for all system-keyboard answers. ``strict``
    # and ``compatible`` remain as historical/old-client values; a grant link
    # is optional audit metadata and no longer controls submission.
    input_mode = db.Column(db.String(20), nullable=True, index=True)
    input_grant_id = db.Column(
        db.Integer,
        db.ForeignKey("dictation_input_grant.id"),
        nullable=True,
        index=True,
    )
    # New clients send a durable id for every answer so network retries are
    # safe.  Legacy rows keep this nullable and continue to work unchanged.
    attempt_id = db.Column(db.String(96), nullable=True, index=True)
    is_first_attempt = db.Column(db.Boolean, nullable=False, default=True, index=True)
    task_review_id = db.Column(
        db.Integer,
        db.ForeignKey("dictation_task_review.id"),
        nullable=True,
        index=True,
    )
    # v2 vocabulary attempts use their own snapshot table while retaining the
    # same durable attempt idempotency surface and history record.
    vocabulary_task_review_id = db.Column(
        db.Integer,
        db.ForeignKey("vocabulary_task_review.id"),
        nullable=True,
        index=True,
    )
    vocabulary_dimension = db.Column(db.String(32), nullable=True, index=True)
    vocabulary_question_id = db.Column(db.String(96), nullable=True, index=True)
    # Group-flow statistics are server-owned. A guidance context choice can
    # be retained as an event while excluded from the task denominator when a
    # harder production question exists for the same sense/dimension.
    vocabulary_phase = db.Column(db.String(32), nullable=True, index=True)
    vocabulary_score_eligible = db.Column(db.Boolean, nullable=True, index=True)
    vocabulary_mastery_applied = db.Column(db.Boolean, nullable=True, index=True)
    
    # Relationships
    student = db.relationship("User", backref=db.backref("dictation_records", lazy="dynamic"))
    book = db.relationship("DictationBook", backref=db.backref("records", lazy="dynamic"))
    word = db.relationship("DictationWord", backref=db.backref("records", lazy="dynamic"))
    task = db.relationship("Task", backref=db.backref("dictation_records", lazy="dynamic"))
    input_grant = db.relationship("DictationInputGrant")
    vocabulary_task_review = db.relationship("VocabularyTaskReview")
    
    def __repr__(self):
        return f"<DictationRecord student={self.student_id} word={self.word_id} correct={self.is_correct}>"


class DictationAnswerAppeal(db.Model, TimestampMixin):
    """Student appeal for an answer that vocabulary practice marked wrong."""

    __tablename__ = "dictation_answer_appeal"

    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    word_id = db.Column(db.Integer, db.ForeignKey("dictation_word.id"), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey("dictation_book.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), index=True)
    mode = db.Column(db.String(20), nullable=False, index=True)
    student_answer = db.Column(db.String(200), nullable=False)
    reference_answer = db.Column(db.String(200), nullable=False)
    reason = db.Column(db.String(500))
    status = db.Column(
        db.String(20), nullable=False, default=STATUS_PENDING, index=True
    )
    reviewer_id = db.Column(db.Integer, db.ForeignKey("user.id"), index=True)
    reviewed_at = db.Column(db.DateTime, index=True)
    resolution_note = db.Column(db.String(500))
    added_to_accepted_answers = db.Column(db.Boolean, nullable=False, default=False)

    student = db.relationship(
        "User",
        foreign_keys=[student_id],
        backref=db.backref("dictation_answer_appeals", lazy="dynamic"),
    )
    reviewer = db.relationship("User", foreign_keys=[reviewer_id])
    word = db.relationship("DictationWord", backref=db.backref("answer_appeals", lazy="dynamic"))
    book = db.relationship("DictationBook")
    task = db.relationship("Task")

    def __repr__(self):
        return f"<DictationAnswerAppeal student={self.student_id} word={self.word_id} status={self.status}>"


class DictationInputGrant(db.Model, TimestampMixin):
    """Staff-issued native-input permission for vocabulary dictation tasks."""

    __tablename__ = "dictation_input_grant"
    __table_args__ = (
        db.Index(
            "ix_dictation_input_grant_student_active",
            "student_id",
            "revoked_at",
            "expires_at",
        ),
        db.Index(
            "ix_dictation_input_grant_task_active",
            "task_id",
            "revoked_at",
            "expires_at",
        ),
    )

    SCOPE_STUDENT = "student"
    SCOPE_TASK = "task"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profile.id"),
        nullable=False,
        index=True,
    )
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=True, index=True)
    scope = db.Column(db.String(16), nullable=False, default=SCOPE_STUDENT)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    revoked_at = db.Column(db.DateTime, nullable=True, index=True)
    reason = db.Column(db.String(255))

    student = db.relationship(
        "User",
        foreign_keys=[student_id],
        backref=db.backref("dictation_input_grants", lazy="dynamic"),
    )
    teacher = db.relationship(
        "User",
        foreign_keys=[teacher_id],
        backref=db.backref("issued_dictation_input_grants", lazy="dynamic"),
    )
    student_profile = db.relationship("StudentProfile")
    task = db.relationship("Task")

    def __repr__(self):
        return f"<DictationInputGrant student={self.student_id} scope={self.scope} expires={self.expires_at}>"


class StudentWordMastery(db.Model, TimestampMixin):
    """Per-student, per-word mastery state for spaced-repetition review."""

    __tablename__ = "student_word_mastery"
    __table_args__ = (
        db.UniqueConstraint("student_id", "word_id", name="uq_mastery_student_word"),
    )

    REVIEW_INTERVALS_DAYS = [1, 3, 7, 14]
    LEVEL_GRADUATED = 5
    STREAK_TO_PROMOTE = 2

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    word_id = db.Column(db.Integer, db.ForeignKey("dictation_word.id"), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey("dictation_book.id"), nullable=False, index=True)

    mistake_count = db.Column(db.Integer, default=0, nullable=False)
    correct_streak = db.Column(db.Integer, default=0, nullable=False)
    review_level = db.Column(db.Integer, default=0, nullable=False, index=True)
    next_review_at = db.Column(db.DateTime, nullable=True, index=True)
    last_seen_at = db.Column(db.DateTime, nullable=True)
    last_mode = db.Column(db.String(20), nullable=True)

    # Automatic wrong-word loop.  These fields are intentionally separate from
    # the older review_level/next_review_at state used by the original review
    # page, so old clients and existing reports remain compatible.
    auto_review_active = db.Column(
        db.Boolean, nullable=False, default=False, index=True
    )
    auto_review_due_at = db.Column(db.DateTime, nullable=True, index=True)
    auto_review_correct_streak = db.Column(
        db.Integer, nullable=False, default=0
    )
    auto_review_last_date = db.Column(db.Date, nullable=True)
    # Non-null only when the new server loop explicitly captured a mistake or
    # the student explicitly confirmed a legacy local-word import.  Existing
    # rows stay NULL so the cutoff cannot silently activate historical data.
    auto_review_activated_at = db.Column(db.DateTime, nullable=True, index=True)

    student = db.relationship("User", backref=db.backref("word_mastery", lazy="dynamic"))
    word = db.relationship("DictationWord", backref=db.backref("mastery_records", lazy="dynamic"))
    book = db.relationship("DictationBook", backref=db.backref("mastery_records", lazy="dynamic"))

    def __repr__(self):
        return f"<StudentWordMastery s={self.student_id} w={self.word_id} lvl={self.review_level}>"

    @classmethod
    def apply_answer(
        cls,
        *,
        student_id,
        word_id,
        book_id,
        is_correct,
        mode=None,
        now=None,
        create_if_missing=False,
    ):
        """Update or create the mastery row for a (student, word) after an answer.

        Rules:
        - Correct answer: only updates an existing row. correct_streak += 1; once it
          reaches STREAK_TO_PROMOTE, the level advances and a new next_review_at is
          set from REVIEW_INTERVALS_DAYS. Reaching LEVEL_GRADUATED clears the queue.
        - Wrong answer: creates the row if absent, increments mistake_count, resets
          streak, and forces review_level back to 1 with next_review_at = now + 1d.
        """
        now = now or datetime.utcnow()
        mastery = cls.query.filter_by(student_id=student_id, word_id=word_id).first()

        if is_correct:
            if mastery is None:
                if not create_if_missing:
                    return None
                mastery = cls(
                    student_id=student_id,
                    word_id=word_id,
                    book_id=book_id,
                    mistake_count=0,
                    correct_streak=1,
                    review_level=1,
                    next_review_at=now + timedelta(days=cls.REVIEW_INTERVALS_DAYS[0]),
                    last_seen_at=now,
                    last_mode=mode,
                )
                db.session.add(mastery)
                return mastery
            mastery.last_seen_at = now
            mastery.last_mode = mode
            mastery.correct_streak += 1
            if (
                mastery.correct_streak >= cls.STREAK_TO_PROMOTE
                and mastery.review_level < cls.LEVEL_GRADUATED
            ):
                mastery.review_level += 1
                mastery.correct_streak = 0
                if mastery.review_level >= cls.LEVEL_GRADUATED:
                    mastery.next_review_at = None
                else:
                    days = cls.REVIEW_INTERVALS_DAYS[mastery.review_level - 1]
                    mastery.next_review_at = now + timedelta(days=days)
            return mastery

        if mastery is None:
            mastery = cls(
                student_id=student_id,
                word_id=word_id,
                book_id=book_id,
                mistake_count=0,
                correct_streak=0,
                review_level=0,
            )
            db.session.add(mastery)
        mastery.mistake_count += 1
        mastery.correct_streak = 0
        mastery.review_level = 1
        mastery.next_review_at = now + timedelta(days=cls.REVIEW_INTERVALS_DAYS[0])
        mastery.last_seen_at = now
        mastery.last_mode = mode
        return mastery

    @classmethod
    def mode_for_level(cls, level):
        """Return the practice mode to use when reviewing a word at the given level.

        Difficulty ratchets up with the level so that students move from passive
        recognition (en→zh) to active production (zh→en) to listening (audio→en).
        """
        if level <= 1:
            return "en_to_zh"
        if level == 2:
            return "zh_to_en"
        return "audio_to_en"


class StudentVocabularyMastery(db.Model, TimestampMixin):
    """Four independent long-term dimensions for one student/sense pair."""

    __tablename__ = "student_vocabulary_mastery"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "sense_id",
            name="uq_student_vocabulary_mastery_student_sense",
        ),
        db.Index(
            "ix_student_vocabulary_mastery_due",
            "student_id",
            "meaning_recall_next_due_at",
            "form_recall_next_due_at",
            "audio_form_recall_next_due_at",
            "context_use_next_due_at",
        ),
    )

    DIMENSIONS = (
        "meaning_recall",
        "form_recall",
        "audio_form_recall",
        "context_use",
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    sense_id = db.Column(db.Integer, db.ForeignKey("vocabulary_sense.id"), nullable=False, index=True)
    representative_word_id = db.Column(
        db.Integer,
        db.ForeignKey("dictation_word.id"),
        nullable=True,
        index=True,
    )
    representative_book_id = db.Column(
        db.Integer,
        db.ForeignKey("dictation_book.id"),
        nullable=True,
        index=True,
    )

    # Stage 0 = not started. Stages 1..6 correspond to successful reviews at
    # +1/+3/+7/+14/+30/+60 days. Stage 6 remains active forever.
    meaning_recall_stage = db.Column(db.Integer, nullable=False, default=0)
    meaning_recall_next_due_at = db.Column(db.DateTime, nullable=True, index=True)
    form_recall_stage = db.Column(db.Integer, nullable=False, default=0)
    form_recall_next_due_at = db.Column(db.DateTime, nullable=True, index=True)
    audio_form_recall_stage = db.Column(db.Integer, nullable=False, default=0)
    audio_form_recall_next_due_at = db.Column(db.DateTime, nullable=True, index=True)
    context_use_stage = db.Column(db.Integer, nullable=False, default=0)
    context_use_next_due_at = db.Column(db.DateTime, nullable=True, index=True)

    meaning_recall_last_answered_at = db.Column(db.DateTime, nullable=True)
    form_recall_last_answered_at = db.Column(db.DateTime, nullable=True)
    audio_form_recall_last_answered_at = db.Column(db.DateTime, nullable=True)
    context_use_last_answered_at = db.Column(db.DateTime, nullable=True)
    # A small marker for the one related-dimension remediation permitted after
    # a failed same-dimension delayed retry. It is scheduling metadata only;
    # the four dimension stages remain the source of truth.
    review_related_dimension = db.Column(db.String(32), nullable=True)
    review_related_due_at = db.Column(db.DateTime, nullable=True)
    review_remediation_date = db.Column(db.Date, nullable=True)
    review_remediation_count = db.Column(db.Integer, nullable=False, default=0)
    meaning_recall_long_term_at = db.Column(db.DateTime, nullable=True, index=True)
    form_recall_long_term_at = db.Column(db.DateTime, nullable=True, index=True)
    audio_form_recall_long_term_at = db.Column(db.DateTime, nullable=True, index=True)
    context_use_long_term_at = db.Column(db.DateTime, nullable=True, index=True)
    long_term_mastered_at = db.Column(db.DateTime, nullable=True, index=True)

    student = db.relationship("User", backref=db.backref("vocabulary_mastery", lazy="dynamic"))
    sense = db.relationship("VocabularySense", backref=db.backref("student_mastery", lazy="dynamic"))
    representative_word = db.relationship("DictationWord", foreign_keys=[representative_word_id])
    representative_book = db.relationship("DictationBook", foreign_keys=[representative_book_id])

    @classmethod
    def stage_column(cls, dimension):
        if dimension not in cls.DIMENSIONS:
            raise ValueError(f"invalid vocabulary dimension: {dimension}")
        return getattr(cls, f"{dimension}_stage")

    @classmethod
    def due_column(cls, dimension):
        if dimension not in cls.DIMENSIONS:
            raise ValueError(f"invalid vocabulary dimension: {dimension}")
        return getattr(cls, f"{dimension}_next_due_at")


class VocabularyReviewPolicyEnrollment(db.Model, TimestampMixin):
    """Explicit per-student opt-in; no row is enabled by a migration."""

    __tablename__ = "vocabulary_review_policy_enrollment"

    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    enabled = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    starts_at = db.Column(db.DateTime, nullable=False)
    state_version = db.Column(db.Integer, nullable=False, default=0, server_default="0")


class VocabularyErrorQueue(db.Model, TimestampMixin):
    """Mandatory error state, separate from existing mastery and answer history."""

    __tablename__ = "vocabulary_error_queue"
    __table_args__ = (
        db.UniqueConstraint("student_id", "sense_id", "dimension", name="uq_vocab_error_ability"),
        db.Index("ix_vocab_error_due", "student_id", "cohort_key", "status", "due_local_date"),
        db.Index(
            "ix_vocab_error_paused",
            "student_id",
            "cohort_key",
            "status",
            "pause_until_local_date",
            "id",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    sense_id = db.Column(db.Integer, db.ForeignKey("vocabulary_sense.id"), nullable=False)
    dimension = db.Column(db.String(32), nullable=False)
    cohort_key = db.Column(db.String(32), nullable=False)
    representative_word_id = db.Column(db.Integer, db.ForeignKey("dictation_word.id"))
    status = db.Column(db.String(16), nullable=False, default="active")
    due_local_date = db.Column(db.Date, nullable=False)
    success_count = db.Column(db.Integer, nullable=False, default=0)
    last_success_local_date = db.Column(db.Date)
    last_attempt_local_date = db.Column(db.Date)
    failure_streak = db.Column(db.Integer, nullable=False, default=0)
    pause_until_local_date = db.Column(db.Date)
    opened_at = db.Column(db.DateTime, nullable=False)
    closed_at = db.Column(db.DateTime)
    closed_reason = db.Column(db.String(40))
    version = db.Column(db.Integer, nullable=False, default=0)


class VocabularyPolicyCheckpoint(db.Model, TimestampMixin):
    """A dated sampling opportunity; missed dates never masquerade as D7/D30."""

    __tablename__ = "vocabulary_policy_checkpoint"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "sense_id",
            "dimension",
            "cohort_key",
            "source_kind",
            "source_key",
            "interval_days",
            name="uq_vocab_checkpoint_cohort",
        ),
        db.Index(
            "ix_vocab_checkpoint_due",
            "student_id",
            "cohort_key",
            "status",
            "due_local_date",
        ),
        db.Index(
            "ix_vocab_checkpoint_select",
            "student_id",
            "cohort_key",
            "status",
            "due_local_date",
            "selection_key",
            "id",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    sense_id = db.Column(db.Integer, db.ForeignKey("vocabulary_sense.id"), nullable=False)
    dimension = db.Column(db.String(32), nullable=False)
    cohort_key = db.Column(db.String(32), nullable=False)
    representative_word_id = db.Column(db.Integer, db.ForeignKey("dictation_word.id"))
    source_kind = db.Column(
        db.String(24), nullable=False, default="first_correct", server_default="first_correct"
    )
    source_key = db.Column(
        db.String(96), nullable=False, default="initial", server_default="initial"
    )
    # A graduation links to its immutable closed event; use_alter breaks the
    # metadata dependency cycle with the event's existing checkpoint reference.
    origin_event_id = db.Column(
        db.Integer,
        db.ForeignKey(
            "vocabulary_policy_event.id", name="fk_vocab_checkpoint_origin", use_alter=True
        ),
    )
    selection_key = db.Column(db.String(64), nullable=False, default=checkpoint_selection_default)
    anchor_at = db.Column(db.DateTime, nullable=False)
    interval_days = db.Column(db.Integer, nullable=False)
    due_local_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pending")


class VocabularyPolicyAllocation(db.Model, TimestampMixin):
    """Durable daily capacity and links to unchanged review session/item tables."""

    __tablename__ = "vocabulary_policy_allocation"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id", "local_date", "mode", "ordinal", name="uq_vocab_policy_slot"
        ),
        db.UniqueConstraint("item_id", name="uq_vocab_policy_item"),
        db.UniqueConstraint(
            "student_id",
            "local_date",
            "sense_id",
            "dimension",
            name="uq_vocab_policy_daily_ability",
        ),
        db.Index("ix_vocab_policy_session", "student_id", "session_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    local_date = db.Column(db.Date, nullable=False)
    mode = db.Column(db.String(16), nullable=False)
    ordinal = db.Column(db.Integer, nullable=False)
    kind = db.Column(db.String(16), nullable=False)
    queue_id = db.Column(db.Integer, db.ForeignKey("vocabulary_error_queue.id"))
    checkpoint_id = db.Column(
        db.Integer, db.ForeignKey("vocabulary_policy_checkpoint.id")
    )
    session_id = db.Column(
        db.Integer, db.ForeignKey("vocabulary_review_session.id"), nullable=False
    )
    item_id = db.Column(
        db.Integer, db.ForeignKey("vocabulary_review_item.id"), nullable=False
    )
    sense_id = db.Column(
        db.Integer, db.ForeignKey("vocabulary_sense.id"), nullable=False
    )
    dimension = db.Column(db.String(32), nullable=False)
    status = db.Column(db.String(16), nullable=False, default="reserved")
    answered_at = db.Column(db.DateTime)


class VocabularyPolicyEvent(db.Model, TimestampMixin):
    """Idempotency and teacher-visible transitions without storing answer text."""

    __tablename__ = "vocabulary_policy_event"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id", "source_key", name="uq_vocab_policy_event_source"
        ),
        db.Index("ix_vocab_policy_event_week", "student_id", "local_date", "kind"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    source_key = db.Column(db.String(192), nullable=False)
    queue_id = db.Column(db.Integer, db.ForeignKey("vocabulary_error_queue.id"))
    checkpoint_id = db.Column(
        db.Integer, db.ForeignKey("vocabulary_policy_checkpoint.id")
    )
    allocation_id = db.Column(
        db.Integer, db.ForeignKey("vocabulary_policy_allocation.id")
    )
    sense_id = db.Column(db.Integer, db.ForeignKey("vocabulary_sense.id"))
    dimension = db.Column(db.String(32))
    kind = db.Column(db.String(32), nullable=False)
    source = db.Column(db.String(16), nullable=False)
    occurred_at = db.Column(db.DateTime, nullable=False)
    local_date = db.Column(db.Date, nullable=False)
    is_correct = db.Column(db.Boolean)
    detail_code = db.Column(db.String(48))


class VocabularyTaskReview(db.Model, TimestampMixin):
    """Server-owned v2 task item and first-answer snapshot."""

    __tablename__ = "vocabulary_task_review"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "task_id",
            "word_id",
            "sense_id",
            "dimension",
            name="uq_vocabulary_task_review_item",
        ),
        db.Index(
            "ix_vocabulary_task_review_task_order",
            "student_id",
            "task_id",
            "queue_index",
        ),
    )

    SOURCE_ASSIGNED = "assigned"
    SOURCE_DUE = "due"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey("dictation_book.id"), nullable=False, index=True)
    word_id = db.Column(db.Integer, db.ForeignKey("dictation_word.id"), nullable=False, index=True)
    sense_id = db.Column(db.Integer, db.ForeignKey("vocabulary_sense.id"), nullable=False, index=True)
    dimension = db.Column(db.String(32), nullable=False, index=True)
    source = db.Column(db.String(16), nullable=False, default=SOURCE_ASSIGNED)
    review_date = db.Column(db.Date, nullable=True, index=True)
    # If the assigned word was already due when this teacher snapshot was
    # created, the teacher task may still show it, but its answer must not
    # consume the independent review window.
    mastery_due_at = db.Column(db.DateTime, nullable=True, index=True)
    queue_index = db.Column(db.Integer, nullable=False, default=0)
    question_id = db.Column(db.String(96), nullable=False, index=True)
    question_snapshot_json = db.Column(db.Text, nullable=False)
    answer_payload_json = db.Column(db.Text, nullable=False)

    first_attempt_id = db.Column(db.String(96), nullable=True, index=True)
    first_is_correct = db.Column(db.Boolean, nullable=True)
    first_answer = db.Column(db.String(200), nullable=True)
    state_applied = db.Column(db.Boolean, nullable=False, default=False, index=True)

    student = db.relationship("User", backref=db.backref("vocabulary_task_reviews", lazy="dynamic"))
    task = db.relationship("Task", backref=db.backref("vocabulary_task_reviews", lazy="dynamic"))
    book = db.relationship("DictationBook")
    word = db.relationship("DictationWord")
    sense = db.relationship("VocabularySense")


class VocabularyTaskSettlement(db.Model, TimestampMixin):
    """Idempotent once-only settlement record for a v2 task."""

    __tablename__ = "vocabulary_task_settlement"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "task_id",
            name="uq_vocabulary_task_settlement_student_task",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    queue_token = db.Column(db.String(96), nullable=False)
    result_json = db.Column(db.Text, nullable=False)
    settled_at = db.Column(db.DateTime, nullable=False)

    student = db.relationship("User", backref=db.backref("vocabulary_settlements", lazy="dynamic"))
    task = db.relationship("Task", backref=db.backref("vocabulary_settlement", uselist=False))


class VocabularyLearningFlow(db.Model, TimestampMixin):
    """Server-owned state machine for the opt-in vocabulary group flow.

    ``VocabularyTaskReview`` is retained for the first v2 queue contract. The
    group flow needs a richer snapshot: fixed group boundaries, familiarity
    progress, phase/position, diagnostics, and a separate retry pass. Keeping
    that state in its own table lets legacy tasks and the autonomous review
    session keep their existing semantics.
    """

    __tablename__ = "vocabulary_learning_flow"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "task_id",
            name="uq_vocabulary_learning_flow_student_task",
        ),
        db.Index(
            "ix_vocabulary_learning_flow_student_status",
            "student_id",
            "status",
        ),
    )

    STATUS_ACTIVE = "active"
    STATUS_COMPLETED = "completed"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey("dictation_book.id"), nullable=False, index=True)
    vocabulary_goal = db.Column(db.String(32), nullable=False, index=True)
    group_size = db.Column(db.Integer, nullable=False)
    total_word_count = db.Column(db.Integer, nullable=False)
    total_group_count = db.Column(db.Integer, nullable=False)
    # Immutable server snapshots. They intentionally contain no answer payload.
    groups_json = db.Column(db.Text, nullable=False)
    diagnostics_json = db.Column(db.Text, nullable=False, default="[]")
    group_results_json = db.Column(db.Text, nullable=False, default="[]")
    context_applied_json = db.Column(db.Text, nullable=False, default="{}")
    retry_question_ids_json = db.Column(db.Text, nullable=False, default="[]")
    related_source_question_ids_json = db.Column(db.Text, nullable=False, default="[]")
    weak_word_ids_json = db.Column(db.Text, nullable=False, default="[]")

    current_group_index = db.Column(db.Integer, nullable=False, default=0, index=True)
    phase = db.Column(db.String(32), nullable=False, default="familiarity", index=True)
    phase_index = db.Column(db.Integer, nullable=False, default=0)
    remediation_wave = db.Column(db.Integer, nullable=False, default=1)
    pending_correction_question_id = db.Column(db.Integer, nullable=True, index=True)
    viewed_word_ids_json = db.Column(db.Text, nullable=False, default="[]")
    queue_token = db.Column(db.String(96), nullable=False, index=True)
    status = db.Column(db.String(16), nullable=False, default=STATUS_ACTIVE, index=True)
    # Every answer/phase move uses a conditional update on this version. This
    # is required because SQLite's ``with_for_update`` is not a lock.
    state_version = db.Column(db.Integer, nullable=False, default=0)
    started_at = db.Column(db.DateTime, nullable=False)
    completed_at = db.Column(db.DateTime, nullable=True)

    student = db.relationship("User", backref=db.backref("vocabulary_learning_flows", lazy="dynamic"))
    task = db.relationship("Task", backref=db.backref("vocabulary_learning_flow", uselist=False))
    book = db.relationship("DictationBook")
    questions = db.relationship(
        "VocabularyLearningQuestion",
        back_populates="flow",
        cascade="all, delete-orphan",
        order_by="VocabularyLearningQuestion.question_order",
    )


class VocabularyLearningQuestion(db.Model, TimestampMixin):
    """Frozen group-flow question and its first/retry answer state."""

    __tablename__ = "vocabulary_learning_question"
    __table_args__ = (
        db.UniqueConstraint(
            "flow_id",
            "question_order",
            name="uq_vocabulary_learning_question_order",
        ),
        db.UniqueConstraint(
            "flow_id",
            "question_id",
            name="uq_vocabulary_learning_question_id",
        ),
        db.Index(
            "ix_vocabulary_learning_question_flow_phase",
            "flow_id",
            "group_index",
            "phase",
            "phase_index",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    flow_id = db.Column(db.Integer, db.ForeignKey("vocabulary_learning_flow.id"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey("dictation_book.id"), nullable=False, index=True)
    group_index = db.Column(db.Integer, nullable=False, index=True)
    phase = db.Column(db.String(32), nullable=False, index=True)
    phase_index = db.Column(db.Integer, nullable=False)
    question_order = db.Column(db.Integer, nullable=False)
    word_id = db.Column(db.Integer, db.ForeignKey("dictation_word.id"), nullable=False, index=True)
    sense_id = db.Column(db.Integer, db.ForeignKey("vocabulary_sense.id"), nullable=False, index=True)
    dimension = db.Column(db.String(32), nullable=False, index=True)
    context_role = db.Column(db.String(20), nullable=True)
    # False marks a guidance/duplicate question that must not enter the task
    # score denominator. The production/degraded context question is the one
    # scoreable encounter for context_use.
    score_eligible = db.Column(db.Boolean, nullable=False, default=True, index=True)
    mastery_applied = db.Column(db.Boolean, nullable=False, default=False, index=True)
    question_id = db.Column(db.String(96), nullable=False, index=True)
    question_snapshot_json = db.Column(db.Text, nullable=False)
    answer_payload_json = db.Column(db.Text, nullable=False)
    first_attempt_id = db.Column(db.String(96), nullable=True, index=True)
    first_is_correct = db.Column(db.Boolean, nullable=True)
    first_answer = db.Column(db.String(200), nullable=True)
    first_response_kind = db.Column(
        db.String(16), nullable=False, default="answer", server_default="answer"
    )
    retry_attempt_id = db.Column(db.String(96), nullable=True, index=True)
    retry_is_correct = db.Column(db.Boolean, nullable=True)
    retry_answer = db.Column(db.String(200), nullable=True)
    retry_response_kind = db.Column(
        db.String(16), nullable=False, default="answer", server_default="answer"
    )
    correction_attempt_id = db.Column(db.String(96), nullable=True, index=True)
    correction_is_correct = db.Column(db.Boolean, nullable=True)
    correction_answer = db.Column(db.String(200), nullable=True)
    correction_count = db.Column(db.Integer, nullable=False, default=0)
    remediation_kind = db.Column(db.String(24), nullable=True, index=True)
    source_question_id = db.Column(db.Integer, nullable=True, index=True)
    formal_ordinal = db.Column(db.Integer, nullable=True, index=True)
    deferred_to_review = db.Column(db.Boolean, nullable=False, default=False, index=True)

    flow = db.relationship("VocabularyLearningFlow", back_populates="questions")
    student = db.relationship("User")
    task = db.relationship("Task")
    book = db.relationship("DictationBook")
    word = db.relationship("DictationWord")
    sense = db.relationship("VocabularySense")


class VocabularyReviewSession(db.Model, TimestampMixin):
    """An independent, student-owned batch from the four-dimension queue.

    This is deliberately not a ``Task``.  A review batch can be started from
    the home page or as a preflight before a teacher task, and settling it
    must never mark or score that teacher task.
    """

    __tablename__ = "vocabulary_review_session"
    __table_args__ = (
        db.UniqueConstraint("session_token", name="uq_vocabulary_review_session_token"),
        db.UniqueConstraint("claim_key", name="uq_vocabulary_review_session_claim_key"),
        db.Index(
            "ix_vocabulary_review_session_student_status",
            "student_id",
            "status",
            "review_date",
        ),
    )

    STATUS_ACTIVE = "active"
    STATUS_EXPIRED = "expired"
    STATUS_SETTLING = "settling"
    STATUS_SETTLED = "settled"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    origin_task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=True, index=True)
    review_date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(16), nullable=False, default=STATUS_ACTIVE, index=True)
    # Only active sessions have a claim key.  SQLite and PostgreSQL both allow
    # multiple NULLs, so a settled session never blocks a later same-day batch.
    claim_key = db.Column(db.String(96), nullable=True)
    session_token = db.Column(db.String(96), nullable=False, index=True)
    queue_token = db.Column(db.String(96), nullable=False)
    batch_limit = db.Column(db.Integer, nullable=False, default=20)
    started_at = db.Column(db.DateTime, nullable=False)
    settled_at = db.Column(db.DateTime, nullable=True)
    duration_seconds = db.Column(db.Integer, nullable=True)
    result_json = db.Column(db.Text, nullable=True)

    student = db.relationship("User", backref=db.backref("vocabulary_review_sessions", lazy="dynamic"))
    origin_task = db.relationship("Task", foreign_keys=[origin_task_id])
    items = db.relationship(
        "VocabularyReviewItem",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="VocabularyReviewItem.queue_index",
    )


class VocabularyReviewItem(db.Model, TimestampMixin):
    """Frozen public question plus server-only answer for one review batch."""

    __tablename__ = "vocabulary_review_item"
    __table_args__ = (
        db.UniqueConstraint(
            "session_id",
            "queue_index",
            name="uq_vocabulary_review_item_session_order",
        ),
        db.UniqueConstraint(
            "session_id",
            "word_id",
            "sense_id",
            "dimension",
            name="uq_vocabulary_review_item_sense_dimension",
        ),
        db.Index(
            "ix_vocabulary_review_item_student_session",
            "student_id",
            "session_id",
            "queue_index",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("vocabulary_review_session.id"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey("dictation_book.id"), nullable=False, index=True)
    word_id = db.Column(db.Integer, db.ForeignKey("dictation_word.id"), nullable=False, index=True)
    sense_id = db.Column(db.Integer, db.ForeignKey("vocabulary_sense.id"), nullable=False, index=True)
    dimension = db.Column(db.String(32), nullable=False, index=True)
    due_at = db.Column(db.DateTime, nullable=False, index=True)
    stage_at_claim = db.Column(db.Integer, nullable=False, default=0)
    queue_index = db.Column(db.Integer, nullable=False)
    question_id = db.Column(db.String(96), nullable=False, index=True)
    question_snapshot_json = db.Column(db.Text, nullable=False)
    answer_payload_json = db.Column(db.Text, nullable=False)
    first_attempt_id = db.Column(db.String(96), nullable=True, index=True)
    first_is_correct = db.Column(db.Boolean, nullable=True)
    first_answer = db.Column(db.String(200), nullable=True)
    first_response_kind = db.Column(
        db.String(16), nullable=False, default="answer", server_default="answer"
    )
    correction_attempt_id = db.Column(db.String(96), nullable=True, index=True)
    correction_is_correct = db.Column(db.Boolean, nullable=True)
    correction_answer = db.Column(db.String(200), nullable=True)
    correction_count = db.Column(db.Integer, nullable=False, default=0)
    correction_exhausted = db.Column(db.Boolean, nullable=False, default=False)
    remediation_kind = db.Column(db.String(24), nullable=True, index=True)
    deferred_to_review = db.Column(db.Boolean, nullable=False, default=False, index=True)
    state_applied = db.Column(db.Boolean, nullable=False, default=False, index=True)

    session = db.relationship("VocabularyReviewSession", back_populates="items")
    student = db.relationship("User")
    book = db.relationship("DictationBook")
    word = db.relationship("DictationWord")
    sense = db.relationship("VocabularySense")
    attempts = db.relationship(
        "VocabularyReviewAttempt",
        back_populates="item",
        cascade="all, delete-orphan",
        order_by="VocabularyReviewAttempt.id",
    )


class VocabularyReviewAttempt(db.Model, TimestampMixin):
    """Durable answer idempotency surface for independent review."""

    __tablename__ = "vocabulary_review_attempt"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "attempt_id",
            name="uq_vocabulary_review_attempt_student_attempt",
        ),
        db.Index(
            "ix_vocabulary_review_attempt_item_first",
            "item_id",
            "is_first_attempt",
        ),
        db.Index(
            "uq_vocabulary_review_attempt_first",
            "item_id",
            unique=True,
            sqlite_where=text("is_first_attempt = 1"),
            postgresql_where=text("is_first_attempt IS TRUE"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("vocabulary_review_session.id"), nullable=False, index=True)
    item_id = db.Column(db.Integer, db.ForeignKey("vocabulary_review_item.id"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    attempt_id = db.Column(db.String(96), nullable=False)
    question_id = db.Column(db.String(96), nullable=False)
    student_answer = db.Column(db.String(200), nullable=False)
    is_correct = db.Column(db.Boolean, nullable=False)
    response_kind = db.Column(
        db.String(16), nullable=False, default="answer", server_default="answer"
    )
    is_first_attempt = db.Column(db.Boolean, nullable=False, default=True)
    attempt_kind = db.Column(db.String(16), nullable=False, default="first")
    input_mode = db.Column(db.String(20), nullable=False, default="native")
    input_grant_id = db.Column(db.Integer, db.ForeignKey("dictation_input_grant.id"), nullable=True)
    submitted_at = db.Column(db.DateTime, nullable=False)

    session = db.relationship("VocabularyReviewSession")
    item = db.relationship("VocabularyReviewItem", back_populates="attempts")
    student = db.relationship("User")
    input_grant = db.relationship("DictationInputGrant")


class VocabularyReviewSettlement(db.Model, TimestampMixin):
    """Once-only independent settlement; never points at a teacher score."""

    __tablename__ = "vocabulary_review_settlement"
    __table_args__ = (
        db.UniqueConstraint("session_id", name="uq_vocabulary_review_settlement_session"),
        db.Index(
            "ix_vocabulary_review_settlement_student_date",
            "student_id",
            "settled_at",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("vocabulary_review_session.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    session_token = db.Column(db.String(96), nullable=False)
    result_json = db.Column(db.Text, nullable=False)
    settled_at = db.Column(db.DateTime, nullable=False)

    session = db.relationship("VocabularyReviewSession", backref=db.backref("settlement", uselist=False))
    student = db.relationship("User")


class DictationTaskReview(db.Model, TimestampMixin):
    """Immutable per-task vocabulary queue snapshot and first-answer state."""

    __tablename__ = "dictation_task_review"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "task_id",
            "word_id",
            name="uq_dictation_task_review_student_task_word",
        ),
        db.Index(
            "ix_dictation_task_review_student_book_date",
            "student_id",
            "book_id",
            "review_date",
        ),
    )

    SOURCE_ASSIGNED = "assigned"
    SOURCE_AUTO_REVIEW = "auto_review"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey("dictation_book.id"), nullable=False, index=True)
    word_id = db.Column(db.Integer, db.ForeignKey("dictation_word.id"), nullable=False, index=True)
    review_date = db.Column(db.Date, nullable=False, index=True)
    source = db.Column(db.String(20), nullable=False, default=SOURCE_ASSIGNED)
    is_auto_review = db.Column(db.Boolean, nullable=False, default=False)
    queue_index = db.Column(db.Integer, nullable=False, default=0)

    # Filled once by the first answer.  Retries are still recorded in
    # DictationRecord but never mutate this state or mastery again.
    first_attempt_id = db.Column(db.String(96), nullable=True, index=True)
    first_is_correct = db.Column(db.Boolean, nullable=True)
    first_answer = db.Column(db.String(200), nullable=True)
    state_applied = db.Column(db.Boolean, nullable=False, default=False, index=True)

    student = db.relationship("User", backref=db.backref("dictation_task_reviews", lazy="dynamic"))
    task = db.relationship("Task", backref=db.backref("dictation_task_reviews", lazy="dynamic"))
    book = db.relationship("DictationBook", backref=db.backref("task_review_snapshots", lazy="dynamic"))
    word = db.relationship("DictationWord", backref=db.backref("task_review_snapshots", lazy="dynamic"))


class StudentSavedWord(db.Model, TimestampMixin):
    """Words students explicitly save from web practice review pages."""

    __tablename__ = "student_saved_word"
    __table_args__ = (
        db.UniqueConstraint("student_id", "word_norm", name="uq_saved_word_student_word"),
        db.Index("ix_student_saved_word_student_archived", "student_id", "archived_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    word_norm = db.Column(db.String(64), nullable=False)
    word_display = db.Column(db.String(80), nullable=False)
    translation = db.Column(db.Text)
    source_kind = db.Column(db.String(32))
    source_ref = db.Column(db.String(80))
    note = db.Column(db.Text)
    archived_at = db.Column(db.DateTime, nullable=True)

    student = db.relationship("User", backref=db.backref("saved_words", lazy="dynamic"))

    def __repr__(self):
        return f"<StudentSavedWord student={self.student_id} word={self.word_norm}>"


# ---- Speaking Practice (Listen & Repeat) ----

class SpeakingBook(db.Model, TimestampMixin, SoftDeleteMixin):
    """Phrase book for listen-and-repeat speaking practice."""

    __tablename__ = "speaking_book"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    topic_category = db.Column(db.String(100))  # e.g. museum, hotel, fitness center
    phrase_count = db.Column(db.Integer, default=0, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)

    creator = db.relationship("User", backref=db.backref("speaking_books", lazy="dynamic"))
    phrases = db.relationship("SpeakingPhrase", backref="book", lazy="dynamic", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<SpeakingBook {self.title}>"


class SpeakingPhrase(db.Model, TimestampMixin):
    """Individual phrase/sentence in a speaking book."""

    __tablename__ = "speaking_phrase"

    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey("speaking_book.id"), nullable=False, index=True)
    sequence = db.Column(db.Integer, nullable=False)
    phrase = db.Column(db.String(500), nullable=False)
    translation = db.Column(db.Text)

    def __repr__(self):
        return f"<SpeakingPhrase {self.phrase[:40]}>"


class SpeakingSession(db.Model, TimestampMixin):
    """Speaking practice session for a student."""

    __tablename__ = "speaking_session"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=False, index=True
    )
    part = db.Column(db.String(16), nullable=False)
    question = db.Column(db.Text, nullable=False)
    question_type = db.Column(db.String(32))
    source = db.Column(db.String(16))
    part2_topic = db.Column(db.String(32))

    student = db.relationship(
        "StudentProfile",
        backref=db.backref("speaking_sessions", lazy="dynamic", cascade="all, delete-orphan"),
    )


class SpeakingMessage(db.Model, TimestampMixin):
    """Chat-style messages for speaking sessions."""

    __tablename__ = "speaking_message"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(
        db.Integer, db.ForeignKey("speaking_session.id"), nullable=False, index=True
    )
    role = db.Column(db.String(16), nullable=False)  # system/user/assistant
    content = db.Column(db.Text)
    result_json = db.Column(db.Text)
    audio_url = db.Column(db.Text)
    meta_json = db.Column(db.Text)

    session = db.relationship(
        "SpeakingSession",
        backref=db.backref("messages", lazy="dynamic", cascade="all, delete-orphan"),
    )


# ============================================================================
# Entrance Test (入学英语水平测试) — 完全独立的数据表，不与现有 studytracker
# 业务表存在外键关联（除了 created_by/reviewer_id 指向 user 表），可以随时
# 整体下线而不影响在读学生功能。
# ============================================================================


class EntranceTestPaper(db.Model, TimestampMixin):
    """入学测试试卷模板。"""

    __tablename__ = "entrance_test_paper"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    exam_type = db.Column(db.String(20), nullable=False, index=True)  # general/ielts/toefl/toefl_junior
    level = db.Column(db.String(40), nullable=False, index=True)  # e.g. general_a2, ielts_45_60
    description = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=False, nullable=False, index=True)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    sections = db.relationship(
        "EntranceTestSection",
        backref="paper",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="EntranceTestSection.sequence",
    )

    def __repr__(self):
        return f"<EntranceTestPaper {self.id}: {self.title}>"


class EntranceTestSection(db.Model, TimestampMixin):
    """试卷分节：listening / reading / writing。"""

    __tablename__ = "entrance_test_section"

    id = db.Column(db.Integer, primary_key=True)
    paper_id = db.Column(db.Integer, db.ForeignKey("entrance_test_paper.id"), nullable=False, index=True)
    section_type = db.Column(db.String(20), nullable=False)  # listening/reading/writing
    sequence = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(200))
    instructions = db.Column(db.Text)
    audio_url = db.Column(db.String(500))  # 仅 listening
    passage = db.Column(db.Text)  # 仅 reading
    duration_minutes = db.Column(db.Integer)

    questions = db.relationship(
        "EntranceTestQuestion",
        backref="section",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="EntranceTestQuestion.sequence",
    )

    def __repr__(self):
        return f"<EntranceTestSection {self.id}: {self.section_type} #{self.sequence}>"


class EntranceTestQuestion(db.Model, TimestampMixin):
    """单道题目。"""

    __tablename__ = "entrance_test_question"

    id = db.Column(db.Integer, primary_key=True)
    section_id = db.Column(db.Integer, db.ForeignKey("entrance_test_section.id"), nullable=False, index=True)
    sequence = db.Column(db.Integer, nullable=False)
    question_type = db.Column(db.String(20), nullable=False)  # single_choice/short_answer/essay
    stem = db.Column(db.Text, nullable=False)
    options_json = db.Column(db.Text)  # JSON: [{"key":"A","text":"..."}, ...]
    correct_answer = db.Column(db.String(500))  # "B" / 标准短答案 / NULL for essay
    points = db.Column(db.Integer, default=1, nullable=False)
    reference_answer = db.Column(db.Text)  # essay 参考答案 / 评分要点

    def __repr__(self):
        return f"<EntranceTestQuestion {self.id}: {self.question_type} #{self.sequence}>"


class EntranceTestInvitation(db.Model, TimestampMixin):
    """老师为意向学生生成的专属测试邀请链接。"""

    __tablename__ = "entrance_test_invitation"

    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(64), nullable=False, unique=True, index=True)
    paper_id = db.Column(db.Integer, db.ForeignKey("entrance_test_paper.id"))

    student_name = db.Column(db.String(100), nullable=False)
    student_phone = db.Column(db.String(50))
    student_age = db.Column(db.Integer)
    student_grade = db.Column(db.String(50))
    has_studied_target = db.Column(db.Boolean, default=False, nullable=False)
    target_exam = db.Column(db.String(20))  # ielts/toefl/toefl_junior

    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    started_at = db.Column(db.DateTime)
    submitted_at = db.Column(db.DateTime)
    status = db.Column(db.String(20), default="pending", nullable=False, index=True)
    # pending / in_progress / submitted / graded

    paper = db.relationship("EntranceTestPaper")
    creator = db.relationship("User", foreign_keys=[created_by])

    def __repr__(self):
        return f"<EntranceTestInvitation {self.id}: {self.student_name} [{self.status}]>"


class EntranceTestDraft(db.Model, TimestampMixin):
    """Autosaved entrance-test work and server-side session controls."""

    __tablename__ = "entrance_test_draft"

    id = db.Column(db.Integer, primary_key=True)
    invitation_id = db.Column(
        db.Integer,
        db.ForeignKey("entrance_test_invitation.id"),
        nullable=False,
        unique=True,
        index=True,
    )
    answers_json = db.Column(db.Text, default="{}", nullable=False)
    audio_state_json = db.Column(db.Text, default="{}", nullable=False)

    # Browser generates a random device id. Only its SHA-256 hash is stored.
    device_hash = db.Column(db.String(64), index=True)
    deadline_at = db.Column(db.DateTime, index=True)
    last_saved_at = db.Column(db.DateTime)
    last_seen_at = db.Column(db.DateTime)

    hidden_at = db.Column(db.DateTime)
    last_exit_at = db.Column(db.DateTime)
    exit_count = db.Column(db.Integer, default=0, nullable=False)
    total_hidden_seconds = db.Column(db.Integer, default=0, nullable=False)
    device_switch_count = db.Column(db.Integer, default=0, nullable=False)

    is_locked = db.Column(db.Boolean, default=False, nullable=False, index=True)
    locked_reason = db.Column(db.String(50))
    locked_at = db.Column(db.DateTime)
    unlock_count = db.Column(db.Integer, default=0, nullable=False)
    unlocked_at = db.Column(db.DateTime)
    unlocked_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    invitation = db.relationship(
        "EntranceTestInvitation",
        backref=db.backref("draft", uselist=False, cascade="all, delete-orphan"),
    )
    unlocker = db.relationship("User", foreign_keys=[unlocked_by])

    def __repr__(self):
        return f"<EntranceTestDraft invitation={self.invitation_id} locked={self.is_locked}>"


class EntranceTestAttempt(db.Model, TimestampMixin):
    """一次完整作答记录（与 invitation 1:1）。"""

    __tablename__ = "entrance_test_attempt"

    id = db.Column(db.Integer, primary_key=True)
    invitation_id = db.Column(
        db.Integer,
        db.ForeignKey("entrance_test_invitation.id"),
        nullable=False,
        unique=True,
        index=True,
    )
    paper_id = db.Column(db.Integer, db.ForeignKey("entrance_test_paper.id"), nullable=False)

    started_at = db.Column(db.DateTime)
    submitted_at = db.Column(db.DateTime)

    auto_score_listening = db.Column(db.Integer, default=0, nullable=False)
    auto_score_reading = db.Column(db.Integer, default=0, nullable=False)
    auto_score_total_max = db.Column(db.Integer, default=0, nullable=False)

    writing_score = db.Column(db.Float)
    writing_comment = db.Column(db.Text)
    speaking_score = db.Column(db.Float)
    speaking_comment = db.Column(db.Text)

    overall_level = db.Column(db.String(50))
    overall_comment = db.Column(db.Text)

    reviewer_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    reviewed_at = db.Column(db.DateTime)
    report_pdf_path = db.Column(db.String(500))

    invitation = db.relationship("EntranceTestInvitation", backref=db.backref("attempt", uselist=False))
    paper = db.relationship("EntranceTestPaper")
    reviewer = db.relationship("User", foreign_keys=[reviewer_id])
    answers = db.relationship(
        "EntranceTestAnswer",
        backref="attempt",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<EntranceTestAttempt {self.id} invitation={self.invitation_id}>"


class EntranceTestAnswer(db.Model, TimestampMixin):
    """单题作答记录。"""

    __tablename__ = "entrance_test_answer"

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(
        db.Integer, db.ForeignKey("entrance_test_attempt.id"), nullable=False, index=True
    )
    question_id = db.Column(
        db.Integer, db.ForeignKey("entrance_test_question.id"), nullable=False, index=True
    )
    answer_text = db.Column(db.Text)
    is_correct = db.Column(db.Boolean)  # 客观题自动判分；主观题为 NULL
    points_earned = db.Column(db.Integer)

    question = db.relationship("EntranceTestQuestion")

    def __repr__(self):
        return f"<EntranceTestAnswer attempt={self.attempt_id} q={self.question_id}>"


# ---- Mock Exam (爱听写式模考) ----


class MockExam(db.Model):
    """教师配卷：一份模考 = 听力 test + 阅读 test + pincode。"""

    __tablename__ = "mock_exam"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    listening_test_id = db.Column(db.String(120), nullable=False)
    reading_test_id = db.Column(db.String(120), nullable=False)
    writing_test_id = db.Column(db.String(120))  # nullable: 未配写作卷=两科模考
    listening_minutes = db.Column(db.Integer, default=32, nullable=False)
    reading_minutes = db.Column(db.Integer, default=60, nullable=False)
    writing_minutes = db.Column(db.Integer, default=60, nullable=False)
    pincode = db.Column(db.String(16), nullable=False, index=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    creator = db.relationship("User", backref=db.backref("mock_exams", lazy="dynamic"))

    def __repr__(self) -> str:
        return f"<MockExam {self.id} {self.name}>"


class MockExamSession(db.Model):
    """学生进入一次模考的运行态：当前 section、deadline、各 section 答题与判分结果。"""

    __tablename__ = "mock_exam_session"

    SECTION_INTRO = "intro"
    SECTION_LISTENING = "listening"
    SECTION_READING = "reading"
    SECTION_WRITING = "writing"
    SECTION_FINISHED = "finished"

    STATUS_IN_PROGRESS = "in_progress"
    STATUS_SUBMITTED = "submitted"
    # Void and read only. MockExamReplacement or MockExamDuplicate names the sitting which counts.
    STATUS_REPLACED = "replaced"

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("mock_exam.id"), nullable=False, index=True)
    student_name = db.Column(db.String(64), nullable=False, index=True)
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profile.id"),
        nullable=True,
        index=True,
    )
    access_token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    status = db.Column(db.String(20), default=STATUS_IN_PROGRESS, nullable=False, index=True)
    current_section = db.Column(db.String(20), default=SECTION_INTRO, nullable=False)

    started_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    finished_at = db.Column(db.DateTime)

    listening_started_at = db.Column(db.DateTime)
    listening_deadline_at = db.Column(db.DateTime)
    listening_submitted_at = db.Column(db.DateTime)
    listening_correct = db.Column(db.Integer)
    listening_total = db.Column(db.Integer)
    listening_accuracy = db.Column(db.Float)
    listening_ielts_score = db.Column(db.Float)
    listening_duration_seconds = db.Column(db.Integer, default=0)
    listening_answers_json = db.Column(db.Text)
    listening_results_json = db.Column(db.Text)
    listening_wrong_numbers_json = db.Column(db.Text)
    listening_auto_submitted = db.Column(db.Boolean, default=False, nullable=False)

    reading_started_at = db.Column(db.DateTime)
    reading_deadline_at = db.Column(db.DateTime)
    reading_submitted_at = db.Column(db.DateTime)
    reading_correct = db.Column(db.Integer)
    reading_total = db.Column(db.Integer)
    reading_accuracy = db.Column(db.Float)
    reading_ielts_score = db.Column(db.Float)
    reading_duration_seconds = db.Column(db.Integer, default=0)
    reading_answers_json = db.Column(db.Text)
    reading_results_json = db.Column(db.Text)
    reading_wrong_numbers_json = db.Column(db.Text)
    reading_auto_submitted = db.Column(db.Boolean, default=False, nullable=False)

    # 写作：不自动判分，只保存原文 + 词数，供老师人工评分
    writing_started_at = db.Column(db.DateTime)
    writing_deadline_at = db.Column(db.DateTime)
    writing_submitted_at = db.Column(db.DateTime)
    writing_essay_task1 = db.Column(db.Text)
    writing_essay_task2 = db.Column(db.Text)
    writing_task1_words = db.Column(db.Integer)
    writing_task2_words = db.Column(db.Integer)
    writing_duration_seconds = db.Column(db.Integer, default=0)
    writing_auto_submitted = db.Column(db.Boolean, default=False, nullable=False)

    exam = db.relationship("MockExam", backref=db.backref("sessions", lazy="dynamic"))
    student_profile = db.relationship(
        "StudentProfile",
        backref=db.backref("mock_exam_sessions", lazy="dynamic"),
    )
    review = db.relationship(
        "MockExamReview",
        back_populates="session",
        uselist=False,
    )

    __table_args__ = (
        db.UniqueConstraint("exam_id", "student_name", name="uq_mock_exam_student"),
    )

    def __repr__(self) -> str:
        return f"<MockExamSession exam={self.exam_id} student={self.student_name} section={self.current_section}>"


class MockExamReview(db.Model, TimestampMixin):
    """Teacher-owned writing review attached one-to-one to a submitted mock exam."""

    __tablename__ = "mock_exam_review"

    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(
        db.Integer,
        db.ForeignKey("mock_exam_session.id"),
        nullable=False,
        unique=True,
        index=True,
    )
    status = db.Column(db.String(16), default=STATUS_DRAFT, nullable=False, index=True)

    listening_feedback = db.Column(db.Text)
    reading_feedback = db.Column(db.Text)
    overall_feedback = db.Column(db.Text)
    next_stage_advice = db.Column(db.Text)

    # Scores are strings so the explicit ``not_scorable`` state is lossless.
    task1_ta = db.Column(db.String(16))
    task1_cc = db.Column(db.String(16))
    task1_lr = db.Column(db.String(16))
    task1_gra = db.Column(db.String(16))
    task2_tr = db.Column(db.String(16))
    task2_cc = db.Column(db.String(16))
    task2_lr = db.Column(db.String(16))
    task2_gra = db.Column(db.String(16))

    task1_band = db.Column(db.Float)
    task2_band = db.Column(db.Float)
    task1_band_state = db.Column(db.String(20), default="pending", nullable=False)
    task2_band_state = db.Column(db.String(20), default="pending", nullable=False)
    writing_raw = db.Column(db.Float)
    writing_band = db.Column(db.Float)
    writing_band_state = db.Column(db.String(20), default="pending", nullable=False)
    task1_band_override = db.Column(db.Float)
    task2_band_override = db.Column(db.Float)
    writing_band_override = db.Column(db.Float)
    override_reason = db.Column(db.Text)

    question_feedback_json = db.Column(db.Text)
    task1_teacher_draft = db.Column(db.Text)
    task2_teacher_draft = db.Column(db.Text)
    annotations_json = db.Column(db.Text)

    reviewer_name = db.Column(db.String(64))
    version = db.Column(db.Integer, default=1, nullable=False)
    auto_saved_at = db.Column(db.DateTime)
    published_at = db.Column(db.DateTime)
    link_version = db.Column(db.Integer, default=1, nullable=False)
    link_expires_at = db.Column(db.DateTime)
    link_revoked_at = db.Column(db.DateTime)
    last_saved_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    # Keep the editor's explicit version increments, while making SQLAlchemy
    # include the previous version in every UPDATE's WHERE clause.
    __mapper_args__ = {"version_id_col": version, "version_id_generator": False}

    session = db.relationship("MockExamSession", back_populates="review")
    last_saved_by_user = db.relationship("User")


class MockExamReviewEditSession(db.Model, TimestampMixin):
    """Short-lived server-side scope exchanged from a signed teacher capability."""

    __tablename__ = "mock_exam_review_edit_session"

    id = db.Column(db.Integer, primary_key=True)
    review_id = db.Column(
        db.Integer,
        db.ForeignKey("mock_exam_review.id"),
        nullable=False,
        index=True,
    )
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    link_version = db.Column(db.Integer, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    last_seen_at = db.Column(db.DateTime)
    revoked_at = db.Column(db.DateTime)

    review = db.relationship(
        "MockExamReview",
        backref=db.backref("edit_sessions", lazy="dynamic"),
    )


class MockExamPaperCopy(db.Model):
    """A paper as one or more sittings took it, answer corrections already applied."""

    __tablename__ = "mock_exam_paper_copy"

    version = db.Column(db.String(64), primary_key=True)  # sha256 of the content
    section = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class MockExamBinding(db.Model):
    """The papers of one sitting, written in the transaction which starts its clock.

    No foreign key: the existing exam tables stay as they are. ``session_key`` is a digest of the
    access token, so that a reused row id can never inherit another sitting's papers.
    """

    __tablename__ = "mock_exam_binding"

    session_id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    session_key = db.Column(db.String(64), nullable=False)
    listening_version = db.Column(db.String(64))
    reading_version = db.Column(db.String(64))
    writing_version = db.Column(db.String(64))
    media_json = db.Column(db.Text)  # local audio and images as they were at the start
    confirmed_json = db.Column(db.Text)  # sections whose paper a teacher vouched for later
    bound_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class MockExamReplacement(db.Model):
    """One sitting of one student retired in favour of a new one of the same student.

    Written in the transaction which retires the old sitting, and never undone: a further change
    replaces the new sitting in turn. No foreign keys, the existing exam tables stay as they are.
    """

    __tablename__ = "mock_exam_replacement"

    id = db.Column(db.Integer, primary_key=True)
    old_session_id = db.Column(db.Integer, nullable=False, unique=True)
    new_session_id = db.Column(db.Integer, nullable=False, unique=True)
    student_profile_id = db.Column(db.Integer, nullable=False, index=True)
    request_id = db.Column(db.String(64), nullable=False, unique=True)
    created_by = db.Column(db.Integer)
    reason = db.Column(db.String(200))
    papers_json = db.Column(db.Text)  # test ids and revisions on both sides, for the record
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    sent_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    sent_count = db.Column(db.Integer, nullable=False, default=1)
    received_at = db.Column(db.DateTime)  # the new preparation page was open and visible


class MockExamDuplicate(db.Model):
    """One of several sittings of the same student which a teacher declared void.

    Its answers and its proctoring record stay as they were. ``kept_session_id`` is the sitting
    which counts instead, and the one to which the pages of the void one lead.
    """

    __tablename__ = "mock_exam_duplicate"

    void_session_id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    kept_session_id = db.Column(db.Integer, nullable=False)
    student_profile_id = db.Column(db.Integer, nullable=False)
    created_by = db.Column(db.Integer)
    reason = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class MockExamSaveCount(db.Model):
    """How often answers were stored for a sitting, and when the last of them arrived.

    Written in the transaction which stores them, see ``services/mock_exam_saves.py``. The exam
    tables only keep the answers themselves, and the times when a section began and ended.
    """

    __tablename__ = "mock_exam_save_count"

    session_id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    saves = db.Column(db.Integer, nullable=False)
    last_at = db.Column(db.DateTime, nullable=False)


# ---- Optional exam integrity (no foreign keys to existing exam tables) ----


class ExamIntegrityPolicy(db.Model):
    __tablename__ = "exam_integrity_policy"
    __table_args__ = (
        db.UniqueConstraint("exam_kind", "exam_ref", name="uq_integrity_policy_exam"),
    )

    id = db.Column(db.Integer, primary_key=True)
    exam_kind = db.Column(db.String(32), nullable=False)
    exam_ref = db.Column(db.String(64), nullable=False)
    mode = db.Column(db.String(16), nullable=False, default="off")
    max_leaves = db.Column(db.Integer, nullable=False, default=3)
    max_hidden_seconds = db.Column(db.Integer, nullable=False, default=60)
    updated_by = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class ExamIntegrityState(db.Model):
    __tablename__ = "exam_integrity_state"
    __table_args__ = (
        db.UniqueConstraint("exam_kind", "session_ref", name="uq_integrity_state_session"),
    )

    id = db.Column(db.Integer, primary_key=True)
    exam_kind = db.Column(db.String(32), nullable=False)
    exam_ref = db.Column(db.String(64), nullable=False, index=True)
    session_ref = db.Column(db.String(64), nullable=False)
    device_hash = db.Column(db.String(64))
    acked_at = db.Column(db.DateTime)
    last_seen_at = db.Column(db.DateTime)
    current_section = db.Column(db.String(20))
    current_page_id = db.Column(db.String(96))
    hidden_at = db.Column(db.DateTime)
    hidden_page_id = db.Column(db.String(96))
    hidden_section = db.Column(db.String(20))
    hidden_client_ts = db.Column(db.Float)
    last_visible_client_ts = db.Column(db.Float)
    discard_visible_page_id = db.Column(db.String(96))
    leave_count = db.Column(db.Integer, nullable=False, default=0)
    hidden_seconds = db.Column(db.Float, nullable=False, default=0)
    blur_count = db.Column(db.Integer, nullable=False, default=0)
    copy_attempt_count = db.Column(db.Integer, nullable=False, default=0)
    paste_attempt_count = db.Column(db.Integer, nullable=False, default=0)
    copy_blocked_count = db.Column(db.Integer, nullable=False, default=0)
    paste_blocked_count = db.Column(db.Integer, nullable=False, default=0)
    device_conflict_count = db.Column(db.Integer, nullable=False, default=0)
    device_conflict_at = db.Column(db.DateTime)
    is_locked = db.Column(db.Boolean, nullable=False, default=False)
    locked_reason = db.Column(db.String(120))
    locked_at = db.Column(db.DateTime)
    locked_section = db.Column(db.String(20))
    unlock_count = db.Column(db.Integer, nullable=False, default=0)
    unlocked_at = db.Column(db.DateTime)
    unlocked_by = db.Column(db.Integer)
    unlock_leave_count = db.Column(db.Integer, nullable=False, default=0)
    unlock_hidden_seconds = db.Column(db.Float, nullable=False, default=0)
    exempt = db.Column(db.Boolean, nullable=False, default=False)
    exempt_by = db.Column(db.Integer)


class ExamIntegrityEvent(db.Model):
    __tablename__ = "exam_integrity_event"

    id = db.Column(db.Integer, primary_key=True)
    state_id = db.Column(db.Integer, nullable=False, index=True)
    exam_kind = db.Column(db.String(32), nullable=False)
    exam_ref = db.Column(db.String(64), nullable=False, index=True)
    type = db.Column(db.String(32), nullable=False)
    section = db.Column(db.String(20))
    question_ref = db.Column(db.String(64))
    duration_seconds = db.Column(db.Float)
    detail_json = db.Column(db.Text)
    client_ts = db.Column(db.String(64))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


# ---- Reading Study (阅读句子解析) ----


class ReadingPassageAnalysis(db.Model, TimestampMixin):
    """One row per reading passage with its offline-generated analysis payload."""

    __tablename__ = "reading_passage_analysis"

    id = db.Column(db.Integer, primary_key=True)
    passage_id = db.Column(db.String(64), unique=True, nullable=False, index=True)
    test_id = db.Column(db.String(64), nullable=False, index=True)
    source_kind = db.Column(db.String(32), nullable=False, index=True)
    passage_title = db.Column(db.String(255), nullable=False)
    difficulty = db.Column(db.String(16), nullable=False)
    schema_version = db.Column(db.Integer, nullable=False, default=1)
    generation_standard = db.Column(db.String(32), nullable=False, default="reading_study_v1")
    content_hash = db.Column(db.String(64), nullable=False)
    sentence_count = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(16), nullable=False, default="ready")
    payload_json = db.Column(db.Text, nullable=False)

    def __repr__(self) -> str:
        return f"<ReadingPassageAnalysis {self.passage_id} status={self.status}>"


class StudentSavedExpression(db.Model, TimestampMixin):
    """A student expression bookmark, deduplicated by normalized text."""

    __tablename__ = "student_saved_expression"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id", "normalized_text", name="uq_saved_expression_student_text"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=False, index=True
    )
    text = db.Column(db.String(255), nullable=False)
    normalized_text = db.Column(db.String(255), nullable=False)
    meaning_zh = db.Column(db.String(255), nullable=False, default="")
    source_kind = db.Column(db.String(32), nullable=False, default="")
    passage_id = db.Column(db.String(64), nullable=False, default="", index=True)
    sentence_id = db.Column(db.String(16), nullable=False, default="")

    def __repr__(self) -> str:
        return f"<StudentSavedExpression student={self.student_id} text={self.normalized_text!r}>"


class ReadingStudySentenceAttempt(db.Model, TimestampMixin):
    """A student's own structure marking for one Reading Study sentence (精读模式).

    One row per student × sentence. ``first_*`` keep the first independent
    submission for teachers; ``result_json`` / ``score`` follow the latest redo.
    """

    __tablename__ = "reading_study_sentence_attempt"
    __table_args__ = (
        db.UniqueConstraint(
            "student_id", "passage_id", "sentence_id", name="uq_reading_study_attempt_sentence"
        ),
    )

    STATUS_SUBMITTED = "submitted"
    STATUS_SKIPPED = "skipped"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=False, index=True
    )
    passage_id = db.Column(db.String(64), nullable=False, index=True)
    test_id = db.Column(db.String(64), nullable=False, default="")
    source_kind = db.Column(db.String(32), nullable=False, default="")
    sentence_id = db.Column(db.String(16), nullable=False)
    sentence_index = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(16), nullable=False, default=STATUS_SUBMITTED)
    skipped_before_submit = db.Column(db.Boolean, nullable=False, default=False)
    attempt_count = db.Column(db.Integer, nullable=False, default=0)
    first_score = db.Column(db.Integer)
    first_result_json = db.Column(db.Text)
    score = db.Column(db.Integer)
    result_json = db.Column(db.Text)

    def __repr__(self) -> str:
        return (
            f"<ReadingStudySentenceAttempt student={self.student_id} "
            f"{self.passage_id}#{self.sentence_id} status={self.status}>"
        )


class WritingTypingAttempt(db.Model, TimestampMixin):
    """Server-owned result for one model-essay typing attempt."""

    __tablename__ = "writing_typing_attempt"

    STATUS_IN_PROGRESS = "in_progress"
    STATUS_COMPLETED = "completed"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profile.id"),
        nullable=False,
        index=True,
    )
    exercise_id = db.Column(db.String(32), nullable=False, index=True)
    band = db.Column(db.String(8), nullable=False)
    status = db.Column(
        db.String(16), default=STATUS_IN_PROGRESS, nullable=False, index=True
    )
    started_at = db.Column(db.DateTime, default=utcnow_naive, nullable=False)
    completed_at = db.Column(db.DateTime)
    duration_seconds = db.Column(db.Integer)
    typed_text = db.Column(db.Text)
    typed_word_count = db.Column(db.Integer)
    target_word_count = db.Column(db.Integer)
    speed_wpm = db.Column(db.Float)
    accuracy = db.Column(db.Float)

    student_profile = db.relationship(
        "StudentProfile",
        backref=db.backref("writing_typing_attempts", lazy="dynamic"),
    )

    __table_args__ = (
        db.Index(
            "ix_writing_attempt_student_exercise_created",
            "student_profile_id",
            "exercise_id",
            "created_at",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<WritingTypingAttempt student={self.student_profile_id} "
            f"exercise={self.exercise_id} band={self.band}>"
        )


# ---- Practice QR login (小程序扫码登录刷题网页；默认关闭，无外键) ----


class PracticeQrLogin(db.Model):
    """One short-lived browser login request approved from the student mini program.

    Only digests are stored: the scan nonce lives in the QR code and the phone's request
    bodies, the browser proof lives in the browser's signed session.
    """

    __tablename__ = "practice_qr_login"

    STATUS_WAITING = "waiting"
    STATUS_SCANNED = "scanned"
    STATUS_CONFIRMED = "confirmed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CONSUMED = "consumed"

    id = db.Column(db.Integer, primary_key=True)
    scan_digest = db.Column(db.String(64), nullable=False, unique=True)
    browser_digest = db.Column(db.String(64), nullable=False)
    # Where it was started: "web" or "desktop". It can only be finished there. The default of
    # the database serves code from before this column.
    channel = db.Column(db.String(16), nullable=False, default="web", server_default="web")
    status = db.Column(db.String(16), nullable=False, default=STATUS_WAITING)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    user_id = db.Column(db.Integer, index=True)
    binding_digest = db.Column(db.String(64))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow_naive)
    scanned_at = db.Column(db.DateTime)
    confirmed_at = db.Column(db.DateTime)
    finished_at = db.Column(db.DateTime)
    # Who ended a cancelled request: "phone", "browser" or "server" (a restart, the feature
    # switched off, an account change). NULL on rows cancelled before this was recorded.
    ended_by = db.Column(db.String(16))
