from flask import Blueprint

api_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")


def init_app(app):
    """Register all API blueprints."""
    from api.azure_tts import azure_tts_bp  # Azure TTS API
    from api.classroom_vocabulary import classroom_vocabulary_bp
    from api.dictation import dictation_bp  # Dictation API
    from api.dictation_input import dictation_input_bp  # Strict spelling input policy
    from api.entrance import entrance_bp  # Entrance test API (新生入学测试)
    from api.exam_integrity import exam_integrity_bp
    from api.exam_sprint import exam_sprint_bp
    from api.followup import followup_bp  # 每日跟进表
    from api.ielts_eval import eval_bp  # IELTS speaking eval API
    from api.listening_training import listening_training_bp
    from api.materials import material_bp  # New material bank API
    from api.miniprogram import mp_bp
    from api.mock_exam_admin import mock_exam_admin_bp  # 模考成绩 / 逐题复盘（教师后台）
    from api.mock_exam_duplicates import mock_exam_duplicates_bp  # 教师核对、作废重复场次
    from api.mock_exam_replacement import mock_exam_replacement_bp  # 教师单人换卷
    from api.mock_exam_review import mock_exam_review_bp  # 模考写作批改 / 学生复盘
    from api.mock_exam_student import mock_exam_student_bp  # 学生模考逐题复盘
    from api.practice_desktop import desktop
    from api.practice_history import practice_history_bp
    from api.practice_install import practice_install_bp
    from api.practice_qr_login import practice_qr_login_bp  # 小程序扫码登录网页（默认关）
    from api.practice_vocabulary import practice_vocabulary_bp
    from api.practice_vocabulary_review import practice_vocabulary_review_bp
    from api.question_type_practice import question_type_practice_bp
    from api.reading_study import reading_study_bp  # Reading Study (阅读句子解析)
    from api.reading_study_assignment import reading_study_assignment_bp
    from api.reading_study_practice import reading_study_practice_bp  # Reading Study 精读模式
    from api.speaking_practice import speaking_bp  # Speaking listen & repeat API
    from api.staff_task_preview import staff_task_preview_bp  # 教师只读预览
    from api.student_passwords import passwords_bp
    from api.students import api_bp
    from api.task_assignments import task_assignments_bp
    from api.task_daily_desk import task_daily_desk_bp
    from api.task_planner import task_planner_bp
    from api.teacher_group_homework import teacher_group_homework_bp
    from api.teacher_practice_access import teacher_practice_bp
    from api.toefl_mock import toefl_mock_bp
    from api.tts import tts_bp  # TTS API
    from api.vocab_review import vocab_review_bp
    from api.vocabulary_error_reports import vocabulary_error_reports_bp
    from api.wechat import wechat_bp
    from api.writing_library import writing_library_bp
    from models import AuditLogEntry, QuestionTypePracticeAttempt, WritingTypingAttempt, db
    from models_reading_study_tasks import ReadingStudyTaskAttempt

    app.register_blueprint(wechat_bp, url_prefix="/api/wechat")  # Restore url_prefix
    app.register_blueprint(api_bp)
    app.register_blueprint(passwords_bp)
    app.register_blueprint(mp_bp)
    app.register_blueprint(desktop)
    app.register_blueprint(practice_history_bp)
    app.register_blueprint(practice_install_bp)
    app.register_blueprint(practice_vocabulary_bp)
    app.register_blueprint(practice_vocabulary_review_bp)
    app.register_blueprint(exam_sprint_bp)
    app.register_blueprint(question_type_practice_bp)
    app.register_blueprint(task_assignments_bp)
    app.register_blueprint(task_planner_bp)
    app.register_blueprint(task_daily_desk_bp)
    app.register_blueprint(followup_bp)
    app.register_blueprint(material_bp)  # Register material bank
    app.register_blueprint(classroom_vocabulary_bp)
    app.register_blueprint(tts_bp)  # Register TTS
    app.register_blueprint(azure_tts_bp)  # Register Azure TTS
    app.register_blueprint(dictation_bp)  # Register Dictation
    app.register_blueprint(dictation_input_bp)
    app.register_blueprint(vocab_review_bp)  # Server-owned vocabulary review queue
    app.register_blueprint(vocabulary_error_reports_bp)
    app.register_blueprint(eval_bp)  # Register IELTS eval
    app.register_blueprint(listening_training_bp)
    app.register_blueprint(speaking_bp)  # Register Speaking practice
    app.register_blueprint(entrance_bp)  # Register Entrance test
    app.register_blueprint(reading_study_bp)  # Register Reading Study
    app.register_blueprint(reading_study_assignment_bp)
    app.register_blueprint(reading_study_practice_bp)  # Register Reading Study 精读模式
    app.register_blueprint(teacher_practice_bp)
    app.register_blueprint(staff_task_preview_bp)
    app.register_blueprint(practice_qr_login_bp)
    app.register_blueprint(teacher_group_homework_bp)
    app.register_blueprint(toefl_mock_bp)
    app.register_blueprint(mock_exam_admin_bp)  # Register mock exam review console
    app.register_blueprint(mock_exam_student_bp)  # Register student mock exam review
    app.register_blueprint(mock_exam_review_bp)
    app.register_blueprint(mock_exam_replacement_bp)
    app.register_blueprint(mock_exam_duplicates_bp)
    app.register_blueprint(exam_integrity_bp)
    app.register_blueprint(writing_library_bp)

    # The project still uses check-first schema creation for additive SQLite
    # tables in production. Keep this local to the feature instead of adding
    # more migration logic to the legacy app.py monolith.
    with app.app_context():
        from models_task_planner import ensure_schema as ensure_task_planner_schema

        ensure_task_planner_schema()
        from models_followup import ensure_schema as ensure_followup_schema

        ensure_followup_schema()
        AuditLogEntry.__table__.create(bind=db.engine, checkfirst=True)
        WritingTypingAttempt.__table__.create(bind=db.engine, checkfirst=True)
        QuestionTypePracticeAttempt.__table__.create(bind=db.engine, checkfirst=True)
        ReadingStudyTaskAttempt.__table__.create(bind=db.engine, checkfirst=True)
