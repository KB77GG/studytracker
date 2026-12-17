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


def page(subject=""):
    now = beijing_now()
    return render_template(
        "practice/desk.html",
        subject=subject,
        today=now.date().isoformat(),
        greeting="早上好" if now.hour < 12 else "下午好" if now.hour < 18 else "晚上好",
        calendar=f"{now.month}月{now.day}日　星期{'一二三四五六日'[now.weekday()]}",
    )


def participant():
    """Only a server-selected account can enter. Empty or malformed lists fail closed."""
    if current_app.config.get("PRACTICE_DESK_ENABLED") is not True:
        return False
    raw = current_app.config.get("PRACTICE_DESK_USER_IDS")
    if not isinstance(raw, str) or not raw:
        return False
    ids = {value.strip() for value in raw.split(",")}
    if any(not v.isascii() or not v.isdecimal() or v.startswith("0") for v in ids):
        return False
    profile = practice_access.account_profile()
    return bool(profile and str(profile.user_id) in ids)


def enabled():
    return request.args.get("layout") != "classic" and participant()


@desk.before_request
def require_participant():
    if not participant():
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
            except (ValueError, OSError):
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
