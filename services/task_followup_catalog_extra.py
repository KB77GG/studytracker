"""Existing manual-assignment resources exposed to the follow-up table picker.

Rows contain the daily desk's ordinary forms; publication still validates those
forms through task_daily_resources. No new assignment or grading mode lives here.
"""

from pathlib import Path

from sqlalchemy import func

from api.teacher_practice_catalog import (
    build_listening_jijing_assignment,
    build_listening_jijing_options,
    load_listening_jijing_part,
)
from models import MaterialBank, Question, SpeakingBook, SpeakingPhrase, db
from services.practice_library_offline import load_offline_test_ids
from services.writing_assignments import catalog_options as writing_catalog_options

EXTRA_KINDS = frozenset({"writing", "material", "speaking", "listening_jijing", "reading_study"})


def _row(identifier, label, form, minutes=20, **metadata):
    return {
        "id": str(identifier),
        "label": label,
        "selection": {"form": form},
        "planned_minutes": minutes,
        **metadata,
    }


def _writing():
    return [
        _row(
            f"{item['resource_type']}:{item['id']}",
            f"{item['label']} · {item['title']}",
            {
                "source": "writing",
                "writing_resource_type": item["resource_type"],
                "writing_resource_id": item["id"],
            },
            item["planned_minutes"],
            search_terms=f"{item['title_en']} {item['meta']}",
        )
        for item in writing_catalog_options()
    ]


def _materials():
    rows = (
        db.session.query(MaterialBank, func.count(Question.id))
        .join(Question, Question.material_id == MaterialBank.id)
        .filter(MaterialBank.is_deleted.is_(False), MaterialBank.is_active.is_(True))
        .group_by(MaterialBank.id)
        .order_by(MaterialBank.created_at.desc(), MaterialBank.id.desc())
        .all()
    )
    return [
        _row(
            material.id,
            f"{material.title} · {count}题",
            {"source": "material", "material_id": str(material.id)},
            question_count=count,
            search_terms=material.type,
        )
        for material, count in rows
    ]


def _speaking():
    rows = (
        db.session.query(
            SpeakingBook,
            func.count(SpeakingPhrase.id),
            func.min(SpeakingPhrase.sequence),
            func.max(SpeakingPhrase.sequence),
        )
        .join(SpeakingPhrase, SpeakingPhrase.book_id == SpeakingBook.id)
        .filter(
            SpeakingBook.is_deleted.is_(False),
            SpeakingBook.is_active.is_(True),
            SpeakingPhrase.sequence.between(1, 100000),
        )
        .group_by(SpeakingBook.id)
        .order_by(SpeakingBook.created_at.desc(), SpeakingBook.id.desc())
        .all()
    )
    return [
        _row(
            f"speaking-{book.id}",
            f"{book.title} · {count}句",
            {
                "source": "material",
                "material_id": f"speaking-{book.id}",
                "speaking_phrase_start": first,
                "speaking_phrase_end": last,
            },
            phrase_count=count,
            first_sequence=first,
            last_sequence=last,
            search_terms=book.topic_category or "口语跟读",
        )
        for book, count, first, last in rows
    ]


def _listening_jijing(root):
    directory = Path(root) / "static/listening_jijing"
    offline = load_offline_test_ids(directory)
    items = []
    for option in build_listening_jijing_options(directory):
        if option["id"] in offline:
            continue
        assigned = build_listening_jijing_assignment(directory, option["id"])
        payload, _ = load_listening_jijing_part(directory, option["id"])
        if not assigned or not payload:
            continue
        count = sum(
            len(group.get("items") or group.get("questions") or [])
            for group in payload.get("groups") or []
        )
        if not count:
            continue
        items.append(
            _row(
                assigned["id"],
                assigned["detail"],
                {
                    "source": "listening",
                    "listening_resource_type": "jijing",
                    "listening_exercise_id": assigned["id"],
                },
                assigned["planned_minutes"],
                question_count=count,
            )
        )
    return items


def catalog_items(kind, root):
    """Return full safe picker rows and extras for an existing manual kind."""
    if kind == "reading_study":
        from services.reading_study_task_resources import catalog

        return catalog(), {}
    if kind == "listening_jijing":
        return _listening_jijing(root), {}
    if kind not in EXTRA_KINDS:
        raise ValueError("暂不支持此任务类型")
    return {"writing": _writing, "material": _materials, "speaking": _speaking}[kind](), {}
