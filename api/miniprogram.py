import os
import re
import json
import html
import hashlib
import secrets
from datetime import datetime, date, timedelta
from pathlib import Path
from urllib.parse import quote
import requests
from flask import has_request_context, Blueprint, jsonify, request, current_app, url_for
from werkzeug.utils import secure_filename
from sqlalchemy import func, and_, or_

from models import (
    db, User, StudentProfile, StudyPlan, PlanItem,
    PlanEvidence, ParentStudentLink, TaskCatalog, Task,
    PlanItemSession, ClassFeedback, ScheduleSnapshot,
    MaterialBank, Question, QuestionOption, SpeakingSession, SpeakingMessage,
    StudentAnswer, StudentSavedWord,
    DictationBook, DictationWord, DictationRecord, StudentWordMastery,
    ListeningSegmentResult, ListeningTestSubmission, ReadingTestSubmission
)
from .auth_utils import can_view_all_schedules, require_api_user
from .listening_intensive import (
    build_intensive_catalog,
    load_registered_intensive_exercise,
)
from .listening_series import parse_test_id
from .teacher_practice_catalog import (
    build_listening_jijing_catalog,
    build_reading_jijing_catalog,
    load_listening_jijing_part,
    load_reading_jijing_test,
)
from .teacher_practice_access import validate_quick_practice_request
from .reading_vocab_grading import grade_reading_vocab_submission
from .stats_utils import (
    average_accuracy,
    compute_badges,
    compute_streak,
    study_level,
    summarize_subjects,
    summarize_today_status,
    summarize_weekly,
)
from services.vocabulary_attempt_reporting import dictation_attempt_display
from services.web_practice_reporting import web_practice_task_report
from services.web_practice_tasks import web_practice_payload, web_practice_required
from services.reading_study_task_views import belongs_to_profile as reading_study_belongs_to_profile
from services import practice_access, practice_materials, practice_qr_login
from services.exam_sprint_student import load_student_ninefen_reading, sprint_reading_image_url
from .wechat import send_subscribe_message, send_subscribe_message_result
from .ielts_eval import run_ielts_eval, run_quick_reply
from .aliyun_asr import transcribe_audio_url
from .aliyun_tts import synthesize_text
from .tencent_soe import evaluate_pronunciation
from .aliyun_oral_warrant import create_oral_warrant
from .aliyun_oral_task import run_oral_task
from practice_tables import normalize_practice_table
from services.scheduler_client import (
    coerce_schedule_list as _shared_coerce_schedule_list,
    fetch_range_schedules_by_dates as _shared_fetch_range_schedules_by_dates,
)
from services.vocabulary_mastery import vocabulary_goal_for_task
from services.task_plan_item_sync import (
    resolve_task_dictation_order as _resolve_task_dictation_order,
    sync_plan_item_from_task_submission,
)
from services.vocabulary_task_submission import settle_vocabulary_group_submission
from services.task_deletion import TaskDeletionError, delete_unstarted_task
from services.teacher_homework_progress import makeup_status_labels
from services.teacher_homework_recipients import legacy_homework_is_group
from services.homework_policy import assignment_group, assignment_note, previous_teacher_days, record_assignment
from services.task_date_gate import (
    TaskDateGateError,
    TEACHER_HOMEWORK_DAYS,
    active_task_grace_date,
    add_task_date_access,
    assert_task_write_allowed,
    beijing_now,
    beijing_today,
    close_expired_task_session,
    gate_error_payload,
    task_date_cutoff_local,
    task_workflow_status,
    task_date_access,
)
from services.listening_training import (
    TRAINING_MODE_OPTIONS,
    normalize_training_mode,
    task_training_mode,
    training_mode_option,
)
from services.practice_attempt_reporting import (
    build_attempt_overview,
    build_detailed_attempt_history,
    load_attempts_by_task,
    retained_attempt_records,
)

mp_bp = Blueprint("miniprogram", __name__, url_prefix="/api/miniprogram")
READING_VOCAB_CHOICE_TYPE = "reading_vocab_choice"
IELTS_READING_PRACTICE_TYPE = "ielts_reading_practice"
# Material types that route to the material-choice practice page. They all
# use Question rows; the page distinguishes per question:
#   - questions WITH options (ABCD)  → radio + immediate feedback (auto-graded)
#   - questions WITHOUT options      → textarea (saved verbatim, teacher reviews)
# So a single "grammar" material can mix 单选 (Q1-20) and 句子改写 (Q21-25),
# and "translation" (single writing question) reuses the textarea path with
# no reference shown to the student.
CHOICE_PRACTICE_TYPES = {READING_VOCAB_CHOICE_TYPE, IELTS_READING_PRACTICE_TYPE, "grammar", "translation"}
VALID_DICTATION_MODES = {"audio_to_en", "zh_to_en", "en_to_zh", "spelling_drill"}
LISTENING_RESOURCE_INTENSIVE = "intensive"
LISTENING_RESOURCE_CAMBRIDGE_TEST = "cambridge_test"
LISTENING_RESOURCE_JIJING = "jijing"
READING_RESOURCE_CAMBRIDGE_TEST = "cambridge_reading_test"


def _task_listening_resource_type(task) -> str:
    value = (getattr(task, "listening_resource_type", "") or "").strip()
    if value in {
        LISTENING_RESOURCE_INTENSIVE,
        LISTENING_RESOURCE_CAMBRIDGE_TEST,
        LISTENING_RESOURCE_JIJING,
    }:
        return value
    return LISTENING_RESOURCE_INTENSIVE


def _task_listening_section_number(task) -> int | None:
    try:
        metadata = json.loads(getattr(task, "question_ids", "") or "{}")
    except Exception:
        metadata = {}
    if not isinstance(metadata, dict):
        return None
    try:
        section_number = int(metadata.get("listening_section_number") or 0)
    except (TypeError, ValueError):
        return None
    return section_number if section_number in {1, 2, 3, 4} else None


def _task_listening_url(task) -> str | None:
    exercise_id = (getattr(task, "listening_exercise_id", "") or "").strip()
    token = (getattr(task, "listening_access_token", "") or "").strip()
    if not exercise_id or not token:
        return None
    if _task_listening_resource_type(task) == LISTENING_RESOURCE_CAMBRIDGE_TEST:
        return None
    if _task_listening_resource_type(task) == LISTENING_RESOURCE_JIJING:
        return (
            f"https://studytracker.xin/listening/jijing/{quote(exercise_id, safe='')}"
            f"?task_id={task.id}&token={quote(token, safe='')}"
        )
    return (
        f"https://studytracker.xin/listening/{exercise_id}"
        f"?task_id={task.id}&token={token}"
    )


def _task_reading_url(task) -> str | None:
    if getattr(task, "grading_mode", None) == "reading_study":
        from services.reading_study_task_views import assignment_url

        path = assignment_url(task)
        return f"https://studytracker.xin{path}" if path else None
    test_id = (getattr(task, "reading_test_id", "") or "").strip()
    token = (getattr(task, "reading_access_token", "") or "").strip()
    if not test_id or not token:
        return None
    path = (
        f"https://studytracker.xin/reading/test/{quote(test_id, safe='')}"
        f"?task_id={task.id}&token={quote(token, safe='')}"
    )
    if getattr(task, "reading_passage_number", None):
        path = f"{path}&passage={int(task.reading_passage_number)}"
    return path


def _static_root(name: str) -> Path:
    return Path(current_app.static_folder) / name


def _load_static_json(root_name: str, filename: str) -> dict | None:
    path = _static_root(root_name) / filename
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _load_cambridge_listening_test(test_id: str) -> tuple[dict | None, str]:
    safe_id = secure_filename(test_id or "")
    return _load_static_json("listening_tests", f"{safe_id}.json"), safe_id


def _load_intensive_listening_exercise(
    exercise_id: str,
) -> tuple[dict | None, dict | None, str | None]:
    return load_registered_intensive_exercise(
        _static_root("listening"),
        exercise_id,
    )


def _listening_group_is_combined_multi(group: dict) -> bool:
    if group.get("type") != 2:
        return False
    options = (group.get("collect_option") or {}).get("list") or []
    questions = group.get("questions") or []
    if not options or not questions:
        return False
    first_answer = questions[0].get("answer") or ""
    return "," in first_answer and all((question.get("answer") or "") == first_answer for question in questions)


def _question_has_multi_answer(question: dict, group: dict | None = None) -> bool:
    answer = str(question.get("answer") or "")
    return "," in answer or (group or {}).get("type") == 9


def _miniprogram_safe_question_title(title: str) -> str:
    return re.sub(r"【\s*】", "____", str(title or ""))


def _miniprogram_safe_rich_text(value: str) -> str:
    text = html.unescape(str(value or ""))
    text = text.replace("\xa0", " ")
    text = re.sub(r"<\s*divider\s*/?\s*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<\s*br\s*/?\s*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"[ \t]{3,}", "  ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _miniprogram_question_number_map(group: dict) -> dict[str, int | str]:
    number_by_key = {}
    for question in group.get("questions") or []:
        key = str(question.get("id") or question.get("number") or "").strip()
        if key:
            number_by_key[key] = question.get("number") or key
    return number_by_key


def _miniprogram_label_placeholders(value: str, group: dict) -> str:
    number_by_key = _miniprogram_question_number_map(group)

    def repl(match):
        key = str(match.group(1)).strip()
        number = number_by_key.get(key)
        if not number:
            return match.group(0)
        before = value[max(0, match.start() - 4):match.start()]
        if re.search(r"Q\s*$", before, flags=re.IGNORECASE):
            return match.group(0)
        return f"Q{number} ${key}$"

    return re.sub(r"\$([^$\s]+)\$", repl, str(value or ""))


def _miniprogram_safe_collect(value: str, group: dict) -> str:
    return _miniprogram_label_placeholders(_miniprogram_safe_rich_text(value), group)


def _miniprogram_safe_table(table, group: dict):
    if not isinstance(table, dict):
        return table
    safe_table = dict(table)
    rows = table.get("content")
    if isinstance(rows, list):
        safe_rows = []
        for row in rows:
            if isinstance(row, list):
                safe_cells = []
                for cell in row:
                    if isinstance(cell, list):
                        if len(cell) == 2 and all(isinstance(part, int) for part in cell):
                            safe_cells.append(cell)
                        else:
                            safe_cells.append([
                                _miniprogram_safe_collect(part, group)
                                for part in cell
                            ])
                    else:
                        safe_cells.append(_miniprogram_safe_collect(cell, group))
                safe_rows.append(safe_cells)
            else:
                safe_rows.append(_miniprogram_safe_collect(row, group))
        safe_table["content"] = safe_rows
    render = table.get("render")
    if isinstance(render, dict):
        safe_render = dict(render)
        safe_render["rows"] = [
            [
                {
                    **cell,
                    "text": _miniprogram_safe_collect(cell.get("text") or "", group),
                }
                for cell in row
                if isinstance(cell, dict)
            ]
            for row in render.get("rows") or []
            if isinstance(row, list)
        ]
        safe_table["render"] = safe_render
    return safe_table


def _letter_options_from_group(group: dict) -> list[dict]:
    desc = f"{group.get('desc') or ''}\n{group.get('question_title') or ''}"
    match = re.search(r"\b([A-Z])\s*[-–]\s*([A-Z])\b", desc)
    start, end = ("A", "I") if not match else (match.group(1), match.group(2))
    start_ord = ord(start)
    end_ord = min(ord(end), ord("Z"))
    if end_ord < start_ord:
        return []
    return [{"title": chr(code), "content": ""} for code in range(start_ord, end_ord + 1)]


def _serialize_cambridge_question(question: dict, group: dict | None = None, legacy_safe: bool = False) -> dict:
    options = []
    for option in question.get("options") or []:
        options.append({
            "title": option.get("title"),
            "content": _miniprogram_safe_rich_text(option.get("content") or "") if legacy_safe else option.get("content"),
        })
    if not options and (group or {}).get("type") == 7:
        options = _letter_options_from_group(group or {})
    return {
        "id": question.get("id") or question.get("number"),
        "number": question.get("number"),
        "title": _miniprogram_safe_question_title(question.get("title") or "") if legacy_safe else question.get("title") or "",
        "options": options,
        "start": question.get("start"),
        "end": question.get("end"),
        "is_multi_answer": _question_has_multi_answer(question, group),
    }


def _usable_cambridge_image(group: dict) -> str:
    img_local = (group.get("img_local") or "").strip()
    if img_local:
        return f"https://studytracker.xin/static/{img_local.lstrip('/')}"
    img_url = (group.get("img_url") or "").strip()
    if re.match(r"^https?://", img_url) and not re.search(r"aliyuncs\.com/?$", img_url):
        return img_url
    return ""


def _serialize_cambridge_group(group: dict, legacy_safe: bool = False) -> dict:
    questions = [
        _serialize_cambridge_question(question, group, legacy_safe=legacy_safe)
        for question in group.get("questions") or []
    ]
    collect_option = group.get("collect_option") or {}
    collect_options = []
    for option in collect_option.get("list") or []:
        collect_options.append({
            "title": option.get("title"),
            "content": _miniprogram_safe_rich_text(option.get("content") or "") if legacy_safe else option.get("content"),
        })
    combined_multi = _listening_group_is_combined_multi(group)
    table = normalize_practice_table(group.get("table"))
    return {
        "group_id": group.get("group_id"),
        "type": group.get("type"),
        "title": _miniprogram_safe_rich_text(group.get("title") or "") if legacy_safe else group.get("title") or "",
        "question_title": _miniprogram_safe_rich_text(group.get("question_title") or "") if legacy_safe else group.get("question_title") or "",
        "desc": _miniprogram_safe_rich_text(group.get("desc") or "") if legacy_safe else group.get("desc") or "",
        "collect": _miniprogram_safe_collect(group.get("collect") or "", group) if legacy_safe else group.get("collect") or "",
        "table": _miniprogram_safe_table(table, group) if legacy_safe else table,
        "image_url": _usable_cambridge_image(group),
        "collect_option": {
            "title": _miniprogram_safe_rich_text(collect_option.get("title") or "") if legacy_safe else collect_option.get("title") or "",
            "list": collect_options,
        },
        "combined_multi": combined_multi if not legacy_safe else False,
        "combined_key": ",".join(str(question.get("id") or question.get("number")) for question in group.get("questions") or [])
        if combined_multi
        else "",
        "combined_numbers": [question.get("number") for question in group.get("questions") or []] if combined_multi else [],
        "questions": questions,
    }


def _serialize_cambridge_test(payload: dict, section_number: int | None = None, legacy_safe: bool = False) -> dict:
    requested_index = int(section_number) - 1 if section_number else None
    sections = []
    for section_index, section in enumerate(payload.get("sections") or []):
        current_number = int(section.get("section") or section_index + 1)
        if requested_index is not None and section_index != requested_index:
            continue
        groups = [
            _serialize_cambridge_group(group, legacy_safe=legacy_safe)
            for group in section.get("groups") or []
        ]
        flat_questions = []
        for group in groups:
            flat_questions.extend(group.get("questions") or [])
        sections.append({
            "id": section.get("id"),
            "section_index": section_index,
            "section_number": current_number,
            "title": section.get("title") or f"Section {current_number}",
            "audio": section.get("audio") or "",
            "question_name": section.get("question_name") or "",
            "question_type": section.get("question_type") or [],
            "groups": groups,
            "flat_questions": flat_questions,
            "question_count": len(flat_questions),
        })
    return {
        "id": payload.get("id"),
        "title": payload.get("title") or "",
        "source": payload.get("source") or "",
        "sections": sections,
        "question_count": sum(section.get("question_count") or 0 for section in sections),
    }


def _load_cambridge_reading_test(test_id: str) -> tuple[dict | None, str]:
    safe_id = secure_filename(test_id or "")
    return _load_static_json("reading_tests", f"{safe_id}.json"), safe_id


def _load_student_reading_test(test_id: str) -> tuple[dict | None, str]:
    safe_id = secure_filename(test_id or "")
    if str(test_id or "").startswith("ninefen_") or safe_id.startswith("ninefen_"):
        return load_student_ninefen_reading(current_app.root_path, test_id), safe_id
    for root_name in ("reading_tests", "reading_jijing"):
        payload = _load_static_json(root_name, f"{safe_id}.json")
        if payload:
            return payload, safe_id
    return None, safe_id


def _reading_question_is_multi_answer(question: dict) -> bool:
    answer = str(question.get("answer") or "")
    return "," in answer


def _serialize_reading_question(question: dict, legacy_safe: bool = False) -> dict:
    options = []
    for option in question.get("options") or []:
        key = option.get("key") or option.get("title")
        text = option.get("text") or option.get("content") or ""
        options.append({"key": key, "text": text})
    return {
        "id": question.get("id") or question.get("number"),
        "number": question.get("number"),
        "title": _miniprogram_safe_question_title(question.get("title") or "") if legacy_safe else question.get("title") or "",
        "input_mode": question.get("input_mode") or ("choice" if options else "text"),
        "options": options,
        "is_multi_answer": _reading_question_is_multi_answer(question),
    }


def _usable_reading_image(group: dict) -> str:
    img_url = group.get("img_url")
    if isinstance(img_url, str) and img_url.startswith("/practice/sprint/assets/"):
        return sprint_reading_image_url(current_app.root_path, img_url)
    img_local = (group.get("img_local") or "").strip()
    if img_local:
        return f"https://studytracker.xin/static/{img_local.lstrip('/')}"
    img_url = (group.get("img_url") or "").strip()
    if re.match(r"^https?://", img_url):
        return img_url
    return ""


def _serialize_reading_group(group: dict, legacy_safe: bool = False) -> dict:
    collect_option = group.get("collect_option") or {}
    collect_options = []
    for option in collect_option.get("list") or []:
        key = option.get("key") or option.get("title")
        text = option.get("text") or option.get("content") or ""
        collect_options.append({"key": key, "text": text})
    table = normalize_practice_table(group.get("table"))
    return {
        "group_id": group.get("group_id"),
        "type": group.get("type"),
        "title": _miniprogram_safe_rich_text(group.get("title") or "") if legacy_safe else group.get("title") or "",
        "question_title": _miniprogram_safe_rich_text(group.get("question_title") or "") if legacy_safe else group.get("question_title") or "",
        "desc": _miniprogram_safe_rich_text(group.get("desc") or "") if legacy_safe else group.get("desc") or "",
        "collect": _miniprogram_safe_collect(group.get("collect") or "", group) if legacy_safe else group.get("collect") or "",
        "table": _miniprogram_safe_table(table, group) if legacy_safe else table,
        "image_url": _usable_reading_image(group),
        "collect_option": {
            "title": collect_option.get("title") or "",
            "list": collect_options,
        },
        "questions": [
            _serialize_reading_question(question, legacy_safe=legacy_safe)
            for question in group.get("questions") or []
        ],
    }


def _serialize_reading_passage(passage: dict, passage_index: int, legacy_safe: bool = False) -> dict:
    content = passage.get("content") if isinstance(passage.get("content"), dict) else {}
    return {
        "id": passage.get("id"),
        "passage_index": passage_index,
        "passage_number": int(passage.get("passage") or passage_index + 1),
        "title": passage.get("title") or f"Passage {passage_index + 1}",
        "question_name": passage.get("question_name") or "",
        "question_type": passage.get("question_type") or [],
        "content": {
            "title": content.get("title") or passage.get("title") or "",
            "summary": content.get("summary") or "",
            "notes": content.get("notes") or "",
            "paragraphs": content.get("paragraphs") or [],
        },
        "groups": [
            _serialize_reading_group(group, legacy_safe=legacy_safe)
            for group in passage.get("groups") or []
        ],
    }


def _serialize_reading_test(payload: dict, passage_number: int | None = None, legacy_safe: bool = False) -> dict:
    passages = []
    for passage_index, passage in enumerate(payload.get("passages") or []):
        current_number = int(passage.get("passage") or passage_index + 1)
        if passage_number and current_number != int(passage_number):
            continue
        passages.append(_serialize_reading_passage(passage, passage_index, legacy_safe=legacy_safe))
    return {
        "id": payload.get("id"),
        "title": payload.get("title") or "",
        "source": payload.get("source") or "",
        "passages": passages,
        "question_count": sum(
            len(group.get("questions") or [])
            for passage in passages
            for group in passage.get("groups") or []
        ),
    }


def _serialize_listening_test_submission(row, include_details: bool = False) -> dict | None:
    if not row:
        return None
    try:
        wrong_numbers = json.loads(row.wrong_numbers_json or "[]")
    except Exception:
        wrong_numbers = []
    payload = {
        "test_id": row.test_id,
        "test_title": row.test_title,
        "correct_count": row.correct_count,
        "total_count": row.total_count,
        "accuracy": row.accuracy,
        "ielts_score": row.ielts_score,
        "completion_rate": row.completion_rate,
        "attempt_count": row.attempt_count,
        "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None,
        "wrong_numbers": wrong_numbers,
    }
    if include_details:
        try:
            payload["answers"] = json.loads(row.answers_json or "{}")
        except Exception:
            payload["answers"] = {}
        try:
            payload["results"] = json.loads(row.results_json or "[]")
        except Exception:
            payload["results"] = []
    return payload


def _serialize_reading_test_submission(row, include_details: bool = False) -> dict | None:
    if not row:
        return None
    try:
        wrong_numbers = json.loads(row.wrong_numbers_json or "[]")
    except Exception:
        wrong_numbers = []
    payload = {
        "test_id": row.test_id,
        "test_title": row.test_title,
        "correct_count": row.correct_count,
        "total_count": row.total_count,
        "accuracy": row.accuracy,
        "ielts_score": row.ielts_score,
        "completion_rate": row.completion_rate,
        "attempt_count": row.attempt_count,
        "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None,
        "wrong_numbers": wrong_numbers,
    }
    if include_details:
        try:
            payload["answers"] = json.loads(row.answers_json or "{}")
        except Exception:
            payload["answers"] = {}
        try:
            payload["results"] = json.loads(row.results_json or "[]")
        except Exception:
            payload["results"] = []
    return payload


def _sync_plan_item_from_legacy_task(task, *, note=None, evidence_files=None, duration=0):
    return sync_plan_item_from_task_submission(
        task,
        note=note,
        evidence_files=evidence_files,
        duration=duration,
        uploader_id=(
            getattr(getattr(request, "current_api_user", None), "id", None)
            if has_request_context() else None
        ),
    )


def _task_evidence_type(file_url) -> str:
    path = str(file_url or "").split("?", 1)[0].split("#", 1)[0].lower()
    if path.endswith((".mp3", ".wav", ".m4a", ".aac", ".caf", ".ogg", ".webm", ".mp4")):
        return "audio"
    if path.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic")):
        return "image"
    if path.endswith((".pdf", ".doc", ".docx")):
        return "doc"
    return "other"


def _task_evidence_files(task) -> dict:
    try:
        files = json.loads(task.evidence_photos or "[]")
    except (TypeError, ValueError, json.JSONDecodeError):
        files = []
    if not isinstance(files, list):
        files = []

    grouped = {"audio": [], "image": [], "doc": [], "other": []}
    for file_url in files:
        if not isinstance(file_url, str) or not file_url.strip():
            continue
        grouped[_task_evidence_type(file_url)].append(file_url.strip())
    return grouped


def _safe_float(value, default=0.0):
    try:
        return round(float(value), 1)
    except (TypeError, ValueError):
        return default


def _merge_pronunciation_result(result: dict, ext: dict) -> dict:
    if not isinstance(result, dict):
        return result

    band = _safe_float(ext.get("band_9"), 0.0)
    scores = result.get("scores") if isinstance(result.get("scores"), dict) else {}
    old_pron = _safe_float(scores.get("pronunciation"), 0.0)
    if band > 0:
        scores["pronunciation"] = band
    elif old_pron > 0:
        scores["pronunciation"] = old_pron

    fc = _safe_float(scores.get("fluency_coherence"), 0.0)
    lr = _safe_float(scores.get("lexical_resource"), 0.0)
    ga = _safe_float(scores.get("grammar_range_accuracy"), 0.0)
    pr = _safe_float(scores.get("pronunciation"), 0.0)
    valid = [x for x in [fc, lr, ga, pr] if x > 0]
    if valid:
        scores["overall"] = round(sum(valid) / len(valid), 1)
    result["scores"] = scores

    criteria = (
        result.get("criteria_feedback")
        if isinstance(result.get("criteria_feedback"), dict)
        else {}
    )
    pron = (
        criteria.get("pronunciation")
        if isinstance(criteria.get("pronunciation"), dict)
        else {}
    )
    audio_obs = (
        pron.get("audio_observations")
        if isinstance(pron.get("audio_observations"), list)
        else []
    )
    suggested = ext.get("suggested_score_100")
    if suggested is not None:
        audio_obs.insert(0, f"Tencent SOE SuggestedScore: {round(float(suggested), 1)}/100")
    if ext.get("pron_accuracy") is not None:
        audio_obs.append(f"PronAccuracy: {ext.get('pron_accuracy')}")
    if ext.get("pron_fluency") is not None:
        audio_obs.append(f"PronFluency: {ext.get('pron_fluency')}")
    if ext.get("pron_completion") is not None:
        audio_obs.append(f"PronCompletion: {ext.get('pron_completion')}")
    pron["audio_observations"] = audio_obs
    if band > 0:
        pron["band"] = band
    pron["confidence"] = "high"
    pron["limitation_note"] = "Pronunciation band is calibrated by Tencent SOE acoustic scoring."
    pron["engine"] = "tencent_soe"
    pron["engine_request_id"] = ext.get("request_id")
    pron["engine_session_id"] = ext.get("session_id")
    criteria["pronunciation"] = pron
    result["criteria_feedback"] = criteria
    return result


def _collect_numeric_scores(payload):
    values = []
    if isinstance(payload, dict):
        for _, value in payload.items():
            if isinstance(value, (int, float)):
                values.append(float(value))
            elif isinstance(value, dict):
                values.extend(_collect_numeric_scores(value))
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        values.extend(_collect_numeric_scores(item))
                    elif isinstance(item, (int, float)):
                        values.append(float(item))
    return values


def _split_part23_sections(content: str) -> tuple[str, str]:
    text = (content or "").replace("\r\n", "\n").strip()
    if not text:
        return "", ""
    lines = text.split("\n")
    part3_index = -1
    for idx, line in enumerate(lines):
        if line.strip().lower().startswith("part 3"):
            part3_index = idx
            break
    if part3_index < 0:
        return text, ""
    part2 = "\n".join(lines[:part3_index]).strip()
    part3 = "\n".join(lines[part3_index + 1:]).strip()
    return part2, part3


def _selected_question_ids(task):
    if not task.question_ids:
        return None
    try:
        loaded = json.loads(task.question_ids)
        if isinstance(loaded, list):
            return {int(x) for x in loaded if str(x).isdigit()}
    except Exception:
        return None
    return None


def _iter_task_material_questions(task):
    if not task.material:
        return []

    selected_ids = _selected_question_ids(task)
    q_start = task.dictation_word_start or 1
    q_end = task.dictation_word_end
    ranged_types = {"grammar", READING_VOCAB_CHOICE_TYPE, IELTS_READING_PRACTICE_TYPE}
    is_ranged = task.material.type in ranged_types and (q_start > 1 or q_end is not None)

    questions = []
    for q in task.material.questions.order_by(Question.sequence).all():
        if selected_ids is not None and q.id not in selected_ids:
            continue
        if is_ranged and q.sequence is not None:
            if q.sequence < q_start:
                continue
            if q_end is not None and q.sequence > q_end:
                continue
        questions.append(q)
    return questions


def _question_options(q):
    rows = [
        {"key": str(opt.option_key or "").strip().upper(), "text": str(opt.option_text or "").strip()}
        for opt in q.options.order_by(QuestionOption.option_key).all()
    ]
    rows = [row for row in rows if row["key"] and row["text"]]

    # Some grammar imports arrive as one DB option:
    #   key=A, text="exceeds B. exceeded C. has exceeded D. was exceeding"
    # Normalize that into four real options so the mini program can tap B/C/D.
    if rows:
        combined_parts = []
        for row in rows:
            if _option_text_starts_with_key(row["text"], row["key"]):
                combined_parts.append(row["text"])
            else:
                combined_parts.append(f"{row['key']}. {row['text']}")
        parsed = _split_inline_options(" ".join(combined_parts))
        parsed_keys = [opt["key"] for opt in parsed]
        row_keys = [row["key"] for row in rows]
        if len(parsed) > len(rows) or (parsed and parsed_keys == row_keys):
            return parsed

    if not rows:
        question_type = str(getattr(q, "question_type", "") or "").strip().lower()
        if question_type in {"", "choice", "single_choice", "multiple_choice", "grammar_choice"}:
            _, inline_options = _extract_inline_options_from_content(getattr(q, "content", "") or "")
            if inline_options:
                return inline_options

    return rows


def _option_text_starts_with_key(text: str, key: str) -> bool:
    return bool(re.match(rf"^\s*{re.escape(key)}\s*[\.\uFF0E、)]\s*", str(text or ""), flags=re.IGNORECASE))


def _split_inline_options(value: str) -> list[dict]:
    text = html.unescape(str(value or ""))
    text = text.replace("\xa0", " ").replace("\u3000", " ")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []

    marker = re.compile(r"(?<![A-Za-z])([A-Z])\s*[\.\uFF0E、)]\s*")
    matches = list(marker.finditer(text))
    if len(matches) < 2:
        return []

    options = []
    seen = set()
    for index, match in enumerate(matches):
        key = match.group(1).upper()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        option_text = text[start:end].strip(" \t\r\n;；")
        if not option_text or key in seen:
            continue
        seen.add(key)
        options.append({"key": key, "text": option_text})

    return options if len(options) >= 2 else []


def _extract_inline_options_from_content(content: str) -> tuple[str, list[dict]]:
    text = str(content or "").strip()
    match = re.search(r"(?<![A-Za-z])A\s*[\.\uFF0E、)]\s*", text)
    if not match:
        return text, []

    options = _split_inline_options(text[match.start():])
    if len(options) < 2:
        return text, []

    stem = text[:match.start()].strip()
    return stem or text, options


def _question_display_content(q, options: list[dict]) -> str:
    content = str(getattr(q, "content", "") or "")
    stem, inline_options = _extract_inline_options_from_content(content)
    if inline_options and [opt["key"] for opt in inline_options] == [opt["key"] for opt in options]:
        return stem
    return content


def _material_question_input_mode(q, material_type: str, options: list[dict]) -> str:
    if options:
        return "choice"

    question_type = str(getattr(q, "question_type", "") or "").strip().lower()
    if material_type == IELTS_READING_PRACTICE_TYPE or question_type in {
        "reading_text",
        "auto_text",
        "short_answer",
        "text_auto",
    }:
        return "auto_text"

    return "writing"


def _task_display_title(task):
    if task.material and task.material.title:
        return task.material.title
    if task.detail:
        return f"{task.category} - {task.detail}"
    return task.category or f"任务 {task.id}"


def _resolve_task_dictation_mode(task, book_type=None):
    mode = (getattr(task, "dictation_mode", "") or "").strip().lower()
    if mode in VALID_DICTATION_MODES:
        return mode
    if (book_type or "").strip().lower() == "translation":
        return "zh_to_en"
    return "audio_to_en"


def _merge_aliyun_oral_result(result: dict, oral: dict) -> dict:
    if not isinstance(result, dict):
        return result

    oral_result = oral.get("result") if isinstance(oral.get("result"), dict) else {}
    scores = result.get("scores") if isinstance(result.get("scores"), dict) else {}
    criteria = (
        result.get("criteria_feedback")
        if isinstance(result.get("criteria_feedback"), dict)
        else {}
    )
    pron = (
        criteria.get("pronunciation")
        if isinstance(criteria.get("pronunciation"), dict)
        else {}
    )
    audio_obs = (
        pron.get("audio_observations")
        if isinstance(pron.get("audio_observations"), list)
        else []
    )

    numeric_scores = [x for x in _collect_numeric_scores(oral_result) if 0 <= x <= 100]
    band = 0.0
    if numeric_scores:
        best = max(numeric_scores)
        band = round(min(9.0, max(0.0, best * 9.0 / 100.0)), 1)
        audio_obs.insert(0, f"Aliyun oral score (max): {round(best, 1)}/100")

    if band > 0:
        scores["pronunciation"] = band
        pron["band"] = band

    fc = _safe_float(scores.get("fluency_coherence"), 0.0)
    lr = _safe_float(scores.get("lexical_resource"), 0.0)
    ga = _safe_float(scores.get("grammar_range_accuracy"), 0.0)
    pr = _safe_float(scores.get("pronunciation"), 0.0)
    valid = [x for x in [fc, lr, ga, pr] if x > 0]
    if valid:
        scores["overall"] = round(sum(valid) / len(valid), 1)
    result["scores"] = scores

    status = oral.get("status")
    if status:
        audio_obs.append(f"Aliyun oral task status: {status}")
    taskid = oral.get("taskid")
    if taskid:
        audio_obs.append(f"Aliyun oral task id: {taskid}")
    pron["audio_observations"] = audio_obs
    pron["confidence"] = "high" if band > 0 else "medium"
    pron["limitation_note"] = (
        "Pronunciation uses Aliyun oral evaluation task output."
        if band > 0
        else "Aliyun oral task returned limited numeric scores; pronunciation kept as estimate."
    )
    pron["engine"] = "aliyun_oral"
    criteria["pronunciation"] = pron
    result["criteria_feedback"] = criteria
    return result

# --- 通用接口 ---

def _student_task_payload_gate(data):
    """Gate an optional assigned-task id before a speaking write."""
    raw_task_id = (data or {}).get("task_id")
    if raw_task_id in (None, ""):
        return None
    user = request.current_api_user
    if getattr(user, "role", None) != User.ROLE_STUDENT:
        return None
    if not str(raw_task_id).isdigit():
        return jsonify({"ok": False, "error": "invalid_task_id"}), 400
    task = Task.query.get(int(raw_task_id))
    profile = getattr(user, "student_profile", None)
    if not task or not profile or not practice_access.owns(task, profile):
        return jsonify({"ok": False, "error": "forbidden"}), 403
    return _task_gate_response(task)

@mp_bp.route("/upload", methods=["POST"])
@require_api_user()
def upload_file():
    """上传文件接口 (图片/音频)"""
    blocked = _student_task_payload_gate({"task_id": request.form.get("task_id")})
    if blocked:
        return blocked
    if "file" not in request.files:
        return jsonify({"ok": False, "error": "no_file"}), 400
    
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"ok": False, "error": "empty_filename"}), 400
        
    if file:
        filename = secure_filename(file.filename)
        # 添加时间戳防止重名
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_filename = f"{timestamp}_{filename}"
        
        # 确保上传目录存在
        upload_folder = current_app.config.get("UPLOAD_FOLDER", "uploads")
        if not os.path.exists(upload_folder):
            os.makedirs(upload_folder)
            
        file_path = os.path.join(upload_folder, unique_filename)
        file.save(file_path)
        
        # 生成访问 URL
        # 假设 Nginx 配置了 /uploads/ 映射到 upload_folder
        file_url = f"/uploads/{unique_filename}"
        
    return jsonify({"ok": True, "url": file_url})


