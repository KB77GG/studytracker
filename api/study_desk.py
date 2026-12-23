"""Student workspace projections. Never serialize test documents into a directory."""

import json
from functools import lru_cache
from pathlib import Path

from flask import Blueprint, abort, current_app, jsonify, render_template, request
from sqlalchemy.orm import contains_eager

from models import PracticeSubmissionAttempt, Task
from services import practice_access
from services.practice_feedback import reviewable
from services.task_date_gate import beijing_now

desk = Blueprint("study_desk", __name__)


def page(subject="", *, app_window=False, desktop_home=None, desktop_version=None):
    now = beijing_now()
    return render_template(
        "practice/desk.html",
        subject=subject,
        app_window=app_window,
        desktop_home=desktop_home,
        desktop_version=desktop_version,
        today=now.date().isoformat(),
        greeting="早上好" if now.hour < 12 else "下午好" if now.hour < 18 else "晚上好",
        calendar=f"{now.month}月{now.day}日　星期{'一二三四五六日'[now.weekday()]}",
    )


def task_summary(payload, task):
    """The desktop snapshot displays assignment labels without any launch credentials."""
    fields = (
        "id", "category", "source_label", "title", "date", "status", "status_label",
        "availability_label", "can_start", "display_status", "note",
    )
    from api import desktop_listening, desktop_reading
    from services import desktop_words

    summary = desktop_listening.summary if task.listening_exercise_id else desktop_reading.summary
    if payload.get("category") == "词汇":
        summary = desktop_words.summary
    return {key: payload[key] for key in fields if key in payload} | summary(task)


def participant():
    """Only a server-selected account can enter. Empty or malformed lists fail closed."""
    ids = practice_access.desk_user_ids()
    if not ids:
        return False
    profile = practice_access.account_profile()
    return bool(profile and str(profile.user_id) in ids)


def pwa_participant():
    """Additional members can use the app without opting into the legacy web pilot."""
    ids = practice_access.pwa_user_ids()
    if not ids:
        return False
    profile = practice_access.account_profile()
    return bool(profile and str(profile.user_id) in ids)


def enabled():
    if participant():
        return request.args.get("layout") != "classic"
    if "classic" in request.args.getlist("layout"):
        return False
    # Keep ordinary web indexes and direct test links on their previous presentation.
    if request.endpoint not in {
        "reading_test_practice", "listening_test_practice", "listening_jijing_part",
        "listening_jijing_index", "reading_jijing_practice", "exam_sprint.reading_practice",
    }:
        return False
    targets = request.args.getlist("practice_return")
    return (
        request.args.getlist("practice_source") == ["practice_library"]
        and len(targets) == 1
        and targets[0].partition("#")[0] == "/practice/app/"
        and pwa_participant()
    )


@desk.before_request
def require_participant():
    if getattr(request, "desktop_admitted", False):
        return None
    if participant():
        return None
    if pwa_participant():
        # App-only APIs have their own channel checks. Shared endpoints remain
        # closed to regular web requests, including when the same user has another tab.
        if request.endpoint in {"study_desk.app_words", "study_desk.word_history"}:
            return None
        if request.endpoint in {"study_desk.recent", "study_desk.library", "study_desk.saved_words"}:
            owner = request.headers.get("X-Practice-Owner")
            if owner and owner == practice_access.owner_key():
                return None
    return practice_access.deny("desk_unavailable")


@lru_cache(maxsize=384)
def _titles(path, stamp, subject):
    document = json.loads(path.read_bytes())
    reading = subject == "reading"
    output = []
    for index, unit in enumerate(document.get("passages" if reading else "sections", []), 1):
        groups = unit.get("groups") or []
        questions = [q for group in groups for q in group.get("questions") or []]
        title = (
            (unit.get("content") or {}).get("title")
            if reading
            else next((g.get("title") for g in groups if g.get("title")), None)
        )
        output.append(
            dict(
                number=unit.get("passage" if reading else "section", index),
                title=title or unit.get("title"),
                total=len(questions),
                types=unit.get("question_type") or [],
            )
        )
    return output


@desk.get("/api/practice/library/<subject>")
def library(subject):
    if subject not in ("reading", "listening"):
        abort(404)
    books = current_app.extensions["practice_catalog"][subject]()
    root = Path(current_app.static_folder) / (subject + "_tests")
    for book in books:
        for test in book["tests"]:
            path = root / (test["id"] + ".json")
            try:
                test["units"] = _titles(path, path.stat().st_mtime_ns, subject)
            except (ValueError, OSError, AttributeError, TypeError):
                test["units"] = []
    return jsonify(books=books)


