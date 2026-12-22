import os
import re
import secrets
import ssl
import time
import uuid
import subprocess
import json
from pathlib import Path
from collections import defaultdict
from datetime import date, datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

import certifi
from flask import (
    Flask,
    current_app,
    flash,
    g,
    has_request_context,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from flask_login import (
    LoginManager,
    current_user,
    login_required,
)
from werkzeug.utils import secure_filename
from sqlalchemy.orm import joinedload
from sqlalchemy import false, func, inspect, or_, text

from config import Config
from pypinyin import lazy_pinyin
from api import init_app as init_api
from api.wechat import send_subscribe_message
from api.tencent_soe import evaluate_pronunciation
from api.listening_series import parse_intensive_id, parse_test_id, series_name
from api.practice_catalog import (
    decorate_reading_books,
    pick_continue_target,
    summarize_book_progress,
    summarize_jijing_book_progress,
)
from api.practice_attempts import append_submission_attempt, preserve_legacy_submission
from api.dictation import schedule_prewarm_for_book as _schedule_dictation_prewarm
from api.teacher_practice_catalog import (
    build_listening_jijing_assignment,
    build_listening_jijing_options,
)
from services import (
    classroom_passcode,
    jijing_attempts,
    jijing_draft,
    practice_access,
    practice_qr_login,
    practice_rounds,
    staff_task_preview,
)
from services.dictation_review import ensure_incremental_schema as _ensure_dictation_review_schema
from services.task_assignment_history import load_previous_day_assignments
from services.question_type_review import derive_listening_payload
from services.dictation_assignment_range import (
    build_dictation_range_hints,
    dictation_range_error,
)
from services.task_assignment_catalogs import (
    intensive_listening_catalog,
    listening_test_catalog,
)
from services.task_assignment_duplicates import (
    build_legacy_duplicate_payload,
    duplicate_conflict_payload,
    legacy_assignment_preflight,
    staff_task_payload,
    write_repeat_audit,
)
from services.reading_study_task_views import manual_change_guard as reading_study_change_guard
from services.task_workspace import (
    TaskWorkspaceFilters,
    apply_task_filters,
    paginate_tasks,
    pagination_window,
    task_metrics,
    top_students as task_workspace_top_students,
)
from services.writing_assignments import (
    TASK_TYPE as WRITING_TASK_TYPE,
    WritingAssignmentError,
    assignment_url as writing_assignment_url,
    build_snapshot as build_writing_assignment_snapshot,
    catalog_options as writing_assignment_options,
    dump_snapshot as dump_writing_assignment_snapshot,
    plan_resource as writing_plan_resource,
    snapshot_from_task as writing_snapshot_from_task,
)
from services.vocabulary_mastery import (
    default_course_system_for_book_id,
    default_goal_for_book_id,
    resolve_task_vocabulary_goal,
)
from services import practice_vocabulary_tasks as vocabulary_tasks
from services.ielts_practice_scoring import (
    grade_listening_jijing_answers as _grade_listening_jijing_answers,
    grade_listening_test_answers as _grade_listening_test_answers_shared,
    grade_reading_test_answers as _grade_reading_test_answers_shared,
)
from services.listening_cloze import ListeningClozeValidationError, grade_first_attempt
from services.listening_training import (
    TRAINING_MODE_OPTIONS,
    normalize_training_mode,
    selected_segment_indices as _training_selected_segment_indices,
    task_training_mode,
    task_training_policy,
    update_task_progress_summary,
    validate_first_attempt_level,
)
from services import mock_exam_paper_copy as _mock_exam_papers
from services import mock_exam_review as _mock_review
from services import mock_exam_review_workflow as _mock_review_workflow
from services import mock_exam_runtime as _mock_exam_runtime
from services import mock_exam_writing as _mock_writing
from services.ielts_exam_payload import build_simulation_payload as _build_simulation_payload
from services.practice_navigation import navigation_defaults, safe_local_target
from services.practice_library_offline import filter_offline_catalog_books, load_offline_test_ids
from services.exam_sprint_store import resolve_listening_part_path, resolve_ninefen_document_path
from services.exam_sprint_catalog import sprint_assignment, sprint_assignment_options
from services.exam_sprint_intensive_view import listening_intensive_context
from practice_tables import normalize_practice_tables
from toefl_practice import catalog_summary as _toefl_catalog_summary
from toefl_practice import toefl_bp
from models import (
    AuditLogEntry,
    DictationAnswerAppeal,
    ParentStudentLink,
    PlanEvidence,
    PlanItem,
    PlanItemSession,
    PlanReviewLog,
    PlanTemplate,
    PlanTemplateItem,
    ScoreRecord,
    StudentProfile,
    StudentSavedWord,
    StudyPlan,
    TaskCatalog,
    TeacherStudentLink,
    User,
    db,
    # Legacy models
    StudySession,
    StudySession,
    Task,
    CoursePlan,
    StageReport,
    ListeningSegmentResult,
    ListeningRepeatResult,
    ListeningTestSubmission,
    ClassroomGrant,
    PracticeRound,
    PracticeSubmissionAttempt,
    ReadingTestSubmission,
    ToeflMockAttempt,
    ToeflMockResponse,
    ToeflQuestionResponse,
    ToeflTestSubmission,
    MockExam,
    MockExamSession,
)
from services.task_deletion import TaskDeletionError, delete_unstarted_task
from services.homework_migration import ensure_homework_schema
from services.homework_policy import (
    assignment_group,
    assignment_note,
    earlier_manual_homework,
    record_assignment,
    workspace_fields,
)
from services.task_date_gate import (
    TaskDateGateError,
    add_task_date_access,
    assert_task_write_allowed,
    bounded_task_session_end,
    beijing_today,
    close_expired_task_session,
    gate_error_payload,
    task_date_cutoff_local,
    task_workflow_status,
    task_date_access,
)


def _student_task_gate_response(task, *, allow_completed_today=False):
    """Return the shared date-gate response for non-staff task requests."""

    if getattr(current_user, "is_authenticated", False) and _role_can_manage_listening(current_user):
        return None
    try:
        assert_task_write_allowed(
            task,
            allow_completed_today=allow_completed_today,
        )
    except TaskDateGateError as error:
        return jsonify(gate_error_payload(error)), error.status_code
    return None

def time_ago(dt):
    """Helper to format time difference"""
    if not dt:
        return ""
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt)
        except ValueError:
            return dt
            
    now = datetime.now()
    diff = now - dt
    seconds = diff.total_seconds()
    
    if seconds < 60:
        return "刚刚"
    elif seconds < 3600:
        return f"{int(seconds // 60)}分钟前"
    elif seconds < 86400:
        return f"{int(seconds // 3600)}小时前"
    elif seconds < 2592000: # 30 days
        return f"{int(seconds // 86400)}天前"
    else:
        return dt.strftime("%Y-%m-%d")


def _role_can_manage_listening(user) -> bool:
    return bool(
        user.is_authenticated
        and user.role in (User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
    )


def _listening_root() -> Path:
    return Path(app.static_folder) / "listening"


def _listening_jijing_root() -> Path:
    return Path(app.static_folder) / "listening_jijing"


def _listening_test_root() -> Path:
    return Path(app.static_folder) / "listening_tests"


def _reading_test_root() -> Path:
    return Path(app.static_folder) / "reading_tests"


def _reading_jijing_root() -> Path:
    return Path(app.static_folder) / "reading_jijing"


def _writing_test_root() -> Path:
    return Path(app.static_folder) / "writing_tests"


def _reading_data_root() -> Path:
    return Path("data") / "idictation_reading"


LISTENING_RESOURCE_INTENSIVE = "intensive"
LISTENING_RESOURCE_CAMBRIDGE_TEST = "cambridge_test"
LISTENING_RESOURCE_JIJING = "jijing"
LISTENING_RESOURCE_TYPES = {
    LISTENING_RESOURCE_INTENSIVE,
    LISTENING_RESOURCE_CAMBRIDGE_TEST,
    LISTENING_RESOURCE_JIJING,
}
READING_RESOURCE_CAMBRIDGE_TEST = "cambridge_reading_test"


WORD_LOOKUP_RE = re.compile(r"^[a-z][a-z'-]{0,39}$")
WORD_LOOKUP_EDGE_CHARS = " \t\r\n\"'“”‘’.,;:!?()[]{}<>…-"
WORD_LOOKUP_RATE_LIMIT = 120
WORD_LOOKUP_RATE_WINDOW_SECONDS = 60
WORD_LOOKUP_GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
WORD_LOOKUP_YOUDAO_URL = "https://dict.youdao.com/suggest"
WORD_LOOKUP_USER_AGENT = (
    "Mozilla/5.0 (compatible; StudyTrackerWordLookup/1.0; +https://studytracker.xin)"
)
WORD_LOOKUP_SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
_WORD_LOOKUP_RATE_BUCKETS = defaultdict(list)
_WORD_TRANSLATION_CACHE_READY = False


def _normalize_lookup_word(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    word = (
        value.strip()
        .replace("’", "'")
        .replace("‘", "'")
        .replace("`", "'")
        .strip(WORD_LOOKUP_EDGE_CHARS)
        .lower()
    )
    if not word or len(word) > 40 or not WORD_LOOKUP_RE.fullmatch(word):
        return None
    return word


def _ensure_word_translation_cache_table() -> None:
    global _WORD_TRANSLATION_CACHE_READY
    if _WORD_TRANSLATION_CACHE_READY:
        return
    with db.engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS word_translation_cache (
                    word TEXT PRIMARY KEY,
                    translation TEXT NOT NULL,
                    source TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
    _WORD_TRANSLATION_CACHE_READY = True


def _lookup_cached_word_translation(word: str) -> dict | None:
    _ensure_word_translation_cache_table()
    row = (
        db.session.execute(
            text(
                """
                SELECT word, translation, source
                FROM word_translation_cache
                WHERE word = :word
                """
            ),
            {"word": word},
        )
        .mappings()
        .first()
    )
    if not row:
        return None
    return {
        "ok": True,
        "found": True,
        "word": row["word"],
        "translation": row["translation"],
        "source": "cache",
        "cached_source": row["source"] or "",
    }


def _cache_word_translation(word: str, translation: str, source: str) -> None:
    clean_translation = (translation or "").strip()
    if not word or not clean_translation:
        return
    clean_translation = clean_translation[:200]
    _ensure_word_translation_cache_table()
    with db.engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT OR IGNORE INTO word_translation_cache (word, translation, source)
                VALUES (:word, :translation, :source)
                """
            ),
            {"word": word, "translation": clean_translation, "source": source},
        )


def _lookup_dictation_word_translation(word: str) -> dict | None:
    row = (
        db.session.execute(
            text(
                """
                SELECT w.word, w.phonetic, w.translation, w.core_meaning_zh
                FROM dictation_word w
                JOIN dictation_book b ON w.book_id = b.id
                WHERE LOWER(w.word) = :word
                  AND COALESCE(b.is_active, 1) = 1
                  AND COALESCE(b.is_deleted, 0) = 0
                ORDER BY w.id ASC
                LIMIT 1
                """
            ),
            {"word": word},
        )
        .mappings()
        .first()
    )
    if not row:
        return None
    translation = (row["core_meaning_zh"] or row["translation"] or "").strip()
    if not translation:
        return None
    translation = translation[:200]
    _cache_word_translation(word, translation, "dictation")
    return {
        "ok": True,
        "found": True,
        "word": word,
        "translation": translation,
        "source": "dictation",
        "phonetic": row["phonetic"] or "",
    }


def _lookup_word_client_key() -> str:
    forwarded_for = (request.headers.get("X-Forwarded-For") or "").split(",", 1)[0].strip()
    return forwarded_for or request.remote_addr or "unknown"


def _word_lookup_rate_limited() -> bool:
    now = time.time()
    cutoff = now - WORD_LOOKUP_RATE_WINDOW_SECONDS
    client_key = _lookup_word_client_key()
    bucket = _WORD_LOOKUP_RATE_BUCKETS[client_key]
    bucket[:] = [timestamp for timestamp in bucket if timestamp >= cutoff]
    if len(bucket) >= WORD_LOOKUP_RATE_LIMIT:
        return True
    bucket.append(now)
    return False


def _lookup_google_word_translation(word: str) -> dict | None:
    query = urlencode(
        {"client": "gtx", "sl": "en", "tl": "zh-CN", "dt": "t", "q": word}
    )
    req = Request(
        f"{WORD_LOOKUP_GOOGLE_URL}?{query}",
        headers={"User-Agent": WORD_LOOKUP_USER_AGENT},
    )
    try:
        with urlopen(req, timeout=2.5, context=WORD_LOOKUP_SSL_CONTEXT) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError):
        return None

    try:
        translation = str(payload[0][0][0]).strip()
    except (TypeError, IndexError, KeyError):
        return {"ok": True, "found": False, "word": word, "source": "google"}
    if not translation:
        return {"ok": True, "found": False, "word": word, "source": "google"}
    translation = translation[:200]
    _cache_word_translation(word, translation, "google")
    return {
        "ok": True,
        "found": True,
        "word": word,
        "translation": translation,
        "source": "google",
    }


def _lookup_youdao_word_translation(word: str) -> dict | None:
    query = urlencode(
        {
            "num": "5",
            "ver": "3.0",
            "doctype": "json",
            "cache": "false",
            "le": "en",
            "q": word,
        }
    )
    req = Request(
        f"{WORD_LOOKUP_YOUDAO_URL}?{query}",
        headers={"User-Agent": WORD_LOOKUP_USER_AGENT},
    )
    try:
        with urlopen(req, timeout=2.5, context=WORD_LOOKUP_SSL_CONTEXT) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError):
        return None

    entries = ((payload.get("data") or {}).get("entries") or [])
    if not isinstance(entries, list):
        return None
    exact_entry = None
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if (entry.get("entry") or "").strip().lower() == word:
            exact_entry = entry
            break
    selected = exact_entry or next((entry for entry in entries if isinstance(entry, dict)), None)
    if not selected:
        return None
    translation = str(selected.get("explain") or "").strip()
    if not translation:
        return None
    translation = translation[:200]
    _cache_word_translation(word, translation, "youdao")
    return {
        "ok": True,
        "found": True,
        "word": word,
        "translation": translation,
        "source": "youdao",
    }


PLAN_RESOURCE_CAMBRIDGE_LISTENING_TEST = "cambridge_listening_test"
PLAN_RESOURCE_CAMBRIDGE_READING_TEST = "cambridge_reading_test"
PLAN_RESOURCE_INTENSIVE_LISTENING = "intensive_listening"
PLAN_RESOURCE_LISTENING_JIJING = "listening_jijing"
PLAN_RESOURCE_DICTATION = "dictation"
PLAN_RESOURCE_SPEAKING = "speaking"
PLAN_RESOURCE_MATERIAL = "material"
PLAN_RESOURCE_FREEFORM = "freeform"
PLAN_RESOURCE_QUESTION_TYPE_PRACTICE = "question_type_practice"


def _task_listening_resource_type(task) -> str:
    value = (getattr(task, "listening_resource_type", "") or "").strip()
    return value if value in LISTENING_RESOURCE_TYPES else LISTENING_RESOURCE_INTENSIVE


def _task_allows_same_day_attempt_retry(task) -> bool:
    """Limit completed-task retries to flows with append-only attempt history."""

    return bool(getattr(task, "reading_test_id", None)) or (
        bool(getattr(task, "listening_exercise_id", None))
        and _task_listening_resource_type(task) == LISTENING_RESOURCE_CAMBRIDGE_TEST
    )


def _task_listening_url(task, absolute: bool = True) -> str | None:
    exercise_id = (getattr(task, "listening_exercise_id", "") or "").strip()
    token = (getattr(task, "listening_access_token", "") or "").strip()
    if not exercise_id or not token:
        return None
    safe_exercise_id = quote(exercise_id, safe="")
    safe_token = quote(token, safe="")
    resource_type = _task_listening_resource_type(task)
    if resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST:
        path = f"/listening/test/{safe_exercise_id}?task_id={task.id}&token={safe_token}"
        section_number = _task_listening_section_number(task)
        if section_number:
            path = f"{path}&section={int(section_number)}"
    elif resource_type == LISTENING_RESOURCE_JIJING:
        path = f"/listening/jijing/{safe_exercise_id}?task_id={task.id}&token={safe_token}"
    else:
        path = f"/listening/{safe_exercise_id}?task_id={task.id}&token={safe_token}"
    if absolute:
        return f"https://studytracker.xin{path}"
    return path


def _reading_test_url(test_id: str | None, absolute: bool = True) -> str | None:
    if not test_id:
        return None
    path = f"/reading/test/{quote(str(test_id), safe='')}"
    if absolute:
        return f"https://studytracker.xin{path}"
    return path


def _task_reading_url(task, absolute: bool = True) -> str | None:
    test_id = (getattr(task, "reading_test_id", "") or "").strip()
    token = (getattr(task, "reading_access_token", "") or "").strip()
    if not test_id or not token:
        return None
    path = (
        f"/reading/test/{quote(test_id, safe='')}"
        f"?task_id={task.id}&token={quote(token, safe='')}"
    )
    passage_number = getattr(task, "reading_passage_number", None)
    if passage_number:
        path = f"{path}&passage={int(passage_number)}"
    if absolute:
        return f"https://studytracker.xin{path}"
    return path


def _web_assigned_practice_context(
    task_id: int | None,
    token: str,
    *,
    resource_kind: str,
    resource_id: str,
) -> dict | None:
    """Build the read-only context for a token-linked web task page."""

    if not task_id:
        return None
    task = Task.query.get(task_id)
    if not task:
        return None
    if resource_kind == "listening":
        if secure_filename(task.listening_exercise_id or "") != resource_id:
            return None
        task_token = (task.listening_access_token or "").strip()
    else:
        if secure_filename(task.reading_test_id or "") != resource_id:
            return None
        task_token = (task.reading_access_token or "").strip()
    if not token:
        # A teacher's link carries no credential: staff who may review the task get the
        # same read-only context from their session and the task number.
        if not practice_access.staff_can_review(task):
            return None
    elif not task_token or not secrets.compare_digest(task_token, token):
        return None

    access = task_date_access(
        task,
        allow_completed_today=_task_allows_same_day_attempt_retry(task),
    )
    staff_mode = (
        getattr(current_user, "is_authenticated", False)
        and _role_can_manage_listening(current_user)
    )
    return {
        "task_id": task.id,
        "task_type": "assigned_task",
        "assignment_note": assignment_note(task),
        "task_date": access.task_date.isoformat() if access.task_date else None,
        "task_date_state": access.state,
        "availability_status": access.state,
        "availability_label": access.label,
        "status_label": access.workflow_label,
        "can_start": access.can_start or staff_mode,
        "can_write": access.can_write and not staff_mode,
        "read_only": access.read_only or staff_mode,
        "staff_view": bool(staff_mode),
    }


def _listening_test_question_count(payload: dict) -> int:
    return sum(
        len(group.get("questions") or [])
        for section in payload.get("sections") or []
        for group in section.get("groups") or []
    )


def _load_listening_test_payload(test_id: str) -> tuple[dict | None, Path | None, str]:
    safe_id = secure_filename(test_id)
    if test_id.startswith("sprint_"):
        from services.mock_exam_paper_access import load_mock_paper

        loaded = load_mock_paper(app.root_path, "listening", test_id)
        if loaded is None:
            return None, None, safe_id
        return normalize_practice_tables(loaded[0]), loaded[1], safe_id
    test_path = _listening_test_root() / f"{safe_id}.json"
    if not test_path.exists():
        return None, None, safe_id
    try:
        payload = json.loads(test_path.read_text(encoding="utf-8"))
        return normalize_practice_tables(payload), test_path, safe_id
    except Exception:
        return None, test_path, safe_id


def _normalize_task_category(value: str | None):
    if not value:
        return ("未分类", "未分模块", "未命名任务")
    normalized = value.replace("—", "-").replace("－", "-")
    parts = [p.strip() for p in normalized.split("-") if p.strip()]
    if len(parts) == 1:
        return (parts[0], "未分模块", parts[0])
    if len(parts) == 2:
        return (parts[0], parts[1], parts[1])
    exam, module, *rest = parts
    return (exam, module, "-".join(rest) if rest else module)


def _is_dictation_plan_resource(
    resource_type: str | None,
    resource_id: str | None = None,
) -> bool:
    return (
        resource_type == PLAN_RESOURCE_DICTATION
        or str(resource_id or "").startswith("dictation_book:")
    )


def _plan_category_for_resource(
    category: str | None,
    resource_type: str | None = None,
    resource_id: str | None = None,
):
    exam_system, module, task_name = _normalize_task_category(category)
    if _is_dictation_plan_resource(resource_type, resource_id):
        display_exam = (
            exam_system
            if exam_system not in {"", "未分类", "材料练习"}
            else "词汇"
        )
        return (display_exam, "词汇", "单词默写")
    return (exam_system, module, task_name)


def _plan_item_review_task_name(item: PlanItem) -> str:
    if _is_dictation_plan_resource(item.resource_type, item.resource_id):
        return "单词默写"
    return item.task_name or "学习任务"


def _safe_plan_date(value: str | None) -> date:
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return date.today()


def _ensure_student_profile_for_task(student_name: str) -> StudentProfile:
    clean_name = (student_name or "").strip() or "未填写学生"
    profile = StudentProfile.query.filter_by(full_name=clean_name, is_deleted=False).first()
    if profile:
        return profile
    profile = StudentProfile(full_name=clean_name, guardian_view_token=secrets.token_urlsafe(16))
    db.session.add(profile)
    db.session.flush()
    return profile


def _ensure_study_plan_for_task(student_name: str, date_value: str | None, creator_id: int, profile=None) -> StudyPlan:
    profile = profile or _ensure_student_profile_for_task(student_name)
    plan_date = _safe_plan_date(date_value)
    plan = StudyPlan.query.filter_by(
        student_id=profile.id,
        plan_date=plan_date,
        is_deleted=False,
    ).first()
    if plan:
        return plan
    plan = StudyPlan(
        student_id=profile.id,
        plan_date=plan_date,
        status=StudyPlan.STATUS_PUBLISHED,
        created_by=creator_id,
        published_by=creator_id,
        published_at=datetime.utcnow(),
    )
    db.session.add(plan)
    db.session.flush()
    return plan


def _task_resource_binding(
    *,
    listening_exercise_id=None,
    listening_resource_type=None,
    listening_training_mode=None,
    reading_test_id=None,
    reading_passage_number=None,
    dictation_book_id=None,
    vocabulary_goal=None,
    dictation_mode=None,
    dictation_order=None,
    dictation_word_start=None,
    dictation_word_end=None,
    speaking_book_id=None,
    speaking_phrase_start=None,
    speaking_phrase_end=None,
    material_id=None,
    question_ids=None,
    grading_mode=None,
    writing_snapshot=None,
) -> tuple[str, str | None, dict]:
    metadata = {}
    if writing_snapshot:
        return writing_plan_resource(writing_snapshot)
    if listening_exercise_id:
        if listening_resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST:
            return PLAN_RESOURCE_CAMBRIDGE_LISTENING_TEST, str(listening_exercise_id), metadata
        if listening_resource_type == LISTENING_RESOURCE_JIJING:
            return PLAN_RESOURCE_LISTENING_JIJING, str(listening_exercise_id), metadata
        metadata["listening_training_mode"] = normalize_training_mode(
            listening_training_mode
        )
        return PLAN_RESOURCE_INTENSIVE_LISTENING, str(listening_exercise_id), metadata
    if reading_test_id:
        metadata = {
            "reading_test_id": str(reading_test_id),
            "reading_passage_number": reading_passage_number,
            "question_ids": question_ids,
            "grading_mode": grading_mode or "reading_test",
        }
        return PLAN_RESOURCE_CAMBRIDGE_READING_TEST, str(reading_test_id), metadata
    if dictation_book_id:
        dictation_order_value = str(dictation_order or "sequence").strip().lower()
        if dictation_order_value not in {"sequence", "random"}:
            dictation_order_value = "sequence"
        metadata = {
            "vocabulary_goal": vocabulary_goal,
            "dictation_mode": dictation_mode or "audio_to_en",
            "dictation_order": dictation_order_value,
            "dictation_word_start": dictation_word_start or 1,
            "dictation_word_end": dictation_word_end,
        }
        return PLAN_RESOURCE_DICTATION, f"dictation_book:{dictation_book_id}", metadata
    if speaking_book_id:
        metadata = {
            "speaking_phrase_start": speaking_phrase_start or 1,
            "speaking_phrase_end": speaking_phrase_end,
        }
        return PLAN_RESOURCE_SPEAKING, f"speaking_book:{speaking_book_id}", metadata
    if material_id:
        metadata = {
            "question_ids": question_ids,
            "grading_mode": grading_mode or "material",
        }
        return PLAN_RESOURCE_MATERIAL, f"material:{material_id}", metadata
    if grading_mode:
        metadata["grading_mode"] = grading_mode
    return PLAN_RESOURCE_FREEFORM, None, metadata


def _task_resource_binding_from_task(task: Task) -> tuple[str, str | None, dict]:
    if task.grading_mode == "reading_study":
        from services.reading_study_task_resources import task_snapshot

        snapshot = task_snapshot(task)
        return "reading_study", snapshot["passage_id"], snapshot
    elif task.grading_mode == "question_type_practice":
        from services.question_type_practice import snapshot_from_task

        snapshot = snapshot_from_task(task) or {}
        return (
            PLAN_RESOURCE_QUESTION_TYPE_PRACTICE,
            snapshot.get("snapshot_hash"),
            {
                "task_type": "question_type_practice",
                "subject": snapshot.get("subject"),
                "standard_type": snapshot.get("standard_type"),
                "pace": snapshot.get("pace"),
                "group_ids": snapshot.get("group_ids") or [],
            },
        )
    if task.grading_mode == WRITING_TASK_TYPE:
        snapshot = writing_snapshot_from_task(task)
        if snapshot:
            return writing_plan_resource(snapshot)
    if task.listening_exercise_id:
        return _task_resource_binding(
            listening_exercise_id=task.listening_exercise_id,
            listening_resource_type=_task_listening_resource_type(task),
            listening_training_mode=task_training_mode(task),
        )
    if task.reading_test_id:
        return _task_resource_binding(
            reading_test_id=task.reading_test_id,
            reading_passage_number=task.reading_passage_number,
            question_ids=task.question_ids,
            grading_mode=task.grading_mode or "reading_test",
        )
    if task.dictation_book_id:
        return _task_resource_binding(
            dictation_book_id=task.dictation_book_id,
            vocabulary_goal=getattr(task, "vocabulary_goal", None),
            dictation_mode=task.dictation_mode,
            dictation_order=getattr(task, "dictation_order", None),
            dictation_word_start=task.dictation_word_start,
            dictation_word_end=task.dictation_word_end,
        )
    if task.speaking_book_id:
        return _task_resource_binding(
            speaking_book_id=task.speaking_book_id,
            speaking_phrase_start=task.speaking_phrase_start,
            speaking_phrase_end=task.speaking_phrase_end,
        )
    if task.material_id:
        return _task_resource_binding(
            material_id=task.material_id,
            question_ids=task.question_ids,
            grading_mode=task.grading_mode,
        )
    metadata = {}
    if task.grading_mode:
        metadata["grading_mode"] = task.grading_mode
    return PLAN_RESOURCE_FREEFORM, None, metadata


def _plan_status_from_task_status(status: str | None):
    value = (status or "pending").lower()
    if value == "done":
        return PlanItem.STUDENT_SUBMITTED, PlanItem.REVIEW_APPROVED
    if value in {"progress", "in_progress"}:
        return PlanItem.STUDENT_IN_PROGRESS, PlanItem.REVIEW_PENDING
    if value == "submitted":
        return PlanItem.STUDENT_SUBMITTED, PlanItem.REVIEW_PENDING
    return PlanItem.STUDENT_PENDING, PlanItem.REVIEW_PENDING


def _create_plan_item_shadow_for_task(
    *,
    student_name: str,
    date_value: str,
    category: str,
    detail: str,
    note: str,
    status: str,
    planned_minutes: int,
    actual_seconds: int = 0,
    creator_id: int,
    resource_type: str | None = None,
    resource_id: str | None = None,
    access_token: str | None = None,
    resource_metadata: dict | None = None,
    profile=None,
) -> PlanItem:
    plan = _ensure_study_plan_for_task(student_name, date_value, creator_id, profile)
    exam_system, module, task_name = _plan_category_for_resource(
        category,
        resource_type,
        resource_id,
    )
    student_status, review_status = _plan_status_from_task_status(status)
    next_order = (
        db.session.query(func.max(PlanItem.order_index))
        .filter(PlanItem.plan_id == plan.id, PlanItem.is_deleted.is_(False))
        .scalar()
    )
    plan_item = PlanItem(
        plan=plan,
        exam_system=exam_system,
        module=module,
        task_name=task_name,
        custom_title=detail,
        instructions=note,
        order_index=int(next_order or 0) + 1,
        planned_minutes=planned_minutes,
        actual_seconds=max(0, int(actual_seconds or 0)),
        student_status=student_status,
        review_status=review_status,
        review_by=creator_id if review_status == PlanItem.REVIEW_APPROVED else None,
        review_at=datetime.utcnow() if review_status == PlanItem.REVIEW_APPROVED else None,
        review_comment=note if review_status == PlanItem.REVIEW_APPROVED else None,
        resource_type=resource_type or PLAN_RESOURCE_FREEFORM,
        resource_id=resource_id,
        access_token=access_token,
        resource_metadata=json.dumps(resource_metadata or {}, ensure_ascii=False),
    )
    db.session.add(plan_item)
    db.session.flush()
    return plan_item


def _sync_plan_item_from_task(task: Task) -> None:
    creator_id = task.created_by
    if not creator_id and has_request_context() and getattr(current_user, "is_authenticated", False):
        creator_id = current_user.id
    item = task.plan_item
    profile = practice_access.score_owner(task) if practice_access.is_paper(task) else None
    if practice_access.is_paper(task) and not profile:
        return
    if not creator_id and item and item.plan:
        creator_id = item.plan.created_by if item.plan else None
    if not item:
        if not creator_id:
            return
        resource_type, resource_id, resource_metadata = _task_resource_binding_from_task(task)
        item = _create_plan_item_shadow_for_task(
            student_name=task.student_name,
            profile=profile,
            date_value=task.date,
            category=task.category,
            detail=task.detail,
            note=task.note,
            status=task.status,
            planned_minutes=int(task.planned_minutes or 0),
            actual_seconds=int(task.actual_seconds or 0),
            creator_id=creator_id,
            resource_type=resource_type,
            resource_id=resource_id,
            access_token=task.listening_access_token or task.reading_access_token,
            resource_metadata=resource_metadata,
        )
        item.homework_role = task.homework_role
        task.plan_item = item
    if task.student_name and not profile and (not item.plan or item.plan.student.full_name != task.student_name):
        if creator_id:
            item.plan = _ensure_study_plan_for_task(task.student_name, task.date, creator_id, profile)
    elif task.date and item.plan and item.plan.plan_date != _safe_plan_date(task.date):
        if creator_id:
            item.plan = _ensure_study_plan_for_task(task.student_name, task.date, creator_id, profile)
    student_status, review_status = _plan_status_from_task_status(task.status)
    resource_type, resource_id, resource_metadata = _task_resource_binding_from_task(task)
    exam_system, module, task_name = _plan_category_for_resource(
        task.category,
        resource_type,
        resource_id,
    )
    item.exam_system = exam_system
    item.module = module
    item.task_name = task_name
    item.custom_title = task.detail
    item.instructions = task.note
    item.planned_minutes = int(task.planned_minutes or 0)
    item.actual_seconds = max(int(item.actual_seconds or 0), int(task.actual_seconds or 0))
    item.student_status = student_status
    item.review_status = review_status
    item.resource_type = resource_type
    item.resource_id = resource_id
    if task.listening_access_token or task.reading_access_token:
        item.access_token = task.listening_access_token or task.reading_access_token
    item.resource_metadata = json.dumps(resource_metadata or {}, ensure_ascii=False)
    if task.submitted_at:
        item.submitted_at = task.submitted_at
    if task.student_note:
        item.student_comment = task.student_note[:255]


def _grade_listening_test_answers(payload: dict, answers: dict, section_number: int | None = None) -> dict:
    return _grade_listening_test_answers_shared(payload, answers, section_number=section_number)


def _grade_reading_test_answers(payload: dict, answers: dict, passage_number: int | None = None) -> dict:
    return _grade_reading_test_answers_shared(payload, answers, passage_number=passage_number)


def _serialize_listening_test_submission(row: ListeningTestSubmission | None) -> dict | None:
    if not row:
        return None
    try:
        answers = json.loads(row.answers_json or "{}")
    except Exception:
        answers = {}
    try:
        results = json.loads(row.results_json or "[]")
    except Exception:
        results = []
    try:
        wrong_numbers = json.loads(row.wrong_numbers_json or "[]")
    except Exception:
        wrong_numbers = []
    return {
        "task_id": row.task_id,
        "student_name": row.student_name,
        "test_id": row.test_id,
        "test_title": row.test_title,
        "correct_count": row.correct_count,
        "total_count": row.total_count,
        "accuracy": row.accuracy,
        "ielts_score": row.ielts_score,
        "completion_rate": row.completion_rate,
        "duration_seconds": row.duration_seconds,
        "attempt_count": row.attempt_count,
        "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None,
        "answers": answers,
        "results": results,
        "wrong_numbers": wrong_numbers,
    }


def _serialize_reading_test_submission(row: ReadingTestSubmission | None) -> dict | None:
    if not row:
        return None
    try:
        answers = json.loads(row.answers_json or "{}")
    except Exception:
        answers = {}
    try:
        results = json.loads(row.results_json or "[]")
    except Exception:
        results = []
    try:
        wrong_numbers = json.loads(row.wrong_numbers_json or "[]")
    except Exception:
        wrong_numbers = []
    return {
        "task_id": row.task_id,
        "student_name": row.student_name,
        "test_id": row.test_id,
        "test_title": row.test_title,
        "correct_count": row.correct_count,
        "total_count": row.total_count,
        "accuracy": row.accuracy,
        "ielts_score": row.ielts_score,
        "completion_rate": row.completion_rate,
        "duration_seconds": row.duration_seconds,
        "attempt_count": row.attempt_count,
        "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None,
        "answers": answers,
        "results": results,
        "wrong_numbers": wrong_numbers,
    }


def _sync_listening_test_score_record(task: Task, payload: dict, grade: dict) -> None:
    student = practice_access.score_owner(task)
    recorder_id = task.created_by
    if not recorder_id and getattr(current_user, "is_authenticated", False):
        recorder_id = current_user.id
    if not student or not recorder_id:
        return
    try:
        taken_on = datetime.strptime(task.date or "", "%Y-%m-%d").date()
    except ValueError:
        taken_on = date.today()
    assessment_name = f"{payload.get('title') or task.detail or task.listening_exercise_id}（任务 #{task.id}）"
    record = ScoreRecord.query.filter(
        ScoreRecord.student_id == student.id,
        ScoreRecord.exam_system == "雅思",
        ScoreRecord.assessment_name == assessment_name,
        ScoreRecord.is_deleted.is_(False),
    ).first()
    if not record:
        record = ScoreRecord(
            student_id=student.id,
            exam_system="雅思",
            assessment_name=assessment_name,
            taken_on=taken_on,
            recorded_by=recorder_id,
        )
        db.session.add(record)
    band = grade.get("ielts_score")
    record.taken_on = taken_on
    record.total_score = band
    record.component_scores = {
        "listening": band,
        "raw_score": grade["correct"],
        "total_questions": grade["total"],
        "accuracy": grade["accuracy"],
    }
    wrong_numbers = grade.get("wrong_numbers") or []
    band_text = f"IELTS Listening {band}，" if band is not None else ""
    record.notes = (
        f"剑雅听力自动判分：{grade['correct']}/{grade['total']}，"
        f"{band_text}"
        f"正确率 {grade['accuracy']}%，错题 "
        f"{'、'.join('Q' + str(n) for n in wrong_numbers[:20]) if wrong_numbers else '无'}"
        f"{'…' if len(wrong_numbers) > 20 else ''}"
    )


def _sync_reading_test_score_record(task: Task, payload: dict, grade: dict) -> None:
    student = practice_access.score_owner(task)
    recorder_id = task.created_by
    if not recorder_id and getattr(current_user, "is_authenticated", False):
        recorder_id = current_user.id
    if not student or not recorder_id:
        return
    try:
        taken_on = datetime.strptime(task.date or "", "%Y-%m-%d").date()
    except ValueError:
        taken_on = date.today()
    assessment_name = f"{payload.get('title') or task.detail}（任务 #{task.id}）"
    record = ScoreRecord.query.filter(
        ScoreRecord.student_id == student.id,
        ScoreRecord.exam_system == "雅思",
        ScoreRecord.assessment_name == assessment_name,
        ScoreRecord.is_deleted.is_(False),
    ).first()
    if not record:
        record = ScoreRecord(
            student_id=student.id,
            exam_system="雅思",
            assessment_name=assessment_name,
            taken_on=taken_on,
            recorded_by=recorder_id,
        )
        db.session.add(record)
    band = grade.get("ielts_score")
    record.taken_on = taken_on
    record.total_score = band
    record.component_scores = {
        "reading": band,
        "raw_score": grade["correct"],
        "total_questions": grade["total"],
        "accuracy": grade["accuracy"],
    }
    wrong_numbers = grade.get("wrong_numbers") or []
    band_text = f"IELTS Reading {band}，" if band is not None else ""
    record.notes = (
        f"剑雅阅读自动判分：{grade['correct']}/{grade['total']}，"
        f"{band_text}"
        f"正确率 {grade['accuracy']}%，错题 "
        f"{'、'.join('Q' + str(n) for n in wrong_numbers[:20]) if wrong_numbers else '无'}"
        f"{'…' if len(wrong_numbers) > 20 else ''}"
    )


PRACTICE_STAFF_ROLES = {User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT}


def _current_user_is_practice_staff() -> bool:
    return bool(
        getattr(current_user, "is_authenticated", False)
        and current_user.role in PRACTICE_STAFF_ROLES
    )


def _practice_staff_mode() -> bool:
    return _current_user_is_practice_staff() or _classroom_unlocked()


def _practice_staff_label() -> str:
    if _current_user_is_practice_staff():
        return (current_user.display_name or current_user.username or "老师").strip()
    if _classroom_unlocked():
        return "课堂模式"
    return ""


def _practice_staff_hint() -> str:
    if _current_user_is_practice_staff():
        return "老师模式：可直接进入题库；未选择学生时，提交只做本地判分，不同步到学生记录。"
    if _classroom_unlocked():
        return "课堂模式：可直接进入题库讲题；提交只做本地判分，不同步到学生记录。"
    return ""


def _current_practice_student_profile() -> StudentProfile | None:
    profile = practice_access.account_profile()
    if profile or _practice_staff_mode() or not practice_access.can_use_name():
        return profile
    name = (session.get("practice_student_name") or "").strip()
    return practice_access.unique_profile(name) if name else None


def inject_practice_navigation_defaults():
    """Expose one identity-aware navigation default to every entry template."""

    paper_page = request.endpoint in practice_access.PAPER_ENDPOINTS or getattr(g, "protected_material", False)
    profile = practice_access.account_profile() if paper_page else None
    authenticated = bool(getattr(current_user, "is_authenticated", False))
    if paper_page and getattr(current_user, "role", None) == User.ROLE_STUDENT:
        authenticated = bool(profile)
    defaults = navigation_defaults(
        authenticated=authenticated,
        role=getattr(current_user, "role", None),
        classroom_mode=_classroom_unlocked(),
        verified_student=practice_access.can_use_name() and bool(session.get("practice_student_name")),
    )
    return {
        "practice_navigation": defaults.as_dict(),
        "paper_owner": practice_access.owner_key() if profile else "",
        "paper_name": profile.full_name if profile else "",
        "paper_mode": "classroom" if _classroom_unlocked() else "staff" if _current_user_is_practice_staff() else "",
        "paper_scope": getattr(g, "paper_scope", None),
        "student_desk": bool(profile and study_desk.enabled()),
    }


def _practice_navigation_query_args() -> dict[str, str]:
    values: dict[str, str] = {}
    for key in ("practice_return", "practice_exit"):
        value = safe_local_target(request.args.get(key), "")
        if value:
            values[key] = value
    for key in ("practice_source", "practice_identity"):
        value = str(request.args.get(key) or "").strip()
        if value and len(value) <= 40 and value.replace("_", "").isalnum():
            values[key] = value
    return values


def _url_for_with_practice_navigation(endpoint: str, **values) -> str:
    return url_for(endpoint, **values, **_practice_navigation_query_args())


def _practice_task_creator_id(profile: StudentProfile | None = None) -> int | None:
    if profile and getattr(profile, "user_id", None):
        return profile.user_id
    if getattr(current_user, "is_authenticated", False):
        return current_user.id
    return None


def _parse_task_resource_metadata(task: Task | None) -> dict:
    if not task or not task.question_ids:
        return {}
    try:
        value = json.loads(task.question_ids)
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}


def _task_matches_section(task: Task, section_number: int | None) -> bool:
    metadata = _parse_task_resource_metadata(task)
    bound = metadata.get("listening_section_number")
    if bound in (None, ""):
        return section_number in (None, "")
    try:
        return int(bound) == int(section_number)
    except (TypeError, ValueError):
        return False


def _task_listening_section_number(task: Task | None) -> int | None:
    metadata = _parse_task_resource_metadata(task)
    value = metadata.get("listening_section_number")
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _latest_submitted_task(tasks: list[Task]) -> Task | None:
    submitted = [task for task in tasks if task.submitted_at]
    pool = submitted or tasks
    if not pool:
        return None
    return sorted(
        pool,
        key=lambda task: (
            task.submitted_at or datetime.min,
            task.date or "",
            int(task.id or 0),
        ),
        reverse=True,
    )[0]


def _upsert_reading_self_task(
    payload: dict,
    duration_seconds: int,
    passage_number: int | None = None,
    safe_id: str | None = None,
) -> Task | None:
    profile = practice_access.account_profile()
    if not profile:
        return None
    today = beijing_today().isoformat()
    safe_id = safe_id or secure_filename(str(payload.get("id") or ""))
    base_detail = payload.get("title") or safe_id or "剑雅阅读整套"
    detail = f"{base_detail} Passage {passage_number}" if passage_number else base_detail
    task = None
    if safe_id:
        # Only the student's own free practice is reused: a submission without a valid
        # assignment link never completes a teacher's task of the same paper (W4.3-5).
        task = (
            Task.query.filter(
                practice_access.own_practice(profile),
                Task.date == today,
                Task.reading_test_id == safe_id,
                Task.reading_passage_number == passage_number,
            )
            .order_by(Task.id.desc())
            .first()
        )
    if not task:
        task = Task(
            practice_student_id=profile.id,
            homework_role="self",
            student_name=profile.full_name,
            date=today,
            category="雅思-阅读-整套",
            detail=detail,
            status="progress",
            note="网页端自主阅读整套练习",
            created_by=_practice_task_creator_id(profile),
            planned_minutes=20 if passage_number else 60,
            reading_test_id=safe_id or None,
            reading_passage_number=passage_number,
            reading_access_token=secrets.token_urlsafe(16),
            grading_mode="reading_test",
        )
        db.session.add(task)
        db.session.flush()
    else:
        task.category = task.category or "雅思-阅读-整套"
        task.detail = task.detail or detail
        task.reading_test_id = task.reading_test_id or safe_id or None
        task.reading_passage_number = task.reading_passage_number or passage_number
        task.reading_access_token = task.reading_access_token or secrets.token_urlsafe(16)
        task.grading_mode = task.grading_mode or "reading_test"
        if not task.created_by:
            task.created_by = _practice_task_creator_id(profile)
    task.actual_seconds = max(int(task.actual_seconds or 0), int(duration_seconds or 0))
    return task


def _upsert_listening_self_task(
    payload: dict,
    safe_id: str,
    duration_seconds: int,
    section_number: int | None = None,
) -> Task | None:
    profile = practice_access.account_profile()
    if not profile:
        return None
    today = beijing_today().isoformat()
    base_detail = payload.get("title") or safe_id or "剑雅听力整套"
    detail = f"{base_detail} Section {section_number}" if section_number else base_detail
    # Only the student's own free practice is reused: a submission without a valid
    # assignment link never completes a teacher's task of the same paper (W4.3-5).
    candidates = (
        Task.query.filter(
            practice_access.own_practice(profile),
            Task.date == today,
            Task.listening_exercise_id == safe_id,
            Task.listening_resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST,
        )
        .order_by(Task.id.desc())
        .all()
    )
    task = next((row for row in candidates if _task_matches_section(row, section_number)), None)
    metadata = (
        {"listening_section_number": section_number}
        if section_number
        else None
    )
    if not task:
        task = Task(
            practice_student_id=profile.id,
            homework_role="self",
            student_name=profile.full_name,
            date=today,
            category="雅思-听力-整套",
            detail=detail,
            status="progress",
            note="网页端自主听力整套练习",
            created_by=_practice_task_creator_id(profile),
            planned_minutes=10 if section_number else 30,
            listening_resource_type=LISTENING_RESOURCE_CAMBRIDGE_TEST,
            listening_exercise_id=safe_id,
            listening_access_token=secrets.token_urlsafe(16),
            question_ids=json.dumps(metadata, ensure_ascii=False) if metadata else None,
        )
        db.session.add(task)
        db.session.flush()
    else:
        task.category = task.category or "雅思-听力-整套"
        task.detail = task.detail or detail
        task.listening_resource_type = LISTENING_RESOURCE_CAMBRIDGE_TEST
        task.listening_exercise_id = task.listening_exercise_id or safe_id
        task.listening_access_token = task.listening_access_token or secrets.token_urlsafe(16)
        if metadata and not task.question_ids:
            task.question_ids = json.dumps(metadata, ensure_ascii=False)
        if not task.created_by:
            task.created_by = _practice_task_creator_id(profile)
    task.actual_seconds = max(int(task.actual_seconds or 0), int(duration_seconds or 0))
    return task


def _upsert_listening_jijing_self_task(
    part: dict,
    safe_id: str,
    duration_seconds: int,
) -> Task | None:
    profile = practice_access.account_profile()
    if not profile:
        return None
    today = beijing_today().isoformat()
    detail_parts = [
        str(part.get("in_book") or "").strip(),
        str(part.get("test_name") or "").strip(),
        str(part.get("part_title") or "").strip(),
    ]
    detail = " ".join(item for item in detail_parts if item) or safe_id
    # Only the student's own record: an assignment is completed through its task link,
    # never by free practice of the same part on the same day.
    task = (
        Task.query.filter(
            practice_access.own_practice(profile),
            Task.date == today,
            Task.listening_resource_type == LISTENING_RESOURCE_JIJING,
            Task.listening_exercise_id == safe_id,
        )
        .order_by(Task.id.desc())
        .first()
    )
    if not task:
        task = Task(
            homework_role="self",
            student_name=profile.full_name,
            date=today,
            category="雅思-听力-机经",
            practice_student_id=profile.id,
            detail=detail,
            status="progress",
            note="网页端自主听力机经练习",
            created_by=_practice_task_creator_id(profile),
            planned_minutes=10,
            listening_resource_type=LISTENING_RESOURCE_JIJING,
            listening_exercise_id=safe_id,
            listening_access_token=secrets.token_urlsafe(16),
        )
        db.session.add(task)
        db.session.flush()
    else:
        task.category = task.category or "雅思-听力-机经"
        task.detail = task.detail or detail
        task.listening_resource_type = LISTENING_RESOURCE_JIJING
        task.listening_exercise_id = task.listening_exercise_id or safe_id
        task.listening_access_token = task.listening_access_token or secrets.token_urlsafe(16)
        if not task.created_by:
            task.created_by = _practice_task_creator_id(profile)
    task.actual_seconds = max(int(task.actual_seconds or 0), int(duration_seconds or 0))
    return task


def _listening_test_catalog() -> list[dict]:
    tests_by_book: dict[tuple, dict] = {}
    for path in sorted(_listening_test_root().glob("*.json")):
        info = parse_test_id(path.stem)
        if not info:
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        question_count = _listening_test_question_count(payload)
        bucket = tests_by_book.setdefault(
            (info["order"], info["book"]),
            {
                "series": info["series"],
                "book": info["book"],
                "label": info["label"],
                "tests": [],
            },
        )
        bucket["tests"].append({
            "id": path.stem,
            "series": info["series"],
            "book": info["book"],
            "test": info["test"],
            "label": info["label"],
            "title": payload.get("title") or info["title"],
            "section_count": len(payload.get("sections") or []),
            "question_count": question_count,
        })
    books = []
    for _key in sorted(tests_by_book):
        bucket = tests_by_book[_key]
        bucket["tests"].sort(key=lambda row: row["test"])
        books.append(bucket)
    return books


def _listening_series_sections(books: list[dict]) -> list[dict]:
    """把整卷目录按系列分组成 [{key, name, books:[...]}]，供模板分区渲染。

    books 已按 (order, book) 排好序，同系列必然相邻，顺序遍历即可保持
    剑桥雅思在前、9分达人在后。
    """
    sections: list[dict] = []
    for book in books:
        key = book.get("series") or "cambridge"
        if not sections or sections[-1]["key"] != key:
            sections.append({"key": key, "name": series_name(key), "books": []})
        sections[-1]["books"].append(book)
    return sections


def _reading_test_question_count(payload: dict) -> int:
    return sum(
        len(group.get("questions") or [])
        for passage in payload.get("passages") or []
        for group in passage.get("groups") or []
    )


def _load_reading_test_payload(test_id: str) -> tuple[dict | None, Path | None, str]:
    safe_id = secure_filename(test_id)
    if test_id.startswith("sprint_"):
        from services.mock_exam_paper_access import load_mock_paper

        loaded = load_mock_paper(app.root_path, "reading", test_id)
        if loaded is None:
            return None, None, safe_id
        return normalize_practice_tables(loaded[0]), loaded[1], safe_id
    if safe_id.startswith("ninefen_"):
        test_path = resolve_ninefen_document_path(app.root_path, "reading", test_id)
        if test_path is None:
            return None, None, safe_id
        payload = json.loads(test_path.read_text(encoding="utf-8"))
        return normalize_practice_tables(payload), test_path, safe_id
    for root in (_reading_test_root(), _reading_jijing_root()):
        test_path = root / f"{safe_id}.json"
        if not test_path.exists():
            continue
        try:
            payload = json.loads(test_path.read_text(encoding="utf-8"))
            return normalize_practice_tables(payload), test_path, safe_id
        except Exception:
            return None, test_path, safe_id
    return None, None, safe_id


def _reading_test_catalog() -> list[dict]:
    catalog_path = _reading_test_root() / "catalog.json"
    if catalog_path.exists():
        try:
            catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
            return catalog.get("books") or []
        except Exception:
            pass
    tests_by_book = defaultdict(list)
    for path in sorted(_reading_test_root().glob("ielts*_test*_reading.json")):
        match = re.match(r"^ielts(?P<book>\d+)_test(?P<test>\d+)_reading\.json$", path.name)
        if not match:
            continue
        book_no = int(match.group("book"))
        test_no = int(match.group("test"))
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        tests_by_book[book_no].append({
            "id": path.stem,
            "book": book_no,
            "test": test_no,
            "passage_count": len(payload.get("passages") or []),
            "question_count": _reading_test_question_count(payload),
        })
    return [
        {"book": book_no, "tests": sorted(tests, key=lambda row: row["test"])}
        for book_no, tests in sorted(tests_by_book.items())
    ]


def _reading_jijing_catalog() -> list[dict]:
    root = _reading_jijing_root()
    catalog_path = root / "catalog.json"
    if catalog_path.exists():
        try:
            catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
            return filter_offline_catalog_books(root, catalog.get("books") or [])
        except Exception:
            pass
    offline_ids = load_offline_test_ids(root)
    tests_by_book = defaultdict(list)
    for path in sorted(root.glob("reading_jijing_*_test_*.json")):
        if path.stem in offline_ids:
            continue
        match = re.match(r"^reading_jijing_(?P<book>\d+)_test_(?P<test>\d+)\.json$", path.name)
        if not match:
            continue
        book_no = int(match.group("book"))
        test_no = int(match.group("test"))
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        tests_by_book[book_no].append({
            "id": path.stem,
            "book": book_no,
            "test": test_no,
            "passage_count": len(payload.get("passages") or []),
            "question_count": _reading_test_question_count(payload),
        })
    return [
        {"book": book_no, "tests": sorted(tests, key=lambda row: row["test"])}
        for book_no, tests in sorted(tests_by_book.items())
    ]


def _load_writing_test_payload(test_id: str) -> tuple[dict | None, Path | None, str]:
    safe_id = secure_filename(test_id)
    test_path = _writing_test_root() / f"{safe_id}.json"
    if not test_path.exists():
        return None, None, safe_id
    try:
        payload = json.loads(test_path.read_text(encoding="utf-8"))
        return payload, test_path, safe_id
    except Exception:
        return None, test_path, safe_id


def _writing_test_catalog() -> list[dict]:
    catalog_path = _writing_test_root() / "catalog.json"
    if catalog_path.exists():
        try:
            catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
            return catalog.get("books") or []
        except Exception:
            pass
    tests_by_book = defaultdict(list)
    for path in sorted(_writing_test_root().glob("ielts*_test*_writing.json")):
        match = re.match(r"^ielts(?P<book>\d+)_test(?P<test>\d+)_writing\.json$", path.name)
        if not match:
            continue
        book_no = int(match.group("book"))
        test_no = int(match.group("test"))
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        tasks = payload.get("tasks") or []
        tests_by_book[book_no].append({
            "id": path.stem,
            "book": book_no,
            "test": test_no,
            "task_count": len(tasks),
            "has_image": any(task.get("image") for task in tasks),
        })
    return [
        {"book": book_no, "tests": sorted(tests, key=lambda row: row["test"])}
        for book_no, tests in sorted(tests_by_book.items())
    ]


def _load_listening_meta(exercise_id: str):
    safe_id = secure_filename(exercise_id)
    json_path = _listening_root() / f"{safe_id}.json"
    if not json_path.exists():
        return None, None, safe_id
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    return payload, json_path, safe_id


def _flatten_listening_segments(payload: dict) -> list[dict]:
    rows = []
    global_index = 0
    for part_idx, part in enumerate(payload.get("parts", [])):
        part_name = part.get("name") or f"Part {part_idx + 1}"
        for seg_idx, seg in enumerate(part.get("segments", [])):
            source_index = seg.get("source_index")
            segment_index = source_index if isinstance(source_index, int) else global_index
            rows.append(
                {
                    "global_index": segment_index,
                    "part_index": part_idx,
                    "part_name": part_name,
                    "sentence_index": seg_idx,
                    "segment_id": seg.get("id"),
                    "start": float(seg.get("start") or 0),
                    "end": float(seg.get("end") or 0),
                    "duration": round(float(seg.get("end") or 0) - float(seg.get("start") or 0), 1),
                    "text": seg.get("text") or "",
                    "translation": seg.get("translation") or "",
                }
            )
            global_index += 1
    return rows


def _strip_listening_speaker_label(text: str) -> str:
    return re.sub(
        r"^(?:[A-Z][A-Z\s.'&/-]{0,40}|[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})\s*:\s*",
        "",
        (text or "").strip(),
    )


def _listening_exercise_usage_map():
    tasks = Task.query.filter(Task.listening_exercise_id.isnot(None)).all()
    usage_map = {}
    for task in tasks:
        if _task_listening_resource_type(task) != LISTENING_RESOURCE_INTENSIVE:
            continue
        exercise_id = (task.listening_exercise_id or "").strip()
        if not exercise_id:
            continue
        entry = usage_map.setdefault(
            exercise_id,
            {
                "task_count": 0,
                "done_count": 0,
                "progress_count": 0,
                "students": set(),
                "accuracy_sum": 0.0,
                "accuracy_count": 0,
                "last_assigned": None,
            },
        )
        entry["task_count"] += 1
        entry["students"].add(task.student_name or "")
        if task.status == "done":
            entry["done_count"] += 1
        elif task.status == "progress":
            entry["progress_count"] += 1
        if task.accuracy is not None:
            entry["accuracy_sum"] += float(task.accuracy)
            entry["accuracy_count"] += 1
        if task.date:
            try:
                task_date = datetime.fromisoformat(task.date)
            except ValueError:
                task_date = None
            if task_date and (entry["last_assigned"] is None or task_date > entry["last_assigned"]):
                entry["last_assigned"] = task_date
    return usage_map


def _selected_listening_segment_indices(task):
    return _training_selected_segment_indices(task)


def _build_listening_task_payload(task, exercise_data: dict):
    selected = _selected_listening_segment_indices(task)
    selected_set = set(selected or [])
    filtered_parts = []
    retained_indices = []
    global_index = 0

    for part in exercise_data.get("parts", []):
        next_part = dict(part)
        next_segments = []
        for segment in part.get("segments", []):
            keep = not selected_set or global_index in selected_set
            if keep:
                next_segment = dict(segment)
                next_segment["source_index"] = global_index
                next_segments.append(next_segment)
                retained_indices.append(global_index)
            global_index += 1
        if next_segments:
            next_part["segments"] = next_segments
            filtered_parts.append(next_part)

    payload = dict(exercise_data)
    payload["parts"] = filtered_parts
    payload["selected_segment_indices"] = retained_indices if selected else []
    payload["selected_segment_count"] = len(retained_indices)
    task_training_policy(task, payload)
    return payload


def _listening_segment_count_for_task(task, exercise_data: dict) -> int:
    payload = _build_listening_task_payload(task, exercise_data)
    return sum(len(part.get("segments", [])) for part in payload.get("parts", []))


LISTENING_REPEAT_PASS_ACCURACY = 75.0
LISTENING_REPEAT_PASS_FLUENCY = 70.0
LISTENING_REPEAT_PASS_COMPLETION = 90.0


def _listening_repeat_overall_score(pron_accuracy: float, pron_fluency: float) -> float:
    return round((pron_accuracy * 0.6) + (pron_fluency * 0.4), 1)


def _listening_repeat_is_passed(pron_accuracy: float, pron_fluency: float, pron_completion: float) -> bool:
    return (
        pron_accuracy >= LISTENING_REPEAT_PASS_ACCURACY
        and pron_fluency >= LISTENING_REPEAT_PASS_FLUENCY
        and pron_completion >= LISTENING_REPEAT_PASS_COMPLETION
    )


def _listening_repeat_public_url(audio_url: str) -> str:
    audio_url = (audio_url or "").strip()
    if not audio_url:
        return ""
    if audio_url.startswith("http://") or audio_url.startswith("https://"):
        return audio_url
    base_url = request.host_url.rstrip("/")
    return f"{base_url}{audio_url if audio_url.startswith('/') else '/' + audio_url}"


def _listening_repeat_error_message(payload: dict) -> str:
    if not isinstance(payload, dict):
        return "跟读评测失败，请稍后重试"
    error = payload.get("error")
    code = payload.get("code")
    if error == "tencent_soe_disabled":
        return "跟读评测服务未启用，请联系老师"
    if error == "missing_tencent_soe_secret":
        return "跟读评测密钥未配置，请联系老师"
    if error == "missing_tencent_soe_app_id":
        return "跟读评测 AppID 未配置，请联系老师"
    if code == "AuthFailure.AccountUnavailable":
        return "腾讯口语评测服务未开通或账号欠费，请联系老师"
    if code in {4002, "4002"}:
        return "腾讯口语评测鉴权失败，请检查 AppID、SecretId 和 SecretKey"
    if code in {4003, "4003"}:
        return "腾讯口语评测 AppID 未开通新版服务，请在控制台开通"
    if code in {4004, "4004"}:
        return "腾讯口语评测资源包已耗尽，请续费或开通后付费"
    if code in {4005, "4005"}:
        return "腾讯云账号欠费，口语评测已暂停"
    if code in {4007, "4007"}:
        return "录音解码失败，请重新录音后提交"
    if code in {4102, "4102", 4103, "4103", 4104, "4104", 4110, "4110", 4114, "4114"}:
        return "跟读文本不符合评测要求，请联系老师检查原文"
    if code in {4105, "4105", 4108, "4108"}:
        return "录音里没有识别到有效人声，请重新录音"
    if error == "tencent_audio_download_failed":
        return "录音文件读取失败，请重新录音"
    if error == "tencent_audio_empty":
        return "录音文件为空，请重新录音"
    if error == "tencent_audio_too_large":
        return "录音文件过大，请缩短录音后重试"
    if error == "tencent_soe_timeout":
        return "跟读评测超时，请稍后重试"
    if error == "tencent_soe_api_error" and payload.get("message"):
        return f"跟读评测失败：{payload.get('message')}"
    return "跟读评测失败，请稍后重试"


def _serialize_listening_repeat_result(row: "ListeningRepeatResult") -> dict:
    words = []
    if row.words_json:
        try:
            words = json.loads(row.words_json)
        except Exception:
            words = []
    return {
        "segment_index": row.segment_index,
        "audio_url": row.audio_url,
        "overall_score": round(float(row.overall_score or 0.0), 1),
        "pron_accuracy": round(float(row.pron_accuracy or 0.0), 1),
        "pron_fluency": round(float(row.pron_fluency or 0.0), 1),
        "pron_completion": round(float(row.pron_completion or 0.0), 1),
        "suggested_score_100": round(float(row.suggested_score_100 or 0.0), 1),
        "is_passed": bool(row.is_passed),
        "attempt_count": int(row.attempt_count or 0),
        "words": words if isinstance(words, list) else [],
    }


def _listening_repeat_summary(rows: list["ListeningRepeatResult"], total_segments: int = 0) -> dict:
    attempted_count = len(rows)
    passed_count = sum(1 for row in rows if row.is_passed)
    avg_score = round(
        sum(float(row.overall_score or 0.0) for row in rows) / attempted_count,
        1,
    ) if attempted_count else 0.0
    completion_rate = round((attempted_count / total_segments) * 100, 1) if total_segments else 0.0
    pass_rate = round((passed_count / attempted_count) * 100, 1) if attempted_count else 0.0
    return {
        "attempted_count": attempted_count,
        "passed_count": passed_count,
        "avg_score": avg_score,
        "completion_rate": completion_rate,
        "pass_rate": pass_rate,
    }


def _listening_repeat_word_issues(words: list) -> list[dict]:
    issues = []
    if not isinstance(words, list):
        return issues
    for raw in words:
        if not isinstance(raw, dict):
            continue
        label = (
            raw.get("Word")
            or raw.get("Text")
            or raw.get("word")
            or raw.get("text")
            or ""
        )
        accuracy = raw.get("PronAccuracy")
        if accuracy is None:
            accuracy = raw.get("pronAccuracy")
        if accuracy is None:
            accuracy = raw.get("Accuracy")
        if accuracy is None:
            accuracy = raw.get("accuracy")
        try:
            accuracy_val = round(float(accuracy), 1)
        except (TypeError, ValueError):
            continue
        if accuracy_val >= LISTENING_REPEAT_PASS_ACCURACY:
            continue
        issues.append({
            "word": str(label).strip() or "未知词",
            "accuracy": accuracy_val,
        })
    issues.sort(key=lambda item: item["accuracy"])
    return issues[:5]



app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)
init_api(app)
app.register_blueprint(toefl_bp)
app.context_processor(inject_practice_navigation_defaults)
from services import practice_feedback, practice_materials, practice_versions, web_session

app.extensions["practice_loaders"] = {
    "reading": _load_reading_test_payload,
    "listening": _load_listening_test_payload,
    "audio": derive_listening_payload,
}
app.after_request(practice_feedback.receipt)

from api import study_desk

app.register_blueprint(study_desk.desk)
app.extensions["practice_catalog"] = {"reading": _reading_test_catalog, "listening": _listening_test_catalog}
app.before_request(practice_materials.protect)
app.after_request(practice_materials.private)
app.before_request(practice_access.check_page)


UPLOAD_ROOT = Path(app.config.get("UPLOAD_FOLDER", Path(app.root_path) / "uploads"))
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)


@app.after_request
def _add_cache_headers(response):
    """Prevent browser caching for admin HTML pages and PDFs."""
    if response.content_type and (
        "text/html" in response.content_type
        or "application/pdf" in response.content_type
    ):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    if request.path.startswith("/api/practice/") or request.endpoint in {
        "api_reading_test_submission", "api_listening_test_submission", "api_student_practices_today"
    }:
        response.headers["Cache-Control"] = "private, no-store"
    # 安卓微信的 MediaPlayer 只认首次 200 响应里的 Accept-Ranges 来判断能否 seek；
    # werkzeug 仅在 206 响应带该头，缺了它精听单句 seek 会退化成从头播放整段。
    if (
        response.status_code == 200
        and response.content_type
        and response.content_type.startswith("audio/")
        and "Accept-Ranges" not in response.headers
    ):
        response.headers["Accept-Ranges"] = "bytes"
    return response

ALLOWED_EVIDENCE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "pdf", "mp3", "mp4", "wav", "doc", "docx"}


def allowed_evidence(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EVIDENCE_EXTENSIONS


VALID_DICTATION_MODES = {"audio_to_en", "zh_to_en", "en_to_zh", "spelling_drill"}
VALID_DICTATION_ORDERS = {"sequence", "random"}


def resolve_task_dictation_mode(task, book_type: str | None = None) -> str:
    mode = (getattr(task, "dictation_mode", "") or "").strip().lower()
    if mode in VALID_DICTATION_MODES:
        return mode
    if (book_type or "").strip().lower() == "translation":
        return "zh_to_en"
    return "audio_to_en"


def resolve_task_dictation_order(task) -> str:
    order = (getattr(task, "dictation_order", "") or "").strip().lower()
    return order if order in VALID_DICTATION_ORDERS else "sequence"


def ensure_legacy_schema() -> None:
    """Ensure legacy Task table has columns expected by the assistant view."""

    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    practice_versions.upgrade(inspector, tables)

    if "task" in tables:
        columns = {col["name"] for col in inspector.get_columns("task")}
        legacy_task_columns = {
            "completion_rate": "FLOAT",
            "question_ids": "TEXT",
            "dictation_mode": "VARCHAR(20) DEFAULT 'audio_to_en'",
            "dictation_order": "VARCHAR(20) DEFAULT 'sequence'",
            "dictation_word_start": "INTEGER DEFAULT 1",
            "dictation_word_end": "INTEGER",
            "speaking_book_id": "INTEGER",
            "speaking_phrase_start": "INTEGER DEFAULT 1",
            "speaking_phrase_end": "INTEGER",
            "grading_mode": "VARCHAR(50) DEFAULT 'image'",
            "student_submitted": "BOOLEAN DEFAULT 0",
            "submitted_at": "DATETIME",
            "evidence_photos": "TEXT",
            "student_note": "TEXT",
            "feedback_text": "TEXT",
            "feedback_audio": "VARCHAR(200)",
            "feedback_image": "VARCHAR(200)",
            "plan_item_id": "INTEGER",
            "practice_student_id": "INTEGER",
            "listening_resource_type": "VARCHAR(32) DEFAULT 'intensive'",
            "listening_exercise_id": "VARCHAR(120)",
            "listening_access_token": "VARCHAR(64)",
            "listening_training_mode": "VARCHAR(24)",
            "reading_test_id": "VARCHAR(120)",
            "reading_passage_number": "INTEGER",
            "reading_access_token": "VARCHAR(64)",
            "assignment_idempotency_key": "VARCHAR(128)",
            "cancelled_at": "DATETIME",
        }
        for column_name, column_type in legacy_task_columns.items():
            if column_name in columns:
                continue
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text(f"ALTER TABLE task ADD COLUMN {column_name} {column_type}")
                    )
                columns.add(column_name)
            except Exception as exc:  # pragma: no cover - best-effort safeguard
                if "duplicate column" in str(exc).lower():
                    columns.add(column_name)
                    continue
                current_app.logger.warning(
                    "Failed to add %s to task table: %s", column_name, exc
                )
        if "completion_rate" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(text("ALTER TABLE task ADD COLUMN completion_rate FLOAT"))
            except Exception as exc:  # pragma: no cover - best-effort safeguard
                current_app.logger.warning(
                    "Failed to add completion_rate to task table: %s", exc
                )
        if "question_ids" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(text("ALTER TABLE task ADD COLUMN question_ids TEXT"))
            except Exception as exc:  # pragma: no cover - best-effort safeguard
                current_app.logger.warning(
                    "Failed to add question_ids to task table: %s", exc
                )
        if "dictation_mode" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text(
                            "ALTER TABLE task ADD COLUMN dictation_mode "
                            "VARCHAR(20) DEFAULT 'audio_to_en'"
                        )
                    )
            except Exception as exc:  # pragma: no cover - best-effort safeguard
                current_app.logger.warning(
                    "Failed to add dictation_mode to task table: %s", exc
                )
        try:
            existing_indexes = {idx["name"] for idx in inspector.get_indexes("task")}
            if (
                "ix_task_assignment_idempotency_key" not in existing_indexes
                and "assignment_idempotency_key" in columns
            ):
                with db.engine.begin() as conn:
                    conn.execute(
                        text(
                            "CREATE UNIQUE INDEX IF NOT EXISTS "
                            "ix_task_assignment_idempotency_key ON task (assignment_idempotency_key)"
                        )
                    )
        except Exception as exc:  # pragma: no cover
            current_app.logger.warning(
                "Failed to ensure index on task.assignment_idempotency_key: %s", exc
            )
        try:
            existing_indexes = {idx["name"] for idx in inspector.get_indexes("task")}
            if "ix_task_plan_item_id" not in existing_indexes and "plan_item_id" in columns:
                with db.engine.begin() as conn:
                    conn.execute(
                        text("CREATE INDEX IF NOT EXISTS ix_task_plan_item_id ON task (plan_item_id)")
                    )
        except Exception as exc:  # pragma: no cover
            current_app.logger.warning(
                "Failed to ensure index on task.plan_item_id: %s", exc
            )
        try:
            existing_indexes = {
                idx["name"] for idx in inspect(db.engine).get_indexes("task")
            }
            if "ix_task_cancelled_at" not in existing_indexes and "cancelled_at" in columns:
                with db.engine.begin() as conn:
                    conn.execute(
                        text(
                            "CREATE INDEX IF NOT EXISTS ix_task_cancelled_at "
                            "ON task (cancelled_at)"
                        )
                    )
        except Exception as exc:  # pragma: no cover
            current_app.logger.warning(
                "Failed to ensure index on task.cancelled_at: %s", exc
            )
    if "listening_segment_result" in tables:
        columns = {
            col["name"] for col in inspector.get_columns("listening_segment_result")
        }
        if "training_level" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text(
                            "ALTER TABLE listening_segment_result "
                            "ADD COLUMN training_level VARCHAR(16)"
                        )
                    )
            except Exception as exc:  # pragma: no cover - best-effort safeguard
                if "duplicate column" not in str(exc).lower():
                    current_app.logger.warning(
                        "Failed to add listening_segment_result.training_level: %s",
                        exc,
                    )
    if "dictation_word" in tables:
        columns = {col["name"] for col in inspector.get_columns("dictation_word")}
        if "accepted_answers" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text("ALTER TABLE dictation_word ADD COLUMN accepted_answers TEXT")
                    )
            except Exception as exc:  # pragma: no cover - best-effort safeguard
                if "duplicate column" not in str(exc).lower():
                    current_app.logger.warning(
                        "Failed to add accepted_answers to dictation_word: %s", exc
                    )
    if "student_answer" in tables:
        columns = {col["name"] for col in inspector.get_columns("student_answer")}
        if "is_uncertain" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text(
                            "ALTER TABLE student_answer "
                            "ADD COLUMN is_uncertain BOOLEAN NOT NULL DEFAULT 0"
                        )
                    )
            except Exception as exc:  # pragma: no cover - best-effort safeguard
                current_app.logger.warning(
                    "Failed to add is_uncertain to student_answer table: %s", exc
                )

    if "plan_item" in tables:
        columns = {col["name"] for col in inspector.get_columns("plan_item")}
        plan_item_resource_columns = {
            "resource_type": "VARCHAR(32)",
            "resource_id": "VARCHAR(120)",
            "access_token": "VARCHAR(64)",
            "resource_metadata": "TEXT",
        }
        for column_name, column_type in plan_item_resource_columns.items():
            if column_name in columns:
                continue
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text(f"ALTER TABLE plan_item ADD COLUMN {column_name} {column_type}")
                    )
                columns.add(column_name)
            except Exception as exc:  # pragma: no cover
                current_app.logger.warning(
                    "Failed to add %s to plan_item table: %s", column_name, exc
                )
        try:
            existing_indexes = {idx["name"] for idx in inspector.get_indexes("plan_item")}
            resource_indexes = {
                "ix_plan_item_resource_type": "resource_type",
                "ix_plan_item_resource_id": "resource_id",
                "ix_plan_item_access_token": "access_token",
            }
            for index_name, column_name in resource_indexes.items():
                if index_name not in existing_indexes and column_name in columns:
                    with db.engine.begin() as conn:
                        conn.execute(
                            text(
                                f"CREATE INDEX IF NOT EXISTS {index_name} "
                                f"ON plan_item ({column_name})"
                            )
                        )
        except Exception as exc:  # pragma: no cover
            current_app.logger.warning(
                "Failed to ensure plan_item resource indexes: %s", exc
            )
        if "student_reset_count" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text(
                            "ALTER TABLE plan_item "
                            "ADD COLUMN student_reset_count INTEGER NOT NULL DEFAULT 0"
                        )
                    )
            except Exception as exc:  # pragma: no cover - best-effort safeguard
                current_app.logger.warning(
                    "Failed to add student_reset_count to plan_item table: %s", exc
                )
        if "evidence_policy" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text(
                            "ALTER TABLE plan_item "
                            "ADD COLUMN evidence_policy VARCHAR(20) DEFAULT 'optional'"
                        )
                    )
            except Exception as exc:  # pragma: no cover - best-effort safeguard
                current_app.logger.warning(
                    "Failed to add evidence_policy to plan_item table: %s", exc
                )
    if "plan_evidence" in tables:
        columns = {col["name"] for col in inspector.get_columns("plan_evidence")}
        if "text_content" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text("ALTER TABLE plan_evidence ADD COLUMN text_content TEXT")
                    )
            except Exception as exc:  # pragma: no cover - best-effort safeguard
                current_app.logger.warning(
                    "Failed to add text_content to plan_evidence table: %s", exc
                )
    if "student_profile" in tables:
        columns = {col["name"] for col in inspector.get_columns("student_profile")}
        if "scheduler_student_id" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text("ALTER TABLE student_profile ADD COLUMN scheduler_student_id INTEGER")
                    )
            except Exception as exc:  # pragma: no cover
                current_app.logger.warning(
                    "Failed to add scheduler_student_id to student_profile table: %s", exc
                )
        try:
            existing_indexes = {idx["name"] for idx in inspector.get_indexes("student_profile")}
            if "ix_student_profile_scheduler_student_id" not in existing_indexes:
                with db.engine.begin() as conn:
                    conn.execute(
                        text(
                            "CREATE UNIQUE INDEX IF NOT EXISTS "
                            "ix_student_profile_scheduler_student_id "
                            "ON student_profile (scheduler_student_id)"
                        )
                    )
        except Exception as exc:  # pragma: no cover
            current_app.logger.warning(
                "Failed to ensure index on student_profile.scheduler_student_id: %s", exc
            )
    if "user" in tables:
        columns = {col["name"] for col in inspector.get_columns("user")}
        if "scheduler_teacher_id" not in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(
                        text("ALTER TABLE user ADD COLUMN scheduler_teacher_id INTEGER")
                    )
            except Exception as exc:  # pragma: no cover
                current_app.logger.warning(
                    "Failed to add scheduler_teacher_id to user table: %s", exc
                )
        try:
            existing_indexes = {idx["name"] for idx in inspector.get_indexes("user")}
            if "ix_user_scheduler_teacher_id" not in existing_indexes:
                with db.engine.begin() as conn:
                    conn.execute(
                        text(
                            "CREATE UNIQUE INDEX IF NOT EXISTS "
                            "ix_user_scheduler_teacher_id ON user (scheduler_teacher_id)"
                        )
                    )
        except Exception as exc:  # pragma: no cover
            current_app.logger.warning(
                "Failed to ensure index on user.scheduler_teacher_id: %s", exc
            )

    try:
        DictationAnswerAppeal.__table__.create(bind=db.engine, checkfirst=True)
    except Exception as exc:  # pragma: no cover
        current_app.logger.warning(
            "Failed to ensure dictation_answer_appeal table exists: %s", exc
        )
    try:
        StageReport.__table__.create(bind=db.engine, checkfirst=True)
    except Exception as exc:  # pragma: no cover
        current_app.logger.warning(
            "Failed to ensure stage_report table exists: %s", exc
        )
    try:
        ListeningRepeatResult.__table__.create(bind=db.engine, checkfirst=True)
    except Exception as exc:  # pragma: no cover
        current_app.logger.warning(
            "Failed to ensure listening_repeat_result table exists: %s", exc
        )
    try:
        ListeningTestSubmission.__table__.create(bind=db.engine, checkfirst=True)
    except Exception as exc:  # pragma: no cover
        current_app.logger.warning(
            "Failed to ensure listening_test_submission table exists: %s", exc
        )
    try:
        ReadingTestSubmission.__table__.create(bind=db.engine, checkfirst=True)
    except Exception as exc:  # pragma: no cover
        current_app.logger.warning(
            "Failed to ensure reading_test_submission table exists: %s", exc
        )
    try:
        PracticeSubmissionAttempt.__table__.create(bind=db.engine, checkfirst=True)
        ClassroomGrant.__table__.create(bind=db.engine, checkfirst=True)
        PracticeRound.__table__.create(bind=db.engine, checkfirst=True)
    except Exception as exc:  # pragma: no cover
        current_app.logger.warning(
            "Failed to ensure practice_submission_attempt table exists: %s", exc
        )
    try:
        ToeflTestSubmission.__table__.create(bind=db.engine, checkfirst=True)
        ToeflQuestionResponse.__table__.create(bind=db.engine, checkfirst=True)
        ToeflMockAttempt.__table__.create(bind=db.engine, checkfirst=True)
        ToeflMockResponse.__table__.create(bind=db.engine, checkfirst=True)
    except Exception as exc:  # pragma: no cover
        current_app.logger.warning(
            "Failed to ensure TOEFL submission/attempt tables exist: %s", exc
        )

    # Vocabulary review owns its incremental columns/tables in a service
    # module; keep this call here so existing production databases upgrade on
    # startup without a destructive migration.
    _ensure_dictation_review_schema(db.engine, current_app.logger)
    ensure_homework_schema(db.engine)
    practice_access.ensure_owner_index(db.engine, current_app.logger)
    practice_qr_login.ensure_schema(db.engine, current_app.logger)


with app.app_context():
    ensure_legacy_schema()

# Flask-Login 配置
login_manager = LoginManager(app)
login_manager.login_view = "login"

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# 首页路由
@app.route("/")
@login_required
def index():
    if current_user.role in (User.ROLE_TEACHER, User.ROLE_ASSISTANT, User.ROLE_ADMIN):
        return redirect(url_for("materials_list"))
    if current_user.role == User.ROLE_COURSE_PLANNER:
        return redirect(url_for("course_plan_list"))
    if current_user.role == User.ROLE_STUDENT:
        return redirect(url_for("student_today"))
    return render_template("index.html")

# 静态文件路由 - 提供上传文件访问
@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    """提供上传文件的访问"""
    from flask import send_from_directory
    return send_from_directory(UPLOAD_ROOT, filename)


ENTRANCE_WEB_ROOT = Path(app.root_path) / "entrance_web"


@app.route("/entrance/")
def entrance_web_index():
    """Serve the standalone entrance test frontend in local/dev environments."""
    return send_from_directory(ENTRANCE_WEB_ROOT, "index.html")


@app.route("/entrance/<path:filename>")
def entrance_web_file(filename):
    """Expose entrance_web static files without requiring an external web server."""
    return send_from_directory(ENTRANCE_WEB_ROOT, filename)

# 登录路由
@app.route("/login", methods=["GET", "POST"])
def login():
    desktop_home = getattr(request, "desktop_home", None)
    next_url = desktop_home or safe_local_target(request.values.get("next"), "")
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and user.is_active and user.check_password(password):
            web_session.start(user)
            return web_session.finish(redirect(next_url or url_for("index")))
        flash("用户名或密码不正确，或账号已被停用。")
    return render_template("login.html", next_url=next_url, desktop_home=desktop_home)


# 登出路由
@app.route("/logout")
def logout():
    web_session.end()
    return web_session.finish(redirect(url_for("login")))


# ---- 课堂模式门禁 ----
CLASSROOM_COOKIE_NAME = web_session.CLASSROOM_COOKIE_NAME


def _classroom_unlocked() -> bool:
    return practice_materials.room_active()


app.config["PRACTICE_CLASSROOM_CHECK"] = _classroom_unlocked
classroom_passcode.warn_if_weak(app)


@app.route("/classroom", methods=["GET", "POST"])
def classroom_gate():
    """课堂模式：老师输入口令后进入刷题库播放音频/讲例题。"""
    expected = (app.config.get("CLASSROOM_PASSCODE") or "").strip()
    next_url = safe_local_target(
        request.values.get("next"), url_for("practice_library")
    )

    if _classroom_unlocked():
        return redirect(next_url)
    if not expected:
        page = render_template(
            "classroom_gate.html", error=classroom_passcode.UNSET_MESSAGE, next_url=next_url
        )
        return page, 403 if request.method == "POST" else 200

    error = None
    if request.method == "POST":
        if classroom_passcode.locked():
            page = render_template(
                "classroom_gate.html", error=classroom_passcode.LOCKED_MESSAGE, next_url=next_url
            )
            return page, 429
        code = (request.form.get("passcode") or "").strip()
        if classroom_passcode.matches(code, expected):
            classroom_passcode.forget()
            web_session.end()
            practice_materials.open_room()
            return web_session.finish(redirect(next_url))
        classroom_passcode.record_failure()
        error = "口令不正确"
    return render_template("classroom_gate.html", error=error, next_url=next_url)


# ---- Admin 权限校验装饰器 ----
from functools import wraps
def admin_required(view_fn):
    @wraps(view_fn)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != User.ROLE_ADMIN:
            # 非管理员直接回首页
            return redirect(url_for("index"))
        return view_fn(*args, **kwargs)
    return wrapper


def role_required(*roles):
    """Require current user to have one of the roles (admins bypass)."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if current_user.role not in roles and current_user.role != User.ROLE_ADMIN:
                if request.accept_mimetypes.best == "application/json":
                    return jsonify({"ok": False, "error": "forbidden"}), 403
                flash("无权限执行该操作。")
                return redirect(url_for("index"))
            return fn(*args, **kwargs)

        return wrapper

    return decorator


SPECIAL_STAGE_REPORT_USERS = {"陈悦"}


def can_access_stage_report(user: User) -> bool:
    """Allow only admins and explicitly whitelisted user names."""

    if not user or not user.is_authenticated:
        return False
    if user.role == User.ROLE_ADMIN:
        return True
    names = {(user.username or "").strip(), (user.display_name or "").strip()}
    return any(name in SPECIAL_STAGE_REPORT_USERS for name in names if name)


def stage_report_access_required(view_fn):
    @wraps(view_fn)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        if not can_access_stage_report(current_user):
            if request.accept_mimetypes.best == "application/json":
                return jsonify({"ok": False, "error": "forbidden"}), 403
            flash("无权限访问阶段学习报告。")
            return redirect(url_for("index"))
        return view_fn(*args, **kwargs)

    return wrapper


def get_accessible_student_ids(user: User) -> set[int]:
    """Students a teacher/assistant/admin can manage."""

    if user.role == User.ROLE_ADMIN:
        return {
            sid
            for (sid,) in db.session.query(StudentProfile.id)
            .filter(StudentProfile.is_deleted.is_(False))
            .all()
        }
    if user.role in (User.ROLE_TEACHER, User.ROLE_ASSISTANT):
        return {
            link.student_id
            for link in user.student_links.filter(
                TeacherStudentLink.student.has(StudentProfile.is_deleted.is_(False))
            ).all()
        }
    if user.role == User.ROLE_STUDENT and user.student_profile:
        return {user.student_profile.id}
    return set()


def require_student_access(student_id: int):
    if student_id not in get_accessible_student_ids(current_user):
        raise PermissionError("forbidden_student")


def can_review_student_submission(user: User, student_id: int) -> bool:
    """Assistants review the shared queue; teachers remain student-scoped."""
    if user.role in (User.ROLE_ADMIN, User.ROLE_ASSISTANT):
        return True
    return student_id in get_accessible_student_ids(user)


def ensure_guardian_token(student: StudentProfile) -> str:
    """Ensure student has a guardian view token; create if missing."""

    if not student.guardian_view_token:
        student.guardian_view_token = secrets.token_urlsafe(16)
        db.session.commit()
    return student.guardian_view_token


def _slugify_name(full_name: str) -> str:
    base = "".join(lazy_pinyin(full_name, errors="ignore"))
    base = re.sub(r"[^a-z0-9]", "", base.lower())
    return base or "student"


class AccountCreationError(Exception):
    """Raised when automatic account provisioning fails."""

    def __init__(self, message: str, code: str = "error"):
        super().__init__(message)
        self.code = code


def create_student_parent_accounts(full_name: str) -> dict[str, str]:
    """Create paired student + parent accounts and return their credentials."""

    clean_name = (full_name or "").strip()
    if not clean_name:
        raise AccountCreationError("请填写学生姓名。", code="missing_full_name")

    student_username = clean_name
    parent_username = f"{clean_name}家长"

    conflict = (
        db.session.query(User.username)
        .filter(User.username.in_([student_username, parent_username]))
        .first()
    )
    if conflict:
        raise AccountCreationError("已存在同名账号，请检查后再试。", code="duplicate_username")

    slug = _slugify_name(clean_name)
    student_password = f"{slug}123"
    parent_password = f"{slug}123prt"

    try:
        student_user = User(
            username=student_username,
            role=User.ROLE_STUDENT,
            display_name=clean_name,
        )
        student_user.set_password(student_password)
        db.session.add(student_user)

        parent_user = User(
            username=parent_username,
            role=User.ROLE_PARENT,
            display_name=f"{clean_name}家长",
        )
        parent_user.set_password(parent_password)
        db.session.add(parent_user)
        db.session.flush()

        profile_kwargs = {
            "user_id": student_user.id,
            "full_name": clean_name,
            "guardian_view_token": secrets.token_urlsafe(16),
        }
        if hasattr(StudentProfile, "primary_parent_id"):
            profile_kwargs["primary_parent_id"] = parent_user.id
        elif hasattr(StudentProfile, "primary_parent"):
            profile_kwargs["primary_parent"] = parent_user
        profile = StudentProfile(**profile_kwargs)
        db.session.add(profile)

        # Create ParentStudentLink for Miniprogram support.
        link = ParentStudentLink(
            parent_id=parent_user.id,
            student_name=clean_name,
            relation="家长",
            is_active=True,
        )
        db.session.add(link)
        db.session.commit()
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        current_app.logger.exception(
            "Automatic account creation failed for %s", clean_name
        )
        raise AccountCreationError(f"创建账号失败：{exc}", code="db_error") from exc

    return {
        "student_username": student_username,
        "student_password": student_password,
        "parent_username": parent_username,
        "parent_password": parent_password,
    }

# ---- 用户管理页：创建/停用/删除 ----
@app.route("/users", methods=["GET", "POST"])
@login_required
@admin_required
def users_page():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "create":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            role = request.form.get("role", User.ROLE_ASSISTANT)
            allowed_roles = {
                User.ROLE_ADMIN,
                User.ROLE_TEACHER,
                User.ROLE_ASSISTANT,
                User.ROLE_STUDENT,
                User.ROLE_PARENT,
                User.ROLE_COURSE_PLANNER,
            }
            if role not in allowed_roles:
                role = User.ROLE_ASSISTANT
            if username and password:
                # 检查用户名是否已存在
                exists = User.query.filter_by(username=username).first()
                if exists:
                    flash("该用户名已存在")
                else:
                    u = User(username=username, role=role, display_name=username)
                    u.set_password(password)
                    db.session.add(u)
                    db.session.flush()
                    if role == User.ROLE_STUDENT:
                        profile = StudentProfile(
                            user_id=u.id,
                            full_name=username,
                            guardian_view_token=secrets.token_urlsafe(16),
                        )
                        db.session.add(profile)
                    db.session.commit()
                    flash("创建成功")
        elif action == "create_student":
            # 仅创建学生档案，不创建User账号（学生将通过微信小程序绑定）
            full_name = request.form.get("full_name", "").strip()
            if not full_name:
                flash("请输入学生姓名")
            else:
                # 检查是否已存在同名学生
                existing = StudentProfile.query.filter_by(full_name=full_name, is_deleted=False).first()
                if existing:
                    flash(f"学生'{full_name}'已存在")
                else:
                    profile = StudentProfile(
                        full_name=full_name,
                        guardian_view_token=secrets.token_urlsafe(16),
                    )
                    db.session.add(profile)
                    db.session.commit()
                    flash(f"学生档案'{full_name}'创建成功，学生可通过微信小程序绑定")
        elif action == "toggle":
            uid = int(request.form.get("user_id"))
            u = User.query.get(uid)
            if u and u.id != current_user.id:  # 不允许自己停用自己
                u.is_active = not u.is_active
                db.session.commit()
                flash("状态已切换")
        elif action == "delete":
            uid = int(request.form.get("user_id"))
            u = User.query.get(uid)
            if u and u.id != current_user.id:
                db.session.delete(u)
                db.session.commit()
                flash("用户已删除")
        elif action == "delete_student":
            # 删除学生档案
            student_id = int(request.form.get("student_id"))
            student = StudentProfile.query.get(student_id)
            if student:
                student.is_deleted = True
                db.session.commit()
                flash(f"学生档案'{student.full_name}'已删除")

    users = User.query.order_by(User.id.asc()).all()
    students = StudentProfile.query.filter_by(is_deleted=False).order_by(StudentProfile.id.asc()).all()
    return render_template("users.html", users=users, students=students)

 # ---- AJAX: 启用/停用 切换（无刷新）----
@app.post("/api/users/<int:uid>/toggle")
@login_required
@admin_required
def api_toggle_user(uid):
    u = User.query.get_or_404(uid)
    if u.id == current_user.id:
        return jsonify({"ok": False, "error": "cannot_toggle_self"}), 400
    u.is_active = not u.is_active
    db.session.commit()
    return jsonify({"ok": True, "user": {"id": u.id, "is_active": u.is_active}})


# ---- AJAX: 删除用户（无刷新）----
@app.post("/api/users/<int:uid>/delete")
@login_required
@admin_required
def api_delete_user(uid):
    u = User.query.get_or_404(uid)
    if u.id == current_user.id:
        return jsonify({"ok": False, "error": "cannot_delete_self"}), 400
    db.session.delete(u)
    db.session.commit()
    return jsonify({"ok": True})

# ---- AJAX: 修改密码（无刷新）----
@app.post("/api/users/<int:uid>/password")
@login_required
@admin_required
def api_change_password(uid):
    u = User.query.get_or_404(uid)
    data = request.get_json(silent=True) or {}
    new_password = (data.get("new_password") or "").strip()
    if not new_password:
        return jsonify({"ok": False, "error": "empty_password"}), 400
    if len(new_password) < 6:
        return jsonify({"ok": False, "error": "too_short"}), 400
    u.set_password(new_password)
    db.session.commit()
    return jsonify({"ok": True})

# ---- AJAX: 设置/清除教师排课ID ----
@app.post("/api/users/<int:uid>/scheduler_teacher")
@login_required
@admin_required
def api_set_scheduler_teacher(uid):
    u = User.query.get_or_404(uid)
    data = request.get_json(silent=True) or {}
    value = data.get("scheduler_teacher_id")
    # 仅老师账号可设置
    if u.role != User.ROLE_TEACHER:
        return jsonify({"ok": False, "error": "not_teacher"}), 400
    if value in (None, "", "null"):
        u.scheduler_teacher_id = None
        db.session.commit()
        return jsonify({"ok": True, "scheduler_teacher_id": None})
    try:
        value_int = int(value)
    except Exception:
        return jsonify({"ok": False, "error": "invalid_id"}), 400
    # 防占用
    exists = User.query.filter(
        User.scheduler_teacher_id == value_int,
        User.id != u.id
    ).first()
    if exists:
        return jsonify({"ok": False, "error": "id_taken"}), 409
    u.scheduler_teacher_id = value_int
    db.session.commit()
    return jsonify({"ok": True, "scheduler_teacher_id": value_int})

@app.post("/api/users/auto-student")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_ASSISTANT)
def api_auto_create_student():
    data = request.get_json(silent=True) or {}
    try:
        creds = create_student_parent_accounts(data.get("full_name"))
    except AccountCreationError as exc:
        status = 400 if exc.code in {"missing_full_name", "duplicate_username"} else 500
        return jsonify({"ok": False, "error": exc.code, "message": str(exc)}), status
    return jsonify({"ok": True, "data": creds})


@app.route("/teacher/plans", methods=["GET", "POST"])
@login_required
def teacher_plans():
    """
    DEPRECATED: Redirects to /tasks page.
    Material bank selection has been integrated into the main tasks page.
    """
    if current_user.role not in [User.ROLE_TEACHER, User.ROLE_ASSISTANT, User.ROLE_ADMIN]:
        flash("权限不足", "error")
        return redirect(url_for("index"))
    
    flash("任务管理已迁移到新页面", "info")
    return redirect(url_for("tasks_page"))


# ---- Student dashboard & APIs ----


@app.route("/student/today", methods=["GET"])
@login_required
@role_required(User.ROLE_STUDENT)
def student_today():
    profile = practice_access.account_profile()
    if not profile or profile.is_deleted:
        flash("未找到对应的学生信息，请联系老师。")
        return redirect(url_for("logout"))

    today = beijing_today()
    plan = (
        StudyPlan.query.filter_by(
            student_id=profile.id, plan_date=today, is_deleted=False
        )
        .options(
            joinedload(StudyPlan.items)
            .joinedload(PlanItem.evidences),
            joinedload(StudyPlan.items).joinedload(PlanItem.sessions),
        )
        .first()
    )

    recent_plans = (
        StudyPlan.query.filter(
            StudyPlan.student_id == profile.id,
            StudyPlan.plan_date < today,
            StudyPlan.is_deleted.is_(False),
        )
        .order_by(StudyPlan.plan_date.desc())
        .limit(3)
        .all()
    )

    # 精听任务 (legacy Task with listening_exercise_id)
    listening_tasks = Task.query.filter(
        practice_access.owner_filter(profile),
        Task.date == today.isoformat(),
        Task.listening_exercise_id.isnot(None),
    ).all()
    question_type_tasks = Task.query.filter(
        Task.student_name == profile.full_name,
        Task.date == today.isoformat(),
        Task.grading_mode == "question_type_practice",
    ).order_by(Task.id.asc()).all()
    writing_tasks = Task.query.filter(
        Task.student_name == profile.full_name,
        Task.date == today.isoformat(),
        Task.grading_mode == WRITING_TASK_TYPE,
    ).order_by(Task.id.asc()).all()
    from services.question_type_assignments import assignment_url

    for task in question_type_tasks:
        task.question_type_url = assignment_url(task)
        task.student_status_label = task_date_access(task).workflow_label
    for task in writing_tasks:
        snapshot = writing_snapshot_from_task(task) or {}
        task.writing_url = writing_assignment_url(task)
        task.writing_label = snapshot.get("label") or "IELTS 写作"
        task.writing_resource_type = snapshot.get("writing_resource_type")
        task.student_status_label = task_date_access(task).workflow_label
    tokens_updated = False
    for task in listening_tasks:
        task.student_status_label = task_date_access(task).workflow_label
        if not task.listening_access_token:
            task.listening_access_token = secrets.token_urlsafe(16)
            tokens_updated = True
        task.listening_resource_type = _task_listening_resource_type(task)
        task.listening_url = _task_listening_url(task, absolute=False)
        if task.listening_resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST:
            test_path = _listening_test_root() / f"{secure_filename(task.listening_exercise_id or '')}.json"
            payload = json.loads(test_path.read_text(encoding="utf-8")) if test_path.exists() else {}
            task.listening_segment_count = _listening_test_question_count(payload) if payload else 0
        else:
            payload, _, _ = _load_listening_meta(task.listening_exercise_id or "")
            task.listening_segment_count = _listening_segment_count_for_task(task, payload) if payload else 0
    if tokens_updated:
        db.session.commit()

    return render_template(
        "student_today.html",
        assignment_note=assignment_note,
        earlier_items=earlier_manual_homework(profile),
        profile=profile,
        today=today,
        plan=plan,
        recent_plans=recent_plans,
        listening_tasks=listening_tasks,
        question_type_tasks=question_type_tasks,
        writing_tasks=writing_tasks,
    )


def _load_plan_item_for_student(item_id: int) -> PlanItem:
    item = (
        PlanItem.query.options(
            joinedload(PlanItem.plan),
            joinedload(PlanItem.sessions),
            joinedload(PlanItem.evidences),
        )
        .filter(PlanItem.id == item_id, PlanItem.is_deleted.is_(False))
        .first_or_404()
    )
    if not practice_access.owns_item(item, practice_access.account_profile()):
        raise PermissionError("forbidden_student_item")
    return item


def _plan_item_payload(item: PlanItem) -> dict:
    sessions = [sess for sess in item.sessions if not sess.is_deleted]
    evidences = [ev for ev in item.evidences if not ev.is_deleted]
    total_sessions = sum(sess.duration_seconds for sess in sessions)
    payload = {
        "id": item.id,
        "plan_id": item.plan_id,
        "task_name": item.task_name,
        "custom_title": item.custom_title,
        "instructions": item.instructions,
        "planned_minutes": item.planned_minutes,
        "actual_seconds": item.actual_seconds,
        "manual_minutes": item.manual_minutes,
        "student_status": item.student_status,
        "review_status": item.review_status,
        "review_comment": item.review_comment,
        "student_comment": item.student_comment,
        "submitted_at": item.submitted_at.isoformat() if item.submitted_at else None,
        "student_reset_count": item.student_reset_count,
        "evidence_policy": item.evidence_policy,
        "sessions": [
            {
                "id": sess.id,
                "started_at": sess.started_at.isoformat(),
                "ended_at": sess.ended_at.isoformat() if sess.ended_at else None,
                "duration_seconds": sess.duration_seconds,
            }
            for sess in sessions
        ],
        "evidence": [
            {
                "id": ev.id,
                "file_type": ev.file_type,
                "note": ev.note,
                "original_filename": ev.original_filename,
                "text_content": ev.text_content,
                "uploaded_at": ev.created_at.isoformat() if hasattr(ev, "created_at") else None,
            }
            for ev in evidences
        ],
        "total_session_seconds": total_sessions,
    }
    return add_task_date_access(payload, item)


@app.post("/api/student/plan-items/<int:item_id>/timer/start")
@login_required
@role_required(User.ROLE_STUDENT)
def api_student_timer_start(item_id):
    try:
        item = _load_plan_item_for_student(item_id)
    except PermissionError:
        return jsonify({"ok": False, "error": "forbidden"}), 403
    if blocked := reading_study_change_guard(item):
        return blocked
    try:
        assert_task_write_allowed(item)
    except TaskDateGateError as error:
        return jsonify(gate_error_payload(error)), error.status_code

    now = datetime.utcnow()
    session = PlanItemSession(
        plan_item=item,
        started_at=now,
        created_by=current_user.id,
        source="timer",
    )
    db.session.add(session)
    if item.student_status == PlanItem.STUDENT_PENDING:
        item.student_status = PlanItem.STUDENT_IN_PROGRESS
    db.session.commit()
    return jsonify({"ok": True, "session_id": session.id, "started_at": now.isoformat()})


@app.post("/api/student/plan-items/<int:item_id>/timer/<int:session_id>/stop")
@login_required
@role_required(User.ROLE_STUDENT)
def api_student_timer_stop(item_id, session_id):
    try:
        item = _load_plan_item_for_student(item_id)
    except PermissionError:
        return jsonify({"ok": False, "error": "forbidden"}), 403
    session = (
        PlanItemSession.query.filter_by(
            id=session_id,
            plan_item_id=item.id,
            created_by=current_user.id,
            is_deleted=False,
        ).first()
    )
    if not session:
        return jsonify({"ok": False, "error": "session_not_found"}), 404

    if session.ended_at:
        return jsonify({"ok": True, "actual_seconds": item.actual_seconds})

    now = datetime.utcnow()
    try:
        assert_task_write_allowed(item, now)
    except TaskDateGateError as error:
        if not close_expired_task_session(session, item, now):
            return jsonify(gate_error_payload(error)), error.status_code
    else:
        session.close(now)
    item.actual_seconds = (item.actual_seconds or 0) + session.duration_seconds
    db.session.commit()
    return jsonify({"ok": True, "actual_seconds": item.actual_seconds, "session_seconds": session.duration_seconds})


@app.post("/api/student/plan-items/<int:item_id>/submit")
@login_required
@role_required(User.ROLE_STUDENT)
def api_student_submit(item_id):
    try:
        item = _load_plan_item_for_student(item_id)
    except PermissionError:
        return jsonify({"ok": False, "error": "forbidden"}), 403
    if blocked := reading_study_change_guard(item):
        return blocked
    try:
        assert_task_write_allowed(item)
    except TaskDateGateError as error:
        return jsonify(gate_error_payload(error)), error.status_code

    data = request.get_json(silent=True) or {}
    manual_minutes = max(0, int(data.get("manual_minutes") or 0))
    comment = (data.get("comment") or "").strip()

    if manual_minutes:
        item.manual_minutes = manual_minutes
        manual_seconds = manual_minutes * 60
        if manual_seconds > item.actual_seconds:
            item.actual_seconds = manual_seconds
    if comment:
        item.student_comment = comment
    item.student_status = PlanItem.STUDENT_SUBMITTED
    item.submitted_at = datetime.utcnow()

    db.session.commit()
    return jsonify({"ok": True, "item": _plan_item_payload(item)})


@app.post("/api/student/plan-items/<int:item_id>/reset-status")
@login_required
@role_required(User.ROLE_STUDENT)
def api_student_reset_status(item_id):
    """Allow student to revert a submission before老师审核."""
    try:
        item = _load_plan_item_for_student(item_id)
    except PermissionError:
        return jsonify({"ok": False, "error": "forbidden"}), 403
    if blocked := reading_study_change_guard(item):
        return blocked
    try:
        assert_task_write_allowed(item)
    except TaskDateGateError as error:
        return jsonify(gate_error_payload(error)), error.status_code
    if item.review_status != PlanItem.REVIEW_PENDING:
        return jsonify({"ok": False, "error": "already_reviewed"}), 400
    item.student_status = PlanItem.STUDENT_PENDING
    item.submitted_at = None
    item.student_comment = None
    db.session.commit()
    return jsonify({"ok": True, "item": _plan_item_payload(item)})


@app.post("/api/student/plan-items/<int:item_id>/evidence")
@login_required
@role_required(User.ROLE_STUDENT)
def api_student_upload_evidence(item_id):
    try:
        item = _load_plan_item_for_student(item_id)
    except PermissionError:
        return jsonify({"ok": False, "error": "forbidden"}), 403
    if blocked := reading_study_change_guard(item):
        return blocked
    try:
        assert_task_write_allowed(item)
    except TaskDateGateError as error:
        return jsonify(gate_error_payload(error)), error.status_code

    if "file" not in request.files:
        return jsonify({"ok": False, "error": "missing_file"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"ok": False, "error": "empty_filename"}), 400
    if not allowed_evidence(file.filename):
        return jsonify({"ok": False, "error": "invalid_extension"}), 400

    filename = secure_filename(file.filename)
    student_dir = UPLOAD_ROOT / f"student_{item.plan.student_id}"
    student_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    stored_name = f"{item.id}_{timestamp}_{filename}"
    save_path = student_dir / stored_name
    file.save(save_path)

    evidence = PlanEvidence(
        plan_item=item,
        uploader_id=current_user.id,
        file_type=filename.rsplit(".", 1)[1].lower(),
        storage_path=str(save_path),
        original_filename=filename,
        file_size=save_path.stat().st_size,
    )
    db.session.add(evidence)
    db.session.commit()

    return jsonify(
        {
            "ok": True,
            "evidence": {
                "id": evidence.id,
                "file_type": evidence.file_type,
                "original_filename": evidence.original_filename,
                "note": evidence.note,
            },
        }
    )


def _build_parent_report(
    student: StudentProfile, start_date: date, end_date: date, *, staff_view: bool = False
):
    """The weekly report. It is for reading: it holds no answering entry and no student
    credential (W4.3-1). In a staff member's copy, tasks they may review get a read-only
    entry; the guardian's copy has none."""
    def _collect_stats(range_start: date, range_end: date):
        items = (
            PlanItem.query.join(StudyPlan)
            .filter(
                StudyPlan.student_id == student.id,
                StudyPlan.plan_date >= range_start,
                StudyPlan.plan_date <= range_end,
                StudyPlan.is_deleted.is_(False),
                PlanItem.is_deleted.is_(False),
            )
            .options(joinedload(PlanItem.plan))
            .order_by(StudyPlan.plan_date.asc(), PlanItem.order_index.asc())
            .all()
        )
        legacy_tasks = (
            Task.query.filter(
                Task.student_name == student.full_name,
                Task.date >= range_start.isoformat(),
                Task.date <= range_end.isoformat(),
            )
            .order_by(Task.date.asc(), Task.id.asc())
            .all()
        )

        filtered_items = [
            item
            for item in items
            if item.review_status
            in (
                PlanItem.REVIEW_APPROVED,
                PlanItem.REVIEW_PARTIAL,
                PlanItem.REVIEW_REJECTED,
            )
        ]
        completed_legacy = [task for task in legacy_tasks if (task.status or "").lower() == "done"]
        total_items = len(items) + len(legacy_tasks)
        reviewed_items = len(filtered_items) + len(completed_legacy)

        planned_total = sum(item.planned_minutes for item in items) + sum(
            int(task.planned_minutes or 0) for task in legacy_tasks
        )
        actual_total = sum((item.actual_seconds or 0) for item in items) + sum(
            int(task.actual_seconds or 0) for task in legacy_tasks
        )
        manual_total = sum((item.manual_minutes or 0) * 60 for item in items)

        module_breakdown = defaultdict(lambda: {"planned": 0, "actual": 0})
        daily = defaultdict(list)
        for item in items:
            module_breakdown[item.module]["planned"] += item.planned_minutes
            module_breakdown[item.module]["actual"] += int(
                (item.actual_seconds or 0) / 60
            )
            daily[item.plan.plan_date].append(item)
        legacy_daily = defaultdict(list)
        for task in legacy_tasks:
            module = (task.category or "").strip() or "旧版任务"
            module_breakdown[module]["planned"] += int(task.planned_minutes or 0)
            module_breakdown[module]["actual"] += int((task.actual_seconds or 0) / 60)
            try:
                task_day = datetime.strptime(task.date or "", "%Y-%m-%d").date()
            except ValueError:
                task_day = range_start
            status = (task.status or "pending").lower()
            if status == "done":
                status_label = "已完成"
            elif status == "submitted" or task.student_submitted:
                status_label = "已提交"
            elif status == "progress" or int(task.actual_seconds or 0) > 0:
                status_label = "进行中"
            else:
                status_label = "未开始"
            submission = task.listening_test_submission
            reading_submission = task.reading_test_submission
            legacy_daily[task_day].append(
                {
                    "id": task.id,
                    "date": task.date,
                    "category": task.category or "未分类",
                    "detail": task.detail or "",
                    "status": status,
                    "status_label": status_label,
                    "planned_minutes": int(task.planned_minutes or 0),
                    "actual_minutes": round(int(task.actual_seconds or 0) / 60.0, 1),
                    "accuracy": round(float(task.accuracy), 1) if task.accuracy is not None else None,
                    "completion_rate": round(float(task.completion_rate), 1) if task.completion_rate is not None else None,
                    "student_note": task.student_note or "",
                    "review_url": staff_task_preview.review_url(task) if staff_view else None,
                    "listening_test": _serialize_listening_test_submission(submission),
                    "reading_test": _serialize_reading_test_submission(reading_submission),
                }
            )

        completion_rate = (
            round(reviewed_items * 100.0 / total_items, 1) if total_items else 0.0
        )

        return {
            "items": items,
            "daily": daily,
            "legacy_daily": legacy_daily,
            "legacy_tasks": legacy_tasks,
            "planned_total": planned_total,
            "actual_total": actual_total,
            "manual_total": manual_total,
            "module_breakdown": module_breakdown,
            "completion_rate": completion_rate,
            "reviewed_items": reviewed_items,
            "total_items": total_items,
        }

    # Current week stats
    cur = _collect_stats(start_date, end_date)

    # Previous period for comparison
    prev_end = start_date - timedelta(days=1)
    prev_start = prev_end - timedelta(days=6)
    prev = _collect_stats(prev_start, prev_end)

    score_records = (
        ScoreRecord.query.filter(
            ScoreRecord.student_id == student.id,
            ScoreRecord.is_deleted.is_(False),
        )
        .order_by(ScoreRecord.taken_on.desc())
        .limit(5)
        .all()
    )

    def delta(cur_val: float, prev_val: float) -> float:
        return round(cur_val - prev_val, 1)

    module_sorted = sorted(
        cur["module_breakdown"].items(),
        key=lambda kv: kv[1]["actual"],
        reverse=True,
    )

    # Highlights / risks heuristic
    highlights = []
    risks = []
    if cur["completion_rate"] >= 85:
        highlights.append("完成率优秀，继续保持当前节奏。")
    elif cur["completion_rate"] >= 70:
        highlights.append("完成率较稳定，可适度提升难度或任务量。")
    else:
        risks.append("完成率偏低，需督促按时提交。")

    if module_sorted:
        top_mod, top_data = module_sorted[0]
        highlights.append(f"{top_mod}投入最多（实际 {top_data['actual']} 分）")

    if cur["actual_total"] < cur["planned_total"] * 0.6:
        risks.append("实际用时明显低于计划，建议查原因或调整计划。")

    # Sample evidences (up to 3)
    sample_evidences = []
    for item in cur["items"]:
        evs = [
            ev
            for ev in getattr(item, "evidences", []) or []
            if not getattr(ev, "is_deleted", False)
        ]
        if not evs:
            continue
        for ev in evs:
            sample_evidences.append(
                {
                    "task": item.task_name,
                    "module": item.module,
                    "url": ev.storage_path,
                    "type": ev.file_type or "file",
                }
            )
            if len(sample_evidences) >= 3:
                break
        if len(sample_evidences) >= 3:
            break

    # Classification summary
    classification = [
        {"module": mod, "planned": data["planned"], "actual": data["actual"]}
        for mod, data in module_sorted
    ]

    return {
        "student": student,
        "start_date": start_date,
        "end_date": end_date,
        "items": cur["items"],
        "daily_items": dict(sorted(cur["daily"].items())),
        "legacy_daily_tasks": dict(sorted(cur["legacy_daily"].items())),
        "legacy_tasks": cur["legacy_tasks"],
        "planned_minutes_total": cur["planned_total"],
        "actual_minutes_total": round(cur["actual_total"] / 60),
        "manual_minutes_total": round(cur["manual_total"] / 60),
        "completion_rate": cur["completion_rate"],
        "module_breakdown": dict(cur["module_breakdown"]),
        "reviewed_items": cur["reviewed_items"],
        "total_items": cur["total_items"],
        "comparison": {
            "completion_delta": delta(cur["completion_rate"], prev["completion_rate"]),
            "actual_delta": delta(
                round(cur["actual_total"] / 60, 1),
                round(prev["actual_total"] / 60, 1),
            ),
            "planned_delta": delta(
                round(cur["planned_total"], 1), round(prev["planned_total"], 1)
            ),
        },
        "highlights": highlights,
        "risks": risks,
        "sample_evidences": sample_evidences,
        "classification": classification,
        "score_records": score_records,
    }


@app.route("/parent/report/<token>", methods=["GET"])
def parent_report_view(token):
    student = (
        StudentProfile.query.filter_by(
            guardian_view_token=token, is_deleted=False
        ).first_or_404()
    )
    end_date = date.today()
    start_date = end_date - timedelta(days=6)
    context = _build_parent_report(student, start_date, end_date)
    context.update({"readonly": True, "token": token})
    return render_template("parent_report.html", **context)


@app.route("/teacher/report/<int:student_id>", methods=["GET"])
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def teacher_parent_report(student_id):
    try:
        require_student_access(student_id)
    except PermissionError:
        flash("无权查看该学生的报告。")
        return redirect(url_for("teacher_plans"))
    student = StudentProfile.query.get_or_404(student_id)
    end_date = date.today()
    start_date = end_date - timedelta(days=6)
    context = _build_parent_report(student, start_date, end_date, staff_view=True)
    context.update(
        {
            "readonly": False,
            "token": student.guardian_view_token,
        }
    )
    return render_template("parent_report.html", **context)


# ---- Teacher APIs & Tools ----


@app.get("/api/catalog/tasks")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def api_catalog_tasks():
    tasks = (
        TaskCatalog.query.filter(
            TaskCatalog.is_active.is_(True), TaskCatalog.is_deleted.is_(False)
        )
        .order_by(TaskCatalog.exam_system, TaskCatalog.module, TaskCatalog.task_name)
        .all()
    )
    return jsonify(
        {
            "ok": True,
            "tasks": [
                {
                    "id": t.id,
                    "exam_system": t.exam_system,
                    "module": t.module,
                    "task_name": t.task_name,
                    "description": t.description,
                    "default_minutes": t.default_minutes,
                }
                for t in tasks
            ],
        }
    )


@app.post("/api/plans")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def api_create_plan():
    payload = request.get_json(silent=True) or {}
    student_id = payload.get("student_id")
    plan_date_str = payload.get("plan_date")
    items = payload.get("items") or []
    notes = payload.get("notes", "")
    template_id = payload.get("template_id")
    status = payload.get("status") or StudyPlan.STATUS_PUBLISHED
    replace_existing = bool(payload.get("replace"))

    if not student_id or not plan_date_str:
        return jsonify({"ok": False, "error": "missing_student_or_date"}), 400
    try:
        plan_date = datetime.strptime(plan_date_str, "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"ok": False, "error": "invalid_date"}), 400
    if not items:
        return jsonify({"ok": False, "error": "empty_items"}), 400

    try:
        student_id = int(student_id)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "invalid_student"}), 400

    try:
        require_student_access(student_id)
    except PermissionError:
        return jsonify({"ok": False, "error": "forbidden"}), 403

    plan = (
        StudyPlan.query.filter_by(student_id=student_id, plan_date=plan_date, is_deleted=False)
        .options(joinedload(StudyPlan.items))
        .first()
    )

    if plan and not replace_existing:
        return jsonify({"ok": False, "error": "plan_exists"}), 409

    if not plan:
        plan = StudyPlan(
            student_id=student_id,
            plan_date=plan_date,
            created_by=current_user.id,
        )
        db.session.add(plan)
    else:
        # 软删除旧 items
        for old in plan.items:
            old.is_deleted = True

    plan.notes = notes
    plan.status = status
    if status == StudyPlan.STATUS_PUBLISHED:
        plan.published_by = current_user.id
        plan.published_at = datetime.utcnow()
    if template_id:
        try:
            template_id = int(template_id)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "invalid_template"}), 400
    plan.template_id = template_id

    for idx, item in enumerate(items):
        catalog_id = item.get("catalog_id")
        custom_title = item.get("custom_title")
        instructions = item.get("instructions")
        planned_minutes = max(0, int(item.get("planned_minutes") or 0))

        exam_system = item.get("exam_system")
        module = item.get("module")
        task_name = item.get("task_name")

        if catalog_id:
            catalog = TaskCatalog.query.get(catalog_id)
            if not catalog:
                return jsonify({"ok": False, "error": f"catalog_not_found_{catalog_id}"}), 400
            exam_system = catalog.exam_system
            module = catalog.module
            task_name = catalog.task_name
            if planned_minutes <= 0:
                planned_minutes = catalog.default_minutes
        else:
            if not (exam_system and module and task_name):
                return jsonify({"ok": False, "error": "missing_task_fields"}), 400

        raw_policy = item.get("evidence_policy")
        if isinstance(raw_policy, str):
            evidence_policy = raw_policy.strip().lower()
        else:
            evidence_policy = PlanItem.EVIDENCE_OPTIONAL
        allowed_policies = {
            PlanItem.EVIDENCE_OPTIONAL,
            PlanItem.EVIDENCE_TEXT,
            PlanItem.EVIDENCE_IMAGE,
            PlanItem.EVIDENCE_AUDIO,
            PlanItem.EVIDENCE_REQUIRED,
        }
        if evidence_policy not in allowed_policies:
            evidence_policy = PlanItem.EVIDENCE_OPTIONAL

        plan_item = PlanItem(
            plan=plan,
            homework_role=assignment_group(None, current_user.role),
            catalog_id=catalog_id,
            exam_system=exam_system,
            module=module,
            task_name=task_name,
            custom_title=custom_title,
            instructions=instructions,
            planned_minutes=planned_minutes,
            order_index=idx,
            evidence_policy=evidence_policy,
        )
        db.session.add(plan_item)

    db.session.commit()
    return jsonify({"ok": True, "plan_id": plan.id})


@app.post("/api/plan-items/<int:item_id>/review")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def api_review_plan_item(item_id):
    item = (
        PlanItem.query.options(joinedload(PlanItem.plan).joinedload(StudyPlan.student))
        .filter(PlanItem.id == item_id, PlanItem.is_deleted.is_(False))
        .first_or_404()
    )
    if not can_review_student_submission(current_user, item.plan.student_id):
        return jsonify({"ok": False, "error": "forbidden"}), 403
    if blocked := reading_study_change_guard(item):
        return blocked

    data = request.get_json(silent=True) or {}
    target_status = data.get("status")
    comment = (data.get("comment") or "").strip()
    if target_status not in {
        PlanItem.REVIEW_APPROVED,
        PlanItem.REVIEW_PARTIAL,
        PlanItem.REVIEW_REJECTED,
    }:
        return jsonify({"ok": False, "error": "invalid_status"}), 400

    previous_status = item.review_status
    item.review_status = target_status
    item.review_comment = comment
    item.review_by = current_user.id
    item.review_at = datetime.utcnow()
    item.locked = target_status in (PlanItem.REVIEW_APPROVED, PlanItem.REVIEW_PARTIAL, PlanItem.REVIEW_REJECTED)

    log = PlanReviewLog(
        plan_item=item,
        reviewer_id=current_user.id,
        from_status=previous_status,
        to_status=target_status,
        comment=comment,
        originated_from="manual",
    )
    db.session.add(log)
    db.session.commit()
    return jsonify({"ok": True, "item_id": item.id, "review_status": item.review_status})


@app.post("/api/students/<int:student_id>/guardian-token")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def api_refresh_guardian_token(student_id):
    try:
        require_student_access(student_id)
    except PermissionError:
        return jsonify({"ok": False, "error": "forbidden"}), 403

    student = StudentProfile.query.get_or_404(student_id)
    action = (request.get_json(silent=True) or {}).get("action", "refresh")
    if action == "clear":
        student.guardian_view_token = None
        db.session.commit()
        return jsonify({"ok": True, "token": None})

    token = secrets.token_urlsafe(16)
    student.guardian_view_token = token
    db.session.commit()
    return jsonify({"ok": True, "token": token})


@app.route("/teacher/evidence/<int:evidence_id>")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def teacher_download_evidence(evidence_id):
    evidence = (
        PlanEvidence.query.options(
            joinedload(PlanEvidence.plan_item).joinedload(PlanItem.plan)
        )
        .filter(PlanEvidence.id == evidence_id, PlanEvidence.is_deleted.is_(False))
        .first_or_404()
    )
    try:
        require_student_access(evidence.plan_item.plan.student_id)
    except PermissionError:
        flash("无权访问该证据。")
        return redirect(url_for("teacher_plans"))

    file_path = Path(evidence.storage_path)
    try:
        file_path.relative_to(UPLOAD_ROOT)
    except ValueError:
        flash("证据文件路径异常。")
        return redirect(url_for("teacher_plans"))
    if not file_path.exists():
        flash("证据文件不存在或已被删除。")
        return redirect(url_for("teacher_plans"))
    return send_from_directory(
        file_path.parent,
        file_path.name,
        as_attachment=True,
        download_name=evidence.original_filename or file_path.name,
    )


@app.route("/tasks", methods=["GET", "POST"])
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def tasks_page():
    if request.method == "POST":
        d = request.form.get("date") or date.today().isoformat()
        student = request.form.get("student_name", "").strip()
        category = request.form.get("category", "").strip()
        detail = request.form.get("detail", "").strip()
        status = request.form.get("status", "pending")
        note = request.form.get("note", "").strip()
        material_id = request.form.get("material_id")
        task_source = (request.form.get("task_source") or "").strip()
        question_ids_raw = (request.form.get("question_ids") or "").strip()
        question_ids = question_ids_raw if question_ids_raw else None
        if task_source in {"custom", "material", "listening", "reading", "writing"}:
            if task_source != "material":
                material_id = None
        
        # 如果选择了材料，自动填充描述
        material_data = None
        dictation_book_data = None
        
        speaking_book_data = None
        if material_id:
            from models import MaterialBank, DictationBook, SpeakingBook

            if material_id.startswith("dictation-"):
                 # It's a dictation book
                 book_id = int(material_id.split("-")[1])
                 dictation_book_data = DictationBook.query.get(book_id)
                 if dictation_book_data and not detail:
                     detail = dictation_book_data.title
                 question_ids = None
            elif material_id.startswith("speaking-"):
                 # It's a speaking book (listen & repeat)
                 book_id = int(material_id.split("-")[1])
                 speaking_book_data = SpeakingBook.query.get(book_id)
                 if speaking_book_data and not detail:
                     detail = speaking_book_data.title
                 question_ids = None
            else:
                # It's a standard material
                material_data = MaterialBank.query.get(int(material_id))
                if material_data and not detail:
                    detail = material_data.title
                if not material_data:
                    question_ids = None

        # 精听练习
        listening_exercise_id = request.form.get("listening_exercise_id", "").strip()
        if task_source in {"custom", "material", "listening", "reading", "writing"} and task_source != "listening":
            listening_exercise_id = ""
        listening_resource_type = (request.form.get("listening_resource_type") or LISTENING_RESOURCE_INTENSIVE).strip()
        if listening_resource_type not in LISTENING_RESOURCE_TYPES:
            listening_resource_type = LISTENING_RESOURCE_INTENSIVE
        listening_access_token = None
        listening_training_mode = None
        listening_error = None
        listening_default_minutes = 0
        if listening_exercise_id:
            # 自动填充 category 和 detail
            listening_access_token = secrets.token_urlsafe(16)
            safe_listening_id = secure_filename(listening_exercise_id)
            if listening_resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST:
                test_json = _listening_test_root() / f"{safe_listening_id}.json"
                if test_json.exists():
                    meta = json.loads(test_json.read_text(encoding="utf-8"))
                    raw_section = request.form.get("listening_section_number")
                    try:
                        listening_section_number = int(raw_section) if raw_section not in (None, "") else None
                    except (TypeError, ValueError):
                        listening_section_number = None
                    if listening_section_number not in {1, 2, 3, 4}:
                        listening_section_number = None
                    title = meta.get("title") or safe_listening_id
                    detail = f"{title} Section {listening_section_number}" if listening_section_number else title
                    category = "雅思-听力-整套"
                    question_ids = (
                        json.dumps({"listening_section_number": listening_section_number}, ensure_ascii=False)
                        if listening_section_number
                        else None
                    )
                    listening_exercise_id = safe_listening_id
                else:
                    listening_error = "选择的剑雅整套练习不存在"
            elif listening_resource_type == LISTENING_RESOURCE_JIJING:
                assignment = build_listening_jijing_assignment(
                    _listening_jijing_root(),
                    listening_exercise_id,
                    app_root=app.root_path,
                )
                if assignment:
                    listening_exercise_id = assignment["id"]
                    detail = assignment["detail"]
                    category = assignment["category"]
                    listening_default_minutes = assignment["planned_minutes"]
                    question_ids = None
                else:
                    listening_error = "选择的听力刷题资源不存在或已更新，请重新选择"
            else:
                listening_resource_type = LISTENING_RESOURCE_INTENSIVE
                listening_training_mode = normalize_training_mode(
                    request.form.get("listening_training_mode"),
                    default="system",
                )
                listening_json = _listening_root() / f"{safe_listening_id}.json"
                if listening_json.exists():
                    meta = json.loads(listening_json.read_text(encoding="utf-8"))
                    detail = meta.get("title", safe_listening_id)
                    listening_exercise_id = safe_listening_id
                elif not detail:
                    detail = safe_listening_id
                title_upper = detail.upper()
                if "托福" in detail or "TOEFL" in title_upper:
                    category = "托福-听力-精听"
                elif "雅思" in detail or "IELTS" in title_upper:
                    category = "雅思-听力-精听"
                else:
                    category = category or "精听练习"

        # 阅读整套 / Passage 练习
        reading_test_id = request.form.get("reading_test_id", "").strip()
        if task_source in {"custom", "material", "listening", "reading", "writing"} and task_source != "reading":
            reading_test_id = ""
        reading_passage_number = None
        reading_access_token = None
        reading_error = None
        reading_default_minutes = 0
        sprint_reading = None
        if "@" in reading_test_id or reading_test_id.startswith("ninefen_"):
            sprint_reading = sprint_assignment(app.root_path, "reading", reading_test_id)
            if sprint_reading:
                reading_test_id = sprint_reading["id"]
            else:
                reading_error = "选择的热榜阅读已更新或不可用，请重新选择"
        if reading_test_id and not reading_error:
            reading_access_token = secrets.token_urlsafe(16)
            payload, _reading_path, safe_reading_id = _load_reading_test_payload(reading_test_id)
            if not payload:
                reading_error = "选择的阅读练习不存在"
            else:
                raw_passage = sprint_reading["passage"] if sprint_reading else request.form.get("reading_passage_number")
                try:
                    reading_passage_number = int(raw_passage) if raw_passage not in (None, "") else None
                except (TypeError, ValueError):
                    reading_passage_number = None
                passages = payload.get("passages") or []
                if reading_passage_number and not any(
                    int(p.get("passage") or idx + 1) == reading_passage_number
                    for idx, p in enumerate(passages)
                ):
                    reading_error = "选择的阅读 Passage 不存在"
                else:
                    title = payload.get("title") or safe_reading_id
                    detail = (
                        f"{title} Passage {reading_passage_number}"
                        if reading_passage_number
                        else title
                    )
                    category = (
                        "雅思-阅读-ZYZ"
                        if payload.get("source") == "idictation_reading_jijing"
                        else "雅思-阅读-整套"
                    )
                    reading_test_id = safe_reading_id
                    reading_default_minutes = 20 if reading_passage_number else 60
                    if sprint_reading:
                        detail = sprint_reading["detail"]
                        category = sprint_reading["category"]
                        reading_default_minutes = sprint_reading["planned_minutes"]

        # 网页端写作真题 / 大作文母题
        writing_snapshot = None
        writing_error = None
        writing_default_minutes = 0
        writing_resource_type = (
            request.form.get("writing_resource_type", "").strip()
            if task_source == "writing"
            else ""
        )
        writing_resource_id = (
            request.form.get("writing_resource_id", "").strip()
            if task_source == "writing"
            else ""
        )
        if task_source == "writing":
            try:
                writing_snapshot = build_writing_assignment_snapshot(
                    writing_resource_type,
                    writing_resource_id,
                )
            except WritingAssignmentError as exc:
                writing_error = str(exc)
            else:
                question_ids = dump_writing_assignment_snapshot(writing_snapshot)
                detail = writing_snapshot["title"]
                category = (
                    "雅思-写作-母题"
                    if writing_resource_type == "mother_topic"
                    else (
                        "雅思-写作-小作文"
                        if writing_snapshot["task"] == "task1"
                        else "雅思-写作-大作文"
                    )
                )
                writing_default_minutes = int(
                    writing_snapshot.get("planned_minutes") or 0
                )

        if material_id and material_id.startswith("dictation-"):
            range_error = dictation_range_error(
                int(material_id.split("-")[1]),
                request.form.get("dictation_word_start"),
                request.form.get("dictation_word_end"),
            )
            if range_error:
                if request.accept_mimetypes.best == "application/json":
                    return jsonify(ok=False, error="invalid_dictation_range", message=range_error), 400
                flash(range_error)
                return redirect(url_for("tasks_page"))

        # Validate: need either a category or a verified library resource.
        if not student:
            flash("请填写学生姓名")
        elif listening_error:
            if request.accept_mimetypes.best == "application/json":
                return jsonify(ok=False, error="invalid_listening_resource", message=listening_error), 400
            flash(listening_error)
        elif reading_error:
            if request.accept_mimetypes.best == "application/json":
                return jsonify(ok=False, error="invalid_reading_resource", message=reading_error), 400
            flash(reading_error)
        elif writing_error:
            flash(writing_error)
        elif not category and not material_id and not listening_exercise_id and not reading_test_id and not writing_snapshot:
            flash("请选择任务类别、材料、听力、阅读或写作练习")
        elif not detail:
            flash("请填写任务描述")
        else:
            # Set grading mode based on material selection
            grading_mode = "image"
            dictation_mode_raw = (request.form.get("dictation_mode") or "").strip().lower()
            dictation_order_raw = (request.form.get("dictation_order") or "").strip().lower()
            vocabulary_goal_raw = (request.form.get("vocabulary_goal") or "").strip().lower()
            # The learning-goal field belongs exclusively to dictation books.
            # Hidden HTML controls are still submitted, so never let their
            # stale/default value classify listening, reading, or custom tasks.
            vocabulary_goal = resolve_task_vocabulary_goal(
                material_id,
                vocabulary_goal_raw,
            )
            dictation_mode = None
            dictation_order = "sequence"
            if material_id:
                grading_mode = "material"
                if not category:
                    category = "材料练习"
                if material_id.startswith("dictation-"):
                    book_default_goal = (
                        getattr(dictation_book_data, "default_vocabulary_goal", None)
                        or default_goal_for_book_id(dictation_book_data.id if dictation_book_data else None)
                    )
                    vocabulary_goal = resolve_task_vocabulary_goal(
                        material_id,
                        vocabulary_goal_raw,
                        book_default_goal,
                    )
                    if not vocabulary_goal:
                        flash("学习目标无效，请重新选择")
                        return redirect(url_for("tasks_page"))
                    dictation_mode = (
                        dictation_mode_raw
                        if dictation_mode_raw in VALID_DICTATION_MODES
                        else resolve_task_dictation_mode(None, getattr(dictation_book_data, "book_type", None))
                    )
                    dictation_order = (
                        dictation_order_raw
                        if dictation_order_raw in VALID_DICTATION_ORDERS
                        else "sequence"
                    )
            if reading_test_id:
                grading_mode = "reading_test"
            if writing_snapshot:
                grading_mode = WRITING_TASK_TYPE
            
            dictation_word_start = request.form.get("dictation_word_start")
            dictation_word_end = request.form.get("dictation_word_end")
            planned_minutes = int(request.form.get("planned_minutes", 0) or 0)
            if not planned_minutes and reading_default_minutes:
                planned_minutes = reading_default_minutes
            if not planned_minutes and listening_default_minutes:
                planned_minutes = listening_default_minutes
            if not planned_minutes and writing_default_minutes:
                planned_minutes = writing_default_minutes
            material_task_id = int(material_id) if material_id and not material_id.startswith(("dictation-", "speaking-")) else None
            dictation_task_book_id = int(material_id.split("-")[1]) if material_id and material_id.startswith("dictation-") else None
            speaking_task_book_id = int(material_id.split("-")[1]) if material_id and material_id.startswith("speaking-") else None
            dictation_task_start = int(dictation_word_start) if dictation_word_start else 1
            dictation_task_end = int(dictation_word_end) if dictation_word_end else None
            speaking_task_start = int(request.form.get("speaking_phrase_start") or 1)
            speaking_task_end = int(request.form.get("speaking_phrase_end")) if request.form.get("speaking_phrase_end") else None
            duplicate_payload = build_legacy_duplicate_payload(
                source=task_source,
                material_id=material_task_id,
                question_ids=question_ids,
                dictation_book_id=dictation_task_book_id,
                dictation_word_start=dictation_task_start,
                dictation_word_end=dictation_task_end,
                speaking_book_id=speaking_task_book_id,
                speaking_phrase_start=speaking_task_start,
                speaking_phrase_end=speaking_task_end,
                listening_exercise_id=listening_exercise_id,
                listening_resource_type=listening_resource_type,
                reading_test_id=reading_test_id,
                reading_passage_number=reading_passage_number,
                writing_resource_type=(
                    writing_snapshot.get("writing_resource_type")
                    if writing_snapshot
                    else None
                ),
                writing_resource_id=(
                    writing_snapshot.get("writing_resource_id")
                    if writing_snapshot
                    else None
                ),
            )
            confirm_repeat = request.form.get("confirm_repeat") in {"1", "true", "on"}
            assignment_idempotency_key, existing_task, duplicate_result = legacy_assignment_preflight(
                student,
                duplicate_payload,
                raw_key=request.form.get("idempotency_key"),
                force_repeat=confirm_repeat,
                force_reason=request.form.get("force_reason", ""),
                confirmed=confirm_repeat,
            )
            if existing_task:
                db.session.rollback()
                if request.accept_mimetypes.best == "application/json":
                    return jsonify(
                        ok=True,
                        idempotent=True,
                        task=staff_task_payload(existing_task),
                        redirect=url_for("tasks_page"),
                    )
                flash("该布置请求已安全处理，无需重复提交。")
                return redirect(url_for("tasks_page"))
            if not duplicate_result["can_publish"]:
                db.session.rollback()
                return jsonify(duplicate_conflict_payload(duplicate_result)), 409
            resource_type, resource_id, resource_metadata = _task_resource_binding(
                listening_exercise_id=listening_exercise_id or None,
                listening_resource_type=listening_resource_type if listening_exercise_id else None,
                listening_training_mode=listening_training_mode,
                reading_test_id=reading_test_id or None,
                reading_passage_number=reading_passage_number,
                dictation_book_id=dictation_task_book_id,
                vocabulary_goal=vocabulary_goal,
                dictation_mode=dictation_mode,
                dictation_order=dictation_order,
                dictation_word_start=dictation_task_start,
                dictation_word_end=dictation_task_end,
                speaking_book_id=speaking_task_book_id,
                speaking_phrase_start=speaking_task_start,
                speaking_phrase_end=speaking_task_end,
                material_id=material_task_id,
                question_ids=question_ids,
                grading_mode=grading_mode,
                writing_snapshot=writing_snapshot,
            )
            paper_student = None
            if reading_test_id or (listening_exercise_id and listening_resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST):
                paper_student = practice_access.unique_profile(student)
                if not paper_student and StudentProfile.query.filter_by(full_name=student).first():
                    db.session.rollback()
                    return practice_access.deny("student_identity_ambiguous", 409)
            plan_item = _create_plan_item_shadow_for_task(
                profile=paper_student,
                student_name=student,
                date_value=d,
                category=category,
                detail=detail,
                note=note,
                status=status,
                planned_minutes=planned_minutes,
                creator_id=current_user.id,
                resource_type=resource_type,
                resource_id=resource_id,
                access_token=listening_access_token or reading_access_token,
                resource_metadata=resource_metadata,
            )

            t = Task(
                practice_student_id=paper_student.id if paper_student else None,
                date=d,
                student_name=student,
                category=category,
                detail=detail,
                status=status,
                note=note,
                created_by=current_user.id,
                plan_item_id=plan_item.id,
                planned_minutes=planned_minutes,
                accuracy=min(100.0, max(0.0, float(request.form.get("accuracy", 0) or 0))),
                material_id=material_task_id,
                question_ids=question_ids,
                dictation_book_id=dictation_task_book_id,
                vocabulary_goal=vocabulary_goal,
                dictation_mode=dictation_mode,
                dictation_order=dictation_order,
                dictation_word_start=dictation_task_start,
                dictation_word_end=dictation_task_end,
                speaking_book_id=speaking_task_book_id,
                speaking_phrase_start=speaking_task_start,
                speaking_phrase_end=speaking_task_end,
                grading_mode=grading_mode,
                listening_resource_type=listening_resource_type if listening_exercise_id else None,
                listening_exercise_id=listening_exercise_id or None,
                listening_access_token=listening_access_token,
                listening_training_mode=listening_training_mode,
                reading_test_id=reading_test_id or None,
                reading_passage_number=reading_passage_number,
                reading_access_token=reading_access_token,
                assignment_idempotency_key=assignment_idempotency_key or None,
            )
            record_assignment(t, plan_item)
            db.session.add(t)
            db.session.flush()
            task_cutoff = task_date_cutoff_local(t)
            if duplicate_result.get("forced"):
                write_repeat_audit(
                    [t],
                    actor_id=current_user.id,
                    reason=request.form.get("force_reason", ""),
                    source_task_ids_by_student={
                        row["student_name"]: row.get("source_task_ids", [])
                        for row in duplicate_result.get("students", [])
                    },
                )
            db.session.commit()
            # Warm dictation TTS cache for this book so the student's first play is fast.
            if dictation_task_book_id and (
                not vocabulary_goal
                or vocabulary_goal in {"listening", "comprehensive"}
            ):
                try:
                    _schedule_dictation_prewarm(dictation_task_book_id)
                except Exception as exc:
                    current_app.logger.warning(
                        "Schedule dictation TTS prewarm failed for book %s: %s",
                        dictation_task_book_id, exc,
                    )
            # Try sending subscription notification if openid exists
            student_profile = StudentProfile.query.filter_by(full_name=student, is_deleted=False).first()
            if student_profile and student_profile.user and student_profile.user.wechat_openid:
                template_id = current_app.config.get("WECHAT_TASK_TEMPLATE_ID", "GElWxP8srvY_TwH-h69q4XcmgLyNZBsvjp6rSt8dhUU")
                data = {
                    "thing1": {"value": detail[:20]},
                    "time2": {"value": f"{d} 08:00"},
                    "time3": {
                        "value": (
                            task_cutoff.strftime("%Y-%m-%d %H:%M")
                            if task_cutoff
                            else f"{d} 23:59"
                        )
                    },
                    "thing4": {"value": "学习任务"}
                }
                try:
                    send_subscribe_message(student_profile.user.wechat_openid, template_id, data)
                except Exception as exc:
                    current_app.logger.warning("Failed to send subscribe message: %s", exc)
            flash("已添加")
            if request.accept_mimetypes.best == "application/json":
                return jsonify(
                    ok=True,
                    task=staff_task_payload(t),
                    redirect=url_for("tasks_page"),
                )
            return redirect(url_for("tasks_page"))
    # Keep the list payload bounded: filtering and pagination happen in SQL.
    period = request.args.get("period", "week")
    if period not in {"week", "month", "year"}:
        period = "week"
    today_obj = date.today()
    previous_day = today_obj - timedelta(days=1)
    previous_day_tasks = load_previous_day_assignments(previous_day.isoformat())
    if period == "month":
        start_date = today_obj - timedelta(days=30)
    elif period == "year":
        start_date = today_obj - timedelta(days=365)
    else:  # week
        start_date = today_obj - timedelta(days=7)

    # Student metadata powers both the assignment drawer and pinyin-aware SQL
    # filtering.  It is intentionally loaded before the task query.
    student_profiles = (
        StudentProfile.query.filter_by(is_deleted=False)
        .order_by(StudentProfile.full_name)
        .all()
    )
    all_students = [student.full_name for student in student_profiles]
    student_memos = {
        student.full_name: {
            "id": student.id,
            "name": student.full_name,
            "memo": student.notes or "",
        }
        for student in student_profiles
    }
    student_picker_options = []
    for student_profile in student_profiles:
        name = student_profile.full_name
        pinyin_parts = lazy_pinyin(name)
        student_picker_options.append(
            {
                "id": student_profile.id,
                "name": name,
                "memo": student_profile.notes or "",
                "search": " ".join(
                    part
                    for part in [name, "".join(pinyin_parts), " ".join(pinyin_parts)]
                    if part
                ),
            }
        )

    workspace_filters = TaskWorkspaceFilters.from_mapping(request.args)
    normalized_student_query = workspace_filters.student.lower()
    matching_student_names = [
        option["name"]
        for option in student_picker_options
        if normalized_student_query
        and normalized_student_query in option["search"].lower()
    ]
    period_query = Task.query.filter(Task.date >= start_date.isoformat())
    filtered_query = apply_task_filters(
        period_query,
        workspace_filters,
        matching_student_names,
    )
    items, task_page = paginate_tasks(filtered_query, workspace_filters)

    def task_workspace_url(
        *, page_number=1, period_value=period, page_size=None, include_task_id=True
    ):
        params = workspace_filters.query_params()
        if not include_task_id:
            params.pop("task_id", None)
        params["period"] = period_value
        params["page"] = page_number
        if page_size is not None:
            params["page_size"] = page_size
        return f"{url_for('tasks_page')}?{urlencode(params)}"

    task_page["previous_url"] = (
        task_workspace_url(page_number=int(task_page["page"]) - 1)
        if task_page["has_previous"]
        else None
    )
    task_page["next_url"] = (
        task_workspace_url(page_number=int(task_page["page"]) + 1)
        if task_page["has_next"]
        else None
    )
    task_page["pages"] = [
        (
            {
                "number": page_number,
                "url": task_workspace_url(page_number=page_number),
            }
            if page_number is not None
            else None
        )
        for page_number in pagination_window(
            int(task_page["page"]), int(task_page["page_count"])
        )
    ]
    task_page["page_sizes"] = [
        {
            "size": size,
            "url": task_workspace_url(page_number=1, page_size=size),
        }
        for size in (10, 25, 50)
    ]
    period_urls = {
        value: task_workspace_url(
            page_number=1, period_value=value, include_task_id=False
        )
        for value in ("week", "month", "year")
    }

    page_task_ids = [task.id for task in items]
    active_sessions = []
    if page_task_ids:
        active_sessions = StudySession.query.filter(
            StudySession.created_by == current_user.id,
            StudySession.ended_at.is_(None),
            StudySession.task_id.in_(page_task_ids),
        ).all()
    active_session_map = {s.task_id: s for s in active_sessions}
    from services.question_type_assignments import assignment_url as question_type_assignment_url

    # 为每个任务计算衍生字段：实际分钟、进度百分比
    enriched_items = []
    for t in items:
        actual_minutes = round(int(t.actual_seconds or 0) / 60, 1)
        planned = int(t.planned_minutes or 0)
        progress = round(actual_minutes / planned * 100, 1) if planned > 0 else 0
        manual_progress = (
            float(t.completion_rate)
            if t.completion_rate is not None
            else None
        )
        accuracy_value = float(t.accuracy) if t.accuracy is not None else None
        
        # Check for active session
        sess = active_session_map.get(t.id)
        current_session_id = sess.id if sess else None
        current_session_start = sess.started_at.isoformat() + "Z" if sess else None

        # 解析证据照片
        evidence_photos = []
        if t.evidence_photos:
            try:
                evidence_photos = json.loads(t.evidence_photos)
            except:
                pass

        enriched_items.append({
            "id": t.id,
            **workspace_fields(t),
            "grading_mode": t.grading_mode,
            "reading_study_review_url": (
                url_for("reading_study_practice.review_page",
                        student_id=t.plan_item.plan.student_id, task_id=t.id)
                if t.grading_mode == "reading_study" and t.plan_item and t.plan_item.plan else None
            ),
            "date": t.date,
            "student_name": t.student_name,
            "category": t.category,
            "detail": t.detail,
            "status": t.status,
            "note": t.note,
            "listening_resource_type": _task_listening_resource_type(t) if t.listening_exercise_id else None,
            "listening_exercise_id": t.listening_exercise_id,
            # Staff links: the task number only, never the student's credential (W4.2-3).
            "listening_paper_url": staff_task_preview.listening_paper_url(t),
            "reading_paper_url": staff_task_preview.reading_paper_url(t),
            "reading_test_id": t.reading_test_id,
            "reading_passage_number": t.reading_passage_number,
            "planned_minutes": planned,
            "actual_minutes": actual_minutes,
            "progress": progress,
            "completion_rate": manual_progress,
            "accuracy": accuracy_value,
            "listening_test": _serialize_listening_test_submission(t.listening_test_submission)
            if _task_listening_resource_type(t)
            in {LISTENING_RESOURCE_CAMBRIDGE_TEST, LISTENING_RESOURCE_JIJING}
            else None,
            "reading_test": _serialize_reading_test_submission(t.reading_test_submission),
            "writing_url": writing_assignment_url(t)
            if t.grading_mode == WRITING_TASK_TYPE
            else None,
            "writing_resource_type": (
                (writing_snapshot_from_task(t) or {}).get("writing_resource_type")
                if t.grading_mode == WRITING_TASK_TYPE
                else None
            ),
            "question_type_url": (
                question_type_assignment_url(t)
                if t.grading_mode == "question_type_practice"
                else None
            ),
            "question_type_result_url": (
                f"/tasks/question-types/{t.id}/result"
                if t.grading_mode == "question_type_practice" and t.submitted_at
                else None
            ),
            "student_submitted": t.student_submitted,
            "evidence_photos": evidence_photos,
            "student_note": t.student_note,
            "session_id": current_session_id,
            "session_start": current_session_start,
        })
    stats_payload = task_metrics(filtered_query)
    top_students = task_workspace_top_students(filtered_query)
    recent_tasks = enriched_items[:5]
    
    # 获取所有材料用于材料库选择
    from models import MaterialBank, Question
    materials_query = MaterialBank.query.filter_by(
        is_deleted=False, is_active=True
    ).order_by(MaterialBank.created_at.desc()).all()
    material_ids = [material.id for material in materials_query]
    material_question_counts = {}
    if material_ids:
        material_question_counts = dict(
            db.session.query(Question.material_id, func.count(Question.id))
            .filter(Question.material_id.in_(material_ids))
            .group_by(Question.material_id)
            .all()
        )
    all_materials = []
    for m in materials_query:
        all_materials.append({
            "id": m.id,
            "title": m.title,
            "type": m.type,
            "question_count": f"{material_question_counts.get(m.id, 0)}题"
        })

    # Add Dictation Books to material dropdown
    from models import DictationBook
    dictation_books = DictationBook.query.filter_by(is_deleted=False, is_active=True).order_by(DictationBook.created_at.desc()).all()
    for book in dictation_books:
        all_materials.append({
            "id": f"dictation-{book.id}",  # Special ID format to distinguish
            "title": book.title,
            "type": "听写词库",
            "question_count": f"{book.word_count}词",
            "book_type": book.book_type or "dictation",
            "vocabulary_goal": getattr(book, "default_vocabulary_goal", None)
            or default_goal_for_book_id(book.id),
            "course_system": getattr(book, "course_system", None)
            or default_course_system_for_book_id(book.id),
        })

    # Add Speaking Books to material dropdown
    from models import SpeakingBook
    speaking_books = SpeakingBook.query.filter_by(is_deleted=False, is_active=True).order_by(SpeakingBook.created_at.desc()).all()
    for book in speaking_books:
        all_materials.append({
            "id": f"speaking-{book.id}",
            "title": book.title,
            "type": "跟读练习",
            "question_count": f"{book.phrase_count}句"
        })

    # Dictation range hints: latest assigned range per student & dictation book
    dictation_tasks = (
        Task.query.filter(Task.dictation_book_id.isnot(None))
        .order_by(Task.id.desc())
        .all()
    )
    dictation_range_hints = build_dictation_range_hints(dictation_tasks)

    # --- 待审核提交 (Pending Reviews) ---
    # 1. PlanItem (新版)
    pending_items_query = PlanItem.query.filter(
        PlanItem.review_status == PlanItem.REVIEW_PENDING,
        PlanItem.student_status == PlanItem.STUDENT_SUBMITTED,
        PlanItem.is_deleted.is_(False),
        PlanItem.plan.has(StudyPlan.is_deleted.is_(False)),
    ).options(
        joinedload(PlanItem.plan).joinedload(StudyPlan.student),
    )
    pending_items = pending_items_query.order_by(PlanItem.created_at.asc()).all()

    pending_reviews = []
    for item in pending_items:
        pending_reviews.append({
            "type": "plan_item",
            "id": item.id,
            "student_name": item.plan.student.full_name,
            "task_name": _plan_item_review_task_name(item),
            "student_comment": item.student_comment or "",
            "submitted_at": item.submitted_at,
            "time_ago": time_ago(item.submitted_at) if item.submitted_at else "",
        })

    # 2. Task (旧版) — 听写自动评分；口语跟读录音需要老师人工批改
    pending_legacy_tasks = Task.query.filter(
        Task.student_submitted == True,
        Task.status.in_(['submitted', 'progress', 'pending']),
        Task.dictation_book_id.is_(None)
    ).all()

    for task in pending_legacy_tasks:
        pending_reviews.append({
            "type": "legacy_task",
            "id": task.id,
            "student_name": task.student_name,
            "task_name": f"{task.category} {task.detail or ''}",
            "submitted_at": task.submitted_at,
            "time_ago": time_ago(task.submitted_at) if task.submitted_at else "",
        })

    # 按提交时间排序
    pending_reviews.sort(key=lambda x: x['submitted_at'] or datetime.min, reverse=True)

    # Only compact metadata belongs in the initial page. Intensive-listening
    # sentence rows are fetched after a teacher selects one exercise.
    listening_exercises = []
    listening_dir = Path(app.static_folder) / "listening"
    for row in intensive_listening_catalog(listening_dir):
        listening_exercises.append(
            {**row, "resource_type": LISTENING_RESOURCE_INTENSIVE}
        )
    for row in listening_test_catalog(_listening_test_root()):
        if parse_test_id(str(row["id"])):
            listening_exercises.append(
                {
                    **row,
                    "resource_type": LISTENING_RESOURCE_CAMBRIDGE_TEST,
                    "segment_count": 0,
                }
            )
    listening_exercises.extend(
        build_listening_jijing_options(_listening_jijing_root())
    )

    reading_exercises = []
    reading_exercise_passages = {}

    def add_reading_exercise_options(books, source_label):
        for book in books:
            for test in book.get("tests") or []:
                test_id = test.get("id")
                if not test_id:
                    continue
                safe_id = secure_filename(str(test_id))
                passage_count = int(test.get("passage_count") or 3)
                question_count = int(test.get("question_count") or 0)
                passages = []
                for passage_no in range(1, passage_count + 1):
                    passages.append({
                        "number": passage_no,
                        "label": f"Passage {passage_no}",
                    })
                book_no = test.get("book") or book.get("book")
                test_no = test.get("test")
                if source_label == "ZYZ 阅读":
                    title = f"ZYZ 阅读 {book_no} Test {test_no}"
                else:
                    title = f"Cambridge IELTS {book_no} Test {test_no} Reading"
                reading_exercises.append({
                    "id": safe_id,
                    "title": title,
                    "source_label": source_label,
                    "book": book_no,
                    "test": test_no,
                    "passage_count": passage_count,
                    "question_count": question_count,
                })
                reading_exercise_passages[safe_id] = passages

    add_reading_exercise_options(_reading_test_catalog(), "剑雅阅读")
    add_reading_exercise_options(_reading_jijing_catalog(), "ZYZ 阅读")
    sprint_options = sprint_assignment_options(app.root_path)
    listening_exercises.extend(sprint_options["listening"])
    reading_exercises.extend(sprint_options["reading"])
    reading_exercise_passages.update(sprint_options["reading_passages"])

    # The specialty builder now lives inside the task drawer.  Keep its
    # inventory server-rendered so the first interaction is useful offline;
    # group details are still fetched through the existing preview API.
    from api.question_type_practice import _type_summaries
    question_type_summaries = _type_summaries()
    writing_resources = writing_assignment_options()

    return render_template(
        "tasks.html",
        items=enriched_items,
        today=date.today().isoformat(),
        stats=stats_payload,
        top_students=top_students,
        recent_tasks=recent_tasks,
        all_students=all_students,
        student_memos=student_memos,
        student_picker_options=student_picker_options,
        period=period,
        start_date=start_date,
        today_obj=today_obj,
        all_materials=all_materials,
        pending_reviews=pending_reviews,
        dictation_range_hints=dictation_range_hints,
        previous_day=previous_day.isoformat(),
        previous_day_tasks=previous_day_tasks,
        listening_exercises=listening_exercises,
        listening_training_modes=TRAINING_MODE_OPTIONS,
        reading_exercises=reading_exercises,
        reading_exercise_passages=reading_exercise_passages,
        sprint_catalogs=sprint_options["catalogs"],
        question_type_summaries=question_type_summaries,
        writing_resources=writing_resources,
        task_filters=workspace_filters,
        task_page=task_page,
        period_urls=period_urls,
    )

# ---- Grading Interface ----

@app.route("/teacher/grading")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def grading_list():
    # List tasks that are submitted by students but not yet graded.
    tasks = Task.query.filter(
        Task.student_submitted == True,
        Task.status.in_(['submitted', 'progress', 'pending']),
        Task.dictation_book_id.is_(None)
    ).order_by(Task.submitted_at.desc()).all()
    
    return render_template("teacher/grading_list.html", tasks=tasks)

@app.route("/teacher/grading/<int:task_id>")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def grading_detail(task_id):
    task = Task.query.get_or_404(task_id)
    
    evidence_images = []
    evidence_audio = []
    if task.evidence_photos:
        try:
            evidence_files = json.loads(task.evidence_photos)
            for file_url in evidence_files if isinstance(evidence_files, list) else []:
                path = str(file_url).split("?", 1)[0].lower()
                if path.endswith((".mp3", ".wav", ".m4a", ".aac", ".caf", ".ogg", ".webm", ".mp4")):
                    evidence_audio.append(file_url)
                else:
                    evidence_images.append(file_url)
        except:
            evidence_images = []
            evidence_audio = []
            
    return render_template(
        "teacher/grading_detail.html", 
        task=task,
        evidence_photos=evidence_images,
        evidence_audio=evidence_audio,
    )

@app.route("/teacher/grading/<int:task_id>/submit", methods=["POST"])
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def grading_submit(task_id):
    task = Task.query.get_or_404(task_id)
    if blocked := reading_study_change_guard(task):
        return blocked
    
    accuracy = request.form.get("accuracy")
    completion_rate = request.form.get("completion_rate")
    feedback_text = request.form.get("feedback_text")
    
    if accuracy:
        try:
            task.accuracy = float(accuracy)
        except ValueError:
            pass
    
    if completion_rate:
        try:
            task.completion_rate = float(completion_rate)
        except ValueError:
            pass
        
    if feedback_text:
        task.feedback_text = feedback_text
        
    # Mark as done
    task.status = "done"
    _sync_plan_item_from_task(task)
    
    db.session.commit()
    
    flash("评分已提交", "success")
    return redirect(url_for("grading_list"))


# ---- AJAX: 删除任务 ----
@app.post("/api/tasks/<int:tid>/delete")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def api_task_delete(tid):
    try:
        delete_unstarted_task(
            tid,
            actor_id=current_user.id,
            is_allowed=lambda task: (
                task.created_by == current_user.id
                or current_user.role in [User.ROLE_ADMIN, User.ROLE_ASSISTANT]
            ),
        )
    except TaskDeletionError as error:
        return jsonify({"ok": False, "error": error.code}), error.status
    return jsonify({"ok": True})


@app.post("/api/students/<int:student_id>/memo")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def api_student_memo_update(student_id):
    student = StudentProfile.query.filter_by(
        id=student_id, is_deleted=False
    ).first_or_404()
    if current_user.role == User.ROLE_TEACHER:
        try:
            require_student_access(student.id)
        except PermissionError:
            return jsonify({"ok": False, "error": "forbidden_student"}), 403

    data = request.get_json(silent=True) or {}
    memo = (data.get("memo") or "").strip()
    student.notes = memo[:5000]
    db.session.commit()
    return jsonify(
        {
            "ok": True,
            "student": {
                "id": student.id,
                "name": student.full_name,
                "memo": student.notes or "",
            },
        }
    )

# ---- AJAX: 编辑任务（可修改日期/学生/类别/详情/状态/备注，部分字段可选）----
@app.post("/api/tasks/<int:tid>/edit")
@login_required
def api_task_edit(tid):
    t = Task.query.get_or_404(tid)
    # 权限：创建者、管理员或助教可改
    if t.created_by != current_user.id and current_user.role not in ["admin", "assistant"]:
        return jsonify({"ok": False, "error": "no_permission"}), 403

    data = request.get_json(silent=True) or {}
    if blocked := reading_study_change_guard(t, data):
        return blocked
    if blocked := practice_access.reassign(
        t, (data.get("student_name") or "").strip(), _ensure_study_plan_for_task
    ):
        return blocked
    # 允许的状态
    allowed_status = {"pending", "progress", "submitted", "done"}

    # 按需更新（有传才更新）
    if "date" in data:
        val = (data.get("date") or "").strip()
        if val:
            t.date = val
    if "student_name" in data:
        val = (data.get("student_name") or "").strip()
        if val:
            t.student_name = val
    if "category" in data:
        val = (data.get("category") or "").strip()
        if val:
            t.category = val
    if "detail" in data:
        val = (data.get("detail") or "").strip()
        if val:
            t.detail = val
    if "status" in data:
        val = (data.get("status") or "").strip()
        if val in allowed_status:
            t.status = val
        else:
            return jsonify({"ok": False, "error": "invalid_status"}), 400
    if "note" in data:
        t.note = (data.get("note") or "").strip()
    # 允许更新正确率（0~100）
    if "accuracy" in data:
        try:
            acc = float(data.get("accuracy") or 0.0)
            t.accuracy = min(100.0, max(0.0, acc))
        except Exception:
            return jsonify({"ok": False, "error": "invalid_accuracy"}), 400

    # 允许更新计划/实际用时（可选）
    if "planned_minutes" in data:
        try:
            pm = int(data.get("planned_minutes") or 0)
            t.planned_minutes = max(0, pm)
        except Exception:
            return jsonify({"ok": False, "error": "invalid_planned"}), 400
    if "actual_seconds" in data:
        try:
            as_ = int(data.get("actual_seconds") or 0)
            t.actual_seconds = max(0, as_)
        except Exception:
            return jsonify({"ok": False, "error": "invalid_actual"}), 400
    if "completion_rate" in data:
        val = data.get("completion_rate")
        if val in ("", None):
            t.completion_rate = None
        else:
            try:
                comp = float(val)
            except (TypeError, ValueError):
                return jsonify({"ok": False, "error": "invalid_completion"}), 400
            t.completion_rate = min(100.0, max(0.0, comp))

    _sync_plan_item_from_task(t)
    db.session.commit()
    return jsonify({
        "ok": True,
        "task": {
            "id": t.id,
            "date": t.date,
            "student_name": t.student_name,
            "category": t.category,
            "detail": t.detail,
            "status": t.status,
            "note": t.note,
            "accuracy": t.accuracy,
            "completion_rate": t.completion_rate,
        }
    })


# ---- 批改任务页面和API ----
@app.route("/tasks/<int:tid>/review")
@login_required
def review_task_page(tid):
    """批改任务页面"""
    # 权限检查：只有老师、助教、管理员可以批改
    if current_user.role not in ["teacher", "assistant", "admin"]:
        flash("您没有权限访问此页面", "error")
        return redirect(url_for("index"))
    
    task = Task.query.get_or_404(tid)
    if task.grading_mode == "reading_study" and task.plan_item and task.plan_item.plan:
        return redirect(url_for(
            "reading_study_practice.review_page",
            student_id=task.plan_item.plan.student_id, task_id=task.id,
        ))
    evidence_photos = []
    if task.evidence_photos:
        try:
            evidence_photos = json.loads(task.evidence_photos)
        except:
            pass
    return render_template("review_task.html", task=task, evidence_photos=evidence_photos)


@app.route("/tasks/<int:tid>/listening")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def task_listening_detail_page(tid):
    # Read-only for staff: same task-level rule as the preview, and no student credential is
    # created or shown here (staff never answer in the student's name).
    task = Task.query.get_or_404(tid)
    if not practice_access.staff_can_review(task):
        return "只能查看你布置的任务", 403
    if not task.listening_exercise_id:
        flash("该任务不是精听任务", "error")
        return redirect(url_for("tasks_page"))
    if _task_listening_resource_type(task) == LISTENING_RESOURCE_CAMBRIDGE_TEST:
        target = staff_task_preview.listening_paper_url(task)
        if target:
            return redirect(target)
        flash("该任务缺少剑桥听力试卷", "error")
        return redirect(url_for("tasks_page"))

    payload, json_path, safe_id = _load_listening_meta(task.listening_exercise_id)
    if payload is None or not json_path:
        flash("精听材料不存在或已损坏", "error")
        return redirect(url_for("tasks_page"))
    task_payload = _build_listening_task_payload(task, payload)

    result_rows = {
        row.segment_index: row
        for row in ListeningSegmentResult.query.filter_by(task_id=task.id).order_by(ListeningSegmentResult.segment_index.asc()).all()
    }
    repeat_rows = {
        row.segment_index: row
        for row in ListeningRepeatResult.query.filter_by(task_id=task.id).order_by(ListeningRepeatResult.segment_index.asc()).all()
    }

    segment_rows = []
    total_correct = 0
    total_words = 0
    completed_count = 0
    for segment in _flatten_listening_segments(task_payload):
        result = result_rows.get(segment["global_index"])
        repeat_result = repeat_rows.get(segment["global_index"])
        repeat_payload = _serialize_listening_repeat_result(repeat_result) if repeat_result else None
        hidden_indices = json.loads(result.hidden_word_indices) if result and result.hidden_word_indices else []
        answers = json.loads(result.answers_json) if result and result.answers_json else []
        pairs = []
        words = [w for w in segment["text"].split() if w]
        for pos, word_index in enumerate(hidden_indices):
            raw_word = words[word_index] if 0 <= word_index < len(words) else ""
            display_answer = re.sub(r"^[\W_]+|[\W_]+$", "", raw_word)
            student_answer = answers[pos] if pos < len(answers) else ""
            pairs.append({
                "index": word_index + 1,
                "answer": display_answer or raw_word,
                "student_answer": student_answer,
                "is_correct": (
                    re.sub(r"[^\w]", "", (student_answer or "").lower())
                    == re.sub(r"[^\w]", "", (display_answer or raw_word or "").lower())
                ),
            })

        if result and result.is_completed:
            completed_count += 1
            total_correct += int(result.correct_words or 0)
            total_words += int(result.total_words or 0)

        segment_rows.append({
            **segment,
            "result": result,
            "repeat_result": repeat_payload,
            "repeat_issues": _listening_repeat_word_issues(repeat_payload.get("words") or []) if repeat_payload else [],
            "hidden_indices": hidden_indices,
            "hidden_indices_display": [idx + 1 for idx in hidden_indices],
            "answers": answers,
            "answer_pairs": pairs,
        })

    total_segments = len(segment_rows)
    training_policy = task_training_policy(task)
    summary_accuracy = (
        None
        if training_policy["review_only"]
        else round(total_correct * 100.0 / total_words, 1)
        if total_words
        else float(task.accuracy or 0.0)
    )
    summary_completion = round(completed_count * 100.0 / total_segments, 1) if total_segments else float(task.completion_rate or 0.0)
    repeat_summary = _listening_repeat_summary(list(repeat_rows.values()), total_segments)

    return render_template(
        "tasks_listening_detail.html",
        task=task,
        exercise=task_payload,
        exercise_id=safe_id,
        segment_rows=segment_rows,
        summary={
            "completed_count": completed_count,
            "total_segments": total_segments,
            "accuracy": summary_accuracy,
            "completion_rate": summary_completion,
            "total_correct": total_correct,
            "total_words": total_words,
        },
        repeat_summary=repeat_summary,
        training_policy=training_policy,
    )


@app.post("/api/tasks/<int:tid>/review")
@login_required
def api_review_task(tid):
    """提交批改（图片+音频+文本）"""
    # 权限检查：只有老师、助教、管理员可以批改
    if current_user.role not in ["teacher", "assistant", "admin"]:
        return jsonify({"ok": False, "error": "no_permission"}), 403
    
    task = Task.query.get_or_404(tid)
    if blocked := reading_study_change_guard(task):
        return blocked
    
    # 1. Handle Image Upload(s) (Annotated) — supports multiple files
    feedback_files = request.files.getlist("feedback_image")
    if feedback_files:
        saved_paths = []
        for f in feedback_files:
            if f and f.filename:
                filename = f"feedback_img_{tid}_{uuid.uuid4().hex}.png"
                path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
                f.save(path)
                saved_paths.append(f"/uploads/{filename}")
        if saved_paths:
            # Store multiple paths joined by comma; first one also goes to feedback_image
            task.feedback_image = ",".join(saved_paths)
            
    # 2. Handle Audio Upload
    if "feedback_audio" in request.files:
        f = request.files["feedback_audio"]
        if f and f.filename:
            # Save original (likely webm)
            raw_filename = f"feedback_audio_{tid}_{uuid.uuid4().hex}.webm"
            raw_path = os.path.join(app.config["UPLOAD_FOLDER"], raw_filename)
            f.save(raw_path)
            
            # Convert to MP3 using ffmpeg
            mp3_filename = raw_filename.replace(".webm", ".mp3")
            mp3_path = os.path.join(app.config["UPLOAD_FOLDER"], mp3_filename)
            
            try:
                subprocess.run(
                    ["ffmpeg", "-i", raw_path, "-acodec", "libmp3lame", "-y", mp3_path],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
                task.feedback_audio = f"/uploads/{mp3_filename}"
                # Clean up webm file
                os.remove(raw_path)
            except Exception as e:
                current_app.logger.error(f"Audio conversion failed: {e}")

    # 3. Update Text Fields
    data = request.form
    if "accuracy" in data:
        try:
            task.accuracy = float(data["accuracy"])
        except:
            pass
    if "completion_rate" in data:
        try:
            task.completion_rate = float(data["completion_rate"])
        except:
            pass
    if "note" in data:
        task.note = data["note"]
        
    task.status = "done"
    _sync_plan_item_from_task(task)
    db.session.commit()
    
    return jsonify({"ok": True})


# ---- 计时会话：开始/结束 ----


@app.post("/api/session/start")
@login_required
def api_session_start():
    payload = request.get_json(silent=True) or {}
    task_id = payload.get("task_id")
    if task_id and getattr(current_user, "role", None) == User.ROLE_STUDENT:
        task = Task.query.get(task_id)
        if not practice_access.owns(task, practice_access.account_profile()):
            return jsonify({"ok": False, "error": "forbidden"}), 403
        blocked = _student_task_gate_response(task)
        if blocked:
            return blocked
    sess = StudySession(
        task_id=task_id,
        started_at=datetime.utcnow(),
        created_by=current_user.id
    )
    db.session.add(sess)

    # 若关联了任务：首次开始则写入 Task.started_at（仅当为空）
    if task_id:
        t = Task.query.get(task_id)
        if t and (t.created_by == current_user.id or current_user.role in ["admin", "assistant"]):
            if not t.started_at:
                t.started_at = sess.started_at

    db.session.commit()
    return jsonify({"ok": True, "session_id": sess.id, "started_at": sess.started_at.isoformat() + "Z"})

@app.post("/api/session/stop/<int:sid>")
@login_required
def api_session_stop(sid):
    sess = StudySession.query.get_or_404(sid)
    if sess.created_by != current_user.id and current_user.role not in ["admin", "assistant"]:
        return jsonify({"ok": False, "error": "no_permission"}), 403
    payload = request.get_json(silent=True) or {}
    seconds_hint = payload.get("seconds")
    if isinstance(seconds_hint, (int, float)):
        seconds_hint = max(0, int(seconds_hint))
    else:
        seconds_hint = None

    task = None
    if sess.task_id and getattr(current_user, "role", None) == User.ROLE_STUDENT:
        task = Task.query.get(sess.task_id)
        if not practice_access.owns(task, practice_access.account_profile()):
            return jsonify({"ok": False, "error": "forbidden"}), 403

    if not sess.ended_at:
        now = datetime.utcnow()
        if task is not None:
            try:
                assert_task_write_allowed(task, now)
            except TaskDateGateError as error:
                if not close_expired_task_session(sess, task, now):
                    return jsonify(gate_error_payload(error)), error.status_code
                ended_at = sess.ended_at
            else:
                ended_at = bounded_task_session_end(
                    task,
                    sess.started_at,
                    now,
                    seconds_hint,
                )
        else:
            ended_at = bounded_task_session_end(
                task,
                sess.started_at,
                now,
                seconds_hint,
            )
        if not sess.ended_at:
            sess.close(ended_at)
        # 若有关联任务则累加实际用时，并填写 ended_at（如未填）
        if sess.task_id:
            t = Task.query.get(sess.task_id)
            if t:
                t.actual_seconds = int((t.actual_seconds or 0) + (sess.seconds or 0))
                if not t.started_at:
                    t.started_at = sess.started_at
                t.ended_at = sess.ended_at  # 最后一次结束时间
                _sync_plan_item_from_task(t)
        db.session.commit()
    return jsonify({"ok": True, "session_id": sess.id, "seconds": sess.seconds or 0})
# ---- 设置任务的预计用时（分钟）----
@app.post("/api/tasks/<int:tid>/plan")
@login_required
def api_task_plan(tid):
    t = Task.query.get_or_404(tid)
    if t.created_by != current_user.id and current_user.role not in ["admin", "assistant"]:
        return jsonify({"ok": False, "error": "no_permission"}), 403
    data = request.get_json(silent=True) or {}
    try:
        pm = int(data.get("planned_minutes") or 0)
        t.planned_minutes = max(0, pm)
        _sync_plan_item_from_task(t)
        db.session.commit()
        return jsonify({"ok": True, "planned_minutes": t.planned_minutes})
    except Exception:
        return jsonify({"ok": False, "error": "invalid_planned"}), 400

# ---- 重置任务计时（清零实际用时与起止时间）----
@app.post("/api/tasks/<int:tid>/time_reset")
@login_required
def api_task_time_reset(tid):
    t = Task.query.get_or_404(tid)
    if t.created_by != current_user.id and current_user.role not in ["admin", "assistant"]:
        return jsonify({"ok": False, "error": "no_permission"}), 403
    t.actual_seconds = 0
    t.started_at = None
    t.ended_at = None
    if t.plan_item:
        t.plan_item.actual_seconds = 0
    _sync_plan_item_from_task(t)
    db.session.commit()
    return jsonify({"ok": True})


# ---- 批量添加任务 ----
@app.route("/bulk", methods=["GET", "POST"])
@login_required
def bulk_page():
    """
    批量添加任务：
    行格式： 学生名 | 类别 | 任务描述 | 备注(可选)
    例如：
    张三 | 基础-四级词汇 | 四级词汇 Day3
    李四 | 雅思-听力-精听 | TPO1 S3 精听 | 家里环境安静
    """
    preview = []
    msg = None

    if request.method == "POST":
        action = request.form.get("action")
        raw = (request.form.get("lines") or "").strip()
        date_str = request.form.get("date") or date.today().isoformat()
        status = request.form.get("status") or "pending"

        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        def parse_line(ln):
            parts = [p.strip() for p in ln.split("|")]
            if len(parts) == 1 and "｜" in ln:
                parts = [p.strip() for p in ln.split("｜")]
            while len(parts) < 3:
                parts.append("")
            student, category, detail, *rest = parts
            note = rest[0].strip() if rest else ""
            return student, category, detail, note

        if action == "preview":
            for ln in lines:
                s, c, d, n = parse_line(ln)
                if s and c and d:
                    preview.append({"student": s, "category": c, "detail": d, "note": n})
            if not preview:
                msg = "没有可预览的有效行（每行至少包含：学生 | 类别 | 任务描述）"

        elif action == "create":
            created = 0
            for ln in lines:
                s, c, d, n = parse_line(ln)
                if not (s and c and d):
                    continue
                plan_item = _create_plan_item_shadow_for_task(
                    student_name=s,
                    date_value=date_str,
                    category=c,
                    detail=d,
                    note=n,
                    status=status,
                    planned_minutes=0,
                    creator_id=current_user.id,
                )
                t = Task(
                    date=date_str,
                    student_name=s,
                    category=c,
                    detail=d,
                    status=status,
                    note=n,
                    created_by=current_user.id,
                    plan_item_id=plan_item.id,
                )
                record_assignment(t, plan_item)
                db.session.add(t)
                created += 1
            if created:
                db.session.commit()
                flash(f"已创建 {created} 条任务")
                return redirect(url_for("tasks_page"))
            else:
                msg = "没有可创建的有效行"

    return render_template("bulk.html",
                           today=date.today().isoformat(),
                           preview=preview,
                           msg=msg)

# ---- 学生任务汇总报告 ----

def _safe_report_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _extract_report_students():
    values = request.args.getlist("student")
    if not values:
        single = (request.args.get("student") or "").strip()
        if single:
            values = [single]
    cleaned = []
    seen = set()
    for val in values:
        name = (val or "").strip()
        if name and name not in seen:
            seen.add(name)
            cleaned.append(name)
    return cleaned


def _parse_report_filters():
    today = date.today()
    period_param = (request.args.get("period") or "").strip()
    if period_param in {"7", "14", "30"}:
        default_days = int(period_param)
    else:
        default_days = 7

    start_raw = (request.args.get("start") or "").strip()
    end_raw = (request.args.get("end") or "").strip()

    start_date = _safe_report_date(start_raw)
    end_date = _safe_report_date(end_raw)

    if not end_date:
        end_date = today
    if not start_date:
        start_date = end_date - timedelta(days=max(default_days, 1) - 1)

    if start_date > end_date:
        start_date, end_date = end_date, start_date

    period_value = period_param or str(default_days)
    if (start_raw and not period_param) or (end_raw and not period_param):
        period_value = "custom"

    return {
        "start": start_date,
        "end": end_date,
        "start_str": start_date.isoformat(),
        "end_str": end_date.isoformat(),
        "category": (request.args.get("category") or "").strip(),
        "students": _extract_report_students(),
        "period": period_value,
    }


def _iter_date_labels(start_date, end_date):
    labels = []
    current = start_date
    while current <= end_date:
        labels.append(current.isoformat())
        current += timedelta(days=1)
    return labels


def _query_report_tasks(filters):
    q = Task.query
    if filters.get("start"):
        q = q.filter(Task.date >= filters["start_str"])
    if filters.get("end"):
        q = q.filter(Task.date <= filters["end_str"])
    if filters.get("category"):
        q = q.filter(Task.category == filters["category"])
    if filters.get("students"):
        q = q.filter(Task.student_name.in_(filters["students"]))
    return q.order_by(Task.date.asc()).all()


def _available_report_students():
    rows = (
        db.session.query(Task.student_name)
        .filter(Task.student_name.isnot(None))
        .filter(Task.student_name != "")
        .distinct()
        .order_by(Task.student_name.asc())
        .all()
    )
    return [row[0] for row in rows]


def _build_report_payload(tasks, filters):
    summary_map = defaultdict(
        lambda: {
            "total": 0,
            "pending": 0,
            "progress": 0,
            "done": 0,
            "planned_minutes_sum": 0,
            "actual_seconds_sum": 0,
            "first_date": None,
            "last_date": None,
            "accuracy_sum": 0.0,
            "accuracy_count": 0,
            "completion_sum": 0.0,
            "completion_count": 0,
        }
    )

    daily_counts = defaultdict(lambda: {"total": 0, "pending": 0, "progress": 0, "done": 0})
    category_daily_minutes = defaultdict(lambda: defaultdict(float))
    category_totals = defaultdict(float)
    accuracy_by_category = defaultdict(lambda: {"sum": 0.0, "count": 0})

    completion_values = []
    accuracy_values = []
    actual_seconds_total = 0
    planned_minutes_total = 0
    total_done = 0

    for task in tasks:
        student = (task.student_name or "").strip() or "未填写学生"
        status = (task.status or "pending").lower()
        if status not in {"pending", "progress", "done"}:
            status = "pending"

        planned_minutes = max(0, int(task.planned_minutes or 0))
        actual_seconds = max(0, int(task.actual_seconds or 0))
        actual_minutes = actual_seconds / 60.0

        completion = task.completion_rate
        if completion is None and planned_minutes > 0:
            completion = (actual_minutes / planned_minutes) * 100.0
        if completion is not None:
            completion = round(float(completion), 1)
            completion_values.append(completion)

        accuracy = task.accuracy
        if accuracy is not None:
            accuracy = round(float(accuracy), 1)
            accuracy_values.append(accuracy)

        entry = summary_map[student]
        entry["total"] += 1
        entry[status] += 1
        entry["planned_minutes_sum"] += planned_minutes
        entry["actual_seconds_sum"] += actual_seconds

        if accuracy is not None:
            entry["accuracy_sum"] += accuracy
            entry["accuracy_count"] += 1
        if completion is not None:
            entry["completion_sum"] += completion
            entry["completion_count"] += 1

        task_date_obj = _safe_report_date(task.date)
        if task_date_obj:
            date_key = task_date_obj.isoformat()
            stats = daily_counts[date_key]
            stats["total"] += 1
            stats[status] += 1

            category = (task.category or "").strip() or "未分类"
            category_daily_minutes[category][date_key] += actual_minutes
            category_totals[category] += actual_minutes

            if accuracy is not None:
                cat_acc = accuracy_by_category[category]
                cat_acc["sum"] += accuracy
                cat_acc["count"] += 1

            if entry["first_date"] is None or date_key < entry["first_date"]:
                entry["first_date"] = date_key
            if entry["last_date"] is None or date_key > entry["last_date"]:
                entry["last_date"] = date_key

        actual_seconds_total += actual_seconds
        planned_minutes_total += planned_minutes
        if status == "done":
            total_done += 1

    summary = []
    for student, data in summary_map.items():
        total = data["total"]
        actual_minutes_sum = round(data["actual_seconds_sum"] / 60.0, 1)
        avg_planned = round(data["planned_minutes_sum"] / total, 1) if total else 0.0
        avg_actual = round(actual_minutes_sum / total, 1) if total else 0.0
        done_rate = round(data["done"] * 100.0 / total, 1) if total else 0.0
        avg_accuracy = (
            round(data["accuracy_sum"] / data["accuracy_count"], 1)
            if data["accuracy_count"]
            else 0.0
        )
        avg_completion = (
            round(data["completion_sum"] / data["completion_count"], 1)
            if data["completion_count"]
            else None
        )
        summary.append(
            {
                "student": student,
                "total": total,
                "pending": data["pending"],
                "progress": data["progress"],
                "done": data["done"],
                "done_rate": done_rate,
                "avg_completion": avg_completion,
                "avg_accuracy": avg_accuracy,
                "planned_minutes_sum": data["planned_minutes_sum"],
                "actual_minutes_sum": actual_minutes_sum,
                "avg_planned": avg_planned,
                "avg_actual": avg_actual,
                "first_date": data["first_date"],
                "last_date": data["last_date"],
            }
        )

    summary.sort(key=lambda r: (-r["done_rate"], -r["total"], r["student"]))

    totals = {
        "students": len(summary_map),
        "tasks": len(tasks),
        "planned_minutes_sum": planned_minutes_total,
        "actual_minutes_sum": round(actual_seconds_total / 60.0, 1),
        "done": total_done,
        "avg_completion": (
            round(sum(completion_values) / len(completion_values), 1)
            if completion_values
            else None
        ),
        "avg_accuracy": (
            round(sum(accuracy_values) / len(accuracy_values), 1) if accuracy_values else None
        ),
    }

    date_labels = _iter_date_labels(filters["start"], filters["end"])
    daily_task_chart = {
        "labels": date_labels,
        "datasets": {
            "assigned": [daily_counts.get(day, {}).get("total", 0) for day in date_labels],
            "completed": [daily_counts.get(day, {}).get("done", 0) for day in date_labels],
            "inProgress": [daily_counts.get(day, {}).get("progress", 0) for day in date_labels],
            "pending": [daily_counts.get(day, {}).get("pending", 0) for day in date_labels],
        },
    }

    sorted_categories = sorted(
        category_totals.items(), key=lambda item: item[1], reverse=True
    )
    top_categories = [cat for cat, _ in sorted_categories[:5]]
    category_datasets = []
    for cat in top_categories:
        date_map = category_daily_minutes[cat]
        category_datasets.append(
            {"label": cat, "data": [round(date_map.get(day, 0.0), 2) for day in date_labels]}
        )
    if len(sorted_categories) > len(top_categories):
        other_by_date = {day: 0.0 for day in date_labels}
        for cat, _total in sorted_categories[len(top_categories) :]:
            for day, minutes in category_daily_minutes[cat].items():
                other_by_date[day] = other_by_date.get(day, 0.0) + minutes
        category_datasets.append(
            {"label": "其他", "data": [round(other_by_date.get(day, 0.0), 2) for day in date_labels]}
        )

    category_share_labels = [cat for cat, _ in sorted_categories[:5]]
    category_share_data = [round(total, 2) for _, total in sorted_categories[:5]]
    if len(sorted_categories) > 5:
        other_total = sum(total for _, total in sorted_categories[5:])
        category_share_labels.append("其他")
        category_share_data.append(round(other_total, 2))

    accuracy_by_student_labels = [row["student"] for row in summary]
    accuracy_by_student_data = [row["avg_accuracy"] for row in summary]

    accuracy_by_category_labels = []
    accuracy_by_category_data = []
    for cat, stats in sorted(accuracy_by_category.items(), key=lambda item: item[0]):
        if stats["count"]:
            accuracy_by_category_labels.append(cat)
            accuracy_by_category_data.append(round(stats["sum"] / stats["count"], 1))

    total_hours = round(actual_seconds_total / 3600.0, 2)
    day_count = max(1, len(date_labels))
    avg_daily_hours = round(total_hours / day_count, 2) if day_count else 0.0
    avg_completion_rate = totals["avg_completion"]
    if avg_completion_rate is None:
        avg_completion_rate = (
            round(total_done * 100.0 / len(tasks), 1) if tasks else 0.0
        )

    top_category = None
    if sorted_categories:
        cat_name, minutes = sorted_categories[0]
        top_category = {
            "name": cat_name,
            "hours": round(minutes / 60.0, 2),
        }

    cards = {
        "total_tasks": len(tasks),
        "completed_tasks": total_done,
        "avg_completion_rate": avg_completion_rate,
        "total_hours": total_hours,
        "avg_daily_hours": avg_daily_hours,
        "top_category": top_category,
        "avg_accuracy": totals["avg_accuracy"] or 0.0,
        "total_students": totals["students"],
    }

    return {
        "filters": {
            "start": filters["start_str"],
            "end": filters["end_str"],
            "category": filters.get("category"),
            "students": filters.get("students", []),
            "period": filters.get("period"),
        },
        "summary": summary,
        "totals": totals,
        "cards": cards,
        "charts": {
            "dailyTasks": daily_task_chart,
            "dailyCategoryMinutes": {"labels": date_labels, "datasets": category_datasets},
            "categoryShare": {"labels": category_share_labels, "data": category_share_data},
            "accuracyByStudent": {
                "labels": accuracy_by_student_labels,
                "data": accuracy_by_student_data,
            },
            "accuracyByCategory": {
                "labels": accuracy_by_category_labels,
                "data": accuracy_by_category_data,
            },
        },
        "availableStudents": _available_report_students(),
        "dateLabels": date_labels,
        "hasData": bool(tasks),
    }


def _available_stage_report_students():
    return (
        StudentProfile.query.filter(StudentProfile.is_deleted.is_(False))
        .order_by(StudentProfile.full_name.asc())
        .all()
    )


def _parse_stage_report_filters(students):
    today = date.today()
    start_raw = (request.args.get("start") or "").strip()
    end_raw = (request.args.get("end") or "").strip()
    start_date = _safe_report_date(start_raw)
    end_date = _safe_report_date(end_raw)

    if not end_date:
        end_date = today
    if not start_date:
        start_date = end_date - timedelta(days=59)
    if start_date > end_date:
        start_date, end_date = end_date, start_date

    selected_student_id = request.args.get("student_id", type=int)
    student_ids = {student.id for student in students}
    if selected_student_id not in student_ids:
        selected_student_id = students[0].id if students else None

    return {
        "student_id": selected_student_id,
        "start": start_date,
        "end": end_date,
        "start_str": start_date.isoformat(),
        "end_str": end_date.isoformat(),
    }


def _mastery_label(score_value: float) -> str:
    if score_value >= 0.85:
        return "掌握较好"
    if score_value >= 0.65:
        return "基本掌握"
    return "需重点提升"


def _build_stage_report_payload(student: StudentProfile, start_date: date, end_date: date):
    items = (
        PlanItem.query.join(StudyPlan)
        .filter(
            StudyPlan.student_id == student.id,
            StudyPlan.plan_date >= start_date,
            StudyPlan.plan_date <= end_date,
            StudyPlan.is_deleted.is_(False),
            PlanItem.is_deleted.is_(False),
        )
        .options(joinedload(PlanItem.plan))
        .order_by(StudyPlan.plan_date.asc(), PlanItem.order_index.asc())
        .all()
    )
    item_ids = {item.id for item in items}
    legacy_filters = [
        Task.student_name == student.full_name,
        Task.date >= start_date.isoformat(),
        Task.date <= end_date.isoformat(),
    ]
    if item_ids:
        legacy_filters.append(
            or_(
                Task.plan_item_id.is_(None),
                ~Task.plan_item_id.in_(item_ids),
            )
        )
    legacy_tasks = (
        Task.query.filter(*legacy_filters)
        .order_by(Task.date.asc(), Task.id.asc())
        .all()
    )
    represented_counts = defaultdict(int)
    for item in items:
        represented_counts[
            (
                item.plan.plan_date.isoformat() if item.plan and item.plan.plan_date else "",
                item.exam_system or "",
                item.module or "",
                item.task_name or "",
                item.custom_title or "",
                item.instructions or "",
            )
        ] += 1
    deduped_legacy_tasks = []
    for task in legacy_tasks:
        if task.plan_item_id in item_ids:
            continue
        exam_system, module, task_name = _normalize_task_category(task.category)
        task_key = (
            task.date or "",
            exam_system or "",
            module or "",
            task_name or "",
            task.detail or "",
            task.note or "",
        )
        if represented_counts[task_key] > 0:
            represented_counts[task_key] -= 1
            continue
        deduped_legacy_tasks.append(task)
    legacy_tasks = deduped_legacy_tasks

    module_map = defaultdict(
        lambda: {
            "planned_minutes": 0,
            "actual_minutes": 0,
            "approved": 0,
            "partial": 0,
            "rejected": 0,
            "pending": 0,
            "total": 0,
            "contents": [],
            "content_seen": set(),
            "mastery_sum": 0.0,
            "mastery_count": 0,
        }
    )

    for item in items:
        module = (item.module or "").strip() or "未分类"
        row = module_map[module]
        row["total"] += 1
        row["planned_minutes"] += int(item.planned_minutes or 0)
        row["actual_minutes"] += int((item.actual_seconds or 0) / 60) + int(item.manual_minutes or 0)

        review_status = item.review_status or PlanItem.REVIEW_PENDING
        mastery_value = 0.35
        if review_status == PlanItem.REVIEW_APPROVED:
            row["approved"] += 1
            mastery_value = 1.0
        elif review_status == PlanItem.REVIEW_PARTIAL:
            row["partial"] += 1
            mastery_value = 0.65
        elif review_status == PlanItem.REVIEW_REJECTED:
            row["rejected"] += 1
            mastery_value = 0.2
        else:
            row["pending"] += 1

        row["mastery_sum"] += mastery_value
        row["mastery_count"] += 1

        content_name = (item.custom_title or item.task_name or "").strip()
        if (
            content_name
            and content_name not in row["content_seen"]
            and len(row["contents"]) < 8
        ):
            row["contents"].append(content_name)
            row["content_seen"].add(content_name)

    for task in legacy_tasks:
        raw_category = (task.category or "").strip() or "未分类"
        parts = [part for part in raw_category.split("-") if part]
        module = parts[1] if len(parts) >= 2 else parts[0]
        row = module_map[module]
        row["total"] += 1
        row["planned_minutes"] += int(task.planned_minutes or 0)
        row["actual_minutes"] += int((task.actual_seconds or 0) / 60)

        task_status = (task.status or "pending").lower()
        status_value = 0.2
        if task_status == "done":
            row["approved"] += 1
            status_value = 0.85
        elif task_status == "progress" or task_status == "in_progress":
            row["partial"] += 1
            status_value = 0.55
        else:
            row["pending"] += 1

        accuracy_value = float(task.accuracy or 0.0)
        if accuracy_value > 0:
            status_value = max(status_value, min(1.0, accuracy_value / 100.0))
        row["mastery_sum"] += status_value
        row["mastery_count"] += 1

        content_name = (task.detail or raw_category).strip()
        if (
            content_name
            and content_name not in row["content_seen"]
            and len(row["contents"]) < 8
        ):
            row["contents"].append(content_name)
            row["content_seen"].add(content_name)

    subject_rows = []
    for module, row in module_map.items():
        total = row["total"]
        reviewed = row["approved"] + row["partial"] + row["rejected"]
        mastery_score = (row["mastery_sum"] / row["mastery_count"]) if row["mastery_count"] else 0.0
        review_rate = round(reviewed * 100.0 / total, 1) if total else 0.0
        execution_rate = (
            round(row["actual_minutes"] * 100.0 / row["planned_minutes"], 1)
            if row["planned_minutes"] > 0
            else 0.0
        )
        mastery_text = _mastery_label(mastery_score)
        content_text = "、".join(row["contents"]) if row["contents"] else "暂无任务记录"
        if mastery_score >= 0.85:
            teacher_comment = "任务完成质量稳定，可进入更高难度训练。"
        elif mastery_score >= 0.65:
            teacher_comment = "已具备基础能力，建议通过限时训练提升稳定性。"
        else:
            teacher_comment = "建议先补基础再提速，优先解决高频错误。"

        subject_rows.append(
            {
                "module": module,
                "content_text": content_text,
                "planned_minutes": row["planned_minutes"],
                "actual_minutes": row["actual_minutes"],
                "review_rate": review_rate,
                "execution_rate": execution_rate,
                "mastery_score": round(mastery_score * 100, 1),
                "mastery_label": mastery_text,
                "teacher_comment": teacher_comment,
            }
        )

    subject_rows.sort(key=lambda entry: entry["planned_minutes"], reverse=True)

    total_items = len(items) + len(legacy_tasks)
    reviewed_items = sum(
        1
        for item in items
        if item.review_status
        in (PlanItem.REVIEW_APPROVED, PlanItem.REVIEW_PARTIAL, PlanItem.REVIEW_REJECTED)
    ) + sum(
        1 for task in legacy_tasks if (task.status or "").lower() in {"done", "progress", "in_progress"}
    )
    planned_total = sum(row["planned_minutes"] for row in subject_rows)
    actual_total = sum(row["actual_minutes"] for row in subject_rows)
    stage_completion_rate = round(reviewed_items * 100.0 / total_items, 1) if total_items else 0.0
    avg_mastery = (
        round(sum(row["mastery_score"] for row in subject_rows) / len(subject_rows), 1)
        if subject_rows
        else 0.0
    )

    phase_score_records = (
        ScoreRecord.query.filter(
            ScoreRecord.student_id == student.id,
            ScoreRecord.is_deleted.is_(False),
            ScoreRecord.taken_on >= start_date,
            ScoreRecord.taken_on <= end_date,
        )
        .order_by(ScoreRecord.taken_on.desc())
        .all()
    )
    recent_score_records = (
        ScoreRecord.query.filter(
            ScoreRecord.student_id == student.id,
            ScoreRecord.is_deleted.is_(False),
        )
        .order_by(ScoreRecord.taken_on.desc())
        .limit(5)
        .all()
    )
    score_records = phase_score_records or recent_score_records
    score_scope_label = "阶段内模考/测评分数" if phase_score_records else "近期模考/测评分数（阶段内暂无）"

    ordered_for_estimate = sorted(
        [record for record in recent_score_records if record.total_score is not None],
        key=lambda record: record.taken_on,
    )
    latest_score = ordered_for_estimate[-1].total_score if ordered_for_estimate else None
    predicted_score = None
    prediction_basis = "暂无可用分数记录"
    if latest_score is not None:
        if len(ordered_for_estimate) >= 2:
            latest_delta = ordered_for_estimate[-1].total_score - ordered_for_estimate[-2].total_score
            predicted_score = round(ordered_for_estimate[-1].total_score + latest_delta * 0.5, 1)
            prediction_basis = "基于最近两次总分趋势做线性外推"
        else:
            predicted_score = round(ordered_for_estimate[-1].total_score, 1)
            prediction_basis = "仅有一次分数记录，预估分等于最近分数"

    weak_subjects = sorted(subject_rows, key=lambda row: row["mastery_score"])
    focus_points = []
    for row in weak_subjects[:2]:
        focus_points.append(
            f"{row['module']}：当前{row['mastery_label']}，建议围绕“{row['content_text'].split('、')[0]}”做专项强化。"
        )
    if not focus_points and subject_rows:
        focus_points.append(f"{subject_rows[0]['module']}：保持当前训练节奏，逐步提高题目难度。")
    if not focus_points:
        focus_points.append("当前阶段暂无任务记录，建议先制定分学科的周计划。")

    suggestions = []
    if stage_completion_rate < 70:
        suggestions.append("优先提高作业提交和审核通过率，建议固定每日提交时段。")
    if planned_total > 0 and actual_total < planned_total * 0.75:
        suggestions.append("实际学习时长偏低，建议每周增加 2-3 次限时训练。")
    if avg_mastery < 70:
        suggestions.append("先补薄弱知识点再做套题，避免无效刷题。")
    if not suggestions:
        suggestions.append("保持当前节奏，下一阶段重点放在稳定输出和错题复盘。")

    if total_items == 0:
        stage_overall_comment = "该阶段暂无学习任务数据，建议先补充阶段计划后再出具报告。"
    elif stage_completion_rate >= 85 and avg_mastery >= 75:
        stage_overall_comment = "该阶段执行度和掌握度整体良好，可在下一阶段提高难度并增加综合训练。"
    elif stage_completion_rate >= 70:
        stage_overall_comment = "该阶段整体达标，但学科表现存在差异，建议对薄弱模块做专项提分。"
    else:
        stage_overall_comment = "该阶段执行度偏低，建议先修复学习节奏与提交习惯，再推进冲分训练。"

    return {
        "student": student,
        "start_date": start_date,
        "end_date": end_date,
        "subject_rows": subject_rows,
        "score_records": score_records,
        "score_scope_label": score_scope_label,
        "total_items": total_items,
        "reviewed_items": reviewed_items,
        "planned_total": planned_total,
        "actual_total": actual_total,
        "stage_completion_rate": stage_completion_rate,
        "avg_mastery": avg_mastery,
        "latest_score": latest_score,
        "predicted_score": predicted_score,
        "prediction_basis": prediction_basis,
        "focus_points": focus_points,
        "suggestions": suggestions,
        "stage_overall_comment": stage_overall_comment,
    }


def _serialize_score_record(score: ScoreRecord) -> dict:
    return {
        "taken_on": score.taken_on.isoformat() if score.taken_on else "",
        "assessment_name": score.assessment_name,
        "total_score": score.total_score,
        "component_scores": score.component_scores or {},
        "notes": score.notes or "",
    }


def _build_stage_report_data(student: StudentProfile, start_date: date, end_date: date) -> dict:
    payload = _build_stage_report_payload(student, start_date, end_date)
    next_stage_plan_text = "\n".join(payload["focus_points"] + payload["suggestions"]).strip()
    return {
        "subject_rows": payload["subject_rows"],
        "score_scope_label": payload["score_scope_label"],
        "score_records": [_serialize_score_record(score) for score in payload["score_records"]],
        "total_items": payload["total_items"],
        "reviewed_items": payload["reviewed_items"],
        "planned_total": payload["planned_total"],
        "actual_total": payload["actual_total"],
        "stage_completion_rate": payload["stage_completion_rate"],
        "avg_mastery": payload["avg_mastery"],
        "latest_score": payload["latest_score"],
        "predicted_score": payload["predicted_score"],
        "prediction_basis": payload["prediction_basis"],
        "class_summary_rows": _default_class_summary_rows(),
        "class_summary_text": "",
        "mock_review_rows": _default_mock_review_rows(),
        "next_stage_plan_text": next_stage_plan_text,
        "focus_points_text": "\n".join(payload["focus_points"]),
        "suggestions_text": "\n".join(payload["suggestions"]),
        "overall_comment": payload["stage_overall_comment"],
    }


def _stage_report_title(student: StudentProfile, start_date: date, end_date: date) -> str:
    return f"{student.full_name} 阶段学习报告 ({start_date.isoformat()} 至 {end_date.isoformat()})"


def _default_class_summary_rows(existing_rows=None):
    subjects = ["听力", "口语", "阅读", "写作"]
    existing_map = {}
    for row in existing_rows or []:
        subject = (row.get("subject") or "").strip()
        if subject:
            existing_map[subject] = row.get("summary") or ""
    return [{"subject": subject, "summary": existing_map.get(subject, "")} for subject in subjects]


def _class_rows_from_legacy_text(raw_text: str):
    """Best-effort parser for old single-text class summary content."""
    rows = _default_class_summary_rows()
    if not raw_text:
        return rows

    subject_set = {row["subject"] for row in rows}
    mapping = {row["subject"]: "" for row in rows}
    lines = [line.strip() for line in str(raw_text).splitlines() if line.strip()]
    current_subject = None

    for line in lines:
        matched = None
        for subject in subject_set:
            if line.startswith(subject + "：") or line.startswith(subject + ":"):
                matched = subject
                payload = line.split("：", 1)[1] if "：" in line else line.split(":", 1)[1]
                mapping[subject] = payload.strip()
                current_subject = subject
                break
        if matched:
            continue
        if current_subject:
            if mapping[current_subject]:
                mapping[current_subject] += "\n" + line
            else:
                mapping[current_subject] = line

    return [{"subject": row["subject"], "summary": mapping.get(row["subject"], "")} for row in rows]


def _default_mock_review_rows(existing_rows=None):
    subjects = ["听力", "口语", "阅读", "写作"]
    existing_map = {}
    for row in existing_rows or []:
        subject = (row.get("subject") or "").strip()
        if subject:
            existing_map[subject] = row

    rows = []
    for subject in subjects:
        found = existing_map.get(subject, {})
        rows.append(
            {
                "subject": subject,
                "accuracy_rate": (found.get("accuracy_rate") or "").strip()
                if isinstance(found.get("accuracy_rate"), str)
                else (str(found.get("accuracy_rate")) if found.get("accuracy_rate") is not None else ""),
                "mock_score": (found.get("mock_score") or "").strip()
                if isinstance(found.get("mock_score"), str)
                else (str(found.get("mock_score")) if found.get("mock_score") is not None else ""),
                "teacher_comment": (found.get("teacher_comment") or "").strip(),
            }
        )
    return rows


@app.route("/report", methods=["GET"])
@login_required
def report_page():
    filters = _parse_report_filters()
    tasks = _query_report_tasks(filters)
    payload = _build_report_payload(tasks, filters)
    return render_template(
        "report.html",
        report_payload=payload,
        summary=payload["summary"],
        totals=payload["totals"],
        filters=payload["filters"],
    )


@app.route("/report/student-view", methods=["GET"])
@login_required
def report_student_view():
    filters = _parse_report_filters()
    available_students = _available_report_students()
    selected = filters["students"][0] if filters["students"] else None
    if not selected and available_students:
        selected = available_students[0]
        filters["students"] = [selected]
    elif selected:
        filters["students"] = [selected]

    tasks = _query_report_tasks(filters) if selected else []
    payload = _build_report_payload(tasks, filters)

    student_summary = payload["summary"][0] if payload["summary"] else None
    submission_map = {
        row.task_id: row
        for row in ListeningTestSubmission.query.filter(
            ListeningTestSubmission.task_id.in_([task.id for task in tasks] or [0])
        ).all()
    }
    reading_submission_map = {
        row.task_id: row
        for row in ReadingTestSubmission.query.filter(
            ReadingTestSubmission.task_id.in_([task.id for task in tasks] or [0])
        ).all()
    }
    records = [
        {
            "id": task.id,
            "date": task.date,
            "category": task.category,
            "detail": task.detail,
            "status": task.status,
            "planned_minutes": int(task.planned_minutes or 0),
            "actual_minutes": round(int(task.actual_seconds or 0) / 60.0, 1),
            "completion_rate": float(task.completion_rate)
            if task.completion_rate is not None
            else None,
            "accuracy": float(task.accuracy or 0.0),
            "listening_test": _serialize_listening_test_submission(
                submission_map.get(task.id)
            ),
            "reading_test": _serialize_reading_test_submission(
                reading_submission_map.get(task.id)
            ),
            "note": task.note or "",
        }
        for task in tasks
    ]
    records.sort(key=lambda row: row["date"] or "", reverse=True)

    return render_template(
        "report_student.html",
        selected_student=selected,
        report_payload=payload,
        student_summary=student_summary,
        student_records=records,
        available_students=available_students,
    )


# ---- JSON: 汇总统计报告（所有学生）----
@app.get("/api/report/summary")
@login_required
def api_report_summary():
    filters = _parse_report_filters()
    tasks = _query_report_tasks(filters)
    payload = _build_report_payload(tasks, filters)
    return jsonify({"ok": True, "data": payload})


# ---- JSON: 单个学生的详细任务曲线 ----
@app.get("/api/report/student/<name>")
@login_required
def api_report_student(name):
    filters = _parse_report_filters()
    filters["students"] = [name]
    tasks = _query_report_tasks(filters)
    payload = _build_report_payload(tasks, filters)
    submission_map = {
        row.task_id: row
        for row in ListeningTestSubmission.query.filter(
            ListeningTestSubmission.task_id.in_([task.id for task in tasks] or [0])
        ).all()
    }
    reading_submission_map = {
        row.task_id: row
        for row in ReadingTestSubmission.query.filter(
            ReadingTestSubmission.task_id.in_([task.id for task in tasks] or [0])
        ).all()
    }
    records = [
        {
            "id": task.id,
            "date": task.date,
            "category": task.category,
            "detail": task.detail,
            "status": task.status,
            "planned": int(task.planned_minutes or 0),
            "actual": round(int(task.actual_seconds or 0) / 60.0, 1),
            "completion_rate": float(task.completion_rate)
            if task.completion_rate is not None
            else None,
            "accuracy": float(task.accuracy or 0.0),
            "listening_test": _serialize_listening_test_submission(
                submission_map.get(task.id)
            ),
            "reading_test": _serialize_reading_test_submission(
                reading_submission_map.get(task.id)
            ),
            "note": task.note,
        }
        for task in tasks
    ]
    return jsonify({"ok": True, "student": name, "records": records, "summary": payload})


@app.get("/api/report")
@login_required
def api_report():
    filters = _parse_report_filters()
    tasks = _query_report_tasks(filters)
    payload = _build_report_payload(tasks, filters)
    return jsonify({"ok": True, "data": payload})

# ---- 导出汇总报告为 Excel（含完成率与平均正确率）----
from io import BytesIO
from flask import send_file
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

try:
    from weasyprint import HTML, CSS
except ImportError:  # pragma: no cover - optional dependency
    HTML = None
    CSS = None

@app.route("/report/export", methods=["GET"])
@login_required
def export_report_excel():
    filters = _parse_report_filters()
    tasks = _query_report_tasks(filters)
    payload = _build_report_payload(tasks, filters)

    selected_students = payload["filters"].get("students") or []
    single_student = selected_students[0] if len(selected_students) == 1 else None
    if selected_students:
        tasks = [
            task
            for task in tasks
            if ((task.student_name or "").strip() or "未填写学生") in selected_students
        ]

    wb = Workbook()
    summary_ws = wb.active
    summary_ws.title = f"{single_student}-汇总" if single_student else "汇总"

    summary_headers = [
        "学生",
        "任务总数",
        "未开始",
        "进行中",
        "已完成",
        "完成率 (%)",
        "平均完成率 (%)",
        "平均正确率 (%)",
        "计划用时 (分钟)",
        "实际用时 (分钟)",
    ]
    summary_ws.append(summary_headers)

    header_font = Font(bold=True)
    header_alignment = Alignment(horizontal="center")
    for cell in summary_ws[1]:
        cell.font = header_font
        cell.alignment = header_alignment

    summary_rows = payload["summary"]
    if selected_students:
        summary_rows = [
            row for row in summary_rows if row["student"] in selected_students
        ]

    for row in summary_rows:
        avg_completion = row.get("avg_completion")
        summary_ws.append(
            [
                row["student"],
                row["total"],
                row["pending"],
                row["progress"],
                row["done"],
                row["done_rate"],
                avg_completion if avg_completion is not None else "",
                row["avg_accuracy"],
                row["planned_minutes_sum"],
                row["actual_minutes_sum"],
            ]
        )

    for column in summary_ws.columns:
        max_len = max(len(str(cell.value)) if cell.value is not None else 0 for cell in column)
        summary_ws.column_dimensions[column[0].column_letter].width = min(max_len + 2, 40)

    detail_title = f"{single_student}-任务明细" if single_student else "任务明细"
    detail_ws = wb.create_sheet(detail_title)
    detail_headers = [
        "学生",
        "日期",
        "类别",
        "任务",
        "状态",
        "计划 (分钟)",
        "实际 (分钟)",
        "完成率 (%)",
        "正确率 (%)",
        "备注",
    ]
    detail_ws.append(detail_headers)
    for cell in detail_ws[1]:
        cell.font = header_font
        cell.alignment = header_alignment

    for task in tasks:
        detail_ws.append(
            [
                (task.student_name or "").strip() or "未填写学生",
                task.date,
                task.category or "",
                task.detail or "",
                task.status or "",
                int(task.planned_minutes or 0),
                round(int(task.actual_seconds or 0) / 60.0, 1),
                float(task.completion_rate) if task.completion_rate is not None else "",
                float(task.accuracy or 0.0),
                task.note or "",
            ]
        )

    for column in detail_ws.columns:
        max_len = max(len(str(cell.value)) if cell.value is not None else 0 for cell in column)
        detail_ws.column_dimensions[column[0].column_letter].width = min(max_len + 2, 60)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"report_{date.today().isoformat()}.xlsx"
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/report/export/pdf", methods=["GET"])
@login_required
def export_report_pdf():
    if HTML is None or CSS is None:
        flash("服务器未安装 PDF 导出依赖（weasyprint），请联系管理员。")
        referrer = request.referrer or url_for("report_page")
        return redirect(referrer)

    filters = _parse_report_filters()
    tasks = _query_report_tasks(filters)
    payload = _build_report_payload(tasks, filters)

    selected_students = payload["filters"].get("students") or []
    single_student = selected_students[0] if len(selected_students) == 1 else None

    summary_rows = payload["summary"]
    if selected_students:
        summary_rows = [
            row for row in summary_rows if row["student"] in selected_students
        ]
        tasks = [
            task
            for task in tasks
            if ((task.student_name or "").strip() or "未填写学生") in selected_students
        ]

    task_rows = [
        {
            "student": (task.student_name or "").strip() or "未填写学生",
            "date": task.date,
            "category": task.category or "",
            "detail": task.detail or "",
            "status": task.status or "",
            "planned_minutes": int(task.planned_minutes or 0),
            "actual_minutes": round(int(task.actual_seconds or 0) / 60.0, 1),
            "completion_rate": (
                f"{float(task.completion_rate):.1f}%"
                if task.completion_rate is not None
                else "—"
            ),
            "accuracy": (
                f"{float(task.accuracy or 0.0):.1f}%"
                if task.accuracy is not None
                else "0.0%"
            ),
            "note": task.note or "",
        }
        for task in tasks
    ]

    generated_at = datetime.now()
    html = render_template(
        "report_pdf.html",
        generated_at=generated_at,
        filters=payload["filters"],
        cards=payload["cards"],
        summary=summary_rows,
        tasks=task_rows,
        selected_students=selected_students,
        single_student=single_student,
    )

    css = CSS(
        string="""
@page {
  size: A4;
  margin: 20mm 16mm 22mm 16mm;
  @top-center {
    content: "Sage Path 学习管理系统";
    font-size: 8pt;
    color: #5f6c7b;
    padding-bottom: 3mm;
    border-bottom: 1px solid #e0e6ed;
  }
  @bottom-center {
    content: "第 " counter(page) " 页，共 " counter(pages) " 页";
    font-size: 8pt;
    color: #5f6c7b;
  }
}

/* Base Styles */
body {
  font-family: 'Noto Sans CJK SC', 'WenQuanYi Zen Hei', 'WenQuanYi Micro Hei', sans-serif;
  color: #1f2d3d;
  font-size: 10pt;
  line-height: 1.5;
}

/* Header Section with Logo */
.header-section {
  display: flex;
  align-items: center;
  margin-bottom: 8mm;
  padding-bottom: 5mm;
  border-bottom: 3px solid #2F8E87;
}

.logo-container {
  margin-right: 6mm;
}

.logo {
  width: 50px;
  height: 50px;
  object-fit: contain;
  border-radius: 8px;
}

.title-group {
  flex: 1;
}

h1 {
  font-size: 22pt;
  margin: 0 0 2mm;
  color: #2F8E87;
  font-weight: 700;
  letter-spacing: 0.5px;
}

.title-underline {
  width: 60px;
  height: 3px;
  background: linear-gradient(90deg, #2F8E87 0%, #5FBAB4 100%);
  border-radius: 2px;
}

/* Meta Information */
.meta {
  background: #f8fafa;
  padding: 4mm;
  border-radius: 8px;
  border-left: 3px solid #2F8E87;
  margin-bottom: 6mm;
  font-size: 9.5pt;
}

.meta-row {
  margin-bottom: 2mm;
}

.meta-row:last-child {
  margin-bottom: 0;
}

.meta-label {
  font-weight: 600;
  color: #2F8E87;
}

/* Section Divider */
.section-divider {
  height: 2px;
  background: linear-gradient(90deg, #2F8E87 0%, transparent 100%);
  margin: 6mm 0;
}

/* Cards */
.cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 4mm;
  margin-bottom: 6mm;
}

.card {
  border: 1px solid #d1e7e5;
  border-radius: 10px;
  padding: 5mm;
  background: linear-gradient(135deg, #ffffff 0%, #f9fdfc 100%);
  box-shadow: 0 2px 4px rgba(47, 142, 135, 0.08);
  text-align: center;
}

.card-icon {
  font-size: 20pt;
  margin-bottom: 2mm;
}

.card-content {
  text-align: center;
}

.card-title {
  font-size: 8.5pt;
  color: #5f6c7b;
  margin-bottom: 2mm;
  font-weight: 500;
}

.card-value {
  font-size: 18pt;
  font-weight: 700;
  color: #2F8E87;
  margin-bottom: 2mm;
}

.card-subtitle {
  font-size: 7.5pt;
  color: #8492a6;
  line-height: 1.4;
}

/* Progress Bar */
.progress-bar {
  width: 100%;
  height: 4px;
  background: #e8ecf5;
  border-radius: 2px;
  margin-top: 2mm;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #2F8E87 0%, #5FBAB4 100%);
  border-radius: 2px;
}

/* Section Title */
h2.section-title {
  font-size: 14pt;
  font-weight: 700;
  margin: 0 0 4mm;
  color: #2F8E87;
  display: flex;
  align-items: center;
  padding-bottom: 2mm;
  border-bottom: 2px solid #e8ecf5;
}

.section-icon {
  margin-right: 2mm;
  font-size: 14pt;
}

/* Table Styles */
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 8.5pt;
  margin-bottom: 6mm;
}

th, td {
  border: 1px solid #d1e7e5;
  padding: 2.5mm 2mm;
  text-align: center;
}

th {
  background: linear-gradient(180deg, #2F8E87 0%, #287f78 100%);
  font-weight: 600;
  color: #ffffff;
  font-size: 9pt;
}

tbody tr:nth-child(odd) {
  background: #fbfdfc;
}

tbody tr:nth-child(even) {
  background: #ffffff;
}

tbody tr:hover {
  background: #f0f7f6;
}

/* Special Table Cells */
.student-name {
  font-weight: 600;
  color: #2F8E87;
}

.highlight-done {
  font-weight: 700;
  color: #10b981;
}

.highlight-accuracy {
  font-weight: 600;
  color: #f59e0b;
}

.category-cell {
  font-size: 8pt;
  color: #5f6c7b;
}

.detail-cell {
  text-align: left;
  font-size: 8pt;
}

.date-range {
  font-size: 7.5pt;
  line-height: 1.3;
  color: #5f6c7b;
}

.note-cell {
  text-align: left;
  font-size: 7.5pt;
  color: #8492a6;
}

/* Status Badges */
.status-badge {
  display: inline-block;
  padding: 1mm 2.5mm;
  border-radius: 4px;
  font-size: 7.5pt;
  font-weight: 600;
}

.status-done {
  background: #d1fae5;
  color: #065f46;
}

.status-progress {
  background: #dbeafe;
  color: #1e40af;
}

.status-pending {
  background: #f3f4f6;
  color: #6b7280;
}

/* Page Break */
.page-break {
  page-break-before: always;
}

/* Footer Note */
.footer-note {
  display: flex;
  align-items: center;
  margin-top: 8mm;
  padding: 4mm;
  background: #f8fafa;
  border-radius: 8px;
  border-left: 3px solid #2F8E87;
  font-size: 8.5pt;
  color: #5f6c7b;
}

.footer-icon {
  margin-right: 2mm;
  font-size: 12pt;
}
"""
    )

    pdf_stream = BytesIO()
    HTML(string=html, base_url=request.base_url).write_pdf(
        target=pdf_stream, stylesheets=[css]
    )
    pdf_stream.seek(0)

    filename_student = single_student if single_student else "all"
    filename = f"report_{filename_student}_{date.today().isoformat()}.pdf"
    return send_file(
        pdf_stream,
        as_attachment=True,
        download_name=filename,
        mimetype="application/pdf",
    )

# ============================================================================
# Material Bank Web Routes
# ============================================================================

@app.route("/materials")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def materials_list():
    """Material bank list page."""
    return render_template("materials.html")


@app.route("/materials/create")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def materials_create():
    """Create new material."""
    return render_template("material_form.html")


@app.route("/materials/<int:material_id>")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def materials_view(material_id):
    """View material details."""
    from api.materials import _normalize_question_payload
    from models import MaterialBank, Question, QuestionOption
    material = MaterialBank.query.filter_by(id=material_id, is_deleted=False).first_or_404()
    display_questions = []
    for q in material.questions.order_by(Question.sequence).all():
        display_questions.append(_normalize_question_payload({
            "id": q.id,
            "sequence": q.sequence,
            "question_type": q.question_type,
            "content": q.content,
            "reference_answer": q.reference_answer,
            "hint": q.hint,
            "points": q.points,
            "options": [
                {"key": opt.option_key, "text": opt.option_text}
                for opt in q.options.order_by(QuestionOption.option_key).all()
            ],
        }))
    return render_template("material_view.html", material=material, display_questions=display_questions)


@app.route("/admin/word-examples")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def word_examples_page():
    """Vocabulary content and answer-appeal review page."""
    return render_template("word_examples.html")


@app.route("/materials/<int:material_id>/edit")
@login_required
@role_required(User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def materials_edit(material_id):
    """Edit material."""
    from api.materials import _normalize_question_payload
    from models import MaterialBank, Question, QuestionOption
    import json
    
    material = MaterialBank.query.filter_by(id=material_id, is_deleted=False).first_or_404()
    
    # Fetch all questions for this material
    questions = Question.query.filter_by(material_id=material_id).order_by(Question.sequence).all()
    
    questions_data = []
    for q in questions:
        options = QuestionOption.query.filter_by(question_id=q.id).order_by(QuestionOption.option_key).all()
        questions_data.append(_normalize_question_payload({
            "sequence": q.sequence,
            "content": q.content,
            "question_type": q.question_type,
            "reference_answer": q.reference_answer,
            "hint": q.hint,
            "points": q.points,
            "options": [{"key": opt.option_key, "text": opt.option_text} for opt in options]
        }))
    
    # Pass questions as JSON string to template
    questions_json = json.dumps(questions_data, ensure_ascii=False)
    
    return render_template("material_form.html", material=material, questions_json=questions_json)


# --- Course Plan Generator Routes ---

@app.route("/admin/course-plan")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_COURSE_PLANNER)
def course_plan_list():
    plans = CoursePlan.query.filter_by(is_deleted=False).order_by(CoursePlan.created_at.desc()).all()
    return render_template("admin/course_plan_list.html", plans=plans)

@app.route("/admin/course-plan/create")
@app.route("/admin/course-plan/<int:plan_id>/edit")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_COURSE_PLANNER)
def course_plan_create(plan_id=None):
    plan_data = None
    if plan_id:
        plan = CoursePlan.query.get_or_404(plan_id)
        plan_payload = dict(plan.plan_data or {})
        plan_payload["id"] = plan.id
        plan_data = json.dumps(plan_payload, ensure_ascii=False)
    return render_template("admin/course_plan_create.html", initial_data=plan_data)

@app.route("/api/course-plans", methods=["POST"])
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_COURSE_PLANNER)
def save_course_plan():
    data = request.json
    if not data:
        return jsonify({"error": "No data provided"}), 400
    
    plan_id = data.get("id")
    student_info = data.get("student", {})
    student_name = student_info.get("name")
    
    if not student_name:
        return jsonify({"error": "Student name is required"}), 400
        
    # Find or create student profile
    student_profile = StudentProfile.query.filter_by(full_name=student_name).first()
    if not student_profile:
        student_profile = StudentProfile(
            full_name=student_name,
            grade_level=student_info.get("currentGradeAndPlan", "")[:32], # Truncate if needed
            notes=f"Created via Course Plan Generator on {datetime.now().strftime('%Y-%m-%d')}"
        )
        db.session.add(student_profile)
        db.session.flush() # Get ID
        
    exam_type = (student_info.get("examType") or "IELTS").upper()
    exam_label = "托福" if exam_type.startswith("TOEFL") else "雅思"
    title = f"{student_name} - {exam_label}学习方案 ({datetime.now().strftime('%Y-%m-%d')})"

    # Update existing plan if id provided, else create new
    if plan_id:
        plan = CoursePlan.query.get(plan_id)
        if not plan:
            return jsonify({"error": "Plan not found"}), 404
        plan.student_id = student_profile.id
        plan.plan_data = data
        plan.title = title
    else:
        plan = CoursePlan(
            student_id=student_profile.id,
            created_by=current_user.id,
            plan_data=data,
            title=title
        )
        db.session.add(plan)
    
    db.session.commit()
    
    return jsonify({"ok": True, "id": plan.id})

@app.route("/api/course-plans/<int:plan_id>", methods=["DELETE"])
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER)
def delete_course_plan(plan_id):
    plan = CoursePlan.query.get_or_404(plan_id)
    plan.is_deleted = True
    db.session.commit()
    return jsonify({"ok": True})

@app.route("/api/course-plans/<int:plan_id>/pdf")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER)
def export_course_plan_pdf(plan_id):
    plan = CoursePlan.query.get_or_404(plan_id)
    
    # Prepare data for template
    data = plan.plan_data
    student = data.get("student", {})
    phases = data.get("phases", [])
    pricing = data.get("pricing", [])
    exam_type = (student.get("examType") or "IELTS").upper()
    exam_label = "托福" if exam_type.startswith("TOEFL") else "雅思"
    
    # Calculate totals
    total_amount = sum(row.get("subtotal", 0) for row in pricing)
    discounted_total = sum(row.get("discountedSubtotal", row.get("subtotal", 0)) for row in pricing)
    final_total = data.get("discountedTotalOverride")
    has_override = final_total not in (None, "", "null")
    if not has_override:
        final_total = discounted_total
    try:
        final_total = float(final_total)
    except Exception:
        final_total = discounted_total
    
    has_discount = False
    for row in pricing:
        try:
            percent = float(row.get("discountPercent") or 0)
        except Exception:
            percent = 0
        try:
            subtotal = float(row.get("subtotal") or 0)
        except Exception:
            subtotal = 0
        try:
            if row.get("discountedSubtotal") is None:
                discounted_subtotal = subtotal
            else:
                discounted_subtotal = float(row.get("discountedSubtotal"))
        except Exception:
            discounted_subtotal = subtotal
        if percent > 0 or discounted_subtotal < subtotal:
            has_discount = True
            break
    show_discount_total = has_discount or has_override
    
    # Load and encode logo as base64
    import base64
    logo_path = os.path.join(app.static_folder, 'sagepath_logo.jpg')
    logo_base64 = ""
    try:
        with open(logo_path, 'rb') as f:
            logo_base64 = base64.b64encode(f.read()).decode('utf-8')
    except:
        pass  # If logo doesn't exist, template will handle gracefully
    
    html = render_template(
        "admin/course_plan_pdf.html",
        plan=plan,
        student=student,
        phases=phases,
        pricing=pricing,
        total_amount=total_amount,
        discounted_total=discounted_total,
        final_total=final_total,
        show_discount_total=show_discount_total,
        generated_at=datetime.now(),
        logo_base64=logo_base64,
        exam_label=exam_label,
    )
    
    css = CSS(string="""
        @page { size: A4; margin: 20mm; }
        body { font-family: "Noto Sans CJK SC", sans-serif; }
    """)
    
    pdf = HTML(string=html).write_pdf(stylesheets=[css])
    
    response = make_response(pdf)
    response.headers["Content-Type"] = "application/pdf"
    # Use URL encoding for Chinese characters in filename
    from urllib.parse import quote
    filename = quote(f"{plan.title}.pdf")
    response.headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{filename}"
    return response


# --- Stage Report Routes ---

@app.route("/admin/stage-report")
@login_required
@stage_report_access_required
def stage_report_list():
    reports = (
        StageReport.query.filter(StageReport.is_deleted.is_(False))
        .options(joinedload(StageReport.student), joinedload(StageReport.creator))
        .order_by(StageReport.updated_at.desc())
        .all()
    )
    return render_template("admin/stage_report_list.html", reports=reports)


@app.route("/admin/stage-report/create", methods=["GET", "POST"])
@app.route("/admin/stage-report/<int:report_id>/edit", methods=["GET", "POST"])
@login_required
@stage_report_access_required
def stage_report_create(report_id=None):
    students = _available_stage_report_students()
    report = None
    if report_id is not None:
        report = StageReport.query.filter(
            StageReport.id == report_id,
            StageReport.is_deleted.is_(False),
        ).first_or_404()

    if request.method == "POST":
        student_id = request.form.get("student_id", type=int)
        selected_student = StudentProfile.query.filter(
            StudentProfile.id == student_id,
            StudentProfile.is_deleted.is_(False),
        ).first()
        if not selected_student:
            flash("请选择有效学生。")
            return redirect(url_for("stage_report_list"))

        start_date = _safe_report_date((request.form.get("start_date") or "").strip())
        end_date = _safe_report_date((request.form.get("end_date") or "").strip())
        if not end_date:
            end_date = date.today()
        if not start_date:
            start_date = end_date - timedelta(days=59)
        if start_date > end_date:
            start_date, end_date = end_date, start_date

        stage_data = _build_stage_report_data(selected_student, start_date, end_date)

        subject_rows = stage_data.get("subject_rows") or []
        for idx, row in enumerate(subject_rows):
            teacher_comment = (request.form.get(f"teacher_comment_{idx}") or "").strip()
            if teacher_comment:
                row["teacher_comment"] = teacher_comment
        stage_data["subject_rows"] = subject_rows

        class_summary_rows = []
        for idx, row in enumerate(_default_class_summary_rows()):
            class_summary_rows.append(
                {
                    "subject": row["subject"],
                    "summary": (request.form.get(f"class_summary_{idx}") or "").strip(),
                }
            )
        stage_data["class_summary_rows"] = class_summary_rows
        stage_data["class_summary_text"] = "\n".join(
            f"{row['subject']}：{row['summary']}" for row in class_summary_rows if row["summary"]
        ).strip()

        mock_review_rows = []
        for idx, row in enumerate(_default_mock_review_rows()):
            mock_review_rows.append(
                {
                    "subject": row["subject"],
                    "accuracy_rate": (request.form.get(f"mock_accuracy_{idx}") or "").strip(),
                    "mock_score": (request.form.get(f"mock_score_{idx}") or "").strip(),
                    "teacher_comment": (request.form.get(f"mock_comment_{idx}") or "").strip(),
                }
            )
        stage_data["mock_review_rows"] = mock_review_rows
        stage_data["next_stage_plan_text"] = (
            request.form.get("next_stage_plan_text") or ""
        ).strip()

        stage_data["overall_comment"] = (request.form.get("overall_comment") or "").strip()
        # Legacy fields kept for compatibility with older exports/records.
        stage_data["focus_points_text"] = stage_data["next_stage_plan_text"]
        stage_data["suggestions_text"] = ""

        stage_data["visible_sections"] = {
            "overview": request.form.get("sec_overview") == "1",
            "subjects": request.form.get("sec_subjects") == "1",
            "class_summary": request.form.get("sec_class_summary") == "1",
            "mock_exam": request.form.get("sec_mock_exam") == "1",
            "next_plan": request.form.get("sec_next_plan") == "1",
        }

        title = (request.form.get("title") or "").strip()
        if not title:
            title = _stage_report_title(selected_student, start_date, end_date)

        if report:
            report.student_id = selected_student.id
            report.start_date = start_date
            report.end_date = end_date
            report.title = title
            report.report_data = stage_data
        else:
            report = StageReport(
                student_id=selected_student.id,
                created_by=current_user.id,
                start_date=start_date,
                end_date=end_date,
                title=title,
                report_data=stage_data,
            )
            db.session.add(report)

        db.session.commit()
        flash("阶段学习报告已保存。")
        return redirect(url_for("stage_report_create", report_id=report.id))

    if report:
        selected_student = report.student
        start_date = report.start_date
        end_date = report.end_date
        stage_data = dict(report.report_data or {})
    else:
        filters = _parse_stage_report_filters(students)
        selected_student = None
        if filters["student_id"] is not None:
            selected_student = next(
                (student for student in students if student.id == filters["student_id"]),
                None,
            )
        start_date = filters["start"]
        end_date = filters["end"]
        stage_data = (
            _build_stage_report_data(selected_student, start_date, end_date)
            if selected_student
            else {}
        )

    if stage_data.get("focus_points_text") is None:
        stage_data["focus_points_text"] = ""
    if stage_data.get("suggestions_text") is None:
        stage_data["suggestions_text"] = ""
    if stage_data.get("overall_comment") is None:
        stage_data["overall_comment"] = ""
    if stage_data.get("class_summary_text") is None:
        stage_data["class_summary_text"] = ""
    stage_data["class_summary_rows"] = _default_class_summary_rows(
        stage_data.get("class_summary_rows")
    )
    stage_data["mock_review_rows"] = _default_mock_review_rows(
        stage_data.get("mock_review_rows")
    )
    if stage_data.get("next_stage_plan_text") is None:
        legacy_combined = "\n".join(
            [value for value in [stage_data.get("focus_points_text"), stage_data.get("suggestions_text")] if value]
        ).strip()
        stage_data["next_stage_plan_text"] = legacy_combined

    if not any((row.get("summary") or "").strip() for row in stage_data["class_summary_rows"]):
        stage_data["class_summary_rows"] = _class_rows_from_legacy_text(
            stage_data.get("class_summary_text") or ""
        )

    title_value = report.title if report else _stage_report_title(selected_student, start_date, end_date) if selected_student else "阶段学习报告"

    return render_template(
        "admin/stage_report_create.html",
        report=report,
        students=students,
        selected_student=selected_student,
        start_date=start_date,
        end_date=end_date,
        stage_data=stage_data,
        title_value=title_value,
    )


@app.post("/admin/stage-report/<int:report_id>/delete")
@login_required
@stage_report_access_required
def delete_stage_report(report_id):
    report = StageReport.query.filter(
        StageReport.id == report_id,
        StageReport.is_deleted.is_(False),
    ).first_or_404()
    report.is_deleted = True
    db.session.commit()
    flash("阶段学习报告已删除。")
    return redirect(url_for("stage_report_list"))


@app.route("/api/stage-reports/<int:report_id>/pdf")
@login_required
@stage_report_access_required
def export_stage_report_pdf(report_id):
    if HTML is None or CSS is None:
        return jsonify({"ok": False, "error": "weasyprint_not_installed"}), 500

    report = StageReport.query.filter(
        StageReport.id == report_id,
        StageReport.is_deleted.is_(False),
    ).first_or_404()

    data = report.report_data or {}
    subject_rows = data.get("subject_rows") or []
    class_summary_rows = _default_class_summary_rows(data.get("class_summary_rows"))
    if not any((row.get("summary") or "").strip() for row in class_summary_rows):
        class_summary_rows = _class_rows_from_legacy_text(
            (data.get("class_summary_text") or "").strip()
        )
    mock_review_rows = _default_mock_review_rows(data.get("mock_review_rows"))
    next_stage_plan_text = (data.get("next_stage_plan_text") or "").strip()
    focus_points_text = (data.get("focus_points_text") or "").strip()
    suggestions_text = (data.get("suggestions_text") or "").strip()
    if not next_stage_plan_text:
        next_stage_plan_text = "\n".join(
            [value for value in [focus_points_text, suggestions_text] if value]
        ).strip()

    visible_sections = data.get("visible_sections", {})

    html = render_template(
        "admin/stage_report_pdf.html",
        report=report,
        student=report.student,
        data=data,
        subject_rows=subject_rows,
        class_summary_rows=class_summary_rows,
        mock_review_rows=mock_review_rows,
        next_stage_plan_text=next_stage_plan_text,
        focus_points_text=focus_points_text,
        suggestions_text=suggestions_text,
        generated_at=datetime.now(),
        secs=visible_sections,
    )

    pdf = HTML(string=html, base_url=app.static_folder).write_pdf()

    response = make_response(pdf)
    response.headers["Content-Type"] = "application/pdf"
    from urllib.parse import quote

    filename = quote(f"{report.title or '阶段学习报告'}.pdf")
    response.headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{filename}"
    return response


# ── Listening (精听练习) ──────────────────────────────────

def _listening_intensive_catalog(exercises):
    """Group imported intensive listening sections by series + book/test."""
    grouped: dict[tuple, dict[int, list[dict]]] = defaultdict(lambda: defaultdict(list))
    book_meta: dict[tuple, dict] = {}
    others = []
    for exercise in exercises:
        info = parse_intensive_id(str(exercise.get("id") or ""))
        if not info:
            others.append(exercise)
            continue
        section = dict(exercise)
        section["series"] = info["series"]
        section["book"] = info["book"]
        section["test"] = info["test"]
        section["section"] = info["section"]
        section["test_key"] = info["test_key"]
        key = (info["order"], info["book"])
        book_meta.setdefault(key, info)
        grouped[key][info["test"]].append(section)

    books = []
    for key in sorted(grouped):
        meta = book_meta[key]
        book_no = meta["book"]
        tests = []
        for test_no in sorted(grouped[key]):
            sections = sorted(grouped[key][test_no], key=lambda item: item["section"])
            test_info = parse_test_id(sections[0]["test_key"]) or meta
            accuracy_values = [
                float(item["avg_accuracy"])
                for item in sections
                if item.get("avg_accuracy") is not None
            ]
            last_assigned_values = [
                item.get("last_assigned")
                for item in sections
                if item.get("last_assigned")
            ]
            tests.append({
                "series": meta["series"],
                "book": book_no,
                "test": test_no,
                "key": sections[0]["test_key"],
                "label": meta["label"],
                "title": test_info["title"].removesuffix(" Listening"),
                "sections": sections,
                "section_count": len(sections),
                "segment_count": sum(int(item.get("segment_count") or 0) for item in sections),
                "task_count": sum(int(item.get("task_count") or 0) for item in sections),
                "done_count": sum(int(item.get("done_count") or 0) for item in sections),
                "avg_accuracy": round(sum(accuracy_values) / len(accuracy_values), 1)
                if accuracy_values
                else None,
                "last_assigned": max(last_assigned_values) if last_assigned_values else None,
            })
        books.append({
            "series": meta["series"],
            "book": book_no,
            "label": meta["label"],
            "search_terms": meta["search_terms"],
            "tests": tests,
            "test_count": len(tests),
            "section_count": sum(test["section_count"] for test in tests),
        })

    return {
        "books": books,
        "others": others,
        "book_count": len(books),
        "test_count": sum(book["test_count"] for book in books),
        "section_count": sum(book["section_count"] for book in books),
        "exercise_count": len(exercises),
    }


def _practice_library_summary() -> dict:
    """Build high-level counts for the unified practice entry."""
    listening_books = _listening_test_catalog()
    reading_books = _reading_test_catalog()
    reading_jijing_books = _reading_jijing_catalog()
    listening_test_count = sum(len(book.get("tests") or []) for book in listening_books)
    listening_question_count = sum(
        int(test.get("question_count") or 0)
        for book in listening_books
        for test in book.get("tests") or []
    )

    intensive_count = 0
    if _listening_root().exists():
        intensive_count = sum(
            1
            for path in _listening_root().glob("*.json")
            if parse_intensive_id(path.stem)
        )

    jijing_book_count = 0
    jijing_test_count = 0
    jijing_part_count = 0
    jijing_catalog_path = _listening_jijing_root() / "catalog.json"
    if jijing_catalog_path.exists():
        try:
            jijing_catalog = json.loads(jijing_catalog_path.read_text(encoding="utf-8"))
            jijing_books = jijing_catalog.get("books") or []
            jijing_book_count = len(jijing_books)
            for book in jijing_books:
                tests = book.get("tests") or []
                jijing_test_count += len(tests)
                for test in tests:
                    jijing_part_count += len(test.get("parts") or [])
        except Exception:
            pass

    reading_material_count = 0
    try:
        from models import MaterialBank
        reading_material_count = MaterialBank.query.filter_by(
            type="ielts_reading_practice",
            is_deleted=False,
        ).count()
    except Exception:
        reading_material_count = 0

    reading_normalized_count = 0
    normalized_path = _reading_data_root() / "normalized.json"
    if normalized_path.exists():
        try:
            normalized = json.loads(normalized_path.read_text(encoding="utf-8"))
            if isinstance(normalized, list):
                reading_normalized_count = len(normalized)
        except Exception:
            pass

    reading_raw_count = 0
    raw_path = _reading_data_root() / "raw.json"
    if raw_path.exists():
        try:
            raw = json.loads(raw_path.read_text(encoding="utf-8"))
            entries = raw.get("entries")
            if isinstance(entries, list):
                reading_raw_count = len(entries)
            else:
                parts = ((raw.get("parts") or {}).get("academic") or {})
                reading_raw_count = len(parts) if isinstance(parts, dict) else 0
        except Exception:
            pass

    return {
        "toefl": _toefl_catalog_summary(),
        "listening": {
            "cambridge_books": len(listening_books),
            "cambridge_tests": listening_test_count,
            "cambridge_questions": listening_question_count,
            "intensive_sections": intensive_count,
            "jijing_books": jijing_book_count,
            "jijing_tests": jijing_test_count,
            "jijing_parts": jijing_part_count,
        },
        "reading": {
            "cambridge_books": len(reading_books),
            "cambridge_tests": sum(len(book.get("tests") or []) for book in reading_books),
            "cambridge_questions": sum(
                int(test.get("question_count") or 0)
                for book in reading_books
                for test in book.get("tests") or []
            ),
            "jijing_books": len(reading_jijing_books),
            "jijing_tests": sum(len(book.get("tests") or []) for book in reading_jijing_books),
            "jijing_questions": sum(
                int(test.get("question_count") or 0)
                for book in reading_jijing_books
                for test in book.get("tests") or []
            ),
            "material_count": reading_material_count,
            "normalized_count": reading_normalized_count,
            "raw_count": reading_raw_count,
            "script_path": "scripts/export_idictation_reading_console.js",
        },
    }


def _practice_status_payload(task: Task) -> dict | None:
    submitted_at = task.submitted_at
    is_done = (task.status or "").lower() in {"done", "submitted", "completed", "finished"}
    if not submitted_at and not is_done:
        return None
    accuracy = task.accuracy
    if task.listening_test_submission:
        accuracy = task.listening_test_submission.accuracy
        submitted_at = task.listening_test_submission.submitted_at or submitted_at
    if task.reading_test_submission:
        accuracy = task.reading_test_submission.accuracy
        submitted_at = task.reading_test_submission.submitted_at or submitted_at
    return {
        "label": "已刷",
        "accuracy": round(float(accuracy or 0.0), 1),
        "submitted_at": submitted_at.isoformat() if submitted_at else None,
    }


def _reading_practice_status_map(profile: StudentProfile | None) -> dict[str, dict]:
    if not profile:
        return {}
    rows = (
        Task.query.filter(
            practice_access.own_practice(profile),
            Task.reading_test_id.isnot(None),
        )
        .options(joinedload(Task.reading_test_submission))
        .order_by(Task.id.asc())
        .all()
    )
    by_test: dict[str, Task] = {}
    for task in rows:
        test_id = (task.reading_test_id or "").strip()
        if not test_id or practice_access.task_scope(task, "reading"):
            continue
        status = _practice_status_payload(task)
        if not status:
            continue
        current = by_test.get(test_id)
        if not current:
            by_test[test_id] = task
            continue
        current_time = current.submitted_at or datetime.min
        task_time = task.submitted_at or datetime.min
        if (task_time, int(task.id or 0)) >= (current_time, int(current.id or 0)):
            by_test[test_id] = task
    return {
        test_id: status
        for test_id, task in by_test.items()
        if (status := _practice_status_payload(task))
    }


def _listening_practice_status_map(profile: StudentProfile | None) -> dict[str, dict]:
    if not profile:
        return {}
    rows = (
        Task.query.filter(
            practice_access.own_practice(profile),
            Task.listening_exercise_id.isnot(None),
            Task.listening_resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST,
        )
        .options(joinedload(Task.listening_test_submission))
        .order_by(Task.id.asc())
        .all()
    )
    by_test: dict[str, Task] = {}
    for task in rows:
        test_id = (task.listening_exercise_id or "").strip()
        if not test_id or practice_access.task_scope(task, "listening"):
            continue
        status = _practice_status_payload(task)
        if not status:
            continue
        current = by_test.get(test_id)
        if not current:
            by_test[test_id] = task
            continue
        current_time = current.submitted_at or datetime.min
        task_time = task.submitted_at or datetime.min
        if (task_time, int(task.id or 0)) >= (current_time, int(current.id or 0)):
            by_test[test_id] = task
    return {
        test_id: status
        for test_id, task in by_test.items()
        if (status := _practice_status_payload(task))
    }


def _listening_jijing_status_map(profile: StudentProfile | None) -> dict[str, dict]:
    if not profile:
        return {}
    rows = (
        Task.query.filter(
            practice_access.own_practice(profile),
            Task.listening_exercise_id.isnot(None),
            Task.listening_resource_type == LISTENING_RESOURCE_JIJING,
        )
        .options(joinedload(Task.listening_test_submission))
        .order_by(Task.id.asc())
        .all()
    )
    by_part: dict[str, Task] = {}
    for task in rows:
        part_id = (task.listening_exercise_id or "").strip()
        if not part_id:
            continue
        status = _practice_status_payload(task)
        if not status:
            continue
        current = by_part.get(part_id)
        if not current:
            by_part[part_id] = task
            continue
        current_time = current.submitted_at or datetime.min
        task_time = task.submitted_at or datetime.min
        if (task_time, int(task.id or 0)) >= (current_time, int(current.id or 0)):
            by_part[part_id] = task
    return {
        part_id: status
        for part_id, task in by_part.items()
        if (status := _practice_status_payload(task))
    }


def _apply_test_statuses(books: list[dict], statuses: dict[str, dict]) -> None:
    if not statuses:
        return
    for book in books:
        for test in book.get("tests") or []:
            test_id = str(test.get("id") or "")
            if test_id in statuses:
                test["practice_status"] = statuses[test_id]


def _apply_listening_jijing_statuses(books: list[dict], statuses: dict[str, dict]) -> None:
    if not statuses:
        return
    for book in books:
        for test in book.get("tests") or []:
            for part in test.get("parts") or []:
                part_id = str(part.get("id") or "")
                if part_id in statuses:
                    part["practice_status"] = statuses[part_id]


@app.route("/practice")
def practice_library():
    """Unified entrance for practice and mock tests."""
    if study_desk.enabled():
        return study_desk.page()
    if not _practice_staff_mode() and not practice_access.account_profile():
        return render_template("practice/access.html")
    return render_template(
        "practice/index.html",
        summary=_practice_library_summary(),
        practice_staff_mode=_practice_staff_mode(),
        practice_staff_label=_practice_staff_label(),
        practice_staff_hint=_practice_staff_hint(),
    )


@app.route("/exams")
def exams_library():
    """Backward-friendly alias for the unified practice entrance."""
    return redirect(url_for("practice_library"))


@app.route("/practices")
@app.route("/listening")
def listening_index():
    """列出当前账号或课堂可用的精听练习。

    `/practices` 是主入口（url_for 默认生成）；`/listening` 保留为兼容别名，
    避免分享给学生的旧链接断掉。
    """
    listening_dir = _listening_root()
    exercises = []
    usage_map = _listening_exercise_usage_map()
    if listening_dir.exists():
        for f in sorted(listening_dir.glob("*.json")):
            try:
                meta = json.loads(f.read_text(encoding="utf-8"))
                if meta.get("hidden_from_catalog"):
                    continue
                usage = usage_map.get(f.stem, {})
                accuracy_count = int(usage.get("accuracy_count") or 0)
                exercises.append({
                    "id": f.stem,
                    "title": meta.get("title", f.stem),
                    "audio": meta.get("audio", ""),
                    "segment_count": sum(
                        len(p.get("segments", []))
                        for p in meta.get("parts", [])
                    ),
                    "task_count": int(usage.get("task_count") or 0),
                    "done_count": int(usage.get("done_count") or 0),
                    "progress_count": int(usage.get("progress_count") or 0),
                    "student_count": len(usage.get("students") or []),
                    "avg_accuracy": round(float(usage.get("accuracy_sum") or 0.0) / accuracy_count, 1)
                    if accuracy_count
                    else None,
                    "last_assigned": usage.get("last_assigned").strftime("%Y-%m-%d")
                    if usage.get("last_assigned")
                    else None,
                })
            except Exception:
                pass
    # 已登录员工可以管理材料；课堂口令模式只允许浏览和讲题，不暴露管理操作。
    show_upload = _role_can_manage_listening(current_user)
    staff_mode = bool(show_upload or _classroom_unlocked())
    catalog = _listening_intensive_catalog(exercises)
    return render_template(
        "listening/index.html",
        exercises=exercises,
        intensive_catalog=catalog,
        show_upload=show_upload,
        staff_mode=staff_mode,
        practice_staff_label=_practice_staff_label(),
        practice_staff_hint=_practice_staff_hint(),
    )


@app.route("/listening/jijing")
def listening_jijing_index():
    """听力机经列表。"""
    catalog_path = _listening_jijing_root() / "catalog.json"
    if not catalog_path.exists():
        return render_template("listening/jijing_index.html", catalog=None, books=[])
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    books = catalog.get("books") or []
    _apply_listening_jijing_statuses(
        books,
        _listening_jijing_status_map(_current_practice_student_profile()),
    )
    summarize_jijing_book_progress(books)
    return render_template("listening/jijing_index.html", catalog=catalog, books=books)


@app.route("/listening/jijing/<part_id>")
def listening_jijing_part(part_id):
    """听力机经 Part 做题页。"""
    safe_id = secure_filename(part_id)
    part_path = resolve_listening_part_path(app.root_path, _listening_jijing_root(), part_id)
    raw_part = part_path.read_bytes() if part_path and part_path.exists() else None
    context = jijing_draft.page(safe_id, raw_part)
    if "jijing_record" in context:
        return render_template("listening/jijing_record.html", **context)
    if raw_part is None:
        return "机经练习不存在", 404
    part = normalize_practice_tables(json.loads(raw_part))
    return render_template(
        "listening/jijing_part.html",
        part=practice_materials.jijing(part),
        practice_source="listening_jijing",
        practice_source_ref=safe_id,
        **context,
        **listening_intensive_context(app, part_id, raw_part, classroom=_classroom_unlocked()),
    )


@app.get("/api/listening/jijing/<part_id>/submission")
def api_listening_jijing_submission(part_id):
    safe_id = secure_filename(part_id)
    if "round_id" in request.args or "shared_context" in request.args:
        path = resolve_listening_part_path(app.root_path, _listening_jijing_root(), part_id)
        if not path or not path.exists() or not jijing_draft.matches_page(safe_id, path.read_bytes()):
            return practice_access.deny("draft_changed", 409)
        if "shared_context" in request.args:
            return jsonify(ok=True, submission=None)
    task_id = request.args.get("task_id", type=int)
    token = (request.args.get("token") or "").strip()
    if task_id and token:
        task = Task.query.get(task_id)
        if (
            not task
            or _task_listening_resource_type(task) != LISTENING_RESOURCE_JIJING
            or secure_filename(task.listening_exercise_id or "") != safe_id
        ):
            return jsonify({"ok": False, "error": "task_not_found"}), 404
        if not task.listening_access_token or not secrets.compare_digest(task.listening_access_token, token):
            return jsonify({"ok": False, "error": "invalid_token"}), 403
        access = task_date_access(task)
        return jsonify({
            "ok": True,
            "task": {
                "id": task.id,
                "status": task.status,
                **access.as_dict(),
                "assignment_note": assignment_note(task),
                "accuracy": task.accuracy,
                "completion_rate": task.completion_rate,
                "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
            },
            "submission": _serialize_listening_test_submission(task.listening_test_submission),
        })

    profile = _current_practice_student_profile()
    if not profile:
        return jsonify({"ok": True, "submission": None})
    # Free practice reads only the student's own free practice; an assignment is read through
    # its task link and never shows up (or pre-fills) here (W4.3-3).
    tasks = (
        Task.query.filter(
            practice_access.own_practice(profile),
            Task.listening_resource_type == LISTENING_RESOURCE_JIJING,
            Task.listening_exercise_id == safe_id,
        )
        .order_by(Task.id.desc())
        .all()
    )
    task = _latest_submitted_task(tasks)
    if not task:
        return jsonify({"ok": True, "submission": None})
    return jsonify({
        "ok": True,
        "task": {
            "id": task.id,
            "status": task.status,
            **task_date_access(task).as_dict(),
            "accuracy": task.accuracy,
            "completion_rate": task.completion_rate,
            "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
        },
        "submission": _serialize_listening_test_submission(task.listening_test_submission),
    })


def _listening_jijing_link_task(data: dict, safe_id: str):
    """(task, None) for a valid assignment link in the body or query, (None, None) without one,
    else (None, the refusal). The date gate is the caller's."""
    task_id = data.get("task_id") or request.args.get("task_id")
    token = (data.get("token") or request.args.get("token") or "").strip()
    if not task_id:
        return None, None
    try:
        task_id = int(task_id)
    except (TypeError, ValueError):
        return None, (jsonify({"ok": False, "error": "invalid_task_id"}), 400)
    if not token:
        return None, (jsonify({"ok": False, "error": "missing_token"}), 400)
    task = Task.query.get(task_id)
    if (
        not task
        or _task_listening_resource_type(task) != LISTENING_RESOURCE_JIJING
        or secure_filename(task.listening_exercise_id or "") != safe_id
    ):
        return None, (jsonify({"ok": False, "error": "task_not_found"}), 404)
    if not task.listening_access_token or not secrets.compare_digest(task.listening_access_token, token):
        return None, (jsonify({"ok": False, "error": "invalid_token"}), 403)
    return task, None


def _write_listening_jijing_submission(task, part, safe_id, answers, grade, duration_seconds):
    """Update the task's summary row and the task itself; the caller keeps the attempt."""
    now = datetime.utcnow()
    submission = ListeningTestSubmission.query.filter_by(task_id=task.id).first()
    if submission:
        jijing_attempts.keep_legacy(submission)
        submission.attempt_count = int(submission.attempt_count or 0) + 1
        submission.updated_at = now
    else:
        submission = ListeningTestSubmission(
            task_id=task.id,
            student_name=task.student_name,
            test_id=safe_id,
            attempt_count=1,
            created_at=now,
        )
        db.session.add(submission)

    title_parts = [
        str(part.get("in_book") or "").strip(),
        str(part.get("test_name") or "").strip(),
        str(part.get("part_title") or "").strip(),
    ]
    title = " ".join(item for item in title_parts if item) or task.detail or safe_id
    submission.student_name = task.student_name
    submission.test_id = safe_id
    submission.test_title = title
    submission.correct_count = grade["correct"]
    submission.total_count = grade["total"]
    submission.accuracy = grade["accuracy"]
    submission.ielts_score = None
    submission.completion_rate = 100.0
    # The summary keeps the longest time; each attempt keeps its own.
    submission.duration_seconds = max(int(submission.duration_seconds or 0), duration_seconds)
    submission.answers_json = json.dumps(answers, ensure_ascii=False)
    submission.results_json = json.dumps(grade["results"], ensure_ascii=False)
    submission.wrong_numbers_json = json.dumps(grade["wrong_numbers"], ensure_ascii=False)
    submission.submitted_at = now

    wrong_numbers = grade["wrong_numbers"]
    task.student_submitted = True
    task.submitted_at = now
    task.status = "done"
    task.accuracy = grade["accuracy"]
    task.completion_rate = 100.0
    if duration_seconds:
        task.actual_seconds = max(int(task.actual_seconds or 0), duration_seconds)
    task.student_note = (
        f"听力机经自动判分：{grade['correct']}/{grade['total']}，正确率 {grade['accuracy']}%。"
        f"{' 错题：' + '、'.join('Q' + str(n) for n in wrong_numbers[:20]) if wrong_numbers else ''}"
        f"{'…' if len(wrong_numbers) > 20 else ''}"
    )
    _sync_plan_item_from_task(task)
    return submission


@app.post("/api/listening/jijing/<part_id>/submit")
def api_listening_jijing_submit(part_id):
    safe_id = secure_filename(part_id)
    part_path = resolve_listening_part_path(app.root_path, _listening_jijing_root(), part_id)
    if part_path is None or not part_path.exists():
        return jsonify({"ok": False, "error": "part_not_found"}), 404
    raw_part = part_path.read_bytes()
    part = json.loads(raw_part)
    data = request.get_json(silent=True) or {}
    if any(key in request.args or key in data for key in ("history_attempt", "history_summary")):
        return practice_access.deny("read_only")  # a kept attempt is only looked at
    answers = data.get("answers") if isinstance(data.get("answers"), dict) else {}
    grade = _grade_listening_jijing_answers(part, answers)
    result = {key: grade[key] for key in ("correct", "total", "accuracy", "wrong_numbers", "results")}
    try:
        duration_seconds = max(0, int(data.get("duration_seconds") or 0))
    except (TypeError, ValueError):
        duration_seconds = 0
    if "shared_context" in data or "shared_context" in request.args:
        if not jijing_draft.matches_shared(safe_id, raw_part, data):
            return practice_access.deny("draft_changed", 409)
        return jsonify(ok=True, synced=False, result=result)
    task, refused = _listening_jijing_link_task(data, safe_id)
    if refused:
        return refused
    linked = task

    def next_round():
        # The page's next draft round, as a reload would name it (W4.3-2).
        return jijing_draft.next_scope(safe_id, raw_part, linked)

    # One real submission is one attempt; a resend of its round replays it (W4.3-6).
    profile = jijing_attempts.owner(task) if task else practice_access.account_profile()
    claim, committed = None, False
    try:
        if profile:
            claim, reply = jijing_attempts.claim(
                profile, task, safe_id, answers, data.get("round_id"), next_round,
                jijing_draft.material_version(raw_part),
            )
            if reply is not None:
                return reply
        if task:
            # A cookie and a web-view link can name different rounds of one assignment.
            jijing_attempts.lock(task)
            _, refused = _listening_jijing_link_task(data, safe_id)
            if refused:
                return refused
            if jijing_attempts.owner(task) != profile:
                return practice_access.deny()
            blocked = _student_task_gate_response(task)
            if blocked:
                return blocked
        if data.get("round_id") and not jijing_draft.matches_write(data["round_id"], next_round):
            return practice_access.deny("draft_changed", 409)
        if not task:
            task = _upsert_listening_jijing_self_task(part, safe_id, duration_seconds)
        if not task:
            return jsonify({"ok": True, "synced": False, "result": result})
        if claim:
            version = jijing_draft.material_version(raw_part)
            reply = jijing_attempts.bind(claim, task, version, next_round)
            if reply is not None:
                return reply
        submission = _write_listening_jijing_submission(
            task, part, safe_id, answers, grade, duration_seconds
        )
        attempt = jijing_attempts.record(claim, submission, duration_seconds)
        db.session.commit()
        committed = True
    finally:
        if not committed:
            db.session.rollback()  # every early exit releases its claim or lock
    return jsonify({
        "ok": True,
        "synced": True,
        "attempt_id": attempt.id,
        "result": result,
        "task": jijing_attempts.task_payload(task),
        "submission": _serialize_listening_test_submission(submission),
        "next_draft_scope": next_round(),
    })


@app.route("/listening/tests")
def listening_test_index():
    """剑桥雅思听力整套练习列表。"""
    if study_desk.enabled():
        return study_desk.page("listening")
    books = _listening_test_catalog()
    _apply_test_statuses(
        books,
        _listening_practice_status_map(practice_access.account_profile()),
    )
    summarize_book_progress(books)
    continue_target = pick_continue_target(books)
    test_count = sum(len(book["tests"]) for book in books)
    sections = _listening_series_sections(books)
    return render_template(
        "listening/test_index.html",
        books=books,
        sections=sections,
        test_count=test_count,
        continue_target=continue_target,
    )


@app.route("/listening/test/<test_id>")
def listening_test_practice(test_id):
    """完整听力 Test 做题页。"""
    test, _test_path, _safe_id = _load_listening_test_payload(test_id)
    if not test:
        return "听力 Test 不存在", 404
    practice_context = _web_assigned_practice_context(
        request.args.get("task_id", type=int),
        (request.args.get("token") or "").strip(),
        resource_kind="listening",
        resource_id=_safe_id,
    )
    test = derive_listening_payload(test, static_root=Path(app.static_folder), audio_root=_listening_root())
    return render_template(
        "listening/test_practice.html",
        test=practice_materials.paper(test, "listening"),
        practice_context=practice_context,
        practice_source="listening_test",
        practice_source_ref=_safe_id,
    )


@app.route("/api/listening/test/<test_id>")
def api_listening_test_practice(test_id):
    """返回完整听力 Test 题目 JSON。"""
    data, _test_path, _safe_id = _load_listening_test_payload(test_id)
    if not data:
        return jsonify({"error": "听力 Test 不存在"}), 404
    return jsonify(practice_materials.paper(derive_listening_payload(data, static_root=Path(app.static_folder), audio_root=_listening_root()), "listening"))


@app.route("/reading/tests")
def reading_test_index():
    """剑桥雅思阅读整套练习列表。"""
    if study_desk.enabled():
        return study_desk.page("reading")
    books = _reading_test_catalog()
    decorate_reading_books(books)
    _apply_test_statuses(
        books,
        _reading_practice_status_map(practice_access.account_profile()),
    )
    summarize_book_progress(books)
    continue_target = pick_continue_target(books)
    sections = _listening_series_sections(books)
    test_count = sum(len(book.get("tests") or []) for book in books)
    return render_template(
        "reading/test_index.html",
        books=books,
        sections=sections,
        test_count=test_count,
        continue_target=continue_target,
    )


@app.route("/reading/jijing")
def reading_jijing_index():
    """阅读机经练习列表。"""
    books = _reading_jijing_catalog()
    decorate_reading_books(books, series="jijing", label_prefix="机经")
    _apply_test_statuses(
        books,
        _reading_practice_status_map(practice_access.account_profile()),
    )
    summarize_book_progress(books)
    test_count = sum(len(book.get("tests") or []) for book in books)
    question_count = sum(
        int(test.get("question_count") or 0)
        for book in books
        for test in book.get("tests") or []
    )
    return render_template(
        "reading/jijing_index.html",
        books=books,
        test_count=test_count,
        question_count=question_count,
    )


@app.route("/reading/test/<test_id>")
def reading_test_practice(test_id):
    """完整阅读 Test 做题页。"""
    test, _test_path, _safe_id = _load_reading_test_payload(test_id)
    if not test:
        return "阅读 Test 不存在", 404
    practice_context = _web_assigned_practice_context(
        request.args.get("task_id", type=int),
        (request.args.get("token") or "").strip(),
        resource_kind="reading",
        resource_id=_safe_id,
    )
    return render_template(
        "reading/test_practice.html",
        test=practice_materials.paper(test, "reading"),
        practice_context=practice_context,
        practice_source="reading_test",
        practice_source_ref=_safe_id,
    )


@app.route("/reading/jijing/<test_id>")
def reading_jijing_practice(test_id):
    """阅读机经整套做题页。"""
    test, _test_path, _safe_id = _load_reading_test_payload(test_id)
    if not test or test.get("source") != "idictation_reading_jijing":
        return "阅读机经不存在", 404
    return render_template(
        "reading/test_practice.html",
        test=practice_materials.paper(test, "reading"),
        practice_source="reading_jijing",
        practice_source_ref=_safe_id,
    )


@app.route("/api/reading/test/<test_id>")
def api_reading_test_practice(test_id):
    """返回完整阅读 Test 题目 JSON。"""
    data, _test_path, _safe_id = _load_reading_test_payload(test_id)
    if not data:
        return jsonify({"error": "阅读 Test 不存在"}), 404
    return jsonify(practice_materials.paper(data, "reading"))


@app.get("/api/reading/test/<test_id>/submission")
@practice_access.with_native_identity
@practice_rounds.lookup("reading")
def api_reading_test_submission(test_id):
    """返回当前登录学生今天对该阅读 Test 的提交结果。"""
    data, _test_path, safe_id = _load_reading_test_payload(test_id)
    if not data:
        return jsonify({"ok": False, "error": "test_not_found"}), 404
    task, error = practice_access.assigned_task("reading", safe_id, request.args)
    if error:
        return error
    if task:
        access = task_date_access(
            task,
            allow_completed_today=_task_allows_same_day_attempt_retry(task),
        )
        return jsonify({
            "ok": True,
            "task": {
                "id": task.id,
                "status": task.status,
                **access.as_dict(),
                "accuracy": task.accuracy,
                "completion_rate": task.completion_rate,
                "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
            },
            "submission": _serialize_reading_test_submission(task.reading_test_submission),
        })
    profile = practice_access.account_profile()
    if not profile:
        return jsonify({"ok": True, "submission": None})
    passage_number = request.args.get("passage", type=int)
    if "passage" in request.args and not practice_access.valid_scope(passage_number, "reading"):
        return practice_access.deny("invalid_scope", 400)
    # The free page reads the student's own free practice only; assignments are read
    # through their link (W4.3-5).
    query = Task.query.filter(
        practice_access.own_practice(profile),
        Task.reading_test_id == safe_id,
    )
    if passage_number:
        query = query.filter(Task.reading_passage_number == passage_number)
    else:
        query = query.filter(Task.reading_passage_number.is_(None))
    task = _latest_submitted_task(query.order_by(Task.id.desc()).all())
    if not task:
        return jsonify({"ok": True, "submission": None})
    access = task_date_access(
        task,
        allow_completed_today=_task_allows_same_day_attempt_retry(task),
    )
    return jsonify({
        "ok": True,
        "task": {
            "id": task.id,
            "status": task.status,
            **access.as_dict(),
            "accuracy": task.accuracy,
            "completion_rate": task.completion_rate,
            "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
        },
        "submission": _serialize_reading_test_submission(task.reading_test_submission),
    })


@app.post("/api/reading/test/<test_id>/submit")
@practice_rounds.submission("reading")
def api_reading_test_submit(test_id):
    """提交剑雅阅读整套 Test 答案并回写任务/报告。"""
    payload, _test_path, safe_id = _load_reading_test_payload(test_id)
    if not payload:
        return jsonify({"ok": False, "error": "test_not_found"}), 404

    data = request.get_json(silent=True) or {}
    answers = data.get("answers") if isinstance(data.get("answers"), dict) else {}
    duration_seconds = 0
    try:
        duration_seconds = max(0, int(data.get("duration_seconds") or 0))
    except (TypeError, ValueError):
        duration_seconds = 0
    passage_number = g.paper_scope
    task = g.paper_task
    if task:
        blocked = _student_task_gate_response(task, allow_completed_today=_task_allows_same_day_attempt_retry(task))
        if blocked:
            return blocked
    else:
        task = _upsert_reading_self_task(payload, duration_seconds, passage_number=passage_number, safe_id=safe_id)
    rejected = practice_rounds.bind_task(task, "reading", payload, passage_number)
    if rejected:
        return rejected

    grade = _grade_reading_test_answers(payload, answers, passage_number=passage_number)
    if not grade.get("total"):
        return practice_access.deny("invalid_scope", 400)

    if not task:
        return jsonify({"ok": True, "synced": False, "result": grade})

    now = datetime.utcnow()
    # A same-day redo resubmits a task that is already done; only the first
    # completion should be celebrated by the student page.
    newly_completed = task.status != "done"
    submission = ReadingTestSubmission.query.filter_by(task_id=task.id).first()
    if submission:
        preserve_legacy_submission(
            submission,
            kind="reading",
            scope_number=task.reading_passage_number,
        )
        submission.attempt_count = int(submission.attempt_count or 0) + 1
        submission.updated_at = now
    else:
        submission = ReadingTestSubmission(
            task_id=task.id,
            student_name=task.student_name,
            test_id=safe_id,
            attempt_count=1,
            created_at=now,
        )
        db.session.add(submission)

    submission.student_name = task.student_name
    submission.test_id = safe_id
    title = payload.get("title") or task.detail or safe_id
    if passage_number:
        title = f"{title} Passage {passage_number}"
    submission.test_title = title
    submission.correct_count = grade["correct"]
    submission.total_count = grade["total"]
    submission.accuracy = grade["accuracy"]
    submission.ielts_score = grade["ielts_score"]
    submission.completion_rate = 100.0
    submission.duration_seconds = duration_seconds
    submission.answers_json = json.dumps(answers, ensure_ascii=False)
    submission.results_json = json.dumps(grade["results"], ensure_ascii=False)
    submission.wrong_numbers_json = json.dumps(grade["wrong_numbers"], ensure_ascii=False)
    submission.submitted_at = now
    attempt = append_submission_attempt(
        submission,
        kind="reading",
        scope_number=task.reading_passage_number,
    )

    task.student_submitted = True
    task.submitted_at = now
    task.status = "done"
    task.accuracy = grade["accuracy"]
    task.completion_rate = 100.0
    if duration_seconds:
        task.actual_seconds = max(int(task.actual_seconds or 0), duration_seconds)
    wrong_numbers = grade.get("wrong_numbers") or []
    band_text = f"IELTS Reading {grade['ielts_score']}，" if grade.get("ielts_score") is not None else ""
    task.student_note = (
        f"剑雅阅读自动判分：{grade['correct']}/{grade['total']}，"
        f"{band_text}正确率 {grade['accuracy']}%。"
        f"{' 错题：' + '、'.join('Q' + str(n) for n in wrong_numbers[:20]) if wrong_numbers else ''}"
        f"{'…' if len(wrong_numbers) > 20 else ''}"
    )
    _sync_plan_item_from_task(task)
    _sync_reading_test_score_record(task, payload, grade)
    practice_rounds.commit_submission(attempt)

    return jsonify({
        "attempt_id": attempt.id,
        "ok": True,
        "synced": True,
        "newly_completed": newly_completed,
        "result": grade,
        "task": {
            "id": task.id,
            "status": task.status,
            **task_date_access(
                task,
                allow_completed_today=_task_allows_same_day_attempt_retry(task),
            ).as_dict(),
            "accuracy": task.accuracy,
            "completion_rate": task.completion_rate,
            "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
        },
        "submission": _serialize_reading_test_submission(submission),
    })


@app.get("/api/listening/test/<test_id>/submission")
@practice_access.with_native_identity
@practice_rounds.lookup("listening")
def api_listening_test_submission(test_id):
    """返回指定任务的整套 Test 已提交结果。"""
    data, _test_path, safe_id = _load_listening_test_payload(test_id)
    if not data:
        return jsonify({"ok": False, "error": "test_not_found"}), 404
    task, error = practice_access.assigned_task("listening", safe_id, request.args)
    if error:
        return error
    if not task:
        section_number = request.args.get("section", type=int)
        if "section" in request.args and not practice_access.valid_scope(section_number, "listening"):
            return practice_access.deny("invalid_scope", 400)
        profile = practice_access.account_profile()
        if not profile:
            return jsonify({"ok": True, "submission": None})
        # The free page reads the student's own free practice only; assignments are read
        # through their link (W4.3-5).
        candidates = (
            Task.query.filter(
                practice_access.own_practice(profile),
                Task.listening_exercise_id == safe_id,
                Task.listening_resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST,
            )
            .order_by(Task.id.desc())
            .all()
        )
        candidates = [row for row in candidates if _task_matches_section(row, section_number)]
        task = _latest_submitted_task(candidates)
        if not task:
            return jsonify({"ok": True, "submission": None})
        return jsonify({
            "ok": True,
            "task": {
                "id": task.id,
                "status": task.status,
                "accuracy": task.accuracy,
                "completion_rate": task.completion_rate,
                "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
            },
            "submission": _serialize_listening_test_submission(task.listening_test_submission),
        })
    return jsonify({
        "ok": True,
        "task": {
            "id": task.id,
            "status": task.status,
            **task_date_access(
                task,
                allow_completed_today=_task_allows_same_day_attempt_retry(task),
            ).as_dict(),
            "accuracy": task.accuracy,
            "completion_rate": task.completion_rate,
            "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
        },
        "submission": _serialize_listening_test_submission(task.listening_test_submission),
    })


@app.post("/api/listening/test/<test_id>/submit")
@practice_rounds.submission("listening")
def api_listening_test_submit(test_id):
    """提交剑雅整套 Test 答案并回写任务/报告。"""
    payload, _test_path, safe_id = _load_listening_test_payload(test_id)
    if not payload:
        return jsonify({"ok": False, "error": "test_not_found"}), 404

    data = request.get_json(silent=True) or {}
    answers = data.get("answers") if isinstance(data.get("answers"), dict) else {}
    try:
        duration_seconds = max(0, int(data.get("duration_seconds") or 0))
    except (TypeError, ValueError):
        duration_seconds = 0
    section_number = g.paper_scope
    task = g.paper_task
    if task:
        blocked = _student_task_gate_response(task, allow_completed_today=_task_allows_same_day_attempt_retry(task))
        if blocked:
            return blocked
    else:
        task = _upsert_listening_self_task(payload, safe_id, duration_seconds, section_number=section_number)
    rejected = practice_rounds.bind_task(task, "listening", payload, section_number)
    if rejected:
        return rejected

    grade = _grade_listening_test_answers(payload, answers, section_number=section_number)
    if not grade.get("total"):
        return practice_access.deny("invalid_scope", 400)

    if not task:
        return jsonify({"ok": True, "synced": False, "result": grade})

    now = datetime.utcnow()

    submission = ListeningTestSubmission.query.filter_by(task_id=task.id).first()
    if submission:
        preserve_legacy_submission(
            submission,
            kind="listening",
            scope_number=section_number,
        )
        submission.attempt_count = int(submission.attempt_count or 0) + 1
        submission.updated_at = now
    else:
        submission = ListeningTestSubmission(
            task_id=task.id,
            student_name=task.student_name,
            test_id=safe_id,
            attempt_count=1,
            created_at=now,
        )
        db.session.add(submission)

    submission.student_name = task.student_name
    submission.test_id = safe_id
    title = payload.get("title") or task.detail or safe_id
    if section_number:
        title = f"{title} Section {section_number}"
    submission.test_title = title
    submission.correct_count = grade["correct"]
    submission.total_count = grade["total"]
    submission.accuracy = grade["accuracy"]
    submission.ielts_score = grade["ielts_score"]
    submission.completion_rate = 100.0
    submission.duration_seconds = duration_seconds
    submission.answers_json = json.dumps(answers, ensure_ascii=False)
    submission.results_json = json.dumps(grade["results"], ensure_ascii=False)
    submission.wrong_numbers_json = json.dumps(grade["wrong_numbers"], ensure_ascii=False)
    submission.submitted_at = now
    attempt = append_submission_attempt(
        submission,
        kind="listening",
        scope_number=section_number,
    )

    task.student_submitted = True
    task.submitted_at = now
    task.status = "done"
    task.accuracy = grade["accuracy"]
    task.completion_rate = 100.0
    if duration_seconds:
        task.actual_seconds = max(int(task.actual_seconds or 0), duration_seconds)
    wrong_numbers = grade.get("wrong_numbers") or []
    band_text = f"IELTS Listening {grade['ielts_score']}，" if grade.get("ielts_score") is not None else ""
    task.student_note = (
        f"剑雅听力自动判分：{grade['correct']}/{grade['total']}，"
        f"{band_text}正确率 {grade['accuracy']}%。"
        f"{' 错题：' + '、'.join('Q' + str(n) for n in wrong_numbers[:20]) if wrong_numbers else ''}"
        f"{'…' if len(wrong_numbers) > 20 else ''}"
    )
    _sync_plan_item_from_task(task)

    _sync_listening_test_score_record(task, payload, grade)
    practice_rounds.commit_submission(attempt)

    return jsonify({
        "attempt_id": attempt.id,
        "ok": True,
        "synced": True,
        "result": grade,
        "task": {
            "id": task.id,
            "status": task.status,
            **task_date_access(
                task,
                allow_completed_today=_task_allows_same_day_attempt_retry(task),
            ).as_dict(),
            "accuracy": task.accuracy,
            "completion_rate": task.completion_rate,
            "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
        },
        "submission": _serialize_listening_test_submission(submission),
    })


# ---- Mock Exam (爱听写式模考) ----


def _mock_exam_listening_options() -> list[dict]:
    """合并剑桥听力 + 听力机经（如有完整 4-section 结构）作为下拉选项。"""
    options: list[dict] = []
    for book in _listening_test_catalog():
        book_label = book.get("label") or f"剑桥{book['book']}"
        for test in book.get("tests") or []:
            options.append({
                "id": test["id"],
                "label": f"{book_label} Test{test['test']} · {test.get('title') or test['id']}",
                "section_count": test.get("section_count"),
                "question_count": test.get("question_count"),
            })
    return options


def _mock_exam_reading_options() -> list[dict]:
    options: list[dict] = []
    for book in _reading_test_catalog():
        for test in book.get("tests") or []:
            options.append({
                "id": test["id"],
                "label": f"剑桥{book['book']} Test{test['test']} · 阅读 {test.get('title') or test['id']}",
                "passage_count": test.get("passage_count"),
                "question_count": test.get("question_count"),
            })
    for book in _reading_jijing_catalog():
        for test in book.get("tests") or []:
            options.append({
                "id": test["id"],
                "label": f"阅读机经 · {book.get('title') or book.get('book')} · {test.get('title') or test['id']}",
                "passage_count": test.get("passage_count"),
                "question_count": test.get("question_count"),
            })
    return options


def _mock_exam_writing_options() -> list[dict]:
    return _mock_writing.build_writing_options(_writing_test_catalog())


def _generate_mock_exam_pincode() -> str:
    raw = secrets.token_urlsafe(6).upper()
    cleaned = re.sub(r"[^A-Z0-9]", "", raw)
    return (cleaned + "PIN")[:5]


def _mock_exam_session_counts() -> dict[int, int]:
    """各模考的作答人数，一次 group by 查完，避免列表页 N+1。"""
    rows = (
        db.session.query(MockExamSession.exam_id, func.count(MockExamSession.id))
        .group_by(MockExamSession.exam_id)
        .all()
    )
    return {exam_id: count for exam_id, count in rows}


def _serialize_mock_exam(exam: MockExam, session_count: int = 0) -> dict:
    return {
        "id": exam.id,
        "session_count": session_count,
        "name": exam.name,
        "listening_test_id": exam.listening_test_id,
        "reading_test_id": exam.reading_test_id,
        "writing_test_id": exam.writing_test_id,
        "listening_minutes": exam.listening_minutes,
        "reading_minutes": exam.reading_minutes,
        "writing_minutes": exam.writing_minutes,
        "has_writing": bool(exam.writing_test_id),
        "pincode": exam.pincode,
        "is_active": bool(exam.is_active),
        "created_at": exam.created_at.strftime("%Y-%m-%d %H:%M") if exam.created_at else "",
        "entry_url": url_for("mock_exam_login", exam_id=exam.id, _external=False),
    }


def _serialize_mock_exam_session(sess: MockExamSession) -> dict:
    return {
        "id": sess.id,
        "exam_id": sess.exam_id,
        "student_name": sess.student_name,
        "status": sess.status,
        "current_section": sess.current_section,
        "started_at": sess.started_at.isoformat() if sess.started_at else None,
        "finished_at": sess.finished_at.isoformat() if sess.finished_at else None,
        "listening": {
            "submitted_at": sess.listening_submitted_at.isoformat() if sess.listening_submitted_at else None,
            "deadline_at": sess.listening_deadline_at.isoformat() if sess.listening_deadline_at else None,
            "correct": sess.listening_correct,
            "total": sess.listening_total,
            "accuracy": sess.listening_accuracy,
            "ielts_score": sess.listening_ielts_score,
            "auto_submitted": bool(sess.listening_auto_submitted),
        },
        "reading": {
            "submitted_at": sess.reading_submitted_at.isoformat() if sess.reading_submitted_at else None,
            "deadline_at": sess.reading_deadline_at.isoformat() if sess.reading_deadline_at else None,
            "correct": sess.reading_correct,
            "total": sess.reading_total,
            "accuracy": sess.reading_accuracy,
            "ielts_score": sess.reading_ielts_score,
            "auto_submitted": bool(sess.reading_auto_submitted),
        },
        "writing": _mock_writing.serialize_writing_session(sess),
    }


def _get_mock_exam_session_or_404(exam_id: int, token: str) -> tuple[MockExam | None, MockExamSession | None, tuple | None]:
    exam = MockExam.query.get(exam_id)
    if not exam:
        return None, None, ("exam_not_found", 404)
    sess = MockExamSession.query.filter_by(access_token=token, exam_id=exam.id).first()
    if not sess:
        return exam, None, ("session_not_found", 404)
    return exam, sess, None


# ---- Admin: 教师配卷 ----

@app.route("/admin/mock-exams")
@login_required
def admin_mock_exams_index():
    if not _role_can_manage_listening(current_user):
        flash("无权限管理模考。")
        return redirect(url_for("index"))
    exams = MockExam.query.order_by(MockExam.created_at.desc()).all()
    counts = _mock_exam_session_counts()
    return render_template(
        "admin/mock_exams_index.html",
        exams=[_serialize_mock_exam(e, counts.get(e.id, 0)) for e in exams],
    )


@app.route("/admin/mock-exams/create", methods=["GET", "POST"])
@login_required
def admin_mock_exams_create():
    if not _role_can_manage_listening(current_user):
        flash("无权限管理模考。")
        return redirect(url_for("index"))

    from api.mock_exam_creation import create_mock_exam

    return create_mock_exam()


@app.post("/admin/mock-exams/<int:exam_id>/regenerate-pincode")
@login_required
def admin_mock_exams_regenerate_pincode(exam_id):
    if not _role_can_manage_listening(current_user):
        return jsonify({"ok": False, "error": "forbidden"}), 403
    exam = MockExam.query.get_or_404(exam_id)
    exam.pincode = _generate_mock_exam_pincode()
    db.session.commit()
    return jsonify({"ok": True, "pincode": exam.pincode})


@app.post("/admin/mock-exams/<int:exam_id>/toggle-active")
@login_required
def admin_mock_exams_toggle_active(exam_id):
    if not _role_can_manage_listening(current_user):
        return jsonify({"ok": False, "error": "forbidden"}), 403
    exam = MockExam.query.get_or_404(exam_id)
    exam.is_active = not exam.is_active
    db.session.commit()
    return jsonify({"ok": True, "is_active": bool(exam.is_active)})


# ---- Student: 模考流程 ----

@app.route("/exam/<int:exam_id>")
def mock_exam_login(exam_id):
    """模考登录页：姓名 + pincode。"""
    exam = MockExam.query.get_or_404(exam_id)
    return render_template(
        "exam/login.html",
        exam=exam,
        start_url=_url_for_with_practice_navigation("api_mock_exam_start", exam_id=exam.id),
    )


@app.post("/api/exam/<int:exam_id>/start")
def api_mock_exam_start(exam_id):
    exam = MockExam.query.get_or_404(exam_id)
    if not exam.is_active:
        return jsonify({"ok": False, "error": "exam_inactive"}), 403

    data = request.get_json(silent=True) or request.form
    name = (data.get("name") or "").strip()
    pincode = (data.get("pincode") or "").strip().upper()
    if not name or not pincode:
        return jsonify({"ok": False, "error": "missing_fields"}), 400

    if not secrets.compare_digest(pincode, exam.pincode.upper()):
        return jsonify({"ok": False, "error": "invalid_pincode"}), 403

    profiles = StudentProfile.query.filter_by(full_name=name, is_deleted=False).all()
    if not profiles:
        return jsonify({"ok": False, "error": "student_not_found"}), 404
    if len(profiles) != 1:
        return jsonify({"ok": False, "error": "student_name_ambiguous"}), 409
    profile = profiles[0]

    sess = MockExamSession.query.filter_by(exam_id=exam.id, student_name=profile.full_name).first()
    if not sess:
        sess = MockExamSession(
            exam_id=exam.id,
            student_name=profile.full_name,
            student_profile_id=profile.id,
            access_token=secrets.token_urlsafe(24),
            current_section=MockExamSession.SECTION_INTRO,
            started_at=datetime.utcnow(),
        )
        db.session.add(sess)
    elif sess.student_profile_id is None:
        sess.student_profile_id = profile.id

    db.session.flush()
    _mock_review_workflow.remember_browser_exam_session(sess.id)
    db.session.commit()

    return jsonify({
        "ok": True,
        "session_url": _url_for_with_practice_navigation(
            "mock_exam_process", exam_id=exam.id, token=sess.access_token
        ),
    })


@app.route("/exam/<int:exam_id>/session/<token>")
def mock_exam_process(exam_id, token):
    """章节列表页（Pre-test / Listening / Reading）。"""
    exam, sess, err = _get_mock_exam_session_or_404(exam_id, token)
    if err:
        return f"模考会话不存在：{err[0]}", err[1]
    if sess.status == MockExamSession.STATUS_SUBMITTED:
        return redirect(
            _url_for_with_practice_navigation("mock_exam_result", exam_id=exam.id, token=token)
        )
    return render_template(
        "exam/process.html",
        exam=exam,
        session=sess,
        session_payload=_serialize_mock_exam_session(sess),
        has_writing=bool(exam.writing_test_id),
        listening_url=_url_for_with_practice_navigation("mock_exam_listening", exam_id=exam.id, token=token),
        reading_url=_url_for_with_practice_navigation("mock_exam_reading", exam_id=exam.id, token=token),
        writing_url=_url_for_with_practice_navigation("mock_exam_writing", exam_id=exam.id, token=token),
        result_url=_url_for_with_practice_navigation("mock_exam_result", exam_id=exam.id, token=token),
    )


def _exam_section_context(exam, sess, section):
    """构造模板用的 exam_context（顶栏、计时、提交目标）。"""
    if section == MockExamSession.SECTION_LISTENING:
        deadline = sess.listening_deadline_at
        submit_path = _url_for_with_practice_navigation("api_mock_exam_submit_listening", exam_id=exam.id, token=sess.access_token)
        section_label = "Listening"
        minutes = exam.listening_minutes
    elif section == MockExamSession.SECTION_WRITING:
        deadline = sess.writing_deadline_at
        submit_path = _url_for_with_practice_navigation("api_mock_exam_submit_writing", exam_id=exam.id, token=sess.access_token)
        section_label = "Writing"
        minutes = exam.writing_minutes
    else:
        deadline = sess.reading_deadline_at
        submit_path = _url_for_with_practice_navigation("api_mock_exam_submit_reading", exam_id=exam.id, token=sess.access_token)
        section_label = "Reading"
        minutes = exam.reading_minutes
    return {
        "exam_id": exam.id,
        "exam_name": exam.name,
        "session_token": sess.access_token,
        "student_name": sess.student_name,
        "section": section,
        "section_label": section_label,
        "minutes": minutes,
        "deadline_at": deadline.isoformat() + "Z" if deadline else None,
        "started_at": (
            sess.listening_started_at.isoformat() + "Z"
            if section == MockExamSession.SECTION_LISTENING and sess.listening_started_at
            else sess.reading_started_at.isoformat() + "Z"
            if section == MockExamSession.SECTION_READING and sess.reading_started_at
            else sess.writing_started_at.isoformat() + "Z"
            if section == MockExamSession.SECTION_WRITING and sess.writing_started_at
            else None
        ),
        "start_url": (
            _url_for_with_practice_navigation(
                "mock_exam_student.start_listening_runtime",
                exam_id=exam.id,
                token=sess.access_token,
            )
            if section == MockExamSession.SECTION_LISTENING
            else None
        ),
        "audio_complete_url": (
            _url_for_with_practice_navigation(
                "mock_exam_student.complete_listening_audio",
                exam_id=exam.id,
                token=sess.access_token,
            )
            if section == MockExamSession.SECTION_LISTENING
            else None
        ),
        "draft_url": (
            _url_for_with_practice_navigation(
                "mock_exam_student.save_objective_draft",
                exam_id=exam.id,
                token=sess.access_token,
                section=section,
            )
            if section in (
                MockExamSession.SECTION_LISTENING,
                MockExamSession.SECTION_READING,
            )
            else None
        ),
        "submit_url": submit_path,
        "next_url": _url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=sess.access_token),
        "exit_url": _url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=sess.access_token),
    }


def _mock_exam_library(exam, section):
    """题库当前版本。考试页和判分都经 _mock_exam_papers 取本场固定的试卷。"""
    load = {
        "listening": _load_listening_test_payload,
        "reading": _load_reading_test_payload,
        "writing": _load_writing_test_payload,
    }[section]
    test_id = getattr(exam, f"{section}_test_id")
    return load(test_id)[0] if test_id else None


@app.route("/exam/<int:exam_id>/session/<token>/listening")
def mock_exam_listening(exam_id, token):
    exam, sess, err = _get_mock_exam_session_or_404(exam_id, token)
    if err:
        return f"模考会话不存在：{err[0]}", err[1]
    if sess.listening_submitted_at or sess.current_section in (
        MockExamSession.SECTION_READING,
        MockExamSession.SECTION_FINISHED,
    ):
        return redirect(_url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=token))

    test = _mock_exam_papers.opening(sess, "listening", lambda k: _mock_exam_library(exam, k))
    if not test:
        return f"听力题目 {exam.listening_test_id} 不存在", 404

    if _mock_exam_runtime.finalize_expired_section(
        sess,
        exam,
        MockExamSession.SECTION_LISTENING,
        test,
    ):
        db.session.commit()
        return redirect(_url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=token))

    return render_template(
        "listening/test_practice.html",
        test=practice_materials.mock_assets(_build_simulation_payload(test, "listening"), sess),
        exam_context=_exam_section_context(exam, sess, MockExamSession.SECTION_LISTENING),
    )


@app.route("/exam/<int:exam_id>/session/<token>/reading")
def mock_exam_reading(exam_id, token):
    exam, sess, err = _get_mock_exam_session_or_404(exam_id, token)
    if err:
        return f"模考会话不存在：{err[0]}", err[1]
    if not sess.listening_submitted_at:
        return redirect(_url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=token))
    if sess.reading_submitted_at or sess.current_section == MockExamSession.SECTION_FINISHED:
        return redirect(_url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=token))

    test = _mock_exam_papers.opening(sess, "reading", lambda k: _mock_exam_library(exam, k))
    if not test:
        return f"阅读题目 {exam.reading_test_id} 不存在", 404

    now = datetime.utcnow()
    if _mock_exam_runtime.finalize_expired_section(
        sess,
        exam,
        MockExamSession.SECTION_READING,
        test,
        now,
    ):
        if sess.status == MockExamSession.STATUS_SUBMITTED:
            _mock_review_workflow.ensure_review_draft(sess)
        db.session.commit()
        return redirect(_url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=token))
    if not sess.reading_started_at:
        _mock_exam_runtime.start_section(
            sess,
            MockExamSession.SECTION_READING,
            exam.reading_minutes,
            now,
        )
        db.session.commit()

    return render_template(
        "reading/test_practice.html",
        test=practice_materials.mock_assets(_build_simulation_payload(test, "reading"), sess),
        exam_context=_exam_section_context(exam, sess, MockExamSession.SECTION_READING),
    )


@app.route("/exam/<int:exam_id>/session/<token>/writing")
def mock_exam_writing(exam_id, token):
    exam, sess, err = _get_mock_exam_session_or_404(exam_id, token)
    if err:
        return f"模考会话不存在：{err[0]}", err[1]
    if not exam.writing_test_id:
        return redirect(_url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=token))
    if not sess.reading_submitted_at:
        return redirect(_url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=token))
    if sess.writing_submitted_at or sess.status == MockExamSession.STATUS_SUBMITTED:
        return redirect(_url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=token))

    test = _mock_exam_papers.opening(sess, "writing", lambda k: _mock_exam_library(exam, k))
    if not test:
        return f"写作题目 {exam.writing_test_id} 不存在", 404

    now = datetime.utcnow()
    if not sess.writing_started_at:
        sess.writing_started_at = now
        sess.writing_deadline_at = now + timedelta(minutes=exam.writing_minutes)
        sess.current_section = MockExamSession.SECTION_WRITING
        db.session.commit()

    return render_template(
        "exam/writing.html",
        test=practice_materials.mock_assets(test, sess),
        exam=exam,
        session=sess,
        exam_context=_exam_section_context(exam, sess, MockExamSession.SECTION_WRITING),
        draft_url=_url_for_with_practice_navigation("api_mock_exam_save_writing_draft", exam_id=exam.id, token=token),
        essay_task1=sess.writing_essay_task1 or "",
        essay_task2=sess.writing_essay_task2 or "",
    )


def _persist_mock_exam_section_grade(
    sess: MockExamSession,
    section: str,
    grade: dict,
    answers: dict,
    duration_seconds: int,
    auto_submitted: bool,
    has_writing: bool = False,
):
    _mock_exam_runtime.persist_section_grade(
        sess,
        section,
        grade,
        answers,
        duration_seconds,
        auto_submitted,
        has_writing=has_writing,
    )


@app.post("/api/exam/<int:exam_id>/session/<token>/submit-listening")
def api_mock_exam_submit_listening(exam_id, token):
    exam, sess, err = _get_mock_exam_session_or_404(exam_id, token)
    if err:
        return jsonify({"ok": False, "error": err[0]}), err[1]
    if sess.listening_submitted_at:
        return jsonify({"ok": True, "already_submitted": True})

    payload = _mock_exam_papers.load(sess, "listening", lambda: _mock_exam_library(exam, "listening"))
    if not payload:
        return jsonify({"ok": False, "error": "test_not_found"}), 404

    data = request.get_json(silent=True) or {}
    incoming_answers = data.get("answers") if isinstance(data.get("answers"), dict) else {}
    try:
        duration_seconds = max(0, int(data.get("duration_seconds") or 0))
    except (TypeError, ValueError):
        duration_seconds = 0

    answers, auto_submitted = _mock_exam_runtime.submission_answers(
        sess,
        MockExamSession.SECTION_LISTENING,
        incoming_answers,
    )

    grade = _grade_listening_test_answers(payload, answers)
    _persist_mock_exam_section_grade(
        sess,
        MockExamSession.SECTION_LISTENING,
        grade,
        answers,
        duration_seconds,
        auto_submitted,
    )
    db.session.commit()

    return jsonify({
        "ok": True,
        "result": grade,
        "next_url": _url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=sess.access_token),
        "auto_submitted": auto_submitted,
    })


@app.post("/api/exam/<int:exam_id>/session/<token>/submit-reading")
def api_mock_exam_submit_reading(exam_id, token):
    exam, sess, err = _get_mock_exam_session_or_404(exam_id, token)
    if err:
        return jsonify({"ok": False, "error": err[0]}), err[1]
    if sess.reading_submitted_at:
        return jsonify({"ok": True, "already_submitted": True})

    payload = _mock_exam_papers.load(sess, "reading", lambda: _mock_exam_library(exam, "reading"))
    if not payload:
        return jsonify({"ok": False, "error": "test_not_found"}), 404

    data = request.get_json(silent=True) or {}
    incoming_answers = data.get("answers") if isinstance(data.get("answers"), dict) else {}
    try:
        duration_seconds = max(0, int(data.get("duration_seconds") or 0))
    except (TypeError, ValueError):
        duration_seconds = 0

    answers, auto_submitted = _mock_exam_runtime.submission_answers(
        sess,
        MockExamSession.SECTION_READING,
        incoming_answers,
    )

    grade = _grade_reading_test_answers(payload, answers)
    _persist_mock_exam_section_grade(
        sess,
        MockExamSession.SECTION_READING,
        grade,
        answers,
        duration_seconds,
        auto_submitted,
        has_writing=bool(exam.writing_test_id),
    )
    if sess.status == MockExamSession.STATUS_SUBMITTED:
        _mock_review_workflow.ensure_review_draft(sess)
    db.session.commit()

    return jsonify({
        "ok": True,
        "result": grade,
        "next_url": _url_for_with_practice_navigation("mock_exam_process", exam_id=exam.id, token=sess.access_token),
        "auto_submitted": auto_submitted,
    })


@app.post("/api/exam/<int:exam_id>/session/<token>/save-writing-draft")
def api_mock_exam_save_writing_draft(exam_id, token):
    exam, sess, err = _get_mock_exam_session_or_404(exam_id, token)
    if err:
        return jsonify({"ok": False, "error": err[0]}), err[1]
    if sess.writing_submitted_at:
        return jsonify({"ok": True, "already_submitted": True})

    data = request.get_json(silent=True) or {}
    counts = _mock_writing.apply_writing_draft(sess, data.get("essay_task1"), data.get("essay_task2"))
    db.session.commit()
    return jsonify({"ok": True, **counts})


@app.post("/api/exam/<int:exam_id>/session/<token>/submit-writing")
def api_mock_exam_submit_writing(exam_id, token):
    exam, sess, err = _get_mock_exam_session_or_404(exam_id, token)
    if err:
        return jsonify({"ok": False, "error": err[0]}), err[1]
    if not exam.writing_test_id:
        return jsonify({"ok": False, "error": "writing_not_configured"}), 400
    if sess.writing_submitted_at:
        return jsonify({"ok": True, "already_submitted": True})

    data = request.get_json(silent=True) or {}
    try:
        duration_seconds = max(0, int(data.get("duration_seconds") or 0))
    except (TypeError, ValueError):
        duration_seconds = 0

    now = datetime.utcnow()
    auto_submitted = _mock_writing.is_auto_submitted(sess.writing_deadline_at, now)
    counts = _mock_writing.finalize_writing_submission(
        sess,
        data.get("essay_task1"),
        data.get("essay_task2"),
        duration_seconds,
        auto_submitted,
        now=now,
    )
    sess.current_section = MockExamSession.SECTION_FINISHED
    sess.status = MockExamSession.STATUS_SUBMITTED
    sess.finished_at = now
    _mock_review_workflow.ensure_review_draft(sess)
    db.session.commit()

    return jsonify({
        "ok": True,
        "result": counts,
        "next_url": _url_for_with_practice_navigation("mock_exam_result", exam_id=exam.id, token=sess.access_token),
        "auto_submitted": auto_submitted,
    })


@app.route("/exam/<int:exam_id>/session/<token>/result")
def mock_exam_result(exam_id, token):
    exam, sess, err = _get_mock_exam_session_or_404(exam_id, token)
    if err:
        return f"模考会话不存在：{err[0]}", err[1]

    # 综合分口径与教师复盘页共用一处（雅思规则：.25 / .75 进位）
    overall_band = _mock_review.overall_band(sess.listening_ielts_score, sess.reading_ielts_score)

    def _wrong(json_blob):
        try:
            return json.loads(json_blob or "[]") or []
        except Exception:
            return []

    writing_test = None
    if exam.writing_test_id:
        writing_test, _wpath, _wsafe = _load_writing_test_payload(exam.writing_test_id)

    return render_template(
        "exam/result.html",
        exam=exam,
        session=sess,
        listening_wrong=_wrong(sess.listening_wrong_numbers_json),
        reading_wrong=_wrong(sess.reading_wrong_numbers_json),
        overall_band=overall_band,
        has_writing=bool(exam.writing_test_id),
        writing_test=practice_materials.mock_assets(writing_test, sess) if writing_test else None,
    )


@app.route("/listening/<exercise_id>")
def listening_player(exercise_id):
    """精听播放器页面。"""
    payload, _json_path, safe_id = _load_listening_meta(exercise_id)
    if payload is None:
        return "精听练习不存在", 404
    profile = _current_practice_student_profile()
    progress_owner = practice_access.owner_key() or (profile.full_name if profile else "")
    return render_template("listening/player.html", exercise_id=safe_id, progress_owner=progress_owner)


@app.post("/api/listening/<exercise_id>/delete")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def api_delete_listening_exercise(exercise_id):
    payload, json_path, safe_id = _load_listening_meta(exercise_id)
    if payload is None or not json_path:
        return jsonify({"ok": False, "error": "exercise_not_found"}), 404

    linked_count = Task.query.filter_by(listening_exercise_id=safe_id).count()
    if linked_count > 0:
        return jsonify({
            "ok": False,
            "error": "exercise_in_use",
            "message": f"已有 {linked_count} 个任务引用该精听练习，无法删除。"
        }), 400

    to_delete = [json_path]
    transcript_path = _listening_root() / f"{safe_id}.txt"
    if transcript_path.exists():
        to_delete.append(transcript_path)
    audio_name = payload.get("audio")
    if audio_name:
        audio_path = _listening_root() / secure_filename(audio_name)
        if audio_path.exists():
            to_delete.append(audio_path)

    for file_path in to_delete:
        try:
            file_path.unlink(missing_ok=True)
        except Exception as exc:
            current_app.logger.warning("Failed deleting listening asset %s: %s", file_path, exc)

    return jsonify({"ok": True, "deleted_id": safe_id})


@app.route("/api/listening/verify", methods=["POST"])
def api_listening_verify():
    """验证学生姓名是否在系统中，并写入轻量 session 用于练习页任务推送。"""
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"ok": False, "error": "missing_name"}), 400
    if not practice_access.can_use_name():
        return practice_access.deny("account_session")
    profile = practice_access.unique_profile(name)
    if not profile:
        session.pop("practice_student_name", None)
        return jsonify({"ok": False, "error": "student_not_found"}), 404
    session["practice_student_name"] = profile.full_name
    today_iso = beijing_today().isoformat()
    task_count = Task.query.filter(
        practice_access.visible_tasks(profile),
        Task.date == today_iso,
        or_(
            Task.listening_exercise_id.isnot(None),
            Task.reading_test_id.isnot(None),
        ),
    ).count()
    return jsonify({
        "ok": True,
        "name": profile.full_name,
        "task_count": task_count,
    })


@app.route("/api/practice/identity")
def api_practice_identity():
    """Return the lightweight identity currently attached to public practice."""
    if _practice_staff_mode():
        return jsonify({
            "ok": True,
            "verified": False,
            "bypass_identity": True,
            "mode": "staff" if _current_user_is_practice_staff() else "classroom",
            "name": _practice_staff_label(),
            "hint": _practice_staff_hint(),
        })
    profile = _current_practice_student_profile()
    if not profile:
        return jsonify({"ok": True, "verified": False})
    return jsonify({
        "ok": True,
        "verified": True,
        "owner_key": practice_access.owner_key(),
        "name": profile.full_name,
    })


@app.route("/api/practice/me")
def api_practice_me():
    """Return whether the current web session belongs to a student account."""
    return jsonify({
        "ok": True,
        "is_student": bool(practice_access.account_profile()),
    })


@app.route("/api/practice/word-lookup", methods=["POST"])
def api_practice_word_lookup():
    """Look up one selected English word for listening/reading review pages."""
    payload = request.get_json(silent=True) or {}
    word = _normalize_lookup_word(payload.get("word"))
    if not word:
        return jsonify({"ok": False, "error": "invalid_word"}), 400

    cached = _lookup_cached_word_translation(word)
    if cached:
        return jsonify(cached)

    local = _lookup_dictation_word_translation(word)
    if local:
        return jsonify(local)

    if _word_lookup_rate_limited():
        return jsonify({"ok": False, "error": "rate_limited"}), 429

    upstream = _lookup_google_word_translation(word)
    if upstream:
        return jsonify(upstream)
    fallback = _lookup_youdao_word_translation(word)
    if fallback:
        return jsonify(fallback)
    return jsonify({"ok": False, "error": "upstream"}), 502


@app.route("/api/practice/save-word", methods=["POST"])
@login_required
@role_required(User.ROLE_STUDENT)
def api_practice_save_word():
    """Save one selected word into the student's cross-device vocabulary list."""
    if current_user.role != User.ROLE_STUDENT:
        return jsonify({"ok": False, "error": "forbidden"}), 403

    payload = request.get_json(silent=True) or {}
    raw_word = (payload.get("word") or "").strip()
    word_norm = _normalize_lookup_word(raw_word)
    if not word_norm:
        return jsonify({"ok": False, "error": "invalid_word"}), 400

    translation = (payload.get("translation") or "").strip()[:500] or None
    source_kind = (payload.get("source_kind") or "manual").strip()[:32] or "manual"
    if source_kind not in {
        "listening_test",
        "reading_test",
        "listening_jijing",
        "reading_jijing",
        "manual",
    }:
        source_kind = "manual"
    source_ref = (payload.get("source_ref") or "").strip()[:80] or None
    now = datetime.utcnow()

    row = StudentSavedWord.query.filter_by(
        student_id=current_user.id,
        word_norm=word_norm,
    ).first()
    if row:
        row.archived_at = None
        row.word_display = raw_word[:80] or row.word_display or word_norm
        row.translation = translation or row.translation
        row.source_kind = source_kind or row.source_kind
        row.source_ref = source_ref or row.source_ref
        row.updated_at = now
    else:
        row = StudentSavedWord(
            student_id=current_user.id,
            word_norm=word_norm,
            word_display=raw_word[:80] or word_norm,
            translation=translation,
            source_kind=source_kind,
            source_ref=source_ref,
            updated_at=now,
        )
        db.session.add(row)
    db.session.commit()
    return jsonify({
        "ok": True,
        "id": row.id,
        "word": row.word_display,
        "translation": row.translation or "",
    })


def _practice_task_status_label(task) -> tuple[str, str]:
    workflow = task_workflow_status(task)
    if workflow == "completed":
        return "done", "已完成"
    if workflow == "submitted":
        return "submitted", "已提交，待批改"
    if workflow == "in_progress":
        return "in_progress", "进行中"
    return "pending", "未开始"


def _practice_task_sort_key(task: Task) -> tuple[int, str, int]:
    status_key, _ = _practice_task_status_label(task)
    status_order = {
        "in_progress": 0,
        "pending": 1,
        "done": 2,
    }.get(status_key, 3)
    return (status_order, task.date or "", int(task.id or 0))


def _practice_task_source_label(task: Task) -> str:
    if task.grading_mode == "reading_study":
        return "阅读精读"
    if task.grading_mode == "question_type_practice":
        return "IELTS 题型专项"
    if task.grading_mode == WRITING_TASK_TYPE:
        snapshot = writing_snapshot_from_task(task) or {}
        return (
            "IELTS 大作文母题"
            if snapshot.get("writing_resource_type") == "mother_topic"
            else "IELTS 写作真题"
        )
    if task.reading_test_id:
        test_id = (task.reading_test_id or "").strip()
        if test_id.startswith("reading_jijing_"):
            return "阅读机经"
        return "剑雅阅读"
    if task.listening_exercise_id:
        resource_type = _task_listening_resource_type(task)
        if resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST:
            return "剑雅听力"
        if resource_type == LISTENING_RESOURCE_JIJING:
            return "听力机经"
        return "精听"
    return "刷题"


def _practice_title_with_scope(
    title: str,
    number: int | None,
    labels: tuple[str, ...],
    display_label: str,
) -> str:
    clean_title = (title or "").strip()
    if not number:
        return clean_title
    label_pattern = "|".join(re.escape(label) for label in labels)
    if re.search(rf"\b(?:{label_pattern})\s*{int(number)}\b", clean_title, re.IGNORECASE):
        return clean_title
    return f"{clean_title} · {display_label} {int(number)}" if clean_title else f"{display_label} {int(number)}"


def _practice_task_payload(task, *, vocabulary_payloads=None, profile=None, read_only=False) -> dict | None:
    if vocabulary_payloads and task.id in vocabulary_payloads:
        return vocabulary_payloads[task.id]
    if task.grading_mode == "reading_study":
        from services.reading_study_task_views import belongs_to_profile, practice_task_payload

        if profile is None or not belongs_to_profile(task, profile):
            return None
        return practice_task_payload(task)
    access = task_date_access(task)
    if task.grading_mode == "question_type_practice":
        from services.question_type_assignments import assignment_url
        from services.question_type_practice import snapshot_from_task

        snapshot = snapshot_from_task(task)
        url = assignment_url(task)
        if not snapshot or not url:
            return None
        category = "题型专项"
        title = task.detail or snapshot.get("standard_type_label") or "IELTS 题型专项"
    elif task.grading_mode == WRITING_TASK_TYPE:
        snapshot = writing_snapshot_from_task(task)
        url = writing_assignment_url(task)
        if not snapshot or not url:
            return None
        category = "写作母题" if snapshot["writing_resource_type"] == "mother_topic" else "写作真题"
        title = snapshot.get("title") or task.detail or "IELTS 写作练习"
    elif task.listening_exercise_id:
        if not read_only and not task.listening_access_token and access.state in {"today", "completed"}:
            task.listening_access_token = secrets.token_urlsafe(16)
        url = None if read_only else _task_listening_url(task, absolute=False)
        if not read_only and not url and access.state not in {"future", "expired"}:
            return None
        resource_type = _task_listening_resource_type(task)
        if resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST:
            category = "听力整套"
        elif resource_type == LISTENING_RESOURCE_JIJING:
            category = "听力机经"
        else:
            category = "精听"
        title = task.detail or task.listening_exercise_id
        if resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST:
            title = _practice_title_with_scope(
                title,
                _task_listening_section_number(task),
                ("section", "part"),
                "Part",
            )
    elif task.reading_test_id:
        if not read_only and not task.reading_access_token and access.state in {"today", "completed"}:
            task.reading_access_token = secrets.token_urlsafe(16)
        url = None if read_only else _task_reading_url(task, absolute=False)
        if not read_only and not url and access.state not in {"future", "expired"}:
            return None
        category = "阅读"
        title = task.detail or task.reading_test_id
        if task.reading_passage_number:
            title = _practice_title_with_scope(
                title,
                int(task.reading_passage_number),
                ("passage",),
                "Passage",
            )
    else:
        return None

    status_key, status_label = _practice_task_status_label(task)
    if access.state in {"future", "expired"} and task_workflow_status(task) in {
        "pending",
        "in_progress",
    }:
        status_label = access.workflow_label
    accuracy = float(task.accuracy or 0.0)
    completion = float(task.completion_rate or 0.0) if task.completion_rate is not None else None
    return {
        "id": task.id,
        "category": category,
        "source_label": _practice_task_source_label(task),
        "title": title,
        "url": url,
        "date": task.date or "",
        "status": status_key,
        "raw_status": status_key,
        "status_label": status_label,
        "display_status": access.state,
        **access.as_dict(),
        "accuracy": round(accuracy, 1) if status_key == "done" else None,
        "completion_rate": round(completion, 1) if completion is not None else None,
        "note": task.note or "",
    }


@app.route("/api/practice/tasks")
def api_practice_tasks():
    """Return assigned web-practice tasks for the current verified student."""
    if _practice_staff_mode():
        return jsonify({
            "ok": True,
            "verified": False,
            "groups": {"assistant": [], "teacher": []},
        })

    profile = practice_access.account_profile()
    if not profile:
        return jsonify({"ok": False, "error": "not_verified"}), 401

    today = beijing_today()
    window_start = today - timedelta(days=30)
    window_end = today + timedelta(days=14)
    window_start_iso = window_start.isoformat()
    window_end_iso = window_end.isoformat()

    rows = (
        Task.query.filter(
            practice_access.visible_tasks(profile),
            or_(
                Task.listening_exercise_id.isnot(None),
                Task.reading_test_id.isnot(None),
                Task.grading_mode == "question_type_practice",
                Task.grading_mode == "reading_study",
                Task.grading_mode == WRITING_TASK_TYPE,
                vocabulary_tasks.vocabulary_task_clause(
                    enabled=app.config.get("PRACTICE_VOCABULARY_WEB_ENABLED", False)
                ),
            ),
            or_(
                Task.date.is_(None),
                Task.date == "",
                Task.date >= window_start_iso,
                Task.status.notin_(("done", "completed", "finished", "submitted")),
            ),
            or_(
                Task.date.is_(None),
                Task.date == "",
                Task.date <= window_end_iso,
                Task.status.notin_(("done", "completed", "finished", "submitted")),
            ),
        )
        .order_by(Task.date.asc(), Task.id.asc())
        .all()
    )

    creator_ids = {task.created_by for task in rows if task.created_by}
    creator_roles: dict[int, str] = {}
    if creator_ids:
        creator_roles = {
            uid: role
            for uid, role in db.session.query(User.id, User.role)
            .filter(User.id.in_(creator_ids))
            .all()
        }

    vocabulary_payloads = vocabulary_tasks.vocabulary_list_payloads(
        profile, rows, enabled=app.config.get("PRACTICE_VOCABULARY_WEB_ENABLED", False)
    )
    groups = {"assistant": [], "teacher": []}
    read_only = getattr(request, "desktop_admitted", False)
    tokens_changed = False
    for task in vocabulary_tasks.sort_practice_tasks(
        rows, vocabulary_payloads, _practice_task_sort_key
    ):
        group_key = assignment_group(task, creator_roles.get(task.created_by))
        if not group_key:
            continue
        had_listening_token = task.listening_access_token
        had_reading_token = task.reading_access_token
        payload = _practice_task_payload(
            task, vocabulary_payloads=vocabulary_payloads, profile=profile, read_only=read_only
        )
        if not payload:
            continue
        if read_only:
            payload = study_desk.task_summary(payload, task)
        payload["assigned_by_role"] = creator_roles.get(task.created_by) or ""
        payload["assigned_group"] = group_key
        groups.setdefault(group_key, []).append(payload)
        if (
            task.listening_access_token != had_listening_token
            or task.reading_access_token != had_reading_token
        ):
            tokens_changed = True

    if tokens_changed and not read_only:
        db.session.commit()

    return jsonify({
        "ok": True,
        "verified": True,
        "name": profile.full_name,
        "groups": groups,
    })


@app.route("/api/student/practices/today")
def api_student_practices_today():
    profile = practice_access.account_profile()
    if not profile:
        return practice_access.deny("not_verified",401)
    today_iso = beijing_today().isoformat()
    tasks = (
        Task.query.filter(
            practice_access.visible_tasks(profile),
            Task.date == today_iso,
            or_(
                Task.listening_exercise_id.isnot(None),
                Task.reading_test_id.isnot(None),
                Task.grading_mode == "question_type_practice",
                Task.grading_mode == WRITING_TASK_TYPE,
            ),
        )
        .order_by(Task.id.asc())
        .all()
    )
    payloads: list[dict] = []
    tokens_changed = False
    for task in tasks:
        had_listening_token = task.listening_access_token
        had_reading_token = task.reading_access_token
        payload = _practice_task_payload(task)
        if payload is None:
            continue
        if task.listening_access_token != had_listening_token or task.reading_access_token != had_reading_token:
            tokens_changed = True
        payloads.append(payload)
    if tokens_changed:
        db.session.commit()
    return jsonify({
        "ok": True,
        "name": profile.full_name,
        "date": today_iso,
        "tasks": payloads,
    })


@app.route("/api/listening/<exercise_id>")
def api_listening_data(exercise_id):
    """返回精听练习的 JSON 数据。"""
    safe_id = secure_filename(exercise_id)
    json_path = Path(app.static_folder) / "listening" / f"{safe_id}.json"
    if not json_path.exists():
        return jsonify({"error": "练习不存在"}), 404
    data = json.loads(json_path.read_text(encoding="utf-8"))
    return jsonify(data)


@app.route("/listening/upload")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def listening_upload():
    """精听练习上传页面（需登录）。"""
    return render_template("listening/upload.html")


# 存储异步处理任务状态（文件持久化，避免多 worker 进程内字典不共享）
def _task_status_path(task_id):
    d = Path(app.static_folder) / "listening" / ".tasks"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{task_id}.json"

def _set_task_status(task_id, data):
    _task_status_path(task_id).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

def _get_task_status(task_id):
    p = _task_status_path(task_id)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


@app.route("/api/listening/upload", methods=["POST"])
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def api_listening_upload():
    """接收音频+文本，启动后台对齐任务。"""
    title = request.form.get("title", "").strip()
    transcript = request.form.get("transcript", "").strip()
    translation = request.form.get("translation", "").strip()
    audio_file = request.files.get("audio")
    try:
        skip_seconds = float(request.form.get("skip_seconds", 0) or 0)
    except (ValueError, TypeError):
        skip_seconds = 0

    if not title or not transcript or not audio_file:
        return jsonify({"error": "请填写标题、上传音频并输入原文"}), 400

    # 检查文件类型
    ext = audio_file.filename.rsplit(".", 1)[-1].lower() if "." in audio_file.filename else ""
    if ext not in ("mp3", "wav", "m4a"):
        return jsonify({"error": "仅支持 MP3、WAV、M4A 格式"}), 400

    # 生成 exercise_id
    exercise_id = re.sub(r"[^\w]", "_", title).lower().strip("_")
    if not exercise_id:
        exercise_id = f"exercise_{uuid.uuid4().hex[:8]}"

    # 保存音频文件（保留原始扩展名）
    listening_dir = Path(app.static_folder) / "listening"
    listening_dir.mkdir(parents=True, exist_ok=True)
    audio_ext = ext or "mp3"
    audio_dest = listening_dir / f"{exercise_id}.{audio_ext}"
    audio_file.save(str(audio_dest))

    # 保存原文到临时文件
    transcript_path = listening_dir / f"{exercise_id}.txt"
    transcript_path.write_text(transcript, encoding="utf-8")

    # 创建任务
    task_id = uuid.uuid4().hex[:12]
    _set_task_status(task_id, {
        "status": "processing",
        "message": "正在处理音频，请稍候...",
        "progress": 20,
        "exercise_id": exercise_id,
        "title": title,
    })

    # 启动后台线程处理
    import threading
    thread = threading.Thread(
        target=_process_listening_task,
        args=(task_id, exercise_id, title, str(audio_dest), transcript, translation, str(listening_dir), audio_ext, skip_seconds),
        daemon=True,
    )
    thread.start()

    return jsonify({"task_id": task_id})


def _process_listening_task(task_id, exercise_id, title, audio_path, transcript, translation, output_dir, audio_ext="mp3", skip_seconds=0):
    """后台线程：用 Whisper 转录并与原文对齐。"""
    import ssl
    ssl._create_default_https_context = ssl._create_unverified_context

    try:
        _set_task_status(task_id, {
            "status": "processing", "message": "正在加载语音识别模型...",
            "progress": 30, "exercise_id": exercise_id, "title": title,
        })

        import whisper
        model = whisper.load_model("base")

        _set_task_status(task_id, {
            "status": "processing", "message": "正在识别音频...",
            "progress": 50, "exercise_id": exercise_id, "title": title,
        })

        result = model.transcribe(audio_path, word_timestamps=True, language="en", verbose=False)

        _set_task_status(task_id, {
            "status": "processing", "message": "正在对齐文本...",
            "progress": 80, "exercise_id": exercise_id, "title": title,
        })

        # 解析用户提供的原文
        user_sentences = [_strip_listening_speaker_label(s) for s in transcript.strip().splitlines() if s.strip()]
        user_sentences = [s for s in user_sentences if s]

        # 如果用户没有分行，按标点自动断句
        if len(user_sentences) == 1:
            import re as _re
            text = user_sentences[0]
            user_sentences = [_strip_listening_speaker_label(s) for s in _re.split(r'(?<=[.!?])\s+', text) if s.strip()]
            user_sentences = [s for s in user_sentences if s]

        translation_sentences = _split_translation_text(translation, len(user_sentences))

        # 获取 Whisper 的段级时间戳
        whisper_segments = []
        for seg in result.get("segments", []):
            text = seg["text"].strip()
            if text:
                whisper_segments.append({
                    "start": round(seg["start"], 2),
                    "end": round(seg["end"], 2),
                    "text": text,
                })

        # 对齐策略：用户提供的句子数 vs Whisper 的段数
        if len(user_sentences) > 1 and len(whisper_segments) > 0:
            # 用户已分句，尝试将 Whisper 时间戳匹配到用户的句子
            segments = _align_user_text_with_whisper(user_sentences, whisper_segments, skip_seconds)
        else:
            # 直接使用 Whisper 的分段结果，跳过指定秒数之前的段
            segments = []
            for i, seg in enumerate(whisper_segments):
                if skip_seconds > 0 and seg["end"] <= skip_seconds:
                    continue
                segments.append({
                    "id": len(segments) + 1,
                    "start": seg["start"],
                    "end": seg["end"],
                    "text": _strip_listening_speaker_label(seg["text"]),
                })

        # 合并过短的片段
        segments = _merge_short(segments)

        if translation_sentences:
            for i, seg in enumerate(segments):
                if i < len(translation_sentences):
                    seg["translation"] = translation_sentences[i]

        # 生成 JSON
        data = {
            "id": exercise_id,
            "title": title,
            "audio": f"{exercise_id}.{audio_ext}",
            "parts": [{"name": "Full", "segments": segments}],
        }
        json_path = Path(output_dir) / f"{exercise_id}.json"
        json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

        # 清理临时文本文件
        txt_path = Path(output_dir) / f"{exercise_id}.txt"
        if txt_path.exists():
            txt_path.unlink()

        _set_task_status(task_id, {
            "status": "done",
            "message": "处理完成",
            "progress": 100,
            "exercise_id": exercise_id,
            "title": title,
            "segment_count": len(segments),
        })

    except Exception as e:
        _set_task_status(task_id, {
            "status": "error",
            "exercise_id": exercise_id,
            "title": title,
            "error": str(e),
        })


def _align_user_text_with_whisper(user_sentences, whisper_segments, skip_seconds=0):
    """将用户提供的句子文本与 Whisper 的时间戳对齐。"""
    def normalize(t):
        return re.sub(r"[^\w\s]", "", t.lower()).split()

    # 如果指定了跳过秒数，过滤掉开头的 Whisper 段
    if skip_seconds > 0:
        whisper_segments = [s for s in whisper_segments if s["end"] > skip_seconds]

    segments = []
    w_idx = 0

    for u_idx, user_text in enumerate(user_sentences):
        user_text = _strip_listening_speaker_label(user_text)
        user_words = normalize(user_text)
        if not user_words:
            continue

        # 第一句搜索全部剩余 whisper 段（正文可能在音频中间才开始）
        # 后续句子只往前搜 5 段（前一句已经定位好了）
        search_range = len(whisper_segments) - w_idx if u_idx == 0 else min(5, len(whisper_segments) - w_idx)

        best_start = w_idx
        best_score = -1
        for offset in range(search_range):
            check = w_idx + offset
            if check >= len(whisper_segments):
                break
            w_words = normalize(whisper_segments[check]["text"])
            # 计算前几个词的匹配度
            score = sum(1 for a, b in zip(user_words[:4], w_words[:4]) if a == b)
            if score > best_score:
                best_score = score
                best_start = check

        # 确定这个用户句子覆盖多少个 whisper 段
        start_time = whisper_segments[best_start]["start"]
        end_idx = best_start

        # 累积 whisper 段的词数直到接近用户句子的词数
        accumulated_words = 0
        target_words = len(user_words)
        while end_idx < len(whisper_segments) and accumulated_words < target_words:
            w_words = normalize(whisper_segments[end_idx]["text"])
            accumulated_words += len(w_words)
            end_idx += 1

        end_time = whisper_segments[min(end_idx, len(whisper_segments)) - 1]["end"]
        w_idx = end_idx

        segments.append({
            "id": len(segments) + 1,
            "start": round(start_time, 2),
            "end": round(end_time, 2),
            "text": user_text,
        })

    return segments


def _split_translation_text(translation_text, expected_count=0):
    """解析译文；优先按行，其次按中文句末标点自动断句。"""
    if not translation_text:
        return []

    lines = [s.strip() for s in translation_text.strip().splitlines() if s.strip()]
    if len(lines) > 1:
        return lines

    if len(lines) == 1 and expected_count != 1:
        import re as _re
        text = lines[0]
        auto = [s.strip() for s in _re.split(r'(?<=[。！？!?])\s*', text) if s.strip()]
        if auto:
            return auto

    return lines


def _merge_short(segments, min_dur=1.5):
    """合并过短的片段。"""
    if not segments:
        return segments
    merged = [segments[0]]
    for seg in segments[1:]:
        if seg["end"] - seg["start"] < min_dur and merged:
            merged[-1]["end"] = seg["end"]
            merged[-1]["text"] += " " + seg["text"]
        else:
            merged.append(seg)
    for i, s in enumerate(merged):
        s["id"] = i + 1
    return merged


@app.route("/api/listening/upload/status/<task_id>")
@login_required
@role_required(User.ROLE_ADMIN, User.ROLE_TEACHER, User.ROLE_ASSISTANT)
def api_listening_upload_status(task_id):
    """查询处理任务状态。"""
    task = _get_task_status(task_id)
    if not task:
        return jsonify({"error": "任务不存在"}), 404
    return jsonify(task)


def _resolve_listening_access_token():
    """从 query 或 JSON body 中获取精听任务访问令牌。"""
    return (
        request.args.get("token")
        or (request.get_json(silent=True) or {}).get("token")
        or ""
    ).strip()


def _serialize_listening_cloze_results(results):
    """Expose canonical word judgments in the shape shared by both JS clients."""
    return [
        {
            "index": row.get("index"),
            "wordIndex": row.get("word_index"),
            "answer": row.get("answer", ""),
            "rawAnswer": row.get("raw_answer", ""),
            "isCorrect": bool(row.get("is_correct")),
            "isExtra": bool(row.get("is_extra")),
        }
        for row in (results or [])
    ]


def _canonical_results_for_saved_listening_segment(exercise_data, row):
    """Best-effort canonical detail for legacy progress rows.

    A few historical rows predate canonical coordinates. Their aggregate score
    remains readable even if their old coordinates cannot be regraded safely.
    """
    try:
        grade = grade_first_attempt(
            exercise_data,
            row.segment_index,
            segment_text=row.segment_text or "",
            hidden_word_indices=json.loads(row.hidden_word_indices or "[]"),
            answers=json.loads(row.answers_json or "[]"),
        )
    except (ListeningClozeValidationError, TypeError, ValueError, json.JSONDecodeError):
        return []
    return _serialize_listening_cloze_results(grade["results"])


@app.route("/api/student/listening/task/<int:task_id>")
def api_student_listening_task(task_id):
    """返回任务信息 + 精听数据 + 已有做题进度。"""
    access_token = _resolve_listening_access_token()
    if not access_token:
        return jsonify({"ok": False, "error": "missing_token"}), 400

    task = Task.query.get(task_id)
    if not task or not task.listening_exercise_id or practice_access.is_paper(task):
        return jsonify({"ok": False, "error": "task_not_found"}), 404
    if not task.listening_access_token or not secrets.compare_digest(task.listening_access_token, access_token):
        return jsonify({"ok": False, "error": "invalid_token"}), 403
    access = task_date_access(task)

    # 加载精听 JSON
    safe_id = secure_filename(task.listening_exercise_id)
    json_path = Path(app.static_folder) / "listening" / f"{safe_id}.json"
    if not json_path.exists():
        return jsonify({"ok": False, "error": "exercise_not_found"}), 404
    exercise_data = json.loads(json_path.read_text(encoding="utf-8"))
    task_exercise_data = _build_listening_task_payload(task, exercise_data)
    training_policy = task_training_policy(task)
    selected_indices = set(task_exercise_data.get("selected_segment_indices") or [])

    # 已有进度
    results = ListeningSegmentResult.query.filter_by(task_id=task_id).all()
    progress = {}
    for r in results:
        if selected_indices and r.segment_index not in selected_indices:
            continue
        progress[r.segment_index] = {
            "segment_index": r.segment_index,
            # Coordinate basis for legacy and new listening-cloze clients.
            # Older web saves stripped text; older mini-program saves original
            # text including the speaker label. Clients must restore the saved
            # indices against this exact text rather than recalculate them.
            "segment_text": r.segment_text or "",
            "correct_words": r.correct_words,
            "total_words": r.total_words,
            "accuracy": r.accuracy,
            "is_completed": r.is_completed,
            "attempt_count": r.attempt_count,
            "training_level": r.training_level,
            "hidden_word_indices": json.loads(r.hidden_word_indices) if r.hidden_word_indices else [],
            "answers_json": json.loads(r.answers_json) if r.answers_json else [],
            "results": _canonical_results_for_saved_listening_segment(exercise_data, r),
        }

    repeat_results = ListeningRepeatResult.query.filter_by(task_id=task_id).all()
    repeat_progress = {}
    for row in repeat_results:
        if selected_indices and row.segment_index not in selected_indices:
            continue
        repeat_progress[row.segment_index] = _serialize_listening_repeat_result(row)

    repeat_summary = _listening_repeat_summary(
        [row for row in repeat_results if not selected_indices or row.segment_index in selected_indices],
        task_exercise_data.get("selected_segment_count") or sum(
            len(part.get("segments", [])) for part in task_exercise_data.get("parts", [])
        ),
    )

    return jsonify({
        "ok": True,
        "task": {
            "id": task.id,
            "student_name": task.student_name,
            "status": task.status,
            **access.as_dict(),
            "assignment_note": assignment_note(task),
            "accuracy": task.accuracy,
            "completion_rate": task.completion_rate,
            "selected_segment_count": task_exercise_data.get("selected_segment_count"),
            "listening_training_mode": task_training_mode(task),
            "listening_training_policy": training_policy,
        },
        "exercise": practice_materials.native_media(task_exercise_data, task),
        "progress": progress,
        "repeat_progress": repeat_progress,
        "repeat_summary": repeat_summary,
    })


@app.route("/api/student/listening/task/<int:task_id>/segment/<int:segment_index>", methods=["POST"])
def api_student_listening_submit_segment(task_id, segment_index):
    """提交单句听写结果，自动汇总到 Task。"""
    data = request.get_json() or {}
    access_token = _resolve_listening_access_token()
    if not access_token:
        return jsonify({"ok": False, "error": "missing_token"}), 400

    task = Task.query.get(task_id)
    if not task or not task.listening_exercise_id or practice_access.is_paper(task):
        return jsonify({"ok": False, "error": "task_not_found"}), 404
    if not task.listening_access_token or not secrets.compare_digest(task.listening_access_token, access_token):
        return jsonify({"ok": False, "error": "invalid_token"}), 403
    blocked = _student_task_gate_response(task)
    if blocked:
        return blocked
    selected_indices = _selected_listening_segment_indices(task)
    if selected_indices and segment_index not in set(selected_indices):
        return jsonify({"ok": False, "error": "segment_not_assigned"}), 400

    # A first attempt is immutable. Retries caused by a lost response return the
    # already persisted result instead of incrementing attempts or overwriting
    # the student's original score.
    result = ListeningSegmentResult.query.filter_by(
        task_id=task_id, segment_index=segment_index
    ).first()
    if result:
        existing_results = []
        safe_id = secure_filename(task.listening_exercise_id)
        existing_json_path = Path(app.static_folder) / "listening" / f"{safe_id}.json"
        if existing_json_path.exists():
            try:
                existing_exercise_data = json.loads(existing_json_path.read_text(encoding="utf-8"))
                existing_results = _canonical_results_for_saved_listening_segment(
                    existing_exercise_data, result
                )
            except (OSError, TypeError, ValueError, json.JSONDecodeError):
                existing_results = []
        return jsonify({
            "ok": True,
            "already_saved": True,
            "segment": {
                "segment_index": segment_index,
                "segment_text": result.segment_text or "",
                "accuracy": result.accuracy,
                "correct_words": result.correct_words,
                "total_words": result.total_words,
                "hidden_word_indices": json.loads(result.hidden_word_indices or "[]"),
                "answers": json.loads(result.answers_json or "[]"),
                "results": existing_results,
                "training_level": result.training_level,
            },
            "task": {
                "status": task.status,
                "accuracy": task.accuracy,
                "completion_rate": task.completion_rate,
            },
        })

    safe_id = secure_filename(task.listening_exercise_id)
    json_path = Path(app.static_folder) / "listening" / f"{safe_id}.json"
    if not json_path.exists():
        return jsonify({"ok": False, "error": "exercise_not_found"}), 404
    ex_data = json.loads(json_path.read_text(encoding="utf-8"))
    try:
        training_level = validate_first_attempt_level(
            task,
            ex_data,
            segment_index,
            submitted_level=data.get("training_level"),
            hidden_word_indices=data.get("hidden_word_indices"),
        )
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 409
    try:
        grade = grade_first_attempt(
            ex_data,
            segment_index,
            segment_text=data.get("segment_text", ""),
            hidden_word_indices=data.get("hidden_word_indices", []),
            answers=data.get("answers", []),
        )
    except ListeningClozeValidationError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    correct_words = grade["correct_words"]
    total_words = grade["total_words"]
    accuracy = grade["accuracy"]
    hidden_word_indices = grade["hidden_word_indices"]
    answers_json = grade["answers"]
    duration_seconds = data.get("duration_seconds")
    result = ListeningSegmentResult(
        task_id=task_id,
        student_name=task.student_name,
        segment_index=segment_index,
        segment_text=grade["segment_text"],
        hidden_word_indices=json.dumps(hidden_word_indices),
        answers_json=json.dumps(answers_json),
        correct_words=correct_words,
        total_words=total_words,
        accuracy=accuracy,
        is_completed=True,
        attempt_count=1,
        training_level=training_level,
    )
    db.session.add(result)

    db.session.flush()
    all_results = ListeningSegmentResult.query.filter_by(task_id=task_id).all()
    update_task_progress_summary(
        task,
        all_results,
        total_segments=_listening_segment_count_for_task(task, ex_data),
        duration_seconds=duration_seconds,
    )

    db.session.commit()

    return jsonify({
        "ok": True,
        "segment": {
            "segment_index": segment_index,
            "accuracy": accuracy,
            "correct_words": correct_words,
            "total_words": total_words,
            "segment_text": grade["segment_text"],
            "hidden_word_indices": hidden_word_indices,
            "answers": answers_json,
            "results": _serialize_listening_cloze_results(grade["results"]),
            "training_level": training_level,
        },
        "task": {
            "status": task.status,
            "accuracy": task.accuracy,
            "completion_rate": task.completion_rate,
        },
    })


@app.route("/api/student/listening/task/<int:task_id>/segment/<int:segment_index>/repeat", methods=["POST"])
def api_student_listening_repeat_segment(task_id, segment_index):
    """提交单句跟读录音并返回腾讯 SOE 评测结果。"""
    data = request.get_json() or {}
    access_token = _resolve_listening_access_token()
    if not access_token:
        return jsonify({"ok": False, "error": "missing_token"}), 400

    task = Task.query.get(task_id)
    if not task or not task.listening_exercise_id or practice_access.is_paper(task):
        return jsonify({"ok": False, "error": "task_not_found"}), 404
    if not task.listening_access_token or not secrets.compare_digest(task.listening_access_token, access_token):
        return jsonify({"ok": False, "error": "invalid_token"}), 403
    blocked = _student_task_gate_response(task)
    if blocked:
        return blocked

    selected_indices = _selected_listening_segment_indices(task)
    selected_set = set(selected_indices or [])
    if selected_set and segment_index not in selected_set:
        return jsonify({"ok": False, "error": "segment_not_assigned"}), 400

    audio_url = (data.get("audio_url") or "").strip()
    segment_text = (data.get("segment_text") or "").strip()
    if not audio_url:
        return jsonify({"ok": False, "error": "missing_audio_url"}), 400
    if not segment_text:
        return jsonify({"ok": False, "error": "missing_segment_text"}), 400

    ok, payload = evaluate_pronunciation(
        _listening_repeat_public_url(audio_url),
        segment_text,
    )
    if not ok:
        current_app.logger.warning(
            "Listening repeat evaluation failed task=%s segment=%s error=%s code=%s message=%s",
            task_id,
            segment_index,
            payload.get("error") if isinstance(payload, dict) else None,
            payload.get("code") if isinstance(payload, dict) else None,
            payload.get("message") if isinstance(payload, dict) else None,
        )
        return jsonify({
            "ok": False,
            "error": "repeat_eval_failed",
            "message": _listening_repeat_error_message(payload),
            "details": payload,
        }), 502

    pron_accuracy = round(float(payload.get("pron_accuracy") or 0.0), 1)
    pron_fluency = round(float(payload.get("pron_fluency") or 0.0), 1)
    pron_completion = round(float(payload.get("pron_completion") or 0.0), 1)
    suggested_score_100 = round(float(payload.get("suggested_score_100") or 0.0), 1)
    overall_score = _listening_repeat_overall_score(pron_accuracy, pron_fluency)
    is_passed = _listening_repeat_is_passed(pron_accuracy, pron_fluency, pron_completion)
    words = payload.get("words") if isinstance(payload.get("words"), list) else []

    result = ListeningRepeatResult.query.filter_by(
        task_id=task_id,
        segment_index=segment_index,
    ).first()
    if result:
        result.segment_text = segment_text
        result.audio_url = audio_url
        result.overall_score = overall_score
        result.pron_accuracy = pron_accuracy
        result.pron_fluency = pron_fluency
        result.pron_completion = pron_completion
        result.suggested_score_100 = suggested_score_100
        result.words_json = json.dumps(words, ensure_ascii=False)
        result.is_passed = is_passed
        result.attempt_count = int(result.attempt_count or 0) + 1
        result.updated_at = datetime.utcnow()
    else:
        result = ListeningRepeatResult(
            task_id=task_id,
            student_name=task.student_name,
            segment_index=segment_index,
            segment_text=segment_text,
            audio_url=audio_url,
            overall_score=overall_score,
            pron_accuracy=pron_accuracy,
            pron_fluency=pron_fluency,
            pron_completion=pron_completion,
            suggested_score_100=suggested_score_100,
            words_json=json.dumps(words, ensure_ascii=False),
            is_passed=is_passed,
            attempt_count=1,
        )
        db.session.add(result)

    duration_seconds = data.get("duration_seconds")
    if duration_seconds is not None:
        try:
            duration_val = max(0, int(duration_seconds))
            task.actual_seconds = max(int(task.actual_seconds or 0), duration_val)
        except (TypeError, ValueError):
            pass

    payload_data, _, _ = _load_listening_meta(task.listening_exercise_id or "")
    total_segments = _listening_segment_count_for_task(task, payload_data) if payload_data else 0
    db.session.commit()

    repeat_results = ListeningRepeatResult.query.filter_by(task_id=task_id).all()
    summary = _listening_repeat_summary(
        [row for row in repeat_results if not selected_set or row.segment_index in selected_set],
        total_segments,
    )
    return jsonify({
        "ok": True,
        "segment": _serialize_listening_repeat_result(result),
        "summary": summary,
        "pass_thresholds": {
            "accuracy": LISTENING_REPEAT_PASS_ACCURACY,
            "fluency": LISTENING_REPEAT_PASS_FLUENCY,
            "completion": LISTENING_REPEAT_PASS_COMPLETION,
        },
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
