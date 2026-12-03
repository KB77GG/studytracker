"""Daily student follow-up board: additive tables only; tasks and scores untouched."""

from models import db, utcnow_naive


class FollowupStudent(db.Model):
    """A student on the shared follow-up roster with long-lived handover notes."""

    __tablename__ = "followup_student"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=False, unique=True
    )
    active = db.Column(db.Boolean, nullable=False, default=True)
    position = db.Column(db.Integer, nullable=False, default=0)
    rule_text = db.Column(db.Text, nullable=False, default="")  # 今日任务（常规安排）
    long_note = db.Column(db.Text, nullable=False, default="")  # 备注
    goal = db.Column(db.String(200), nullable=False, default="")  # 学生目标
    exam_note = db.Column(db.String(200), nullable=False, default="")  # 考试大概日期（原文）
    exam_date = db.Column(db.Date)  # 确定的考试日期，用于考前提醒
    weak_points = db.Column(db.Text, nullable=False, default="")  # 薄弱项及重点练习
    interests = db.Column(db.Text, nullable=False, default="")  # 兴趣
    updated_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow_naive)


class FollowupDay(db.Model):
    """One student's follow-up record for one Beijing calendar day."""

    __tablename__ = "followup_day"
    __table_args__ = (db.UniqueConstraint("student_id", "day"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=False, index=True
    )
    day = db.Column(db.Date, nullable=False, index=True)
    reminded = db.Column(db.Boolean)  # 盯催：已提醒
    reminded_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    reminded_at = db.Column(db.DateTime)
    came = db.Column(db.Boolean)  # 是否来机构（含自习）
    came_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    came_at = db.Column(db.DateTime)
    speaking = db.Column(db.Boolean)  # 口语已练习（线下练习由助教标记）
    speaking_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    speaking_at = db.Column(db.DateTime)
    note = db.Column(db.Text, nullable=False, default="")  # 特殊备注（当天）
    note_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    note_at = db.Column(db.DateTime)
    # Task status as the board showed it on that day (refreshed while viewed), so a
    # past day reads "当时未完成 → 后来补完" instead of only today's live status.
    seen_label = db.Column(db.String(8))
    seen_done = db.Column(db.Integer)
    seen_total = db.Column(db.Integer)
    seen_at = db.Column(db.DateTime)


class FollowupRoutine(db.Model):
    """Shared handbook entry: a daily item to tick, a standing guideline, or a link."""

    __tablename__ = "followup_routine"

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(
        db.String(10), nullable=False, default="task"
    )  # task (tick daily) | guide | link
    title = db.Column(db.Text, nullable=False)
    url = db.Column(db.String(500), nullable=False, default="")
    time_label = db.Column(db.String(10), nullable=False, default="")  # e.g. 10:00
    weekdays = db.Column(
        db.String(20), nullable=False, default=""
    )  # "0,1,2" (Mon=0); empty = every day
    position = db.Column(db.Integer, nullable=False, default=0)
    active = db.Column(db.Boolean, nullable=False, default=True)
    updated_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow_naive)


class FollowupRoutineCheck(db.Model):
    """Who ticked a routine item on a given day."""

    __tablename__ = "followup_routine_check"
    __table_args__ = (db.UniqueConstraint("routine_id", "day"),)

    id = db.Column(db.Integer, primary_key=True)
    routine_id = db.Column(
        db.Integer, db.ForeignKey("followup_routine.id"), nullable=False, index=True
    )
    day = db.Column(db.Date, nullable=False)
    done_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    done_at = db.Column(db.DateTime, nullable=False, default=utcnow_naive)


class FollowupLog(db.Model):
    """Append-only change history for handover (who changed what, when)."""

    __tablename__ = "followup_log"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profile.id"), index=True)
    day = db.Column(db.Date)
    field = db.Column(db.String(32), nullable=False)
    old_value = db.Column(db.Text, nullable=False, default="")
    new_value = db.Column(db.Text, nullable=False, default="")
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow_naive, index=True)


TABLES = (FollowupStudent, FollowupDay, FollowupRoutine, FollowupRoutineCheck, FollowupLog)


def ensure_schema():
    """Create only this feature's new tables; never alter existing ones."""
    for model in TABLES:
        model.__table__.create(bind=db.engine, checkfirst=True)