@mp_bp.route("/speaking/assigned", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def get_speaking_assigned():
    """Get speaking tasks with material questions for a student (default today)."""
    user = request.current_api_user
    student = user.student_profile
    if not student:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    date_str = request.args.get("date")
    if date_str:
        try:
            query_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            query_date = beijing_today()
    else:
        query_date = beijing_today()

    tasks = Task.query.filter_by(
        student_name=student.full_name,
        date=query_date.isoformat()
    ).all()

    speaking_types = {"speaking_part1", "speaking_part2", "speaking_part2_3"}
    results = []
    for task in tasks:
        if not task.material or task.material.type not in speaking_types:
            continue
        selected_ids = None
        if task.question_ids:
            try:
                loaded = json.loads(task.question_ids)
                if isinstance(loaded, list):
                    selected_ids = {int(x) for x in loaded if str(x).isdigit()}
            except Exception:
                selected_ids = None
        questions = []
        for q in task.material.questions.order_by(Question.sequence).all():
            if selected_ids is not None and q.id not in selected_ids:
                continue
            questions.append({
                "id": q.id,
                "sequence": q.sequence,
                "type": q.question_type,
                "content": q.content,
                "hint": q.hint,
                "reference_answer": q.reference_answer,
            })
        access = task_date_access(task)
        results.append({
            "task_id": task.id,
            "task_name": f"{task.category} - {task.detail}" if task.detail else task.category,
            "status_label": access.label,
            **access.as_dict(),
            "material": {
                "id": task.material.id,
                "title": task.material.title,
                "type": task.material.type,
                "description": task.material.description,
                "questions": questions,
            }
        })

    return jsonify({"ok": True, "date": query_date.isoformat(), "tasks": results})


@mp_bp.route("/speaking/random", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def get_speaking_random():
    """Get a random speaking question by part."""
    part = (request.args.get("part") or "Part1").strip()
    part = part if part.startswith("Part") else f"Part{part}"

    if part == "Part1":
        types = ["speaking_part1"]
    elif part == "Part2":
        types = ["speaking_part2", "speaking_part2_3"]
    else:
        types = ["speaking_part2_3"]

    base_query = (
        Question.query.join(MaterialBank)
        .filter(MaterialBank.is_deleted.is_(False))
        .filter(MaterialBank.is_active.is_(True))
        .filter(Question.question_type.in_(types))
    )

    question = None
    for _ in range(8):
        candidate = base_query.order_by(func.random()).first()
        if not candidate:
            break
        if part == "Part2" and candidate.question_type == "speaking_part2_3":
            part2_text, _ = _split_part23_sections(candidate.content or "")
            if not part2_text:
                continue
        question = candidate
        break

    if not question:
        return jsonify({"ok": False, "error": "no_question_found"}), 404

    return jsonify({
        "ok": True,
        "question": {
            "id": question.id,
            "sequence": question.sequence,
            "type": question.question_type,
            "content": question.content,
            "material_id": question.material_id,
        }
    })


_CONTROL_CHAR_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_PROMPT_INJECTION_RE = re.compile(
    r'(ignore\s+(previous|above|all)\s+instructions|'
    r'system\s*:\s*|'
    r'you\s+are\s+now\s+|'
    r'forget\s+(everything|all|your)\s+|'
    r'new\s+instructions?\s*:)',
    re.IGNORECASE
)


def _sanitize_transcript(text: str, max_len: int = 300) -> str:
    """Strip control chars, truncate, and neutralize obvious prompt injection patterns."""
    if not text:
        return ""
    # Remove control characters (keep newlines and tabs)
    cleaned = _CONTROL_CHAR_RE.sub('', text)
    # Truncate to max_len
    cleaned = cleaned[:max_len].strip()
    # Neutralize prompt-injection-style phrases by wrapping in brackets
    cleaned = _PROMPT_INJECTION_RE.sub(r'[\1]', cleaned)
    return cleaned


def _load_conversation_history(session, student_id, limit=6):
    """Load last N messages from a session as compressed history for the AI prompt."""
    recent_msgs = (
        SpeakingMessage.query
        .filter_by(session_id=session.id)
        .filter(SpeakingMessage.role.in_(["user", "assistant"]))
        .order_by(SpeakingMessage.created_at.desc())
        .limit(limit)
        .all()
    )
    recent_msgs.reverse()
    history = []
    for msg in recent_msgs:
        if msg.role == "user":
            # Old data may have content=None; fall back to transcript from meta_json
            user_text = (msg.content or "").strip()
            if not user_text and msg.meta_json:
                try:
                    _meta = json.loads(msg.meta_json)
                    user_text = str(_meta.get("transcript") or "").strip()
                except Exception:
                    pass
            if user_text:
                history.append({
                    "role": "user",
                    "summary": _sanitize_transcript(user_text[:300]),
                })
        elif msg.role == "assistant":
            meta = {}
            if msg.meta_json:
                try:
                    meta = json.loads(msg.meta_json)
                except Exception:
                    pass
            result = {}
            if msg.result_json:
                try:
                    result = json.loads(msg.result_json)
                except Exception:
                    pass
            # reply_text: prefer msg.content, then result_json field, then empty
            reply_text = (msg.content or "").strip() or str(result.get("reply_text") or "").strip()
            # follow_up: prefer meta_json field, then result_json field
            follow_up = str(meta.get("follow_up_question") or result.get("follow_up_question") or "").strip()
            scores = result.get("scores") if isinstance(result.get("scores"), dict) else {}
            history.append({
                "role": "assistant",
                "reply_text": reply_text,
                "follow_up": follow_up,
                "overall_score": scores.get("overall", 0),
            })
    return history


@mp_bp.route("/speaking/evaluate", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def evaluate_speaking():
    data = request.get_json(silent=True) or {}
    blocked = _student_task_payload_gate(data)
    if blocked:
        return blocked

    # Inject conversation history for multi-turn context
    user = request.current_api_user
    student = user.student_profile if user else None
    session_id = data.get("session_id")
    if session_id and student:
        session = SpeakingSession.query.filter_by(
            id=session_id, student_id=student.id
        ).first()
        if session:
            data["conversation_history"] = _load_conversation_history(session, student.id)

    payload, status = run_ielts_eval(data)

    if not student:
        user = request.current_api_user
        student = user.student_profile if user else None
    pronunciation_payload = None
    pronunciation_error = None
    audio_url = (data.get("audio_url") or "").strip()
    transcript = (data.get("transcript") or "").strip()
    if payload.get("ok") and payload.get("result") and audio_url and transcript:
        if not audio_url.startswith("http"):
            base_url = request.host_url.rstrip("/")
            audio_url = f"{base_url}{audio_url if audio_url.startswith('/') else '/' + audio_url}"
        pron_ok, pron_res = evaluate_pronunciation(audio_url, transcript)
        if pron_ok:
            payload["result"] = _merge_pronunciation_result(payload["result"], pron_res)
            pronunciation_payload = pron_res
            payload["pronunciation_engine"] = {
                "engine": pron_res.get("engine"),
                "request_id": pron_res.get("request_id"),
            }
        else:
            pronunciation_error = pron_res

    oral_payload = None
    oral_error = None
    oral_eval = data.get("oral_evaluation")
    if payload.get("ok") and payload.get("result") and isinstance(oral_eval, dict):
        payload["result"] = _merge_aliyun_oral_result(payload["result"], oral_eval)
        oral_payload = oral_eval
        payload["oral_engine"] = {"engine": "aliyun_oral", "source": "client_payload"}

    if payload.get("ok") and payload.get("result") and student:
        record_ids = data.get("oral_record_ids")
        warrant_id = str(data.get("oral_warrant_id") or "").strip()
        appid = str(current_app.config.get("ALIYUN_ORAL_APP_KEY") or "").strip()
        if isinstance(record_ids, list):
            record_id_list = [str(x).strip() for x in record_ids if str(x).strip()]
        elif isinstance(record_ids, str) and record_ids.strip():
            record_id_list = [record_ids.strip()]
        else:
            record_id_list = []

        if record_id_list and warrant_id and appid:
            oral_ok, oral_res = run_oral_task(
                appid=appid,
                user_id=f"student_{student.id}",
                warrant_id=warrant_id,
                record_id_list=record_id_list,
            )
            if oral_ok:
                payload["result"] = _merge_aliyun_oral_result(payload["result"], oral_res)
                oral_payload = oral_res
                payload["oral_engine"] = {"engine": "aliyun_oral", "source": "server_task"}
            else:
                oral_error = oral_res

    session_id = data.get("session_id")
    if session_id and payload.get("ok") and payload.get("result"):
        if student:
            session = SpeakingSession.query.filter_by(
                id=session_id, student_id=student.id
            ).first()
            if session:
                transcript = (data.get("transcript") or "").strip()
                audio_url = (data.get("audio_url") or "").strip() or None
                audio_metrics = data.get("audio_metrics")
                meta_payload = {
                    "audio_metrics": audio_metrics if isinstance(audio_metrics, dict) else {},
                    "asr_model": data.get("asr_model"),
                    "asr_task_id": data.get("asr_task_id"),
                    "transcription_url": data.get("transcription_url"),
                    "pronunciation_engine": pronunciation_payload if isinstance(pronunciation_payload, dict) else None,
                    "pronunciation_engine_error": pronunciation_error if isinstance(pronunciation_error, dict) else None,
                    "oral_engine": oral_payload if isinstance(oral_payload, dict) else None,
                    "oral_engine_error": oral_error if isinstance(oral_error, dict) else None,
                }
                user_msg = SpeakingMessage(
                    session_id=session.id,
                    role="user",
                    content=transcript or None,
                    audio_url=(data.get("audio_url") or "").strip() or None,
                    meta_json=json.dumps(meta_payload, ensure_ascii=False),
                )
                reply_text = (payload["result"].get("reply_text") or "").strip()
                follow_up_question = (payload["result"].get("follow_up_question") or "").strip()
                assistant_msg = SpeakingMessage(
                    session_id=session.id,
                    role="assistant",
                    content=reply_text or None,
                    result_json=json.dumps(payload["result"], ensure_ascii=False),
                    meta_json=json.dumps(
                        {
                            "model": payload.get("model"),
                            "usage": payload.get("usage"),
                            "follow_up_question": follow_up_question,
                        },
                        ensure_ascii=False,
                    ),
                )
                db.session.add(user_msg)
                db.session.add(assistant_msg)
                db.session.commit()
    if pronunciation_error:
        payload["pronunciation_engine_error"] = pronunciation_error
    if oral_error:
        payload["oral_engine_error"] = oral_error
    if payload.get("result"):
        payload["follow_up_question"] = (payload["result"].get("follow_up_question") or "").strip()
    return jsonify(payload), status


@mp_bp.route("/speaking/transcribe", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def transcribe_speaking_audio():
    data = request.get_json(silent=True) or {}
    blocked = _student_task_payload_gate(data)
    if blocked:
        return blocked
    file_url = (data.get("audio_url") or data.get("file_url") or "").strip()
    if not file_url:
        return jsonify({"ok": False, "error": "missing_audio_url"}), 400

    if not file_url.startswith("http"):
        base_url = request.host_url.rstrip("/")
        file_url = f"{base_url}{file_url if file_url.startswith('/') else '/' + file_url}"

    ok, payload = transcribe_audio_url(file_url)
    if not ok:
        return jsonify({"ok": False, **payload}), 500
    return jsonify({"ok": True, **payload})


@mp_bp.route("/speaking/oral/warrant", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def get_oral_warrant():
    """Create temporary warrant_id for Aliyun oral evaluation SDK."""
    user = request.current_api_user
    student = user.student_profile
    if not student:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    user_id = f"student_{student.id}"
    user_client_ip = (
        request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        or request.remote_addr
        or "127.0.0.1"
    )
    ok, payload = create_oral_warrant(user_id=user_id, user_client_ip=user_client_ip)
    if not ok:
        return jsonify({"ok": False, **payload}), 500
    return jsonify({
        "ok": True,
        "appid": str(current_app.config.get("ALIYUN_ORAL_APP_KEY") or ""),
        **payload
    })


@mp_bp.route("/speaking/oral/task", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def evaluate_oral_task():
    """Run Aliyun oral evaluation task using record_id list returned by client SDK."""
    data = request.get_json(silent=True) or {}
    blocked = _student_task_payload_gate(data)
    if blocked:
        return blocked
    user = request.current_api_user
    student = user.student_profile
    if not student:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    warrant_id = str(data.get("warrant_id") or "").strip()
    record_ids = data.get("record_ids")
    if isinstance(record_ids, list):
        record_id_list = [str(x).strip() for x in record_ids if str(x).strip()]
    elif isinstance(record_ids, str) and record_ids.strip():
        record_id_list = [record_ids.strip()]
    else:
        record_id_list = []

    if not warrant_id:
        return jsonify({"ok": False, "error": "missing_warrant_id"}), 400
    if not record_id_list:
        return jsonify({"ok": False, "error": "missing_record_ids"}), 400

    appid = str(current_app.config.get("ALIYUN_ORAL_APP_KEY") or "").strip()
    if not appid:
        return jsonify({"ok": False, "error": "missing_aliyun_oral_appid"}), 500

    ok, payload = run_oral_task(
        appid=appid,
        user_id=f"student_{student.id}",
        warrant_id=warrant_id,
        record_id_list=record_id_list,
    )
    if not ok:
        return jsonify({"ok": False, **payload}), 502
    return jsonify({"ok": True, **payload})


@mp_bp.route("/speaking/session", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def create_speaking_session():
    data = request.get_json(silent=True) or {}
    blocked = _student_task_payload_gate(data)
    if blocked:
        return blocked
    question = (data.get("question") or "").strip()
    part = (data.get("part") or "").strip() or "Part1"
    question_type = (data.get("question_type") or "").strip()
    source = (data.get("source") or "").strip()
    part2_topic = (data.get("part2_topic") or "").strip()

    if not question:
        return jsonify({"ok": False, "error": "missing_question"}), 400

    user = request.current_api_user
    student = user.student_profile
    if not student:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    session = SpeakingSession(
        student_id=student.id,
        part=part,
        question=question,
        question_type=question_type or None,
        source=source or None,
        part2_topic=part2_topic or None,
    )
    db.session.add(session)
    db.session.flush()

    system_msg = SpeakingMessage(
        session_id=session.id,
        role="system",
        content=question,
    )
    db.session.add(system_msg)
    db.session.commit()

    return jsonify({
        "ok": True,
        "session_id": session.id,
        "messages": [
            {"id": system_msg.id, "role": "system", "content": system_msg.content}
        ],
    })


@mp_bp.route("/speaking/session/<int:session_id>", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def get_speaking_session(session_id: int):
    user = request.current_api_user
    student = user.student_profile
    if not student:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    session = SpeakingSession.query.filter_by(
        id=session_id, student_id=student.id
    ).first()
    if not session:
        return jsonify({"ok": False, "error": "session_not_found"}), 404

    messages = []
    for msg in session.messages.order_by(SpeakingMessage.created_at).all():
        meta = {}
        if msg.meta_json:
            try:
                parsed_meta = json.loads(msg.meta_json)
                if isinstance(parsed_meta, dict):
                    meta = parsed_meta
            except Exception:
                meta = {}
        payload = {
            "id": msg.id,
            "role": msg.role,
            "content": msg.content,
            "audio_url": msg.audio_url,
            "meta": meta,
        }
        if msg.result_json:
            try:
                payload["result"] = json.loads(msg.result_json)
            except Exception:
                payload["result"] = None
        messages.append(payload)

    return jsonify({
        "ok": True,
        "session": {
            "id": session.id,
            "part": session.part,
            "question": session.question,
            "question_type": session.question_type,
            "source": session.source,
            "part2_topic": session.part2_topic,
        },
        "messages": messages,
    })


@mp_bp.route("/speaking/sessions", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def list_speaking_sessions():
    user = request.current_api_user
    student = user.student_profile
    if not student:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    limit = min(int(request.args.get("limit", 20)), 50)
    sessions = (
        SpeakingSession.query.filter_by(student_id=student.id)
        .order_by(SpeakingSession.created_at.desc())
        .limit(limit)
        .all()
    )
    return jsonify({
        "ok": True,
        "sessions": [
            {
                "id": s.id,
                "part": s.part,
                "question": s.question,
                "question_type": s.question_type,
                "source": s.source,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in sessions
        ],
    })


@mp_bp.route("/speaking/quick-reply", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def quick_reply_speaking():
    """Lightweight eval for call mode — fast reply without full scoring."""
    data = request.get_json(silent=True) or {}
    blocked = _student_task_payload_gate(data)
    if blocked:
        return blocked

    user = request.current_api_user
    student = user.student_profile if user else None
    session_id = data.get("session_id")
    if session_id and student:
        session = SpeakingSession.query.filter_by(
            id=session_id, student_id=student.id
        ).first()
        if session:
            data["conversation_history"] = _load_conversation_history(session, student.id)

    payload, status = run_quick_reply(data)

    if session_id and payload.get("ok") and student:
        session = SpeakingSession.query.filter_by(
            id=session_id, student_id=student.id
        ).first()
        if session:
            transcript = (data.get("transcript") or "").strip()
            audio_url = (data.get("audio_url") or "").strip() or None
            user_msg = SpeakingMessage(
                session_id=session.id,
                role="user",
                content=transcript or None,
                audio_url=audio_url,
                meta_json=json.dumps({
                    "audio_url": audio_url,
                    "mode": "call",
                }, ensure_ascii=False),
            )
            reply_text = (payload.get("reply_text") or "").strip()
            follow_up = (payload.get("follow_up_question") or "").strip()
            assistant_msg = SpeakingMessage(
                session_id=session.id,
                role="assistant",
                content=reply_text or None,
                result_json=json.dumps(payload.get("result") or {}, ensure_ascii=False),
                meta_json=json.dumps({
                    "model": payload.get("model"),
                    "usage": payload.get("usage"),
                    "follow_up_question": follow_up,
                    "mode": "call",
                }, ensure_ascii=False),
            )
            db.session.add(user_msg)
            db.session.add(assistant_msg)
            db.session.commit()

    if payload.get("result"):
        payload["follow_up_question"] = (payload["result"].get("follow_up_question") or "").strip()
    return jsonify(payload), status


@mp_bp.route("/speaking/tts", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def speaking_tts():
    data = request.get_json(silent=True) or {}
    blocked = _student_task_payload_gate(data)
    if blocked:
        return blocked
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "missing_text"}), 400
    if len(text) > 2000:
        return jsonify({"ok": False, "error": "text_too_long"}), 400

    upload_folder = current_app.config.get("UPLOAD_FOLDER", "uploads")
    tts_dir = os.path.join(upload_folder, "tts_cache")
    os.makedirs(tts_dir, exist_ok=True)
    cache_key = hashlib.md5(text.encode("utf-8")).hexdigest()
    filename = f"hammer_{cache_key}.mp3"
    file_path = os.path.join(tts_dir, filename)
    file_url = f"/uploads/tts_cache/{filename}"

    if os.path.exists(file_path):
        return jsonify({"ok": True, "audio_url": file_url})

    ok, payload = synthesize_text(text)
    if not ok:
        return jsonify({"ok": False, **payload}), 500

    audio_bytes = payload.get("audio_bytes") or b""
    if not audio_bytes:
        return jsonify({"ok": False, "error": "tts_empty_audio"}), 500

    with open(file_path, "wb") as f:
        f.write(audio_bytes)

    return jsonify({"ok": True, "audio_url": file_url})

# --- 学生接口 ---

# 常规五日窗口之外，仅允许回看本周仍在展示范围内的老师作业。
HOME_DATE_PAST_DAYS = 2
HOME_DATE_FUTURE_DAYS = 2


def _task_allows_same_day_attempt_retry(task) -> bool:
    """Allow assigned-window retries only for append-only attempt histories."""

    return bool(getattr(task, "reading_test_id", None)) or (
        bool(getattr(task, "listening_exercise_id", None))
        and _task_listening_resource_type(task) == LISTENING_RESOURCE_CAMBRIDGE_TEST
    )


def _student_task_access(task, now=None):
    return task_date_access(
        task,
        now,
        allow_completed_today=_task_allows_same_day_attempt_retry(task),
    )


def _task_access_payload(task) -> dict:
    return {**_student_task_access(task).as_dict(), "assignment_note": assignment_note(task)}


def _task_gate_response(task):
    try:
        assert_task_write_allowed(task)
    except TaskDateGateError as error:
        return jsonify(gate_error_payload(error)), error.status_code
    return None


def _student_home_grace_payload(student, now: datetime) -> dict:
    """Describe the previous assignment day while its 03:00 window is open."""

    grace_date = active_task_grace_date(now)
    if grace_date is None:
        return {
            "active": False,
            "task_date": None,
            "pending_count": 0,
            "cutoff_time": "03:00",
        }

    grace_tasks = Task.query.filter(
        practice_access.owner_filter(student),
        Task.status != Task.STATUS_CANCELLED,
        Task.date == grace_date.isoformat(),
    ).all()
    pending_count = sum(
        reading_study_belongs_to_profile(task, student)
        and _student_task_access(task, now).is_grace_period
        and task_workflow_status(task) in {"pending", "in_progress"}
        for task in grace_tasks
    )
    return {
        "active": True,
        "task_date": grace_date.isoformat(),
        "pending_count": pending_count,
        "cutoff_time": "03:00",
    }


@mp_bp.route("/student/tasks/today", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def get_student_today_tasks():
    """按原任务日返回作业，跨日未完成的老师作业仅提供日期入口。"""
    from models import Task

    user = request.current_api_user
    student = user.student_profile
    if not student:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    now = beijing_now()
    today = now.date()
    query_date = today
    home_info = {
        "grace_period": _student_home_grace_payload(student, now),
        "teacher_days": previous_teacher_days(student, now),
        "server_date": today.isoformat(),
        # Capability for the home page's 扫码登录 entry; older backends simply lack it.
        "practice_qr_login": practice_qr_login.eligible(user) is not None,
    }

    date_str = request.args.get("date")
    if date_str:
        try:
            query_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            pass # Invalid date format, fallback to today

    window_start = today - timedelta(days=HOME_DATE_PAST_DAYS)
    window_end = today + timedelta(days=HOME_DATE_FUTURE_DAYS)
    extended = today - timedelta(days=TEACHER_HOMEWORK_DAYS) <= query_date < window_start
    outside = not window_start <= query_date <= window_end
    tasks = []
    if extended or not outside:
        query = Task.query.filter(practice_access.owner_filter(student), Task.date == query_date.isoformat())
        if extended:
            query = query.filter_by(homework_role="teacher")
        tasks = [
            task for task in query.order_by(Task.id.desc())
            if reading_study_belongs_to_profile(task, student)
        ]
    if not tasks:
        return jsonify({
            "ok": True,
            "date": query_date.isoformat(),
            "tasks": [],
            "outside_home_window": outside,
            "message": "该日期暂无可查看的作业，如需补做请联系助教或老师重新布置。" if outside else "当前日期无任务",
            **home_info,
        })

    # 只给当前可操作或已完成任务补齐访问令牌；过期未完成任务的 GET 保持真正只读。
    tokens_updated = False
    for task in tasks:
        access = _student_task_access(task, now)
        if (
            task.listening_exercise_id
            and not task.listening_access_token
            and access.state in {"today", "completed"}
        ):
            task.listening_access_token = secrets.token_urlsafe(16)
            tokens_updated = True
        if (
            task.reading_test_id
            and not task.reading_access_token
            and access.state in {"today", "completed"}
        ):
            task.reading_access_token = secrets.token_urlsafe(16)
            tokens_updated = True
    if tokens_updated:
        db.session.commit()

    # 批量取布置人角色，避免逐条访问 task.creator 触发 N+1 查询。
    creator_ids = {task.created_by for task in tasks if task.created_by}
    creator_roles = {}
    if creator_ids:
        for uid, crole in (
            db.session.query(User.id, User.role)
            .filter(User.id.in_(creator_ids))
            .all()
        ):
            creator_roles[uid] = crole

    tasks_data = []
    for task in tasks:
        dictation_book = DictationBook.query.get(task.dictation_book_id) if task.dictation_book_id else None
        dictation_book_type = dictation_book.book_type if dictation_book else "dictation"
        listening_test_submission = (
            ListeningTestSubmission.query.filter_by(task_id=task.id).first()
            if _task_listening_resource_type(task)
            in {LISTENING_RESOURCE_CAMBRIDGE_TEST, LISTENING_RESOURCE_JIJING}
            else None
        )
        reading_test_submission = (
            ReadingTestSubmission.query.filter_by(task_id=task.id).first()
            if task.reading_test_id
            else None
        )
        # 判断状态
        workflow_status = task_workflow_status(task)
        status = {
            "pending": "pending",
            "in_progress": "in_progress",
            "submitted": "submitted",
            "completed": "completed",
        }[workflow_status]

        access = _student_task_access(task, now)
        status_label = {
            "pending": "待完成",
            "in_progress": "进行中",
            "submitted": "审核中",
            "completed": "已完成",
        }.get(status, status)
        task_payload = {
            "id": task.id,
            "web_practice": web_practice_payload(task),
            "date": task.date,
            "is_carryover": False,
            "weekly_homework": task.homework_role == "teacher",
            "assigned_by_role": creator_roles.get(task.created_by, ""),
            "assigned_group": assignment_group(task, creator_roles.get(task.created_by)),
            "task_name": f"{task.category} - {task.detail}" if task.detail else task.category,
            "module": task.category or "其他",
            "exam_system": "",
            "instructions": task.note or "", # 这里note作为任务说明
            "planned_minutes": task.planned_minutes,
            "actual_seconds": task.actual_seconds,
            "status": status,
            "raw_status": status,
            "status_label": status_label,
            **access.as_dict(),
            "is_locked": False,
            "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
            "dictation_book_id": task.dictation_book_id,
            "dictation_book_type": dictation_book_type,
            "vocabulary_goal": vocabulary_goal_for_task(task),
            "learning_goal": vocabulary_goal_for_task(task),
            "dictation_mode": _resolve_task_dictation_mode(task, dictation_book_type),
            "dictation_order": _resolve_task_dictation_order(task),
            "dictation_word_start": task.dictation_word_start,
            "dictation_word_end": task.dictation_word_end,
            "speaking_book_id": task.speaking_book_id,
            "speaking_phrase_start": task.speaking_phrase_start,
            "speaking_phrase_end": task.speaking_phrase_end,
            "material_id": task.material.id if task.material else None,
            "material_type": task.material.type if task.material else None,
            # 反馈字段
            "accuracy": task.accuracy,
            "completion_rate": task.completion_rate,
            "teacher_note": task.feedback_text or task.note,
            # 精听练习字段
            "listening_resource_type": _task_listening_resource_type(task) if task.listening_exercise_id else None,
            "listening_exercise_id": task.listening_exercise_id,
            "listening_training_mode": task_training_mode(task),
            "listening_training_mode_label": training_mode_option(
                task_training_mode(task)
            )["label"],
            "listening_section_number": _task_listening_section_number(task),
            "listening_token": task.listening_access_token,
            "listening_url": _task_listening_url(task),
            "listening_test_result": _serialize_listening_test_submission(listening_test_submission),
            "reading_test_id": task.reading_test_id,
            "reading_passage_number": task.reading_passage_number,
            "reading_token": task.reading_access_token,
            "reading_url": _task_reading_url(task),
            "reading_test_result": _serialize_reading_test_submission(reading_test_submission),
        }
        tasks_data.append(task_payload)
        
    return jsonify({
        "ok": True,
        "date": query_date.isoformat(),
        "tasks": tasks_data,
        "outside_home_window": False,
        **home_info,
    })


@mp_bp.route("/student/tasks/<int:task_id>", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def get_task_detail(task_id):
    """获取单个任务详情"""
    from models import Task
    try:
        user = request.current_api_user
        task = Task.query.get(task_id)
        
        if not task:
            return jsonify({"ok": False, "error": "task_not_found"}), 404
            
        # 简单权限验证
        if not practice_access.owns(task, user.student_profile):
             return jsonify({"ok": False, "error": "forbidden"}), 403
        if not reading_study_belongs_to_profile(task, user.student_profile):
            return jsonify({"ok": False, "error": "forbidden"}), 403
        access = _student_task_access(task)
        if (
            task.listening_exercise_id
            and not task.listening_access_token
            and access.state in {"today", "completed"}
        ):
            task.listening_access_token = secrets.token_urlsafe(16)
            db.session.commit()
        if (
            task.reading_test_id
            and not task.reading_access_token
            and access.state in {"today", "completed"}
        ):
            task.reading_access_token = secrets.token_urlsafe(16)
            db.session.commit()

        workflow_status = task_workflow_status(task)
        status = {
            "pending": "pending",
            "in_progress": "in_progress",
            "submitted": "submitted",
            "completed": "completed",
        }[workflow_status]

        status_label = {
            "pending": "待完成",
            "in_progress": "进行中",
            "submitted": "审核中",
            "completed": "已完成",
        }.get(status, status)
        # 获取关联的材料信息
        dictation_book = DictationBook.query.get(task.dictation_book_id) if task.dictation_book_id else None
        dictation_book_type = dictation_book.book_type if dictation_book else "dictation"
        listening_test_submission = (
            ListeningTestSubmission.query.filter_by(task_id=task.id).first()
            if _task_listening_resource_type(task)
            in {LISTENING_RESOURCE_CAMBRIDGE_TEST, LISTENING_RESOURCE_JIJING}
            else None
        )
        reading_test_submission = (
            ReadingTestSubmission.query.filter_by(task_id=task.id).first()
            if task.reading_test_id
            else None
        )
        material_data = None
        if task.material:
            questions = []
            for q in _iter_task_material_questions(task):
                options = _question_options(q)
                questions.append({
                    "id": q.id,
                    "sequence": q.sequence,
                    "type": q.question_type,
                    "content": _question_display_content(q, options),
                    "hint": q.hint,
                    "reference_answer": q.reference_answer,
                    "options": options
                })
            
            material_data = {
                "material_id": task.material.id,
                "dictation_book_id": task.dictation_book_id,
                "dictation_word_start": task.dictation_word_start,
                "dictation_word_end": task.dictation_word_end,
                "actual_seconds": task.actual_seconds,
                "title": task.material.title,
                "type": task.material.type,
                "description": task.material.description,
                "questions": questions
            }

        return jsonify({
            "ok": True,
            "task": {
                "id": task.id,
                "web_practice": web_practice_payload(task),
                "task_name": f"{task.category} - {task.detail}" if task.detail else task.category,
                "module": task.category or "其他",
                "exam_system": "",
                "instructions": task.note or "",
                "planned_minutes": task.planned_minutes,
                "status": status,
                "raw_status": status,
                "status_label": status_label,
                **access.as_dict(),
                "assignment_note": assignment_note(task),
                "is_locked": False,
                "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
                # 反馈字段
                "accuracy": task.accuracy,
                "completion_rate": task.completion_rate,
                "teacher_note": task.feedback_text or task.note,
                "student_note": task.student_note,
                "evidence_photos": json.loads(task.evidence_photos) if task.evidence_photos else [],
                "feedback_image": task.feedback_image,
                "feedback_audio": task.feedback_audio,
                # Dictation Info
                "dictation_book_id": task.dictation_book_id,
                "dictation_book_type": dictation_book_type,
                "vocabulary_goal": vocabulary_goal_for_task(task),
                "learning_goal": vocabulary_goal_for_task(task),
                "dictation_mode": _resolve_task_dictation_mode(task, dictation_book_type),
                "dictation_order": _resolve_task_dictation_order(task),
                "dictation_word_start": task.dictation_word_start,
                "dictation_word_end": task.dictation_word_end,
                # Speaking Info
                "speaking_book_id": task.speaking_book_id,
                "speaking_phrase_start": task.speaking_phrase_start,
                "speaking_phrase_end": task.speaking_phrase_end,
                # Listening Info
                "listening_resource_type": _task_listening_resource_type(task) if task.listening_exercise_id else None,
                "listening_exercise_id": task.listening_exercise_id,
                "listening_training_mode": task_training_mode(task),
                "listening_training_mode_label": training_mode_option(
                    task_training_mode(task)
                )["label"],
                "listening_section_number": _task_listening_section_number(task),
                "listening_token": task.listening_access_token,
                "listening_url": _task_listening_url(task),
                "listening_test_result": _serialize_listening_test_submission(listening_test_submission),
                "reading_test_id": task.reading_test_id,
                "reading_passage_number": task.reading_passage_number,
                "reading_token": task.reading_access_token,
                "reading_url": _task_reading_url(task),
                "reading_test_result": _serialize_reading_test_submission(reading_test_submission),
                # 材料信息
                "material": material_data
            }
        })
    except Exception as e:
        import traceback
        current_app.logger.error(traceback.format_exc())
        return jsonify({"ok": False, "message": str(e), "error": str(e)}), 500


@mp_bp.route("/student/listening/cambridge/<int:task_id>", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def get_student_cambridge_listening_task(task_id):
    """获取剑雅整套/Section 原生小程序答题数据。"""
    user = request.current_api_user
    profile = user.student_profile
    if not profile:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    token = (request.args.get("token") or "").strip()
    if not token:
        return jsonify({"ok": False, "error": "missing_token"}), 400

    task = Task.query.get(task_id)
    if (
        not task
        or not practice_access.owns(task, profile)
        or _task_listening_resource_type(task) != LISTENING_RESOURCE_CAMBRIDGE_TEST
        or not task.listening_exercise_id
    ):
        return jsonify({"ok": False, "error": "task_not_found"}), 404
    if not task.listening_access_token or not secrets.compare_digest(task.listening_access_token, token):
        return jsonify({"ok": False, "error": "invalid_token"}), 403

    payload, safe_id = _load_cambridge_listening_test(task.listening_exercise_id)
    if not payload:
        return jsonify({"ok": False, "error": "test_not_found"}), 404

    section_number = _task_listening_section_number(task)
    submission = ListeningTestSubmission.query.filter_by(task_id=task.id).first()
    legacy_safe = (request.args.get("render") or "").strip() != "rich_v2"
    return jsonify({
        "ok": True,
        "section_number": section_number,
        "audio_base_url": "https://studytracker.xin/static/listening/",
        "test": practice_materials.native_media(_serialize_cambridge_test(payload, section_number, legacy_safe=legacy_safe), task),
        "task": {
            "id": task.id,
            "status": task.status,
            **_task_access_payload(task),
            "student_name": task.student_name,
            "title": task.detail or payload.get("title") or safe_id,
            "listening_exercise_id": safe_id,
            "listening_section_number": section_number,
            "accuracy": task.accuracy,
            "completion_rate": task.completion_rate,
            "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
        },
        "submission": _serialize_listening_test_submission(submission, include_details=True),
    })


@mp_bp.route("/student/reading/cambridge/<int:task_id>", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def get_student_cambridge_reading_task(task_id):
    """获取阅读整套/Passage 原生小程序答题数据。"""
    user = request.current_api_user
    profile = user.student_profile
    if not profile:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    token = (request.args.get("token") or "").strip()
    if not token:
        return jsonify({"ok": False, "error": "missing_token"}), 400

    task = Task.query.get(task_id)
    if (
        not task
        or not practice_access.owns(task, profile)
        or not task.reading_test_id
    ):
        return jsonify({"ok": False, "error": "task_not_found"}), 404
    if not task.reading_access_token or not secrets.compare_digest(task.reading_access_token, token):
        return jsonify({"ok": False, "error": "invalid_token"}), 403

    payload, safe_id = _load_student_reading_test(task.reading_test_id)
    if not payload:
        return jsonify({"ok": False, "error": "test_not_found"}), 404

    passage_number = int(task.reading_passage_number) if task.reading_passage_number else None
    submission = ReadingTestSubmission.query.filter_by(task_id=task.id).first()
    return jsonify({
        "ok": True,
        "passage_number": passage_number,
        "test": practice_materials.native_media(_serialize_reading_test(payload, passage_number, legacy_safe=True), task),
        "task": {
            "id": task.id,
            "status": task.status,
            **_task_access_payload(task),
            "student_name": task.student_name,
            "title": task.detail or payload.get("title") or safe_id,
            "reading_test_id": safe_id,
            "reading_passage_number": passage_number,
            "accuracy": task.accuracy,
            "completion_rate": task.completion_rate,
            "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
        },
        "submission": _serialize_reading_test_submission(submission, include_details=True),
    })


@mp_bp.route("/student/reading-vocab-wrongs", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def list_reading_vocab_wrongs():
    """List the student's current reading-vocab items that still need review."""
    user = request.current_api_user
    student = user.student_profile
    if not student:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    rows = (
        db.session.query(StudentAnswer, Task, Question, MaterialBank)
        .join(Task, StudentAnswer.task_id == Task.id)
        .join(MaterialBank, Task.material_id == MaterialBank.id)
        .join(Question, StudentAnswer.question_id == Question.id)
        .filter(
            StudentAnswer.student_id == user.id,
            or_(
                StudentAnswer.is_correct.is_(False),
                StudentAnswer.is_uncertain.is_(True),
            ),
            MaterialBank.type == READING_VOCAB_CHOICE_TYPE,
            practice_access.owner_filter(student),
        )
        .order_by(StudentAnswer.submitted_at.desc(), StudentAnswer.id.desc())
        .all()
    )

    question_ids = [q.id for _, _, q, _ in rows]
    options_by_question = {}
    if question_ids:
        option_rows = (
            db.session.query(
                QuestionOption.question_id,
                QuestionOption.option_key,
                QuestionOption.option_text,
            )
            .filter(QuestionOption.question_id.in_(question_ids))
            .order_by(QuestionOption.question_id, QuestionOption.option_key)
            .all()
        )
        for question_id, option_key, option_text in option_rows:
            options_by_question.setdefault(question_id, {})[option_key] = option_text

    items = []
    for answer, task, question, material in rows:
        options = options_by_question.get(question.id, {})
        your_key = str(answer.text_answer or "").strip().upper()
        correct_key = str(question.reference_answer or "").strip().upper()
        items.append({
            "task_id": task.id,
            "task_title": material.title or _task_display_title(task),
            "question_id": question.id,
            "word": question.content,
            "your_key": your_key,
            "your_text": options.get(your_key, "未作答" if not your_key else ""),
            "correct_key": correct_key,
            "correct_text": options.get(correct_key, question.hint or ""),
            "hint": question.hint or "",
            "is_uncertain": bool(answer.is_uncertain),
            "submitted_at": answer.submitted_at.isoformat() if answer.submitted_at else None,
        })

    return jsonify({
        "ok": True,
        "items": items,
    })


@mp_bp.route("/student/saved-words", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def list_saved_words():
    """List words the student saved from web practice review pages."""
    user = request.current_api_user
    rows = (
        StudentSavedWord.query.filter(
            StudentSavedWord.student_id == user.id,
            StudentSavedWord.archived_at.is_(None),
        )
        .order_by(StudentSavedWord.updated_at.desc(), StudentSavedWord.id.desc())
        .limit(500)
        .all()
    )
    return jsonify({
        "ok": True,
        "items": [
            {
                "id": row.id,
                "word": row.word_display,
                "translation": row.translation or "",
                "source_kind": row.source_kind or "manual",
                "source_ref": row.source_ref or "",
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
            for row in rows
        ],
    })


@mp_bp.route("/student/task-history", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def list_student_task_history():
    """Return completed and submitted tasks for the student's review center."""
    user = request.current_api_user
    student = user.student_profile
    if not student:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    task_query = (
        Task.query.filter(
            practice_access.owner_filter(student),
            or_(
                Task.status.in_(("done", "submitted")),
                Task.student_submitted.is_(True),
            ),
        )
        .order_by(Task.date.desc(), Task.id.desc())
    )
    tasks = task_query.all()

    completed = sum(1 for task in tasks if task_workflow_status(task) == "completed")
    total_seconds = sum(max(0, task.actual_seconds or 0) for task in tasks)
    accuracy_values = [
        float(task.accuracy)
        for task in tasks
        if task_workflow_status(task) == "completed" and task.accuracy is not None
    ]

    task_ids = [task.id for task in tasks]
    practice_results = {}
    if task_ids:
        for row in ListeningTestSubmission.query.filter(
            ListeningTestSubmission.task_id.in_(task_ids)
        ).all():
            practice_results[row.task_id] = _serialize_teacher_practice_result("listening", row)
        for row in ReadingTestSubmission.query.filter(
            ReadingTestSubmission.task_id.in_(task_ids)
        ).all():
            practice_results[row.task_id] = _serialize_teacher_practice_result("reading", row)

    items = []
    for task in tasks:
        workflow_status = task_workflow_status(task)
        is_completed = workflow_status == "completed"
        is_submitted = workflow_status == "submitted"
        access = task_date_access(task)
        practice_result = practice_results.get(task.id)
        items.append({
            "id": task.id,
            "date": task.date,
            "category": task.category or "学习任务",
            "title": _task_display_title(task),
            "assignment_note": assignment_note(task),
            "state": "completed" if is_completed else "pending_review",
            "state_label": (
                "已完成"
                if is_completed
                else "已提交，待批改"
                if is_submitted
                else "待审核"
            ),
            "raw_state": "completed" if is_completed else "pending_review",
            "raw_state_label": "已完成" if is_completed else "待审核",
            "display_state": access.state,
            "display_state_label": access.workflow_label,
            **access.as_dict(),
            "planned_minutes": task.planned_minutes or 0,
            "actual_seconds": task.actual_seconds or 0,
            "accuracy": task.accuracy if is_completed else None,
            "completion_rate": task.completion_rate,
            "has_feedback": bool(task.feedback_text or task.feedback_audio or task.feedback_image),
            "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
            "result_kind": practice_result["kind"] if practice_result else None,
            "correct_count": practice_result["correct_count"] if practice_result else None,
            "total_count": practice_result["total_count"] if practice_result else None,
            "wrong_count": practice_result["wrong_count"] if practice_result else 0,
            "wrong_numbers": practice_result["wrong_numbers"] if practice_result else [],
        })

    summary_only = request.args.get("summary_only") in {"1", "true", "yes"}
    return jsonify({
        "ok": True,
        "items": [] if summary_only else items,
        "summary": {
            "total": len(tasks),
            "completed": completed,
            "total_minutes": round(total_seconds / 60, 1),
            "average_accuracy": (
                round(sum(accuracy_values) / len(accuracy_values), 1)
                if accuracy_values else None
            ),
            "wrong_tasks": sum(
                1 for result in practice_results.values()
                if result and result["wrong_count"] > 0
            ),
        },
    })


@mp_bp.route("/student/saved-words/<int:item_id>", methods=["DELETE"])
@require_api_user(User.ROLE_STUDENT)
def delete_saved_word(item_id):
    """Archive one saved word for the current student."""
    user = request.current_api_user
    row = StudentSavedWord.query.filter_by(id=item_id, student_id=user.id).first()
    if not row:
        return jsonify({"ok": False, "error": "not_found"}), 404
    row.archived_at = datetime.utcnow()
    db.session.commit()
    return jsonify({"ok": True})


@mp_bp.route("/student/tasks/<int:task_id>/reading-vocab-practice", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def get_reading_vocab_practice(task_id):
    """Return reading vocab choice questions.

    Query params:
      - mode: '' (default practice), 'review' (show correct answers + user picks),
              'redo_wrong' (only previously-wrong questions),
              'redo_all'   (all questions, prior selections cleared).
    """
    user = request.current_api_user
    task = Task.query.get(task_id)
    if not task:
        return jsonify({"ok": False, "error": "task_not_found"}), 404
    if not practice_access.owns(task, user.student_profile):
        return jsonify({"ok": False, "error": "forbidden"}), 403
    if not task.material or task.material.type not in CHOICE_PRACTICE_TYPES:
        return jsonify({"ok": False, "error": "invalid_material_type"}), 400
    access = task_date_access(task)

    mode = (request.args.get("mode") or "").strip().lower()
    is_done = bool(task.student_submitted) or (task.status == "done")

    answer_records = {
        a.question_id: a
        for a in StudentAnswer.query.filter_by(task_id=task.id, student_id=user.id).all()
    }

    all_questions = list(_iter_task_material_questions(task))

    # Filter for redo_wrong
    if mode == "redo_wrong":
        if not is_done:
            return jsonify({"ok": False, "error": "task_not_completed"}), 400
        wrong_ids = {
            qid for qid, a in answer_records.items()
            if (not a.is_correct) or bool(a.is_uncertain)
        }
        filtered = [q for q in all_questions if q.id in wrong_ids]
        if not filtered:
            return jsonify({"ok": False, "error": "no_wrong_questions"}), 400
        questions_iter = filtered
    else:
        questions_iter = all_questions

    questions = []
    for q in questions_iter:
        opts = _question_options(q)
        input_mode = _material_question_input_mode(q, task.material.type, opts)
        is_auto_text = input_mode == "auto_text"
        is_writing = input_mode == "writing"  # 无 options = 改写/翻译类输入题
        correct_key = "" if input_mode != "choice" else str(q.reference_answer or "").strip().upper()
        options_map = {opt["key"]: opt["text"] for opt in opts}
        item = {
            "id": q.id,
            "sequence": q.sequence,
            "content": _question_display_content(q, opts),
            "options": opts,
            "input_mode": input_mode,
            "is_writing": is_writing,
            "is_auto_text": is_auto_text,
            "correct_key": correct_key,
            "correct_text": (q.reference_answer or "") if is_auto_text else options_map.get(correct_key, q.reference_answer or q.hint or ""),
            "hint": q.hint or "",
        }
        questions.append(item)

    # Backward-compat flat map: qid -> answer key string.
    # Cleared in redo modes so the student starts fresh.
    if mode in ("redo_wrong", "redo_all"):
        previous_answers = {}
    else:
        previous_answers = {qid: (a.text_answer or "") for qid, a in answer_records.items()}

    # Per-question correctness for review UI
    answer_records_out = {
        qid: {
            "answer_key": a.text_answer or "",
            "is_correct": bool(a.is_correct),
            "is_uncertain": bool(a.is_uncertain),
        }
        for qid, a in answer_records.items()
    }

    effective_mode = mode or ("review" if is_done else "practice")

    return jsonify({
        "ok": True,
        "task": {
            "id": task.id,
            "task_name": _task_display_title(task),
            "material_title": task.material.title,
            "description": task.material.description or "",
            "planned_minutes": task.planned_minutes,
            "status": task.status or "pending",
            **access.as_dict(),
            "assignment_note": assignment_note(task),
            "accuracy": task.accuracy,
        },
        "is_done": is_done,
        "mode": effective_mode,
        "questions": questions,
        "previous_answers": previous_answers,
        "answer_records": answer_records_out,
    })


def _build_reading_vocab_question_view(task, q):
    """把一道 ORM Question 解析成判分纯函数所需的原始 dict（ORM→值的边界）。"""
    opts = _question_options(q)
    return {
        "question_id": q.id,
        "input_mode": _material_question_input_mode(q, task.material.type, opts),
        "options": opts,
        "reference_answer": q.reference_answer or "",
        "hint": q.hint or "",
        "word": _question_display_content(q, opts),
        "task_id": task.id,
        "task_title": _task_display_title(task),
    }


@mp_bp.route("/student/tasks/<int:task_id>/reading-vocab-practice/submit", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def submit_reading_vocab_practice(task_id):
    """Grade and submit a reading vocab choice practice task.

    判分逻辑在纯函数 grade_reading_vocab_submission()（api/reading_vocab_grading.py），
    本 handler 只负责 I/O：鉴权、解析、删旧记录、把 ORM 解析成 view、入库、改任务状态、拼响应。
    """
    user = request.current_api_user
    task = Task.query.get(task_id)
    if not task:
        return jsonify({"ok": False, "error": "task_not_found"}), 404
    if not practice_access.owns(task, user.student_profile):
        return jsonify({"ok": False, "error": "forbidden"}), 403
    blocked = _task_gate_response(task)
    if blocked:
        return blocked
    if not task.material or task.material.type not in CHOICE_PRACTICE_TYPES:
        return jsonify({"ok": False, "error": "invalid_material_type"}), 400

    data = request.get_json() or {}
    answers = data.get("answers") or []
    duration = int(data.get("duration_seconds") or 0)
    note = (data.get("note") or "").strip()
    # mode: '' / 'redo_all' grade entire question set; 'redo_wrong' merges with prior answers
    submit_mode = (data.get("mode") or "").strip().lower()
    uncertain_question_ids = {
        int(qid)
        for qid in (data.get("uncertain_question_ids") or [])
        if str(qid).isdigit()
    }
    answer_map = {}
    for item in answers:
        qid = item.get("question_id")
        answer_key = str(item.get("answer_key") or "").strip().upper()
        if str(qid).isdigit() and answer_key:
            answer_map[int(qid)] = answer_key

    # text_answers: list of {question_id, text_answer} for writing questions
    # (e.g. 句子改写). These are stored verbatim and NOT auto-graded;
    # teacher reviews them later in the backend.
    text_answer_map = {}
    for item in (data.get("text_answers") or []):
        qid = item.get("question_id")
        text_val = (item.get("text_answer") or "").strip()
        if str(qid).isdigit() and text_val:
            text_answer_map[int(qid)] = text_val

    questions = _iter_task_material_questions(task)
    if not questions:
        return jsonify({"ok": False, "error": "no_questions"}), 400

    # In redo_wrong, keep previously-correct answers untouched and only update the questions
    # the student is re-attempting (i.e. the ones present in answer_map / text_answer_map).
    resubmit_qids = set(answer_map.keys()) | set(text_answer_map.keys())
    if submit_mode == "redo_wrong":
        # Delete only records for questions being re-submitted
        if resubmit_qids:
            StudentAnswer.query.filter(
                StudentAnswer.task_id == task.id,
                StudentAnswer.student_id == user.id,
                StudentAnswer.question_id.in_(list(resubmit_qids)),
            ).delete(synchronize_session=False)
        # Pull existing records for all other questions to compute totals
        existing = {
            a.question_id: a
            for a in StudentAnswer.query.filter_by(task_id=task.id, student_id=user.id).all()
        }
    else:
        StudentAnswer.query.filter_by(task_id=task.id, student_id=user.id).delete()
        existing = {}

    # ORM → 原始值，交给纯判分核心
    question_views = [_build_reading_vocab_question_view(task, q) for q in questions]
    prior_by_qid = {
        qid: {
            "text_answer": a.text_answer,
            "is_correct": a.is_correct,
            "is_uncertain": a.is_uncertain,
        }
        for qid, a in existing.items()
    }
    result = grade_reading_vocab_submission(
        question_views,
        answer_map=answer_map,
        text_answer_map=text_answer_map,
        uncertain_ids=uncertain_question_ids,
        prior_by_qid=prior_by_qid,
        resubmit_qids=resubmit_qids,
    )

    now = datetime.now()
    for rec in result.records:
        db.session.add(StudentAnswer(
            task_id=task.id,
            student_id=user.id,
            submitted_at=now,
            **rec,
        ))

    final_note = note
    if result.note_suffix:
        final_note = f"{note}\n{result.note_suffix}" if note else result.note_suffix

    task.student_submitted = True
    task.submitted_at = datetime.now()
    task.student_note = final_note
    if duration > 0:
        # In redo modes, accumulate practice time rather than overwrite
        if submit_mode in ("redo_wrong", "redo_all") and task.actual_seconds:
            task.actual_seconds = int(task.actual_seconds or 0) + duration
        else:
            task.actual_seconds = duration
    task.accuracy = result.accuracy
    task.completion_rate = result.completion_rate
    task.status = "done"
    db.session.commit()

    return jsonify({
        "ok": True,
        "correct_count": result.correct_count,
        "total_count": result.total,
        "choice_total": result.objective_total,
        "objective_total": result.objective_total,
        "writing_total": result.writing_total,
        "writing_answered": result.writing_answered,
        "accuracy": result.accuracy,
        "completion_rate": result.completion_rate,
        "wrong_items": result.wrong_items,
    })

@mp_bp.route("/student/tasks/<int:task_id>/submit", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def submit_task(task_id):
    """学生提交任务"""
    from models import Task

    user = request.current_api_user
    data = request.get_json(silent=True) or {}

    # Vocabulary v2 has its own four-dimension snapshot/settlement service.
    # It is selected only by an explicit task vocabulary_goal; all old tasks
    # retain the existing strict dictation path below.
    from services.vocabulary_group_learning import (
        VocabularyGroupLearningError,
    )
    from services.vocabulary_mastery import is_vocabulary_v2_task
    current_task = Task.query.get(task_id)
    if current_task and not reading_study_belongs_to_profile(current_task, user.student_profile):
        return jsonify({"ok": False, "error": "forbidden"}), 403
    if current_task and practice_access.owns(current_task, user.student_profile):
        web_only = web_practice_required(current_task)
        if web_only:
            return jsonify(web_only), 409
        # The settlement checks the date itself, after it has looked for a saved result:
        # a phone which did not get the first answer asks again.
        blocked = None if is_vocabulary_v2_task(current_task) else _task_gate_response(current_task)
        if blocked:
            return blocked
    if is_vocabulary_v2_task(current_task):
        try:
            result = settle_vocabulary_group_submission(
                user, task_id, data, uploader_id=user.id
            )
        except VocabularyGroupLearningError as error:
            db.session.rollback()
            payload = {"ok": False, "error": error.error}
            payload.update(error.details)
            return jsonify(payload), error.status_code
        db.session.commit()
        return jsonify(result)

    # New legacy dictation clients submit only a queue token and answer ids.
    # The server computes the merged score from persisted first answers; the
    # old client path remains unchanged for compatibility.
    if data.get("strict_queue"):
        from services.dictation_review import DictationReviewError, finalize_strict_task

        try:
            result = finalize_strict_task(user, task_id, data)
        except DictationReviewError as error:
            db.session.rollback()
            payload = {"ok": False, "error": error.error}
            payload.update(error.details)
            return jsonify(payload), error.status_code
        task = Task.query.get(task_id)
        if task:
            _sync_plan_item_from_legacy_task(
                task,
                note=data.get("note"),
                evidence_files=data.get("evidence_files", []),
                duration=data.get("duration_seconds", 0),
            )
        db.session.commit()
        return jsonify(result)

    note = data.get("note")
    evidence_files = data.get("evidence_files", []) # List of URLs
    duration = data.get("duration_seconds", 0)
    accuracy = data.get("accuracy") # Optional float 0-100
    
    # 1. 尝试查找 Task (旧版)
    task = Task.query.get(task_id)
    if task:
        # 验证权限
        if not practice_access.owns(task, user.student_profile):
            return jsonify({"ok": False, "error": "forbidden"}), 403
        blocked = _task_gate_response(task)
        if blocked:
            return blocked
            
        task.student_submitted = True
        task.submitted_at = datetime.now()

        # Merge wrong words into note if provided
        final_note = note
        if data.get("wrong_words"):
             wrong_summary = f"[错题记录] {data.get('wrong_words')}"
             final_note = f"{note}\n{wrong_summary}" if note else wrong_summary

        task.student_note = final_note
        task.evidence_photos = json.dumps(evidence_files)

        if duration > 0:
            task.actual_seconds = duration

        if accuracy is not None:
            task.accuracy = float(accuracy)
            task.completion_rate = 100.0
            task.status = "done"  # 自动评分任务(听写/跟读)直接完成
        else:
            task.status = "submitted"  # 需人工批改

        _sync_plan_item_from_legacy_task(
            task,
            note=final_note,
            evidence_files=evidence_files,
            duration=duration,
        )
        db.session.commit()
        return jsonify({"ok": True})

    # 2. 尝试查找 PlanItem (新版)
    item = PlanItem.query.get(task_id)
    if item:
        # 验证该任务是否属于当前学生
        if item.plan.student_id != user.student_profile.id:
            return jsonify({"ok": False, "error": "forbidden"}), 403
        web_only = web_practice_required(item)
        if web_only:
            return jsonify(web_only), 409
        blocked = _task_gate_response(item)
        if blocked:
            return blocked
            
        # 更新任务状态
        item.student_status = PlanItem.STUDENT_SUBMITTED
        item.submitted_at = datetime.now()
        item.student_comment = note
        
        # 如果有实际耗时
        if duration > 0:
            item.actual_seconds = duration
            
        # 保存证据文件
        for file_url in evidence_files:
            file_type = "image"
            if file_url.endswith(".mp3") or file_url.endswith(".wav"):
                file_type = "audio"
                
            evidence = PlanEvidence(
                plan_item_id=item.id,
                uploader_id=user.id,
                file_type=file_type,
                storage_path=file_url,
                original_filename=os.path.basename(file_url)
            )
            db.session.add(evidence)
            
        db.session.commit()
        return jsonify({"ok": True})

    return jsonify({"ok": False, "error": "task_not_found"}), 404

@mp_bp.route("/student/tasks/<int:task_id>/timer/start", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def start_timer(task_id):
    """Start timer for a task"""
    user = request.current_api_user
    
    # Try to find Task (old format) first
    task = Task.query.get(task_id)
    if task:
        if not reading_study_belongs_to_profile(task, user.student_profile):
            return jsonify({"ok": False, "error": "forbidden"}), 403
        # Verify ownership
        if not practice_access.owns(task, user.student_profile):
            return jsonify({"ok": False, "error": "forbidden"}), 403
        web_only = web_practice_required(task)
        if web_only:
            return jsonify(web_only), 409
        blocked = _task_gate_response(task)
        if blocked:
            return blocked

        if task.plan_item:
            now = datetime.utcnow()
            session = PlanItemSession(
                plan_item=task.plan_item,
                started_at=now,
                created_by=user.id,
                source="timer",
            )
            db.session.add(session)
            if task.plan_item.student_status == PlanItem.STUDENT_PENDING:
                task.plan_item.student_status = PlanItem.STUDENT_IN_PROGRESS
            task.status = "progress"
            db.session.commit()
            return jsonify({
                "ok": True,
                "session_id": session.id,
                "started_at": now.isoformat(),
            })

        # For old orphan Task format, we don't create session, just return success
        task.status = "in_progress"
        db.session.commit()
        # The miniprogram will handle timer locally
        return jsonify({
            "ok": True,
            "session_id": task_id,  # Use task_id as session_id for compatibility
            "started_at": datetime.utcnow().isoformat()
        })
    
    # Try to find PlanItem (new format)
    item = PlanItem.query.get(task_id)
    if not item:
        return jsonify({"ok": False, "error": "task_not_found"}), 404
        
    # Verify ownership
    if not practice_access.owns_item(item, user.student_profile):
        return jsonify({"ok": False, "error": "forbidden"}), 403
    web_only = web_practice_required(item)
    if web_only:
        return jsonify(web_only), 409
    blocked = _task_gate_response(item)
    if blocked:
        return blocked
    
    # Create session for new format
    now = datetime.utcnow()
    session = PlanItemSession(
        plan_item=item,
        started_at=now,
        created_by=user.id,
        source="timer"
    )
    db.session.add(session)
    
    # Update status if pending
    if item.student_status == PlanItem.STUDENT_PENDING:
        item.student_status = PlanItem.STUDENT_IN_PROGRESS
        item.started_at = now
        
    db.session.commit()
    
    return jsonify({
        "ok": True,
        "session_id": session.id,
        "started_at": now.isoformat()
    })


@mp_bp.route("/student/tasks/<int:task_id>/timer/<int:session_id>/stop", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def stop_timer(task_id, session_id):
    """Stop timer for a task"""
    user = request.current_api_user
    
    # Check if this is a legacy Task (session_id == task_id)
    if session_id == task_id:
        task = Task.query.get(task_id)
        if task and not reading_study_belongs_to_profile(task, user.student_profile):
            return jsonify({"ok": False, "error": "forbidden"}), 403
        if task and not task.plan_item and practice_access.owns(task, user.student_profile):
            web_only = web_practice_required(task)
            if web_only:
                return jsonify(web_only), 409
            blocked = _task_gate_response(task)
            if blocked:
                return blocked
            # For old Task format, just return success
            # Timer duration is handled by miniprogram locally
            return jsonify({
                "ok": True,
                "duration": 0,  # Placeholder
                "ended_at": datetime.utcnow().isoformat()
            })
    
    # Handle new PlanItem format with sessions
    session = PlanItemSession.query.get(session_id)
    if (not session or session.created_by != user.id
            or not practice_access.owns_item(session.plan_item,user.student_profile)):
        return jsonify({"ok": False, "error": "forbidden"}), 403
    requested_task = Task.query.get(task_id)
    requested_item = (
        requested_task.plan_item
        if requested_task and requested_task.plan_item
        else PlanItem.query.get(task_id)
        if not requested_task
        else None
    )
    if not requested_item or requested_item.id != session.plan_item.id:
        return jsonify({"ok": False, "error": "forbidden"}), 403
    task_or_item = requested_task or requested_item
    web_only = web_practice_required(task_or_item)
    if web_only:
        return jsonify(web_only), 409

    if session.ended_at:
        return jsonify({
            "ok": True,
            "duration": session.duration_seconds or 0,
            "ended_at": session.ended_at.isoformat(),
        })

    # Update session end time
    now = datetime.utcnow()
    try:
        assert_task_write_allowed(task_or_item, now)
    except TaskDateGateError as error:
        if not close_expired_task_session(session, task_or_item, now):
            return jsonify(gate_error_payload(error)), error.status_code
    else:
        session.close(now)

    duration = session.duration_seconds or 0
    item = session.plan_item
    item.actual_seconds = (item.actual_seconds or 0) + duration
    linked_task = Task.query.filter_by(plan_item_id=item.id).first()
    if linked_task:
        linked_task.actual_seconds = max(int(linked_task.actual_seconds or 0), int(item.actual_seconds or 0))
        if linked_task.status in (None, "", "pending", "in_progress"):
            linked_task.status = "progress"

    db.session.commit()

    return jsonify({
        "ok": True,
        "duration": duration,
        "ended_at": session.ended_at.isoformat()
    })


@mp_bp.route("/student/stats", methods=["GET"])
@require_api_user(User.ROLE_STUDENT)
def get_student_stats():
    """获取学生统计概览"""
    user = request.current_api_user
    student = user.student_profile
    
    # 使用 Task 表进行统计
    today = beijing_today()
    week_dates = [(today - timedelta(days=i)) for i in range(6, -1, -1)]
    week_date_strings = [d.isoformat() for d in week_dates]
    
    # 1. 累计学习时长 (小时)
    total_seconds = db.session.query(func.sum(Task.actual_seconds)).filter(
        practice_access.owner_filter(student),
        Task.status == 'done'
    ).scalar() or 0
    total_hours = round(total_seconds / 3600, 1)
    accuracy_values = [
        float(value)
        for (value,) in db.session.query(Task.accuracy).filter(
            practice_access.owner_filter(student),
            Task.status == 'done',
            Task.date.in_(week_date_strings),
            Task.accuracy.isnot(None),
        ).all()
    ]
    avg_accuracy = average_accuracy(accuracy_values)

    # 2. 连续打卡天数 (Streak)
    # 获取所有有完成任务的日期，按倒序排列
    completed_dates = db.session.query(Task.date).filter(
        practice_access.owner_filter(student),
        Task.status == 'done'
    ).distinct().order_by(Task.date.desc()).all()

    streak = compute_streak([row[0] for row in completed_dates], today)

    # 3. 本周活跃度 (过去7天)
    weekly_activity = []
    weekly_practice_count = 0
    
    for d in week_dates:
        d_str = d.isoformat()
        day_tasks = Task.query.filter(
            practice_access.owner_filter(student),
            Task.date == d_str,
            Task.status == 'done'
        ).all()
        count = len(day_tasks)
        weekly_practice_count += count
        day_seconds = sum(max(0, task.actual_seconds or 0) for task in day_tasks)
        weekly_activity.append({
            "date": d.strftime("%m-%d"),
            "count": count,
            "minutes": round(day_seconds / 60),
            "day_label": ["周一","周二","周三","周四","周五","周六","周日"][d.weekday()]
        })

    # 4. 勋章
    badges = compute_badges(streak, total_hours, avg_accuracy)

    return jsonify({
        "ok": True,
        "stats": {
            "streak": streak,
            "total_hours": total_hours,
            "weekly_practice_count": weekly_practice_count,
            "average_accuracy": avg_accuracy,
            "weekly_activity": weekly_activity,
            "badges": badges,
            "level": study_level(total_hours)
        }
    })

# --- 家长接口 ---

@mp_bp.route("/parent/children", methods=["GET"])
@require_api_user(User.ROLE_PARENT)
def get_parent_children():
    """获取家长绑定的孩子列表"""
    user = request.current_api_user
    
    # 查找 ParentStudentLink
    links = ParentStudentLink.query.filter_by(parent_id=user.id, is_active=True).all()
    
    children = []
    for link in links:
        # 尝试关联 StudentProfile
        profile = StudentProfile.query.filter_by(full_name=link.student_name).first()
        children.append({
            "name": link.student_name,
            "relation": link.relation,
            "student_id": profile.id if profile else None,
            "has_profile": profile is not None
        })
        
    return jsonify({"ok": True, "children": children})

@mp_bp.route("/parent/report", methods=["GET"])
@require_api_user(User.ROLE_PARENT)
def get_child_report():
    """获取孩子日报/周报"""
    student_id = request.args.get("student_id")
    date_str = request.args.get("date") # YYYY-MM-DD
    
    if not student_id:
        return jsonify({"ok": False, "error": "missing_student_id"}), 400
        
    # 验证权限：确保该家长绑定了这个孩子
    # ... (省略严格验证，假设前端传来的 student_id 是合法的)
    
    target_date = beijing_today()
    if date_str:
        try:
            target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except:
            pass
            
    plan = StudyPlan.query.filter_by(
        student_id=student_id, 
        plan_date=target_date
    ).first()
    
    report_data = {
        "date": target_date.isoformat(),
        "tasks": [],
        "summary": "今日无计划"
    }
    
    if plan:
        completed_count = 0
        total_count = 0
        for item in plan.items:
            total_count += 1
            if item.student_status == PlanItem.STUDENT_SUBMITTED or item.review_status == PlanItem.REVIEW_APPROVED:
                completed_count += 1
                
            report_data["tasks"].append({
                "name": item.task_name,
                "status": item.student_status,
                "review": item.review_status,
                "comment": item.review_comment
            })
            
        report_data["summary"] = f"今日计划 {total_count} 项任务，已完成 {completed_count} 项。"
        
    return jsonify({"ok": True, "report": report_data})

# --- 家长接口 ---

@mp_bp.route("/parent/students", methods=["GET"])
@require_api_user(User.ROLE_PARENT)
def get_parent_students():
    """获取家长绑定的学生列表"""
    user = request.current_api_user
    
    # 通过 ParentStudentLink 查询
    links = ParentStudentLink.query.filter_by(
        parent_id=user.id,
        is_active=True
    ).all()
    
    students = []
    for link in links:
        students.append({
            "name": link.student_name,
            "relation": link.relation or "家长"
        })
        
    return jsonify({
        "ok": True,
        "students": students
    })


def _parent_task_state(task):
    if task.status == "done":
        return "completed", "已完成"
    if task.status == "submitted" or task.student_submitted:
        return "pending_review", "待审核"
    if task.status in ("progress", "in_progress") or (task.actual_seconds or 0) > 0:
        return "in_progress", "进行中"
    return "not_started", "待完成"


def _parent_clean_question_text(value, limit=600):
    text_value = html.unescape(str(value or ""))
    text_value = re.sub(r"<[^>]+>", " ", text_value)
    text_value = re.sub(r"\$[^$\s]+\$", "____", text_value)
    text_value = re.sub(r"\s+", " ", text_value).strip()
    if len(text_value) > limit:
        return f"{text_value[:limit].rstrip()}…"
    return text_value


def _parent_test_question_map(payload, kind):
    result = {}
    container_key = "sections" if kind == "listening_test" else "passages"
    for container in (payload or {}).get(container_key) or []:
        for group in container.get("groups") or []:
            group_prompt = (
                group.get("question_title")
                or group.get("title")
                or group.get("desc")
                or group.get("collect")
                or ""
            )
            for question in group.get("questions") or []:
                key = str(question.get("id") or question.get("number") or "").strip()
                number = str(question.get("number") or "").strip()
                prompt = _parent_clean_question_text(question.get("title") or group_prompt)
                if key:
                    result[key] = prompt
                if number:
                    result[number] = prompt
    return result


def _parent_choice_answer_text(raw_value, options):
    value = str(raw_value or "").strip()
    if not value:
        return "未作答"
    option_map = {str(item.get("key") or "").upper(): item.get("text") or "" for item in options}
    option_text = option_map.get(value.upper())
    return f"{value.upper()}. {option_text}" if option_text else value


def _parent_material_task_report(task, include_items):
    questions = list(_iter_task_material_questions(task))
    answer_rows = StudentAnswer.query.filter_by(task_id=task.id).order_by(StudentAnswer.id).all()
    answers = {row.question_id: row for row in answer_rows}
    items = []
    answered = correct = wrong = pending = 0

    for question in questions:
        options = _question_options(question)
        answer = answers.get(question.id)
        if answer and (answer.text_answer or answer.audio_url):
            answered += 1
        if not answer or not (answer.text_answer or answer.audio_url):
            result_status, result_label = "unanswered", "未作答"
        elif answer.is_correct is True:
            correct += 1
            result_status, result_label = "correct", "正确"
        elif answer.is_correct is False:
            wrong += 1
            result_status, result_label = "wrong", "错误"
        else:
            pending += 1
            result_status, result_label = "pending", "待批改"

        if include_items:
            items.append({
                "id": f"question-{question.id}",
                "number": question.sequence,
                "prompt": _parent_clean_question_text(_question_display_content(question, options)),
                "student_answer": "已提交录音" if answer and answer.audio_url else _parent_choice_answer_text(answer.text_answer if answer else "", options),
                "student_audio": answer.audio_url if answer and answer.audio_url else "",
                "correct_answer": _parent_choice_answer_text(question.reference_answer, options)
                if question.reference_answer else "暂无参考答案",
                "teacher_comment": answer.teacher_comment if answer else "",
                "result_status": result_status,
                "result_label": result_label,
            })

    return {
        "kind": "material",
        "summary": {
            "assigned_total": len(questions),
            "attempted_total": answered,
            "correct_total": correct,
            "wrong_total": wrong,
            "pending_total": pending,
            "mastered_total": 0,
        },
        "items": items,
    }


def _parent_dictation_task_report(task, include_items):
    word_query = DictationWord.query.filter_by(book_id=task.dictation_book_id)
    start = max(1, int(task.dictation_word_start or 1))
    word_query = word_query.filter(DictationWord.sequence >= start)
    if task.dictation_word_end:
        word_query = word_query.filter(DictationWord.sequence <= int(task.dictation_word_end))
    words = word_query.order_by(DictationWord.sequence).all()

    record_rows = (
        DictationRecord.query.filter_by(task_id=task.id)
        .order_by(DictationRecord.created_at, DictationRecord.id)
        .all()
    )
    records_by_word = {}
    for row in record_rows:
        records_by_word.setdefault(row.word_id, []).append(row)

    known_word_ids = {word.id for word in words} | set(records_by_word)
    if not words and known_word_ids:
        words = DictationWord.query.filter(DictationWord.id.in_(known_word_ids)).order_by(DictationWord.sequence).all()

    student_id = None
    if record_rows:
        student_id = record_rows[-1].student_id
    else:
        profile = StudentProfile.query.filter_by(full_name=task.student_name, is_deleted=False).first()
        student_id = profile.user_id if profile else None

    mastery_by_word = {}
    if student_id and known_word_ids:
        mastery_rows = StudentWordMastery.query.filter(
            StudentWordMastery.student_id == student_id,
            StudentWordMastery.word_id.in_(known_word_ids),
        ).all()
        mastery_by_word = {row.word_id: row for row in mastery_rows}

    items = []
    attempted = correct = wrong = mastered = 0
    for word in words:
        attempts = records_by_word.get(word.id) or []
        latest = attempts[-1] if attempts else None
        mastery = mastery_by_word.get(word.id)
        if latest:
            attempted += 1
            if latest.is_correct:
                correct += 1
                result_status, result_label = "correct", "正确"
            else:
                wrong += 1
                result_status, result_label = "wrong", "需复习"
        else:
            result_status, result_label = "unanswered", "未测试"

        level = int(mastery.review_level or 0) if mastery else 0
        if level >= StudentWordMastery.LEVEL_GRADUATED:
            mastered += 1
            mastery_label = "已掌握"
        elif level > 0:
            mastery_label = "巩固中"
        else:
            mastery_label = "未掌握"

        if include_items:
            items.append({
                "id": f"word-{word.id}",
                "number": word.sequence,
                "prompt": word.word,
                "translation": word.translation or word.core_meaning_zh or "",
                **dictation_attempt_display(attempts),
                "correct_answer": word.word,
                "result_status": result_status,
                "result_label": result_label,
                "attempt_count": len(attempts),
                "mistake_count": int(mastery.mistake_count or 0) if mastery else sum(1 for row in attempts if not row.is_correct),
                "mastery_label": mastery_label,
                "review_level": level,
                "next_review_at": mastery.next_review_at.isoformat() if mastery and mastery.next_review_at else None,
            })

    return {
        "kind": "dictation",
        "summary": {
            "assigned_total": len(words),
            "attempted_total": attempted,
            "correct_total": correct,
            "wrong_total": wrong,
            "pending_total": 0,
            "mastered_total": mastered,
        },
        "items": items,
    }


def _parent_test_task_report(task, submission, kind, include_items):
    detail = (
        _serialize_listening_test_submission(submission, include_details=True)
        if kind == "listening_test"
        else _serialize_reading_test_submission(submission, include_details=True)
    ) or {}
    rows = detail.get("results") or []
    items = []
    prompt_map = {}
    if include_items:
        if kind == "listening_test":
            payload, _ = _load_cambridge_listening_test(task.listening_exercise_id)
        else:
            payload, _ = _load_student_reading_test(task.reading_test_id)
        prompt_map = _parent_test_question_map(payload or {}, kind)

    for index, row in enumerate(rows):
        numbers = row.get("numbers") or []
        ids = row.get("ids") or []
        question_label = row.get("q") or ",".join(str(item) for item in numbers if item is not None) or str(index + 1)
        lookup_keys = [str(item) for item in ids + numbers if item is not None]
        prompt = next((prompt_map.get(key) for key in lookup_keys if prompt_map.get(key)), "")
        status = row.get("status") or ("correct" if row.get("correct") else "incorrect")
        result_status = "correct" if status == "correct" else "partial" if status == "partial" else "wrong"
        result_label = row.get("status_label") or (
            f"部分正确 {row.get('awarded') or 0}/{row.get('marks') or 1}"
            if status == "partial"
            else "正确" if status == "correct" else "错误"
        )
        if include_items:
            items.append({
                "id": f"test-{index}",
                "number": question_label,
                "prompt": prompt or f"第 {question_label} 题",
                "student_answer": str(row.get("value") or "未作答"),
                "correct_answer": str(row.get("answer") or "暂无参考答案"),
                "result_status": result_status,
                "result_label": result_label,
                "status": status,
                "awarded": row.get("awarded") or 0,
                "marks": row.get("marks") or 1,
            })

    total = int(detail.get("total_count") or len(rows))
    correct = int(detail.get("correct_count") or 0)
    wrong = max(0, total - correct)
    report = {
        "kind": kind,
        "summary": {
            "assigned_total": total,
            "attempted_total": total,
            "correct_total": correct,
            "wrong_total": wrong,
            "pending_total": 0,
            "mastered_total": 0,
        },
        "items": items,
        "ielts_score": detail.get("ielts_score"),
        "attempt_count": detail.get("attempt_count"),
    }
    if include_items:
        history_kind = "listening" if kind == "listening_test" else "reading"
        snapshots = load_attempts_by_task([task.id]).get(task.id, [])
        report["attempt_overview"] = build_detailed_attempt_history(
            submission,
            snapshots,
            kind=history_kind,
        )
    return report


def _parent_generic_task_report(task):
    return {
        "kind": "submission",
        "summary": {
            "assigned_total": 0,
            "attempted_total": 0,
            "correct_total": 0,
            "wrong_total": 0,
            "pending_total": 1 if task.status == "submitted" or task.student_submitted else 0,
            "mastered_total": 0,
        },
        "items": [],
    }


def _parent_task_report(task, include_items=False):
    web_report = web_practice_task_report(
        task, include_items=include_items, clean_text=_parent_clean_question_text,
    )
    if web_report is not None:
        return web_report
    listening_submission = ListeningTestSubmission.query.filter_by(task_id=task.id).first()
    reading_submission = ReadingTestSubmission.query.filter_by(task_id=task.id).first()
    if task.dictation_book_id:
        report = _parent_dictation_task_report(task, include_items)
    elif listening_submission:
        report = _parent_test_task_report(task, listening_submission, "listening_test", include_items)
    elif reading_submission:
        report = _parent_test_task_report(task, reading_submission, "reading_test", include_items)
    elif task.material_id:
        report = _parent_material_task_report(task, include_items)
    else:
        report = _parent_generic_task_report(task)

    summary = report["summary"]
    if report["kind"] == "dictation":
        report["summary_text"] = (
            f"应背 {summary['assigned_total']} 词 · 已测 {summary['attempted_total']} · "
            f"正确 {summary['correct_total']} · 需复习 {summary['wrong_total']}"
        )
    elif summary["assigned_total"]:
        report["summary_text"] = (
            f"共 {summary['assigned_total']} 题 · 已答 {summary['attempted_total']} · "
            f"正确 {summary['correct_total']} · 错误 {summary['wrong_total']}"
        )
    elif summary["pending_total"]:
        report["summary_text"] = "作业已提交，等待老师批改"
    else:
        report["summary_text"] = "本次任务暂无逐题作答记录"
    return report


@mp_bp.route("/parent/tasks/<int:task_id>", methods=["GET"])
@require_api_user(User.ROLE_PARENT)
def get_parent_task_detail(task_id):
    """Return one linked student's question- or word-level practice report."""
    user = request.current_api_user
    task = Task.query.get(task_id)
    if not task:
        return jsonify({"ok": False, "error": "task_not_found"}), 404

    link = ParentStudentLink.query.filter_by(
        parent_id=user.id,
        student_name=task.student_name,
        is_active=True,
    ).first()
    if not link or not practice_access.parent_visible(task.student_name, task):
        return jsonify({"ok": False, "error": "student_not_bound"}), 403

    report = _parent_task_report(task, include_items=True)
    state, state_label = _parent_task_state(task)
    report.update({
        "id": task.id,
        "student_name": task.student_name,
        "date": task.date,
        "category": task.category or "学习任务",
        "title": _task_display_title(task),
        "assignment_note": assignment_note(task),
        "state": state,
        "state_label": state_label,
        "accuracy": report.get("accuracy", task.accuracy),
        "completion_rate": task.completion_rate,
        "student_note": task.student_note or "",
        "teacher_note": task.feedback_text or task.note or "",
        "submitted_at": report.get("submitted_at", task.submitted_at.isoformat() if task.submitted_at else None),
        "evidence": _task_evidence_files(task),
    })
    return jsonify({"ok": True, "detail": report})


@mp_bp.route("/parent/stats", methods=["GET"])
@require_api_user(User.ROLE_PARENT)
def get_parent_stats():
    """获取指定学生的统计数据"""
    from models import Task
    
    user = request.current_api_user
    student_name = request.args.get("student_name")
    
    if not student_name:
        return jsonify({"ok": False, "error": "missing_student_name"}), 400
        
    # 验证绑定关系
    link = ParentStudentLink.query.filter_by(
        parent_id=user.id,
        student_name=student_name,
        is_active=True
    ).first()
    
    if not link or not practice_access.parent_visible(student_name):
        return jsonify({"ok": False, "error": "student_not_bound"}), 403
        
    today = beijing_today()
    
    # 1. 今日任务概览
    today_tasks = Task.query.filter_by(
        student_name=student_name,
        date=today.isoformat()
    ).all()
    
    today_task_items = []
    today_states = []
    for t in today_tasks:
        state, state_label = _parent_task_state(t)
        today_states.append(state)
        today_task_items.append({
            "id": t.id,
            "assignment_note": assignment_note(t),
            "category": t.category or "学习任务",
            "task_name": t.detail or t.category or "学习任务",
            "planned_minutes": t.planned_minutes or 0,
            "actual_seconds": t.actual_seconds or 0,
            "state": state,
            "state_label": state_label,
        })

    # 计数/完成率聚合下沉到纯函数；保留 status_counts 等变量名以兼容下方响应块与既有源码断言
    status_counts = summarize_today_status(today_states)
    total_tasks = status_counts["total"]
    completed_count = status_counts["completed_count"]
    completion_rate = status_counts["rate"]
    
    # 2. 最近动态 (最近完成的5个任务)
    recent_tasks = Task.query.filter(
        Task.student_name == student_name,
        Task.status == "done"
    ).order_by(Task.date.desc(), Task.id.desc()).limit(5).all()
    
    recent_feed = []
    for t in recent_tasks:
        listening_test_submission = (
            ListeningTestSubmission.query.filter_by(task_id=t.id).first()
            if _task_listening_resource_type(t)
            in {LISTENING_RESOURCE_CAMBRIDGE_TEST, LISTENING_RESOURCE_JIJING}
            else None
        )
        task_report = _parent_task_report(t, include_items=False)
        recent_feed.append({
            "id": t.id,
            "assignment_note": assignment_note(t),
            "date": t.date,
            "category": t.category,
            "detail": t.detail,
            "accuracy": task_report.get("accuracy", t.accuracy),
            "completion_rate": t.completion_rate,
            "teacher_note": t.feedback_text or t.note,
            "result_summary": task_report["summary_text"],
            "result_kind": task_report["kind"],
            "listening_test_result": _serialize_listening_test_submission(listening_test_submission),
        })

    # 3. 本周趋势 (过去7天)
    from datetime import timedelta
    weekly_rows = []
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        day_str = day.isoformat()

        day_tasks = Task.query.filter_by(
            student_name=student_name,
            date=day_str
        ).all()

        weekly_rows.append({
            "date": day.strftime("%m-%d"),
            "total": len(day_tasks),
            "completed": sum(1 for t in day_tasks if t.status == "done"),
        })

    weekly_stats = summarize_weekly(weekly_rows)
        
    # 3. 学科分布统计 (最近30天)
    thirty_days_ago = today - timedelta(days=30)
    recent_30day_tasks = Task.query.filter(
        Task.student_name == student_name,
        Task.date >= thirty_days_ago.isoformat()
    ).all()

    subject_stats = summarize_subjects([t.category for t in recent_30day_tasks])
    
    # 4. 检测是否正在学习（有活跃的计时器）
    # 查找最近10分钟内启动的活跃计时会话
    is_studying = False
    try:
        from models import PlanItemSession
        from datetime import datetime
        
        # 获取学生档案
        student_profile = StudentProfile.query.filter_by(
            full_name=student_name,
            is_deleted=False
        ).first()
        
        if student_profile:
            # 查找活跃的计时会话（最近10分钟内启动且未结束）
            # 注意：started_at 由 start_timer 用 datetime.utcnow() 写入，
            # 故阈值也必须用 utcnow()，否则本地时区(UTC+8)会差 8 小时导致永远查不到。
            ten_min_ago = datetime.utcnow() - timedelta(minutes=10)
            active_session = PlanItemSession.query.join(PlanItem).join(StudyPlan).filter(
                StudyPlan.student_id == student_profile.id,
                PlanItemSession.started_at >= ten_min_ago,
                PlanItemSession.ended_at.is_(None)
            ).first()
            
            is_studying = active_session is not None
    except Exception as e:
        # 如果查询失败（比如表不存在），默认不显示
        import logging
        logging.getLogger(__name__).warning(f"Failed to check isStudying: {e}")

    feedback_list = []
    feedback_total = 0
    try:
        feedback_query = ClassFeedback.query.filter_by(student_name=student_name)
        feedback_total = feedback_query.count()
        feedback_items = feedback_query.order_by(ClassFeedback.created_at.desc()).limit(3).all()
        feedback_list = [_serialize_class_feedback(item) for item in feedback_items]
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"Failed to load class feedback: {e}")
    
    return jsonify({
        "ok": True,
        "isStudying": is_studying,
        "today": {
            "total": total_tasks,
            "completed": completed_count,
            "not_started": status_counts["not_started"],
            "in_progress": status_counts["in_progress"],
            "pending_review": status_counts["pending_review"],
            "pending": status_counts["pending_review"],
            "rate": completion_rate
        },
        "today_tasks": today_task_items,
        "recent": recent_feed,
        "weekly": weekly_stats,
        "subjects": subject_stats,
        "feedback": feedback_list,
        "feedback_total": feedback_total
    })


@mp_bp.route("/parent/feedback", methods=["GET"])
@require_api_user(User.ROLE_PARENT)
def get_parent_feedback():
    """获取指定学生的课堂反馈列表"""
    user = request.current_api_user
    student_name = (request.args.get("student_name") or "").strip()
    if not student_name:
        return jsonify({"ok": False, "error": "missing_student_name"}), 400

    link = ParentStudentLink.query.filter_by(
        parent_id=user.id,
        student_name=student_name,
        is_active=True
    ).first()
    if not link:
        return jsonify({"ok": False, "error": "student_not_bound"}), 403

    limit = request.args.get("limit", 30)
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 30
    limit = max(1, min(limit, 100))

    try:
        query = ClassFeedback.query.filter_by(student_name=student_name)
        total = query.count()
        items = query.order_by(ClassFeedback.created_at.desc()).limit(limit).all()
        feedback_list = [_serialize_class_feedback(item) for item in items]
        return jsonify({"ok": True, "total": total, "feedback": feedback_list})
    except Exception as exc:
        msg = str(exc).lower()
        if "no such table" in msg and "class_feedback" in msg:
            return jsonify({"ok": False, "error": "feedback_table_missing"}), 500
        current_app.logger.error("Failed to load parent feedback: %s", exc)
        return jsonify({"ok": False, "error": "load_failed"}), 500


@mp_bp.route("/parent/feedback/detail", methods=["GET"])
@require_api_user(User.ROLE_PARENT)
def get_parent_feedback_detail():
    """获取单条课堂反馈详情"""
    user = request.current_api_user
    feedback_id = request.args.get("feedback_id")
    try:
        feedback_id = int(feedback_id)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "missing_feedback_id"}), 400

    try:
        feedback = ClassFeedback.query.get(feedback_id)
        if not feedback:
            return jsonify({"ok": False, "error": "feedback_not_found"}), 404

        link = ParentStudentLink.query.filter_by(
            parent_id=user.id,
            student_name=feedback.student_name,
            is_active=True
        ).first()
        if not link:
            return jsonify({"ok": False, "error": "student_not_bound"}), 403

        return jsonify({"ok": True, "feedback": _serialize_class_feedback(feedback)})
    except Exception as exc:
        msg = str(exc).lower()
        if "no such table" in msg and "class_feedback" in msg:
            return jsonify({"ok": False, "error": "feedback_table_missing"}), 500
        current_app.logger.error("Failed to load feedback detail: %s", exc)
        return jsonify({"ok": False, "error": "load_failed"}), 500
@mp_bp.route("/debug/fix_db", methods=["GET"])
def debug_fix_db():
    """临时修复数据库结构 - 增强版"""
    from models import db
    from sqlalchemy import text
    
    result = {
        "ok": True,
        "logs": [],
        "columns_before": [],
        "columns_after": []
    }
    
    try:
        # 1. 检查现有列
        try:
            rows = db.session.execute(text("PRAGMA table_info(parent_student_link)")).fetchall()
            result["columns_before"] = [row[1] for row in rows] # row[1] is name
        except Exception as e:
            result["logs"].append(f"Error checking columns: {str(e)}")
            
        # 2. 尝试添加 created_at
        if "created_at" not in result["columns_before"]:
            try:
                db.session.execute(text("ALTER TABLE parent_student_link ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP"))
                db.session.commit()
                result["logs"].append("Added created_at")
            except Exception as e:
                db.session.rollback()
                result["logs"].append(f"Failed to add created_at: {str(e)}")
        else:
            result["logs"].append("created_at already exists")
            
        # 3. 尝试添加 updated_at
        if "updated_at" not in result["columns_before"]:
            try:
                # 使用固定时间字符串作为默认值，避免 SQLite "non-constant default" 错误
                db.session.execute(text("ALTER TABLE parent_student_link ADD COLUMN updated_at DATETIME DEFAULT '2000-01-01 00:00:00'"))
                db.session.commit()
                result["logs"].append("Added updated_at")
            except Exception as e:
                db.session.rollback()
                result["logs"].append(f"Failed to add updated_at: {str(e)}")
        else:
            result["logs"].append("updated_at already exists")

        # 4. 再次检查
        try:
            rows = db.session.execute(text("PRAGMA table_info(parent_student_link)")).fetchall()
            result["columns_after"] = [row[1] for row in rows]
        except Exception as e:
            result["logs"].append(f"Error checking columns after: {str(e)}")
            
        return jsonify(result)
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@mp_bp.route("/bind_scheduler_student", methods=["POST"])
@require_api_user(User.ROLE_STUDENT)
def bind_scheduler_student():
    """绑定排课系统的学生ID到当前学生档案"""
    data = request.get_json() or {}
    scheduler_student_id = data.get("scheduler_student_id")
    student_name = (data.get("student_name") or "").strip()

    if not scheduler_student_id:
        return jsonify({"ok": False, "error": "missing_scheduler_student_id"}), 400

    user = request.current_api_user
    profile = user.student_profile
    if not profile:
        return jsonify({"ok": False, "error": "no_student_profile"}), 404

    if student_name and student_name != profile.full_name:
        return jsonify({"ok": False, "error": "name_mismatch"}), 400

    existing = StudentProfile.query.filter(
        StudentProfile.scheduler_student_id == scheduler_student_id,
        StudentProfile.id != profile.id,
    ).first()
    if existing:
        return jsonify({"ok": False, "error": "scheduler_id_taken"}), 409

    profile.scheduler_student_id = scheduler_student_id
    db.session.commit()
    return jsonify({"ok": True, "scheduler_student_id": scheduler_student_id})


@mp_bp.route("/bind_scheduler_teacher", methods=["POST"])
@require_api_user(User.ROLE_TEACHER)
def bind_scheduler_teacher():
    """绑定排课系统的教师ID到当前教师账号"""
    data = request.get_json() or {}
    scheduler_teacher_id = data.get("scheduler_teacher_id")
    if not scheduler_teacher_id:
        return jsonify({"ok": False, "error": "missing_scheduler_teacher_id"}), 400

    user = request.current_api_user
    existing = User.query.filter(
        User.scheduler_teacher_id == scheduler_teacher_id,
        User.id != user.id,
    ).first()
    if existing:
        return jsonify({"ok": False, "error": "scheduler_id_taken"}), 409

    user.scheduler_teacher_id = scheduler_teacher_id
    db.session.commit()
    return jsonify({"ok": True, "scheduler_teacher_id": scheduler_teacher_id})


def _fetch_tomorrow_schedules():
    base_url = current_app.config.get("SCHEDULER_BASE_URL")
    token = current_app.config.get("SCHEDULER_PUSH_TOKEN")
    if not base_url or not token:
        return None, "scheduler_config_missing"
    try:
        resp = requests.get(
            f"{base_url}/api/schedules/tomorrow",
            headers={"X-Push-Token": token},
            timeout=5,
        )
        if resp.status_code != 200:
            current_app.logger.warning("Scheduler API error: %s %s", resp.status_code, resp.text)
            return None, "scheduler_api_error"
        return resp.json(), None
    except Exception as exc:  # pragma: no cover
        current_app.logger.error("Scheduler API request failed: %s", exc)
        return None, "scheduler_request_failed"


def _fetch_range_schedules_by_dates(start: date, end: date, teacher_id=None):
    """调用排课系统 range 接口，返回指定日期范围内的课表。"""
    return _shared_fetch_range_schedules_by_dates(start, end, teacher_id=teacher_id)


def _fetch_range_schedules(days=7, teacher_id=None):
    """调用排课系统 range 接口，返回指定天数内的课表。"""
    today = beijing_today()
    start = today
    end = today + timedelta(days=days)
    return _fetch_range_schedules_by_dates(start, end, teacher_id=teacher_id)


def _coerce_schedule_list(payload):
    return _shared_coerce_schedule_list(payload)


def _first_schedule_value(item: dict, *keys):
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def _extract_schedule_fields(item: dict):
    """兼容字段提取"""
    schedule_id = _first_schedule_value(item, "schedule_id", "id", "scheduleId")
    student_id = _first_schedule_value(item, "student_id", "scheduler_student_id", "studentId", "studentID")
    teacher_id = _first_schedule_value(item, "teacher_id", "scheduler_teacher_id", "teacherId", "teacherID")
    course_name = _first_schedule_value(item, "course_name", "courseName", "name") or "课程"
    start_time = _first_schedule_value(item, "start_time", "start_at", "startTime", "startAt", "datetime")
    end_time = _first_schedule_value(item, "end_time", "end_at", "endTime", "endAt", "end_datetime")
    teacher_name = _first_schedule_value(item, "teacher_name", "teacherName", "teacher") or "老师待定"
    student_name = (
        _first_schedule_value(
            item,
            "student_name",
            "student",
            "studentName",
            "student_full_name",
            "studentFullName",
        )
    )
    schedule_date = _first_schedule_value(item, "schedule_date", "scheduleDate", "date")

    # 拼成完整时间，避免仅有时分导致订阅模板校验失败
    if schedule_date and start_time and len(str(start_time)) <= 5:
        start_dt = f"{schedule_date} {start_time}"
    else:
        start_dt = start_time
    if schedule_date and end_time and len(str(end_time)) <= 5:
        end_dt = f"{schedule_date} {end_time}"
    else:
        end_dt = end_time

    return schedule_id, student_id, teacher_id, course_name, start_dt, end_dt, teacher_name, student_name


def _infer_subject(course_name: str):
    name = (course_name or "").strip()
    if not name:
        return "其他"
    if "雅思听力" in name:
        return "雅思听力"
    return name


def _parse_time_minutes(value):
    if not value:
        return None
    time_str = str(value)
    if " " in time_str:
        time_str = time_str.split(" ")[1]
    parts = time_str.split(":")
    if not parts or len(parts) < 2:
        return None
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError:
        return None
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        return None
    return hour * 60 + minute


def _build_schedule_uid(schedule_id, teacher_id, student_id, course_name, start_time):
    if schedule_id:
        return f"id:{schedule_id}"
    raw = f"{teacher_id or ''}|{student_id or ''}|{course_name or ''}|{start_time or ''}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]
    return f"hash:{digest}"


def _serialize_class_feedback(feedback: ClassFeedback):
    return {
        "id": feedback.id,
        "schedule_uid": feedback.schedule_uid,
        "schedule_id": feedback.schedule_id,
        "student_name": feedback.student_name,
        "teacher_name": feedback.teacher_name,
        "course_name": feedback.course_name,
        "start_time": feedback.start_time,
        "end_time": feedback.end_time,
        "schedule_date": feedback.schedule_date,
        "feedback_text": feedback.feedback_text,
        "feedback_image": feedback.feedback_image,
        "created_at": feedback.created_at.isoformat() if feedback.created_at else None,
    }


def _collect_student_openids(student_id, student_name):
    openids = []
    profile = None
    if student_id:
        profile = StudentProfile.query.filter_by(scheduler_student_id=student_id).first()
    if not profile and student_name:
        profile = StudentProfile.query.filter_by(full_name=student_name).first()
    if profile:
        if profile.user and profile.user.wechat_openid:
            openids.append(profile.user.wechat_openid)
        links = ParentStudentLink.query.filter_by(student_name=profile.full_name, is_active=True).all()
        for link in links:
            parent = User.query.get(link.parent_id)
            if parent and parent.wechat_openid:
                openids.append(parent.wechat_openid)
    return list(dict.fromkeys(openids))


def _collect_teacher_openid(scheduler_teacher_id):
    if not scheduler_teacher_id:
        return None
    teacher = User.query.filter(
        User.scheduler_teacher_id == scheduler_teacher_id,
        User.is_active.is_(True),
        User.role.in_([User.ROLE_TEACHER, User.ROLE_ADMIN, User.ROLE_ASSISTANT]),
    ).first()
    if teacher and teacher.wechat_openid:
        return teacher.wechat_openid
    return None


def _course_template_id():
    return current_app.config.get("WECHAT_COURSE_TEMPLATE_ID")


def _task_template_id():
    return current_app.config.get("WECHAT_TASK_TEMPLATE_ID")


def _normalize_subscribe_push_error(result):
    if not result:
        return "unknown_error"
    if result.get("ok"):
        return None

    errcode = result.get("errcode")
    if errcode == 43101:
        return "user_refused"
    if errcode == 40037:
        return "invalid_template_id"
    if errcode == 41030:
        return "invalid_page"
    if errcode == 47003:
        return "template_param_error"
    if result.get("error") == "missing_access_token":
        return "missing_access_token"
    return "send_failed"


@mp_bp.route("/send_tomorrow_class_reminders", methods=["POST"])
@require_api_user(User.ROLE_ADMIN, User.ROLE_TEACHER)
def send_tomorrow_class_reminders():
    """向绑定了 scheduler_student_id 的学生/家长推送明日课程提醒"""
    result = send_tomorrow_class_reminders_internal()
    if result.get("ok"):
        return jsonify(result)
    return jsonify(result), 400


def send_tomorrow_class_reminders_internal():
    template_id = _course_template_id()
    if not template_id:
        return {"ok": False, "error": "missing_template_id"}

    schedules, err = _fetch_tomorrow_schedules()
    student_error = err
    schedules_list = [] if err else _coerce_schedule_list(schedules)

    sent = 0
    student_sent = 0
    teacher_sent = 0
    teacher_total = 0
    teacher_errors = []
    dedupe = set()
    for item in schedules_list:
        schedule_id, student_id, teacher_id, course_name, start_time, end_time, teacher_name, student_name = _extract_schedule_fields(item)
        if schedule_id and schedule_id in dedupe:
            continue
        if schedule_id:
            dedupe.add(schedule_id)
        # 学生+家长
        openids = _collect_student_openids(student_id, student_name)
        if openids:
            data = {
                "thing27": {"value": (course_name or "课程")[:20]},
                "time6": {"value": str(start_time)[:32]},
                "time38": {"value": str(end_time or start_time)[:32]},
                "thing15": {"value": (teacher_name or "")[:20]},
            }
            for oid in openids:
                if send_subscribe_message(oid, template_id, data, page="pages/student/home/index"):
                    sent += 1
                    student_sent += 1

    tomorrow = beijing_today() + timedelta(days=1)
    teachers = User.query.filter(
        User.scheduler_teacher_id.isnot(None),
        User.is_active.is_(True),
        User.role.in_([User.ROLE_TEACHER, User.ROLE_ADMIN, User.ROLE_ASSISTANT]),
    ).all()
    for teacher in teachers:
        teacher_openid = teacher.wechat_openid
        teacher_data, teacher_err = _fetch_range_schedules_by_dates(
            tomorrow,
            tomorrow,
            teacher_id=teacher.scheduler_teacher_id,
        )
        if teacher_err:
            teacher_errors.append({"teacher_id": teacher.id, "error": teacher_err})
            continue
        teacher_schedules = _coerce_schedule_list(teacher_data)
        teacher_total += len(teacher_schedules)
        if not teacher_openid:
            if teacher_schedules:
                teacher_errors.append({"teacher_id": teacher.id, "error": "missing_teacher_openid"})
            continue
        teacher_dedupe = set()
        for item in teacher_schedules:
            schedule_id, _student_id, _teacher_id, course_name, start_time, end_time, teacher_name, _student_name = _extract_schedule_fields(item)
            dedupe_key = _build_schedule_uid(
                schedule_id,
                teacher.scheduler_teacher_id,
                _student_id,
                course_name,
                start_time,
            )
            if dedupe_key in teacher_dedupe:
                continue
            teacher_dedupe.add(dedupe_key)
            if teacher_openid:
                data_t = {
                    "thing27": {"value": (course_name or "课程")[:20]},
                    "time6": {"value": str(start_time)[:32]},
                    "time38": {"value": str(end_time or start_time)[:32]},
                    "thing15": {"value": (teacher_name or teacher.display_name or teacher.username or "")[:20]},
                }
                result = send_subscribe_message_result(
                    teacher_openid,
                    template_id,
                    data_t,
                    page="pages/teacher/home/index",
                )
                if result.get("ok"):
                    sent += 1
                    teacher_sent += 1
                else:
                    teacher_errors.append({
                        "teacher_id": teacher.id,
                        "error": _normalize_subscribe_push_error(result),
                    })

    return {
        "ok": True,
        "sent": sent,
        "student_sent": student_sent,
        "teacher_sent": teacher_sent,
        "total": len(schedules_list),
        "teacher_total": teacher_total,
        "student_error": student_error,
        "teacher_errors": teacher_errors[:20],
    }


def check_schedule_changes_internal(days=7):
    """检查课表变化并推送新增/取消提醒。"""
    template_id = _course_template_id()
    if not template_id:
        return {"ok": False, "error": "missing_template_id"}

    teachers = User.query.filter(
        User.scheduler_teacher_id.isnot(None),
        User.is_active.is_(True),
        User.role.in_([User.ROLE_TEACHER, User.ROLE_ADMIN, User.ROLE_ASSISTANT]),
    ).all()

    start_date = beijing_today()
    end_date = start_date + timedelta(days=days)
    added = 0
    removed = 0
    sent = 0

    for teacher in teachers:
        data, err = _fetch_range_schedules_by_dates(start_date, end_date, teacher_id=teacher.scheduler_teacher_id)
        if err:
            continue
        schedules = _coerce_schedule_list(data)

        current_uids = set()
        for item in schedules:
            schedule_id, student_id, teacher_id, course_name, start_time, end_time, teacher_name, student_name = _extract_schedule_fields(item)
            schedule_date = item.get("schedule_date") or item.get("date")
            if not schedule_date and start_time and " " in str(start_time):
                schedule_date = str(start_time).split(" ")[0]

            uid = _build_schedule_uid(schedule_id, teacher.scheduler_teacher_id, student_id, course_name, start_time)
            current_uids.add(uid)
            snapshot = ScheduleSnapshot.query.filter_by(schedule_uid=uid).first()
            if not snapshot:
                snapshot = ScheduleSnapshot(
                    schedule_uid=uid,
                    teacher_id=teacher.id,
                    scheduler_teacher_id=teacher.scheduler_teacher_id,
                )
                db.session.add(snapshot)
                is_new = True
            else:
                is_new = snapshot.status != "active"

            snapshot.schedule_id = str(schedule_id) if schedule_id is not None else None
            snapshot.student_id = student_id
            snapshot.student_name = student_name
            snapshot.course_name = course_name
            snapshot.start_time = start_time
            snapshot.end_time = end_time
            snapshot.schedule_date = schedule_date
            snapshot.status = "active"
            snapshot.last_seen = datetime.now()

            if is_new:
                added += 1
                change_label = "新增"
                openids = _collect_student_openids(student_id, student_name)
                teacher_openid = _collect_teacher_openid(teacher.scheduler_teacher_id)
                if teacher_openid:
                    openids.append(teacher_openid)
                openids = list(dict.fromkeys(openids))
                data_msg = {
                    "thing27": {"value": f"[{change_label}]{(course_name or '课程')}"[:20]},
                    "time6": {"value": str(start_time)[:32]},
                    "time38": {"value": str(end_time or start_time)[:32]},
                    "thing15": {"value": (teacher_name or "")[:20]},
                }
                for oid in openids:
                    if send_subscribe_message(oid, template_id, data_msg, page="pages/teacher/home/index"):
                        sent += 1

        # 检测取消的课程
        existing = ScheduleSnapshot.query.filter(
            ScheduleSnapshot.teacher_id == teacher.id,
            ScheduleSnapshot.status == "active",
            ScheduleSnapshot.schedule_date >= start_date.isoformat(),
            ScheduleSnapshot.schedule_date <= end_date.isoformat(),
        ).all()
        for snapshot in existing:
            if snapshot.schedule_uid not in current_uids:
                snapshot.status = "removed"
                removed += 1
                change_label = "取消"
                openids = _collect_student_openids(snapshot.student_id, snapshot.student_name)
                teacher_openid = _collect_teacher_openid(teacher.scheduler_teacher_id)
                if teacher_openid:
                    openids.append(teacher_openid)
                openids = list(dict.fromkeys(openids))
                data_msg = {
                    "thing27": {"value": f"[{change_label}]{(snapshot.course_name or '课程')}"[:20]},
                    "time6": {"value": str(snapshot.start_time)[:32]},
                    "time38": {"value": str(snapshot.end_time or snapshot.start_time)[:32]},
                    "thing15": {"value": ""[:20]},
                }
                for oid in openids:
                    if send_subscribe_message(oid, template_id, data_msg, page="pages/teacher/home/index"):
                        sent += 1

    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.warning("Schedule snapshot commit failed: %s", exc)

    return {"ok": True, "added": added, "removed": removed, "sent": sent}

@mp_bp.route("/teacher/feedback", methods=["POST"])
@require_api_user(User.ROLE_TEACHER)
def submit_class_feedback():
    """老师提交课程反馈并推送给家长。"""
    data = request.get_json() or {}
    feedback_text = (data.get("feedback_text") or "").strip()
    if not feedback_text:
        return jsonify({"ok": False, "error": "missing_feedback_text"}), 400

    user = request.current_api_user
    schedule_id = data.get("schedule_id")
    schedule_date = data.get("schedule_date")
    course_name = data.get("course_name") or ""
    start_time = data.get("start_time") or ""
    end_time = data.get("end_time") or ""
    teacher_name = data.get("teacher_name") or user.display_name or user.username
    feedback_image = data.get("feedback_image")

    scheduler_student_id = data.get("student_id")
    try:
        scheduler_student_id = int(scheduler_student_id) if scheduler_student_id is not None else None
    except (TypeError, ValueError):
        scheduler_student_id = None

    student_name = (data.get("student_name") or "").strip()
    profile = None
    if scheduler_student_id:
        profile = StudentProfile.query.filter_by(scheduler_student_id=scheduler_student_id).first()
        if profile and not student_name:
            student_name = profile.full_name

    if not schedule_date and start_time and " " in start_time:
        schedule_date = start_time.split(" ")[0]

    schedule_uid = data.get("schedule_uid")
    if not schedule_uid:
        schedule_uid = _build_schedule_uid(
            schedule_id,
            user.scheduler_teacher_id,
            scheduler_student_id,
            course_name,
            start_time,
        )

    feedback = ClassFeedback.query.filter_by(schedule_uid=schedule_uid).first()
    if feedback and feedback.teacher_id != user.id:
        return jsonify({"ok": False, "error": "forbidden"}), 403

    is_new = feedback is None
    if is_new:
        feedback = ClassFeedback(schedule_uid=schedule_uid, teacher_id=user.id)
        db.session.add(feedback)

    feedback.schedule_id = str(schedule_id) if schedule_id is not None else None
    feedback.scheduler_student_id = scheduler_student_id
    feedback.student_name = student_name or None
    feedback.teacher_name = teacher_name
    feedback.course_name = course_name
    feedback.start_time = start_time
    feedback.end_time = end_time
    feedback.schedule_date = schedule_date
    feedback.feedback_text = feedback_text
    feedback.feedback_image = feedback_image

    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        msg = str(exc).lower()
        if "no such table" in msg and "class_feedback" in msg:
            return jsonify({"ok": False, "error": "feedback_table_missing"}), 500
        current_app.logger.error("Failed to save class feedback: %s", exc)
        return jsonify({"ok": False, "error": "save_failed"}), 500

    template_id = current_app.config.get("WECHAT_FEEDBACK_TEMPLATE_ID")
    push_sent = 0
    push_error = None

    openids = []
    target_name = student_name
    if not target_name and profile:
        target_name = profile.full_name

    if target_name:
        links = ParentStudentLink.query.filter_by(student_name=target_name, is_active=True).all()
        for link in links:
            parent = User.query.get(link.parent_id)
            if parent and parent.wechat_openid:
                openids.append(parent.wechat_openid)

    openids = list(dict.fromkeys(openids))

    if not template_id:
        push_error = "missing_template_id"
    elif not openids:
        push_error = "no_parent_openid"
    else:
        time_value = start_time or schedule_date or ""
        payload = {
            "thing2": {"value": (target_name or "学生")[:20]},
            "thing1": {"value": (course_name or "课程")[:20]},
            "phrase4": {"value": feedback_text[:20]},
            "time3": {"value": str(time_value)[:32]},
        }
        page = f"pages/parent/feedback/index?feedback_id={feedback.id}"
        if target_name:
            page = f"{page}&student={quote(target_name)}"
        for oid in openids:
            if send_subscribe_message(oid, template_id, payload, page=page):
                push_sent += 1

    if push_sent > 0:
        feedback.push_success = True
        feedback.pushed_at = datetime.now()
        try:
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            current_app.logger.warning("Failed to update push status: %s", exc)

    return jsonify({
        "ok": True,
        "feedback": _serialize_class_feedback(feedback),
        "push_sent": push_sent,
        "push_error": push_error,
        "created": is_new,
    })


def _practice_listening_catalog() -> list[dict]:
    books: dict[tuple, dict] = {}
    for path in sorted(_static_root("listening_tests").glob("*.json")):
        info = parse_test_id(path.stem)
        if not info:
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        sections = []
        question_count = 0
        for section in payload.get("sections") or []:
            groups = section.get("groups") or []
            count = sum(len(group.get("questions") or []) for group in groups)
            question_count += count
            section_no = int(section.get("section") or len(sections) + 1)
            sections.append({
                "number": section_no,
                "title": f"Part {section_no}",
                "question_name": section.get("question_name") or f"Q{(section_no - 1) * 10 + 1}-{section_no * 10}",
                "question_count": count,
            })
        bucket = books.setdefault(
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
            "section_count": len(sections),
            "question_count": question_count,
            "sections": sections,
        })
    result = []
    for key in sorted(books):
        bucket = books[key]
        bucket["tests"].sort(key=lambda item: item["test"])
        result.append(bucket)
    return result


def _practice_intensive_catalog() -> list[dict]:
    return build_intensive_catalog(_static_root("listening"))


def _practice_listening_jijing_catalog() -> list[dict]:
    return build_listening_jijing_catalog(_static_root("listening_jijing"))


def _practice_reading_jijing_catalog() -> list[dict]:
    return build_reading_jijing_catalog(_static_root("reading_jijing"))


def _practice_reading_catalog() -> list[dict]:
    catalog = _load_static_json("reading_tests", "catalog.json")
    if catalog and isinstance(catalog.get("books"), list):
        books = catalog.get("books") or []
    else:
        books = []
        by_book: dict[int, list[dict]] = {}
        for path in sorted(_static_root("reading_tests").glob("ielts*_test*_reading.json")):
            match = re.match(r"^ielts(?P<book>\d+)_test(?P<test>\d+)_reading\.json$", path.name)
            if not match:
                continue
            book_no = int(match.group("book"))
            test_no = int(match.group("test"))
            payload = _load_static_json("reading_tests", path.name) or {}
            by_book.setdefault(book_no, []).append({
                "id": path.stem,
                "book": book_no,
                "test": test_no,
                "passage_count": len(payload.get("passages") or []),
                "question_count": sum(
                    len(group.get("questions") or [])
                    for passage in payload.get("passages") or []
                    for group in passage.get("groups") or []
                ),
            })
        books = [
            {"book": book_no, "tests": sorted(tests, key=lambda item: item["test"])}
            for book_no, tests in sorted(by_book.items())
        ]

    enriched_books = []
    for book in books:
        tests = []
        for test in book.get("tests") or []:
            payload = _load_static_json("reading_tests", f"{secure_filename(test.get('id') or '')}.json") or {}
            passages = []
            for passage in payload.get("passages") or []:
                passage_no = int(passage.get("passage") or len(passages) + 1)
                question_count = sum(len(group.get("questions") or []) for group in passage.get("groups") or [])
                passages.append({
                    "number": passage_no,
                    "title": f"Passage {passage_no}",
                    "question_name": passage.get("question_name") or "",
                    "question_count": question_count,
                })
            row = dict(test)
            row["title"] = payload.get("title") or f"Cambridge IELTS {test.get('book')} Test {test.get('test')} Reading"
            row["passages"] = passages
            tests.append(row)
        enriched_books.append({"book": book.get("book"), "tests": tests})
    return enriched_books


@mp_bp.route("/practice/catalog", methods=["GET"])
@require_api_user(User.ROLE_TEACHER)
def get_practice_catalog():
    """给小程序布置作业页提供雅思刷题与精听目录。"""
    return jsonify({
        "ok": True,
        "capabilities": {
            "listening_training_modes": True,
        },
        "listening_training_modes": [dict(option) for option in TRAINING_MODE_OPTIONS],
        "cambridge_listening": _practice_listening_catalog(),
        "listening_intensive": _practice_intensive_catalog(),
        "listening_jijing": _practice_listening_jijing_catalog(),
        "cambridge_reading": _practice_reading_catalog(),
        "reading_jijing": _practice_reading_jijing_catalog(),
    })


def _teacher_practice_question_map(task: Task, kind: str) -> dict[str, dict]:
    if kind == "listening":
        if _task_listening_resource_type(task) == LISTENING_RESOURCE_JIJING:
            payload, _ = load_listening_jijing_part(
                _static_root("listening_jijing"),
                task.listening_exercise_id or "",
            )
            roots = [payload] if payload else []
        else:
            payload, _ = _load_cambridge_listening_test(task.listening_exercise_id or "")
            roots = (payload or {}).get("sections") or []
    else:
        payload, _ = _load_student_reading_test(task.reading_test_id or "")
        roots = (payload or {}).get("passages") or []

    question_map = {}
    for root in roots:
        for group in root.get("groups") or []:
            group_title = group.get("question_title") or group.get("title") or ""
            for question in group.get("questions") or []:
                context = {
                    "title": _miniprogram_safe_question_title(
                        question.get("title") or group_title
                    ),
                    "analysis": _miniprogram_safe_rich_text(question.get("analysis") or ""),
                }
                for key in (question.get("id"), question.get("number")):
                    if key not in (None, ""):
                        question_map[str(key)] = context
    return question_map


def _teacher_wrong_answer_details(task: Task, kind: str, submission) -> list[dict]:
    try:
        results = json.loads(submission.results_json or "[]")
    except Exception:
        results = []
    question_map = _teacher_practice_question_map(task, kind)
    details = []
    for row in results:
        if row.get("status") == "correct" or (
            "status" not in row and row.get("correct") is True
        ):
            continue
        ids = [str(value) for value in (row.get("ids") or []) if value not in (None, "")]
        numbers = [value for value in (row.get("numbers") or []) if value not in (None, "")]
        contexts = [question_map[key] for key in ids if key in question_map]
        title = next((item.get("title") for item in contexts if item.get("title")), "")
        analysis = next((item.get("analysis") for item in contexts if item.get("analysis")), "")
        details.append({
            "question_label": "、".join(f"Q{number}" for number in numbers) or f"Q{row.get('q') or ''}",
            "question_title": title,
            "student_answer": row.get("value") if row.get("value") not in (None, "") else "未作答",
            "correct_answer": row.get("answer") or "",
            "analysis": analysis,
            "awarded": row.get("awarded") or 0,
            "marks": row.get("marks") or 1,
            "status": row.get("status") or ("correct" if row.get("correct") else "incorrect"),
            "status_label": row.get("status_label")
            or (
                f"部分正确 {row.get('awarded') or 0}/{row.get('marks') or 1}"
                if (row.get("awarded") or 0) > 0
                else "选择错误"
            ),
        })
    return details


def _serialize_teacher_practice_result(
    kind: str,
    submission,
    *,
    task: Task | None = None,
    include_details: bool = False,
) -> dict | None:
    if not submission:
        return None
    try:
        wrong_numbers = json.loads(submission.wrong_numbers_json or "[]")
    except Exception:
        wrong_numbers = []
    result = {
        "kind": kind,
        "kind_label": "听力" if kind == "listening" else "阅读",
        "correct_count": submission.correct_count,
        "total_count": submission.total_count,
        "accuracy": submission.accuracy,
        "ielts_score": submission.ielts_score,
        "wrong_numbers": wrong_numbers,
        "wrong_count": max(
            0,
            int(submission.total_count or 0) - int(submission.correct_count or 0),
        ),
        "attempt_count": int(
            getattr(
                submission,
                "attempt_count",
                getattr(submission, "attempt_number", 1),
            )
            or 1
        ),
        "submitted_at": submission.submitted_at.isoformat() if submission.submitted_at else None,
    }
    if include_details and task:
        result["wrong_details"] = _teacher_wrong_answer_details(task, kind, submission)
    return result


def _teacher_practice_result_with_attempts(
    task: Task,
    kind: str,
    submission,
    snapshots: list,
    *,
    include_details: bool = False,
) -> tuple[dict, dict]:
    """Keep the legacy latest result while exposing honest attempt history."""
    current_result = _serialize_teacher_practice_result(
        kind,
        submission,
        task=task,
        include_details=include_details,
    )
    overview = build_attempt_overview(submission, snapshots, kind=kind)
    current_result["attempt_overview"] = overview
    if not include_details:
        return current_result, overview

    detailed_attempts = []
    current_number = int(overview["attempt_count"] or 1)
    for attempt_number, row in retained_attempt_records(
        submission,
        snapshots,
        kind=kind,
    ):
        detail = _serialize_teacher_practice_result(
            kind,
            row,
            task=task,
            include_details=True,
        )
        detail.update({
            "attempt_number": attempt_number,
            "is_first": attempt_number == 1,
            "is_latest": attempt_number == current_number,
        })
        detailed_attempts.append(detail)
    detail_overview = dict(overview)
    detail_overview["attempts"] = detailed_attempts
    return current_result, detail_overview


def _serialize_teacher_homework_task(task: Task, practice_result: dict | None = None) -> dict:
    listening_section_number = _task_listening_section_number(task)
    listening_training = training_mode_option(task_training_mode(task))
    source_type = "custom"
    source_summary = task.detail or ""
    if task.listening_exercise_id:
        listening_resource_type = _task_listening_resource_type(task)
        if listening_resource_type == LISTENING_RESOURCE_CAMBRIDGE_TEST:
            source_type = "cambridge_listening"
            suffix = f"Section {listening_section_number}" if listening_section_number else "整套 Test"
            source_summary = f"{task.detail or task.listening_exercise_id} · {suffix}"
        elif listening_resource_type == LISTENING_RESOURCE_JIJING:
            source_type = "listening_jijing"
            source_summary = task.detail or task.listening_exercise_id
        else:
            source_type = "listening_intensive"
            source_summary = task.detail or task.listening_exercise_id
    elif task.reading_test_id:
        source_type = (
            "reading_jijing"
            if task.reading_test_id.startswith("reading_jijing_")
            else "cambridge_reading"
        )
        suffix = f"Passage {task.reading_passage_number}" if task.reading_passage_number else "整套 Test"
        source_summary = f"{task.detail or task.reading_test_id} · {suffix}"

    status_label = {
        "pending": "待完成",
        "progress": "进行中",
        "submitted": "待批改",
        "done": "已完成",
    }.get(task.status or "", task.status or "待完成")

    return {
        "id": task.id,
        "date": task.date,
        "assignment_note": assignment_note(task),
        "student_name": task.student_name,
        "category": task.category,
        "detail": task.detail,
        "planned_minutes": task.planned_minutes,
        "actual_seconds": task.actual_seconds or 0,
        "note": task.note,
        "status": task.status,
        "status_label": status_label,
        "student_submitted": bool(task.student_submitted),
        "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
        "accuracy": task.accuracy,
        "completion_rate": task.completion_rate,
        "practice_result": practice_result,
        "source_type": source_type,
        "source_summary": source_summary,
        "listening_resource_type": _task_listening_resource_type(task) if task.listening_exercise_id else None,
        "listening_exercise_id": task.listening_exercise_id,
        "listening_training_mode": task_training_mode(task),
        "listening_training_mode_label": listening_training["label"],
        "listening_section_number": listening_section_number,
        "listening_url": _task_listening_url(task),
        "reading_test_id": task.reading_test_id,
        "reading_passage_number": task.reading_passage_number,
        "reading_url": _task_reading_url(task),
        "can_edit": source_type in {
            "custom",
            "cambridge_listening",
            "listening_intensive",
            "listening_jijing",
            "cambridge_reading",
            "reading_jijing",
        },
        "can_delete": True,
    }


def _serialize_teacher_grading_task(task: Task) -> dict:
    evidence = _task_evidence_files(task)
    return {
        "id": task.id,
        "date": task.date,
        "student_name": task.student_name,
        "category": task.category,
        "detail": task.detail,
        "student_note": task.student_note,
        "submitted_at": task.submitted_at.isoformat() if task.submitted_at else None,
        "actual_seconds": task.actual_seconds or 0,
        "accuracy": task.accuracy,
        "completion_rate": task.completion_rate,
        "feedback_text": task.feedback_text or "",
        "audio_files": evidence["audio"],
        "image_files": evidence["image"],
        "document_files": evidence["doc"],
        "other_files": evidence["other"],
        "status": task.status,
    }


def _teacher_homework_error(error: str, status: int = 400):
    return jsonify({"ok": False, "error": error}), status


def _parse_teacher_homework_date(value, default_value: str | None = None) -> tuple[str | None, str | None]:
    task_date = (value or default_value or beijing_today().isoformat()).strip()
    try:
        datetime.strptime(task_date, "%Y-%m-%d")
    except ValueError:
        return None, "invalid_date"
    return task_date, None


def _parse_teacher_homework_planned_minutes(value) -> int:
    try:
        planned_minutes = int(value or 0)
    except (TypeError, ValueError):
        planned_minutes = 0
    return max(0, min(planned_minutes, 600))


def _cambridge_listening_access_token(task: Task | None, test_id: str, section_number: int | None) -> str:
    if (
        task
        and task.listening_exercise_id == test_id
        and _task_listening_resource_type(task) == LISTENING_RESOURCE_CAMBRIDGE_TEST
        and _task_listening_section_number(task) == section_number
        and task.listening_access_token
    ):
        return task.listening_access_token
    return secrets.token_urlsafe(16)


def _cambridge_reading_access_token(task: Task | None, test_id: str, passage_number: int | None) -> str:
    if (
        task
        and task.reading_test_id == test_id
        and (task.reading_passage_number or None) == passage_number
        and task.reading_access_token
    ):
        return task.reading_access_token
    return secrets.token_urlsafe(16)


def _intensive_listening_access_token(task: Task | None, exercise_id: str) -> str:
    if (
        task
        and task.listening_exercise_id == exercise_id
        and _task_listening_resource_type(task) == LISTENING_RESOURCE_INTENSIVE
        and task.listening_access_token
    ):
        return task.listening_access_token
    return secrets.token_urlsafe(16)


def _jijing_listening_access_token(task: Task | None, exercise_id: str) -> str:
    if (
        task
        and task.listening_exercise_id == exercise_id
        and _task_listening_resource_type(task) == LISTENING_RESOURCE_JIJING
        and task.listening_access_token
    ):
        return task.listening_access_token
    return secrets.token_urlsafe(16)


def _build_teacher_homework_values(
    data: dict,
    *,
    existing_task: Task | None = None,
    default_date: str | None = None,
    include_source: bool = True,
) -> tuple[dict | None, str | None, int]:
    task_date, date_error = _parse_teacher_homework_date(data.get("date"), default_date)
    if date_error:
        return None, date_error, 400

    detail = (data.get("detail") or "").strip()
    category = (data.get("category") or data.get("course_name") or "课后作业").strip()[:32]
    note = (data.get("note") or "").strip()
    planned_minutes = _parse_teacher_homework_planned_minutes(data.get("planned_minutes"))

    values = {
        "date": task_date,
        "category": category,
        "detail": detail[:200],
        "note": note[:200] if note else None,
        "planned_minutes": planned_minutes,
    }

    if not include_source:
        if not values["detail"]:
            return None, "missing_detail", 400
        return values, None, 200

    source_type = (data.get("source_type") or "custom").strip()
    if source_type not in {
        "custom",
        "cambridge_listening",
        "listening_intensive",
        "listening_jijing",
        "cambridge_reading",
        "reading_jijing",
    }:
        return None, "invalid_source_type", 400

    listening_resource_type = None
    listening_exercise_id = None
    listening_access_token = None
    listening_training_mode = None
    reading_test_id = None
    reading_passage_number = None
    reading_access_token = None
    task_metadata = {}

    if source_type == "cambridge_listening":
        payload, safe_id = _load_cambridge_listening_test(data.get("practice_test_id") or "")
        if not payload:
            return None, "practice_not_found", 404
        scope = (data.get("practice_scope") or "test").strip()
        raw_section = data.get("practice_section_number")
        try:
            section_number = int(raw_section) if raw_section not in (None, "") else None
        except (TypeError, ValueError):
            section_number = None
        sections = payload.get("sections") or []
        if scope == "section":
            if not section_number or section_number < 1 or section_number > len(sections):
                return None, "invalid_practice_scope", 400
            task_metadata["listening_section_number"] = section_number
        else:
            scope = "test"
            section_number = None
        listening_resource_type = LISTENING_RESOURCE_CAMBRIDGE_TEST
        listening_exercise_id = safe_id
        listening_access_token = _cambridge_listening_access_token(existing_task, safe_id, section_number)
        default_detail = payload.get("title") or safe_id
        if section_number:
            default_detail = f"{default_detail} Section {section_number}"
        detail = detail or default_detail
        category = (data.get("category") or "雅思-听力").strip()[:32]
        if not planned_minutes:
            planned_minutes = 30 if section_number else 40
    elif source_type == "listening_intensive":
        exercise_id = (
            data.get("practice_exercise_id")
            or data.get("practice_test_id")
            or ""
        )
        payload, info, safe_id = _load_intensive_listening_exercise(exercise_id)
        if not payload or not info or not safe_id:
            return None, "practice_not_found", 404
        listening_resource_type = LISTENING_RESOURCE_INTENSIVE
        listening_exercise_id = safe_id
        listening_access_token = _intensive_listening_access_token(
            existing_task,
            safe_id,
        )
        raw_training_mode = data.get("listening_training_mode")
        if raw_training_mode in (None, ""):
            listening_training_mode = task_training_mode(existing_task)
        else:
            listening_training_mode = normalize_training_mode(raw_training_mode)
            if not listening_training_mode:
                return None, "invalid_listening_training_mode", 400
        default_detail = payload.get("title") or info["title"]
        detail = detail or default_detail
        category = (data.get("category") or "雅思-听力-精听").strip()[:32]
        if not planned_minutes:
            planned_minutes = 20
    elif source_type == "listening_jijing":
        payload, safe_id = load_listening_jijing_part(
            _static_root("listening_jijing"),
            data.get("practice_exercise_id") or data.get("practice_test_id") or "",
        )
        if not payload:
            return None, "practice_not_found", 404
        listening_resource_type = LISTENING_RESOURCE_JIJING
        listening_exercise_id = safe_id
        listening_access_token = _jijing_listening_access_token(
            existing_task,
            safe_id,
        )
        default_detail = " ".join(
            value
            for value in (
                payload.get("source_label") or payload.get("collection_title") or "虾滑听力",
                payload.get("test_name"),
                payload.get("part_title"),
            )
            if value
        )
        detail = detail or default_detail or safe_id
        category = (data.get("category") or "雅思-听力-虾滑").strip()[:32]
        if not planned_minutes:
            planned_minutes = 15
    elif source_type in {"cambridge_reading", "reading_jijing"}:
        if source_type == "reading_jijing":
            payload, safe_id = load_reading_jijing_test(
                _static_root("reading_jijing"),
                data.get("practice_test_id") or "",
            )
        else:
            payload, safe_id = _load_cambridge_reading_test(
                data.get("practice_test_id") or ""
            )
        if not payload:
            return None, "practice_not_found", 404
        scope = (data.get("practice_scope") or "test").strip()
        raw_passage = data.get("practice_passage_number")
        try:
            passage_number = int(raw_passage) if raw_passage not in (None, "") else None
        except (TypeError, ValueError):
            passage_number = None
        passages = payload.get("passages") or []
        if scope == "passage":
            if not passage_number or passage_number < 1 or passage_number > len(passages):
                return None, "invalid_practice_scope", 400
            reading_passage_number = passage_number
        else:
            scope = "test"
            reading_passage_number = None
        reading_test_id = safe_id
        reading_access_token = _cambridge_reading_access_token(existing_task, safe_id, reading_passage_number)
        default_detail = payload.get("title") or safe_id
        if reading_passage_number:
            default_detail = f"{default_detail} Passage {reading_passage_number}"
        detail = detail or default_detail
        default_category = (
            "雅思-阅读-ZYZ" if source_type == "reading_jijing" else "雅思-阅读"
        )
        category = (data.get("category") or default_category).strip()[:32]
        if not planned_minutes:
            planned_minutes = 20 if reading_passage_number else 60
    elif not detail:
        return None, "missing_detail", 400

    clear_practice_metadata = (
        not existing_task
        or source_type != "custom"
        or bool(
            existing_task.listening_exercise_id
            or existing_task.reading_test_id
        )
    )
    values.update({
        "category": category,
        "detail": detail[:200],
        "planned_minutes": planned_minutes,
        "listening_resource_type": listening_resource_type,
        "listening_exercise_id": listening_exercise_id,
        "listening_access_token": listening_access_token,
        "listening_training_mode": listening_training_mode,
        "reading_test_id": reading_test_id,
        "reading_passage_number": reading_passage_number,
        "reading_access_token": reading_access_token,
        "question_ids": (
            json.dumps(task_metadata, ensure_ascii=False)
            if task_metadata
            else None
            if clear_practice_metadata
            else existing_task.question_ids
        ),
    })
    return values, None, 200


def _teacher_homework_list(tasks):
    if not tasks:
        return []
    by_id = {task.id: task for task in tasks}
    attempts = load_attempts_by_task(list(by_id))
    results = {}
    for kind, model in (("listening", ListeningTestSubmission), ("reading", ReadingTestSubmission)):
        for row in model.query.filter(model.task_id.in_(list(by_id))).all():
            results[row.task_id], _overview = _teacher_practice_result_with_attempts(
                by_id[row.task_id], kind, row, attempts.get(row.task_id, [])
            )
    labels = makeup_status_labels(tasks)
    rows = [_serialize_teacher_homework_task(task, results.get(task.id)) for task in tasks]
    for row in rows:
        if row["id"] in labels:
            row["status_label"] = labels[row["id"]]
    return rows


@mp_bp.route("/teacher/homework", methods=["GET"])
@require_api_user(User.ROLE_TEACHER)
def list_teacher_homework():
    """老师查看当前学生已经布置的作业。"""
    user = request.current_api_user

    task_date = (request.args.get("date") or beijing_today().isoformat()).strip()
    scope = (request.args.get("scope") or "date").strip()
    if scope not in {"date", "recent"}:
        return jsonify({"ok": False, "error": "invalid_scope"}), 400
    try:
        datetime.strptime(task_date, "%Y-%m-%d")
    except ValueError:
        return jsonify({"ok": False, "error": "invalid_date"}), 400

    raw_teacher_id = request.args.get("teacher_id")
    try:
        schedule_teacher_id = int(raw_teacher_id) if raw_teacher_id not in (None, "") else None
    except (TypeError, ValueError):
        schedule_teacher_id = None
    if user.scheduler_teacher_id and schedule_teacher_id and schedule_teacher_id != user.scheduler_teacher_id:
        return jsonify({"ok": False, "error": "forbidden_schedule"}), 403

    raw_student_id = request.args.get("student_id")
    try:
        scheduler_student_id = int(raw_student_id) if raw_student_id not in (None, "") else None
    except (TypeError, ValueError):
        scheduler_student_id = None

    student_name = (request.args.get("student_name") or "").strip()
    profile = None
    if scheduler_student_id:
        profile = StudentProfile.query.filter_by(
            scheduler_student_id=scheduler_student_id,
            is_deleted=False,
        ).first()
    if not profile and student_name:
        profile = practice_access.unique_profile(student_name)
    if not profile:
        return jsonify({"ok": False, "error": "student_not_found"}), 404

    task_filters = [
        practice_access.owner_filter(profile),
        Task.created_by == user.id,
    ]
    if scope == "date":
        task_filters.append(Task.date == task_date)

    tasks = (
        Task.query.filter(*task_filters)
        .order_by(Task.date.desc(), Task.id.desc())
        .limit(100)
        .all()
    )

    return jsonify({
        "ok": True,
        "date": task_date,
        "scope": scope,
        "student_name": profile.full_name,
        "tasks": _teacher_homework_list(tasks),
    })


@mp_bp.route("/teacher/homework/<int:task_id>/result", methods=["GET"])
@require_api_user(User.ROLE_TEACHER)
def get_teacher_homework_result(task_id):
    """老师按需查看自己布置的听力/阅读作业逐题判分明细。"""
    user = request.current_api_user
    task = Task.query.get_or_404(task_id)
    if task.created_by != user.id:
        return _teacher_homework_error("forbidden_task", 403)

    submission = ListeningTestSubmission.query.filter_by(task_id=task.id).first()
    kind = "listening"
    if not submission:
        submission = ReadingTestSubmission.query.filter_by(task_id=task.id).first()
        kind = "reading"
    if not submission:
        return _teacher_homework_error("result_not_found", 404)

    attempts_by_task = load_attempts_by_task([task.id])
    practice_result, attempt_history = _teacher_practice_result_with_attempts(
        task,
        kind,
        submission,
        attempts_by_task.get(task.id, []),
        include_details=True,
    )

    return jsonify({
        "ok": True,
        "task_id": task.id,
        "student_name": task.student_name,
        "task_title": _task_display_title(task),
        "practice_result": practice_result,
        "attempt_history": attempt_history,
    })


def _create_teacher_homework(data: dict, *, force_quick: bool = False):
    """Create homework, optionally requiring the signed shortcut context."""
    data = dict(data or {})
    if force_quick:
        data["quick_practice"] = 1
    user = request.current_api_user

    quick_context, quick_error, quick_status = validate_quick_practice_request(user, data)
    if quick_error:
        return _teacher_homework_error(quick_error, quick_status)
    if legacy_homework_is_group(data, quick_context):
        return _teacher_homework_error("group_assignment_required", 409)

    raw_teacher_id = data.get("teacher_id")
    if quick_context:
        raw_teacher_id = quick_context["schedule"].get("teacher_id")
    try:
        schedule_teacher_id = int(raw_teacher_id) if raw_teacher_id not in (None, "") else None
    except (TypeError, ValueError):
        schedule_teacher_id = None
    if user.scheduler_teacher_id and schedule_teacher_id and schedule_teacher_id != user.scheduler_teacher_id:
        return _teacher_homework_error("forbidden_schedule", 403)

    raw_student_id = (
        quick_context["scheduler_student_id"]
        if quick_context
        else data.get("student_id")
    )
    try:
        scheduler_student_id = int(raw_student_id) if raw_student_id not in (None, "") else None
    except (TypeError, ValueError):
        scheduler_student_id = None

    student_name = (
        quick_context.get("student_name")
        if quick_context
        else (data.get("student_name") or "").strip()
    )
    profile = None
    if scheduler_student_id:
        profile = StudentProfile.query.filter_by(
            scheduler_student_id=scheduler_student_id,
            is_deleted=False,
        ).first()
    if not profile and student_name:
        profile = practice_access.unique_profile(student_name)
    if not profile:
        return _teacher_homework_error("student_not_found", 404)

    values, error, status = _build_teacher_homework_values(data)
    if error:
        return _teacher_homework_error(error, status)

    task = Task(
        date=values["date"],
        practice_student_id=profile.id,
        student_name=profile.full_name,
        category=values["category"],
        detail=values["detail"],
        status="pending",
        note=values["note"],
        created_by=user.id,
        planned_minutes=values["planned_minutes"],
        listening_resource_type=values["listening_resource_type"],
        listening_exercise_id=values["listening_exercise_id"],
        listening_access_token=values["listening_access_token"],
        listening_training_mode=values["listening_training_mode"],
        reading_test_id=values["reading_test_id"],
        reading_passage_number=values["reading_passage_number"],
        reading_access_token=values["reading_access_token"],
        question_ids=values["question_ids"],
    )
    record_assignment(task)
    db.session.add(task)
    db.session.commit()

    push_sent = 0
    push_error = None
    template_id = _task_template_id()
    target_openid = profile.user.wechat_openid if profile.user and profile.user.wechat_openid else None

    if not template_id:
        push_error = "missing_template_id"
    elif not target_openid:
        push_error = "no_student_openid"
    else:
        task_cutoff = task_date_cutoff_local(task)
        payload = {
            "thing1": {"value": values["detail"][:20]},
            "time2": {"value": f"{values['date']} 08:00"},
            "time3": {
                "value": (
                    task_cutoff.strftime("%Y-%m-%d %H:%M")
                    if task_cutoff
                    else f"{values['date']} 23:59"
                )
            },
            "thing4": {"value": (values["category"] or "学习任务")[:20]},
        }
        push_result = send_subscribe_message_result(
            target_openid,
            template_id,
            payload,
            page="pages/student/home/index",
        )
        if push_result.get("ok"):
            push_sent = 1
        else:
            push_error = _normalize_subscribe_push_error(push_result)

    return jsonify({
        "ok": True,
        "task": _serialize_teacher_homework_task(task),
        "push_sent": push_sent,
        "push_error": push_error,
    })


@mp_bp.route("/teacher/homework", methods=["POST"])
@require_api_user(User.ROLE_TEACHER)
def create_teacher_homework():
    """老师在小程序内为单个学生布置作业并触发任务提醒。"""
    return _create_teacher_homework(request.get_json(silent=True) or {})


@mp_bp.route("/teacher/homework/quick-practice", methods=["POST"])
@require_api_user(User.ROLE_TEACHER)
def create_teacher_quick_practice_homework():
    """快捷刷题专用创建入口，永远要求服务端学科上下文。"""
    return _create_teacher_homework(
        request.get_json(silent=True) or {},
        force_quick=True,
    )


def _update_teacher_homework(task_id: int, data: dict, *, force_quick: bool = False):
    """Update homework, optionally requiring the signed shortcut context."""
    data = dict(data or {})
    if force_quick:
        data["quick_practice"] = 1
    user = request.current_api_user
    task = Task.query.get_or_404(task_id)
    if task.created_by != user.id:
        return _teacher_homework_error("forbidden_task", 403)
    from services.reading_study_task_views import manual_change_guard

    if blocked := manual_change_guard(task):
        return blocked

    quick_context, quick_error, quick_status = validate_quick_practice_request(user, data)
    if quick_error:
        return _teacher_homework_error(quick_error, quick_status)
    if quick_context and task.student_name != quick_context["student_name"]:
        return _teacher_homework_error("forbidden_subject", 403)

    include_source = "source_type" in data
    values, error, status = _build_teacher_homework_values(
        data,
        existing_task=task,
        default_date=task.date,
        include_source=include_source,
    )
    if error:
        return _teacher_homework_error(error, status)

    next_training_mode = values.get(
        "listening_training_mode",
        task_training_mode(task),
    )
    if (
        next_training_mode != task_training_mode(task)
        and ListeningSegmentResult.query.filter_by(task_id=task.id).first()
    ):
        return _teacher_homework_error("listening_progress_exists", 409)

    for field, value in values.items():
        setattr(task, field, value)
    db.session.commit()

    return jsonify({
        "ok": True,
        "task": _serialize_teacher_homework_task(task),
    })


@mp_bp.route("/teacher/homework/<int:task_id>", methods=["PATCH"])
@require_api_user(User.ROLE_TEACHER)
def update_teacher_homework(task_id):
    """老师在小程序内修正自己刚布置的作业。"""
    return _update_teacher_homework(
        task_id,
        request.get_json(silent=True) or {},
    )


@mp_bp.route("/teacher/homework/quick-practice/<int:task_id>", methods=["PATCH"])
@require_api_user(User.ROLE_TEACHER)
def update_teacher_quick_practice_homework(task_id):
    """快捷刷题专用修改入口，永远要求服务端学科上下文。"""
    return _update_teacher_homework(
        task_id,
        request.get_json(silent=True) or {},
        force_quick=True,
    )


@mp_bp.route("/teacher/homework/<int:task_id>", methods=["DELETE"])
@require_api_user(User.ROLE_TEACHER)
def delete_teacher_homework(task_id):
    """老师在小程序内删除自己布置错的作业。"""
    user = request.current_api_user
    try:
        delete_unstarted_task(
            task_id,
            actor_id=user.id,
            is_allowed=lambda task: task.created_by == user.id,
            permission_error="forbidden_task",
        )
    except TaskDeletionError as error:
        return _teacher_homework_error(error.code, error.status)
    return jsonify({"ok": True})


@mp_bp.route("/teacher/grading", methods=["GET"])
@require_api_user(User.ROLE_TEACHER)
def list_teacher_grading():
    """Return submitted assignments created by the current teacher."""
    user = request.current_api_user
    tasks = (
        Task.query.filter(
            Task.created_by == user.id,
            Task.student_submitted.is_(True),
            Task.status.in_(("submitted", "progress", "pending")),
        )
        .order_by(Task.submitted_at.desc(), Task.id.desc())
        .limit(100)
        .all()
    )
    return jsonify({
        "ok": True,
        "pending_count": len(tasks),
        "tasks": [_serialize_teacher_grading_task(task) for task in tasks],
    })


def _teacher_grading_percentage(value, field_name):
    if value in (None, ""):
        return None, None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None, f"invalid_{field_name}"
    if parsed < 0 or parsed > 100:
        return None, f"invalid_{field_name}"
    return round(parsed, 1), None


@mp_bp.route("/teacher/grading/<int:task_id>", methods=["POST"])
@require_api_user(User.ROLE_TEACHER)
def submit_teacher_grading(task_id):
    """Save teacher feedback and mark a submitted assignment as reviewed."""
    user = request.current_api_user
    task = Task.query.get_or_404(task_id)
    if task.created_by != user.id and user.role != User.ROLE_ADMIN:
        return jsonify({"ok": False, "error": "forbidden_task"}), 403
    from services.reading_study_task_views import manual_change_guard

    if blocked := manual_change_guard(task):
        return blocked
    if not task.student_submitted:
        return jsonify({"ok": False, "error": "task_not_submitted"}), 409

    data = request.get_json(silent=True) or {}
    accuracy, error = _teacher_grading_percentage(data.get("accuracy"), "accuracy")
    if error:
        return jsonify({"ok": False, "error": error}), 400
    completion_rate, error = _teacher_grading_percentage(
        data.get("completion_rate"),
        "completion_rate",
    )
    if error:
        return jsonify({"ok": False, "error": error}), 400

    feedback_text = (data.get("feedback_text") or "").strip()
    if accuracy is not None:
        task.accuracy = accuracy
    task.completion_rate = completion_rate if completion_rate is not None else 100.0
    task.feedback_text = feedback_text or None
    task.status = "done"

    item = getattr(task, "plan_item", None)
    if item:
        item.student_status = PlanItem.STUDENT_SUBMITTED
        item.review_status = PlanItem.REVIEW_APPROVED
        item.review_comment = feedback_text[:255] if feedback_text else None
        item.review_by = user.id
        item.review_at = datetime.utcnow()
        item.locked = True

    db.session.commit()
    return jsonify({
        "ok": True,
        "task": _serialize_teacher_grading_task(task),
    })


def _normalize_teacher_schedules(schedules, fallback_teacher_id=None):
    """把排课系统返回的课表统一成前端结构，并附上课堂记录。"""
    schedules = schedules or []
    normalized = []
    student_name_map = None
    for item in schedules:
        sid, student_id, teacher_id, course_name, start_dt, end_dt, teacher_name, student_name = _extract_schedule_fields(item)
        if not student_name and student_id:
            if student_name_map is None:
                student_ids = set()
                for sched_item in schedules:
                    _, sched_student_id, _, _, _, _, _, _ = _extract_schedule_fields(sched_item)
                    if sched_student_id:
                        student_ids.add(sched_student_id)
                if student_ids:
                    profiles = StudentProfile.query.filter(
                        StudentProfile.scheduler_student_id.in_(student_ids)
                    ).all()
                    student_name_map = {
                        profile.scheduler_student_id: profile.full_name
                        for profile in profiles
                        if profile.scheduler_student_id
                    }
                else:
                    student_name_map = {}
            student_name = student_name_map.get(student_id)
        schedule_uid = _build_schedule_uid(sid, teacher_id or fallback_teacher_id, student_id, course_name, start_dt)
        normalized.append({
            "schedule_id": sid,
            "schedule_uid": schedule_uid,
            "student_id": student_id,
            "teacher_id": teacher_id,
            "course_name": course_name,
            "start_time": start_dt,
            "end_time": end_dt,
            "teacher_name": teacher_name,
            "student_name": student_name,
            "schedule_date": item.get("schedule_date") or item.get("date"),
            # 排课系统新增的学生概况字段，原样透传给小程序（可能为 None）
            "scheduler_student_id": _first_schedule_value(
                item, "scheduler_student_id", "student_id", "studentId"
            ),
            "student_profile": item.get("student_profile"),
            "student_profiles": item.get("student_profiles"),
        })

    feedback_map = {}
    try:
        schedule_uids = [item["schedule_uid"] for item in normalized if item.get("schedule_uid")]
        if schedule_uids:
            feedbacks = ClassFeedback.query.filter(ClassFeedback.schedule_uid.in_(schedule_uids)).all()
            feedback_map = {feedback.schedule_uid: feedback for feedback in feedbacks}
    except Exception as exc:
        current_app.logger.warning("Class feedback lookup failed: %s", exc)

    for item in normalized:
        feedback = feedback_map.get(item.get("schedule_uid"))
        if feedback:
            item["feedback"] = {
                "id": feedback.id,
                "text": feedback.feedback_text,
                "image": feedback.feedback_image,
                "created_at": feedback.created_at.isoformat() if feedback.created_at else None,
            }
        else:
            item["feedback"] = None

    return normalized


@mp_bp.route("/teacher/schedules", methods=["GET"])
@require_api_user(User.ROLE_TEACHER)
def teacher_schedules():
    """老师查看课表。

    默认未来7天 + 过去2天；也可传 month=YYYY-MM 获取整月课表。
    """
    days = request.args.get("days", 7)
    try:
        days = int(days)
    except Exception:
        days = 7
    days = max(1, min(days, 60))  # 限制 1-60 天

    past_days = request.args.get("past_days", 2)
    try:
        past_days = int(past_days)
    except Exception:
        past_days = 2
    past_days = max(0, min(past_days, 14))  # 限制 0-14 天

    month_arg = (request.args.get("month") or "").strip()
    month_start = None
    month_end = None
    if month_arg:
        try:
            year_str, month_str = month_arg.split("-", 1)
            year = int(year_str)
            month = int(month_str)
            if month < 1 or month > 12:
                raise ValueError("month out of range")
            month_start = date(year, month, 1)
            if month == 12:
                month_end = date(year + 1, 1, 1) - timedelta(days=1)
            else:
                month_end = date(year, month + 1, 1) - timedelta(days=1)
        except Exception:
            return jsonify({"ok": False, "error": "invalid_month"}), 400

    user = request.current_api_user
    if not user.scheduler_teacher_id:
        current_app.logger.warning(
            "teacher_schedules missing scheduler_teacher_id user=%s role=%s",
            user.id, user.role
        )
        return jsonify({"ok": False, "error": "missing_scheduler_teacher_id"}), 400

    if month_start and month_end:
        start_date = month_start
        end_date = month_end
    else:
        start_date = beijing_today() - timedelta(days=past_days)
        end_date = beijing_today() + timedelta(days=days)
    data, err = _fetch_range_schedules_by_dates(start_date, end_date, teacher_id=user.scheduler_teacher_id)
    if err:
        return jsonify({"ok": False, "error": err}), 400

    schedules = data.get("schedules") if isinstance(data, dict) else data
    normalized = _normalize_teacher_schedules(schedules, fallback_teacher_id=user.scheduler_teacher_id)

    return jsonify({
        "ok": True,
        "days": days,
        "past_days": past_days,
        "month": month_arg or None,
        "count": len(normalized),
        "schedules": normalized
    })


def _parse_schedule_range_args():
    """解析 days / past_days / month 参数，返回 (start_date, end_date, days, past_days, month_arg) 或 error 字符串。"""
    days = request.args.get("days", 7)
    try:
        days = int(days)
    except Exception:
        days = 7
    days = max(1, min(days, 60))

    past_days = request.args.get("past_days", 2)
    try:
        past_days = int(past_days)
    except Exception:
        past_days = 2
    past_days = max(0, min(past_days, 14))

    month_arg = (request.args.get("month") or "").strip()
    if month_arg:
        try:
            year_str, month_str = month_arg.split("-", 1)
            year = int(year_str)
            month = int(month_str)
            if month < 1 or month > 12:
                raise ValueError("month out of range")
            start_date = date(year, month, 1)
            if month == 12:
                end_date = date(year + 1, 1, 1) - timedelta(days=1)
            else:
                end_date = date(year, month + 1, 1) - timedelta(days=1)
        except Exception:
            return None, None, None, None, None, "invalid_month"
    else:
        start_date = beijing_today() - timedelta(days=past_days)
        end_date = beijing_today() + timedelta(days=days)
    return start_date, end_date, days, past_days, month_arg, None


@mp_bp.route("/teacher/all_schedules", methods=["GET"])
@require_api_user(User.ROLE_TEACHER)
def teacher_all_schedules():
    """管理员/超级老师查看全部老师的课表（只读）。

    不按 scheduler_teacher_id 过滤，调用排课系统 range 接口拉取所有老师的课。
    支持 days / past_days，或 month=YYYY-MM 获取整月。
    仅 admin 角色或在白名单内的老师账号可访问。
    """
    if not can_view_all_schedules(request.current_api_user):
        return jsonify({"ok": False, "error": "forbidden"}), 403

    start_date, end_date, days, past_days, month_arg, err = _parse_schedule_range_args()
    if err:
        return jsonify({"ok": False, "error": err}), 400

    data, err = _fetch_range_schedules_by_dates(start_date, end_date, teacher_id=None)
    if err:
        return jsonify({"ok": False, "error": err}), 400

    schedules = data.get("schedules") if isinstance(data, dict) else data
    normalized = _normalize_teacher_schedules(schedules, fallback_teacher_id=None)

    return jsonify({
        "ok": True,
        "days": days,
        "past_days": past_days,
        "month": month_arg or None,
        "count": len(normalized),
        "schedules": normalized
    })


_STUDENT_PROFILE_FIELDS = ("grade_level", "profile_summary", "learning_goals", "class_notes")


@mp_bp.route("/students/<int:scheduler_student_id>/profile", methods=["PATCH", "POST"])
@require_api_user(User.ROLE_TEACHER)
def update_scheduler_student_profile(scheduler_student_id):
    """老师编辑排课系统的学生概况。

    小程序无法直接访问排课系统（X-Push-Token 是服务端密钥），由本接口代理转发：
    PATCH /api/students/<scheduler_student_id>/profile。支持部分更新。
    """
    base_url = current_app.config.get("SCHEDULER_BASE_URL")
    token = current_app.config.get("SCHEDULER_PUSH_TOKEN")
    if not base_url or not token:
        return jsonify({"ok": False, "error": "scheduler_config_missing"}), 503

    payload = request.get_json(silent=True) or {}
    body = {
        key: payload[key]
        for key in _STUDENT_PROFILE_FIELDS
        if key in payload and payload[key] is not None
    }
    if not body:
        return jsonify({"ok": False, "error": "empty_payload"}), 400

    try:
        resp = requests.patch(
            f"{base_url}/api/students/{scheduler_student_id}/profile",
            headers={"X-Push-Token": token},
            json=body,
            timeout=5,
        )
    except Exception as exc:  # pragma: no cover
        current_app.logger.error("Scheduler profile update failed: %s", exc)
        return jsonify({"ok": False, "error": "scheduler_request_failed"}), 502

    try:
        data = resp.json()
    except Exception:
        data = None

    if resp.status_code != 200:
        message = None
        if isinstance(data, dict):
            message = data.get("message") or data.get("error")
        current_app.logger.warning(
            "Scheduler profile update error: %s %s", resp.status_code, resp.text
        )
        return jsonify({
            "ok": False,
            "error": message or "scheduler_api_error",
            "message": message,
        }), 502

    if isinstance(data, dict):
        data.setdefault("ok", True)
        return jsonify(data)
    return jsonify({"ok": True})


@mp_bp.route("/teacher/monthly_stats", methods=["GET"])
@require_api_user(User.ROLE_TEACHER)
def teacher_monthly_stats():
    """老师查看当月课时统计（按科目汇总）。"""
    user = request.current_api_user
    if not user.scheduler_teacher_id:
        return jsonify({"ok": False, "error": "missing_scheduler_teacher_id"}), 400

    month_str = request.args.get("month")
    today = beijing_today()
    if month_str:
        try:
            year, month = month_str.split("-")
            year = int(year)
            month = int(month)
        except Exception:
            year = today.year
            month = today.month
    else:
        year = today.year
        month = today.month

    import calendar

    last_day = calendar.monthrange(year, month)[1]
    start_date = date(year, month, 1)
    end_date = date(year, month, last_day)

    data, err = _fetch_range_schedules_by_dates(start_date, end_date, teacher_id=user.scheduler_teacher_id)
    if err:
        return jsonify({"ok": False, "error": err}), 400

    schedules = data.get("schedules") if isinstance(data, dict) else data
    schedules = schedules or []

    stats_map = {}
    total_minutes = 0
    total_sessions = 0

    for item in schedules:
        _sid, _student_id, _teacher_id, course_name, start_dt, end_dt, _teacher_name, _student_name = _extract_schedule_fields(item)
        subject = _infer_subject(course_name)
        start_min = _parse_time_minutes(start_dt)
        end_min = _parse_time_minutes(end_dt)
        if start_min is None:
            duration = 60
        else:
            if end_min is None:
                duration = 60
            else:
                if end_min <= start_min:
                    end_min = start_min + 60
                duration = max(30, end_min - start_min)

        if subject not in stats_map:
            stats_map[subject] = {"subject": subject, "minutes": 0, "sessions": 0}
        stats_map[subject]["minutes"] += duration
        stats_map[subject]["sessions"] += 1
        total_minutes += duration
        total_sessions += 1

    subjects = list(stats_map.values())
    for item in subjects:
        item["hours"] = round(item["minutes"] / 60, 1)

    subjects.sort(key=lambda x: (-x["minutes"], x["subject"]))

    total = {
        "sessions": total_sessions,
        "minutes": total_minutes,
        "hours": round(total_minutes / 60, 1),
    }

    return jsonify({
        "ok": True,
        "month": f"{year:04d}-{month:02d}",
        "subjects": subjects,
        "total": total,
    })
