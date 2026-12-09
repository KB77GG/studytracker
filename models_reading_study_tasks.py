"""Task-specific Reading Study attempts, separate from lifelong study history."""

from models import TimestampMixin, db


class ReadingStudyTaskAttempt(db.Model, TimestampMixin):
    __tablename__ = "reading_study_task_attempt"
    __table_args__ = (
        db.UniqueConstraint("task_id", "sentence_id", name="uq_reading_study_task_sentence"),
    )

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profile.id"), nullable=False, index=True
    )
    passage_id = db.Column(db.String(64), nullable=False, index=True)
    sentence_id = db.Column(db.String(16), nullable=False)
    sentence_index = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(16), nullable=False)
    skipped_before_submit = db.Column(db.Boolean, default=False, nullable=False)
    attempt_count = db.Column(db.Integer, default=0, nullable=False)
    first_score = db.Column(db.Integer)
    first_result_json = db.Column(db.Text)
    score = db.Column(db.Integer)
    result_json = db.Column(db.Text)