@desk.get("/api/practice/recent")
def recent():
    from api.practice_history import _test_review_url

    profile = practice_access.account_profile()
    if not profile:
        abort(403)
    attempts = (
        PracticeSubmissionAttempt.query.join(Task, Task.id == PracticeSubmissionAttempt.task_id)
        # The review URL reads the task; fill it from this join, not one query per row.
        .options(contains_eager(PracticeSubmissionAttempt.task))
        .filter(practice_access.owner_filter(profile))
        .order_by(
            PracticeSubmissionAttempt.submitted_at.desc(), PracticeSubmissionAttempt.id.desc()
        )
        .limit(240)
    )
    records = []
    for row in attempts:
        if not reviewable(row.submitted_at):
            continue
        try:
            results = json.loads(row.results_json or "[]")
        except ValueError:
            results = []
        wrong = sum(
            1
            for item in results
            if isinstance(item, dict)
            and not item.get("correct")
            and str(item.get("value") or "").strip()
        )
        records.append(
            dict(
                id=row.id,
                task=row.task_id,
                kind=row.kind,
                material=row.test_id,
                scope=row.scope_number or 0,
                wrong=wrong,
                total=row.total_count,
                correct=row.correct_count,
                title=row.test_title,
                number=row.attempt_number,
                date=beijing_now(row.submitted_at).date().isoformat(),
                url=_test_review_url(row.task, row.test_id, row.kind, row.scope_number, row.id),
            )
        )
    if getattr(request, "desktop_admitted", False):
        for record in records:
            record.pop("url", None)
    return jsonify(records=records)


@desk.get("/api/practice/saved-words")
def saved_words():
    from models import StudentSavedWord

    profile = practice_access.account_profile()
    if not profile:
        return practice_access.deny()
    page = max(1, request.args.get("page", 1, type=int))
    batch = (
        StudentSavedWord.query.filter_by(student_id=profile.user_id, archived_at=None)
        .order_by(StudentSavedWord.updated_at.desc(), StudentSavedWord.id.desc())
        .offset((page - 1) * 50)
        .limit(51)
        .all()
    )
    return jsonify(
        words=[dict(word=r.word_display, meaning=r.translation) for r in batch[:50]],
        more=len(batch) > 50,
        review_enabled=bool(current_app.config.get("PRACTICE_VOCABULARY_WEB_ENABLED")),
    )


def app_words_eligible():
    """Keep the optional vocabulary view and its review return link in the same pilot."""
    from api import practice_install

    config = current_app.config
    return (
        config.get("PRACTICE_APP_WORDS_V2_ENABLED") is True
        and config.get("PRACTICE_APP_UI_V2_ENABLED") is True
        and config.get("PRACTICE_APP_LIBRARY_V2_ENABLED") is True
        and "classic" not in request.args.getlist("layout")
        and "miniprogram" not in request.user_agent.string.lower()
        and "Authorization" not in request.headers
        and practice_install.eligible()
    )


@desk.get("/api/practice/app/words")
def app_words():
    """Read the pilot student's saved words without opening a vocabulary session."""
    from services.practice_words_v2 import saved_word_page

    if not app_words_eligible():
        return practice_access.deny("desk_unavailable")
    profile = practice_access.account_profile()
    if not profile:
        return practice_access.deny()
    page = saved_word_page(profile.user_id, request.args)
    if page is None:
        return practice_access.deny("invalid_filter", 400)
    return jsonify(
        **page,
        review_enabled=bool(current_app.config.get("PRACTICE_VOCABULARY_WEB_ENABLED")),
        owner_key=practice_access.owner_key(),
    )


@desk.get("/api/practice/app/word-history")
def word_history():
    """Only the pilot desk may read the signed-in student's vocabulary receipts."""
    from services.practice_word_history import history_page

    config = current_app.config
    if (
        config.get("PRACTICE_APP_WORD_HISTORY_V2_ENABLED") is not True
        or config.get("PRACTICE_APP_WORD_STUDY_V2_ENABLED") is not True
        or config.get("PRACTICE_VOCABULARY_WEB_ENABLED") is not True
        or not app_words_eligible()
    ):
        return practice_access.deny("desk_unavailable")
    profile = practice_access.account_profile()
    if not profile:
        return practice_access.deny()
    try:
        page = history_page(profile, request.args)
    except ValueError:
        return practice_access.deny("invalid_filter", 400)
    if page is None:
        return practice_access.deny("task_not_found", 404)
    return jsonify(ok=True, owner_key=practice_access.owner_key(), **page)
