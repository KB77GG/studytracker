"""Trusted resource adapters for the daily task desk (no notifications)."""

from __future__ import annotations

import json
import secrets
from datetime import date

from sqlalchemy import func, null

from models import (
    DictationBook,
    MaterialBank,
    PlanItem,
    Question,
    SpeakingBook,
    SpeakingPhrase,
    Task,
    db,
)
from services import task_planner_resources as resources
from services.homework_policy import record_assignment
from services.writing_assignments import build_snapshot, dump_snapshot, plan_resource


def _number(value, label, default=None):
    if value in (None, "") and default is not None:
        return default
    return resources._integer(value, label, maximum=100000)


def _ids(value, minimum=1):
    if isinstance(value, str):
        value = json.loads(value or "[]")
    if not isinstance(value, list) or len(value) > 1200:
        raise ValueError("题目范围无效")
    return list(
        dict.fromkeys(resources._integer(v, "题号", minimum=minimum, maximum=100000) for v in value)
    )


def _generic(title, fields, binding, duplicate, content):
    return {
        "kind": "daily_generic",
        "title": title,
        "fields": fields,
        "binding": binding,
        "duplicate_payload": duplicate,
        "coverage_units": [],
        "content_hash": resources._digest(content),
    }


def _material(form):
    value = str(form.get("material_id") or "")
    if value.startswith("dictation-"):
        book_id = _number(value[10:], "词书")
        book = db.session.get(DictationBook, book_id)
        if not book or book.is_deleted or not book.is_active:
            raise ValueError("词书不可用")
        goal = form.get("vocabulary_goal") or ""
        prepared = resources.prepare_resource(
            "dictation",
            {
                "book_id": book_id,
                "word_start": form.get("dictation_word_start") or 1,
                "word_end": form.get("dictation_word_end") or book.word_count,
                "vocabulary_goal": goal or "reading",
                "dictation_mode": form.get("dictation_mode") or "audio_to_en",
                "dictation_order": form.get("dictation_order") or "sequence",
            },
        )
        if goal:
            return prepared
        # Legacy dictation must stay legacy; a makeup must not switch its learning engine.
        s = prepared["selection"]
        fields = {
            "dictation_book_id": book_id,
            "dictation_word_start": s["word_start"],
            "dictation_word_end": s["word_end"],
            "dictation_mode": s["dictation_mode"],
            "dictation_order": s["dictation_order"],
            "vocabulary_goal": None,
            "grading_mode": "material",
        }
        return _generic(
            prepared["title"],
            fields,
            ["dictation", f"dictation_book:{book_id}", fields],
            prepared["duplicate_payload"],
            prepared["content_hash"],
        )
    if value.startswith("speaking-"):
        book_id = _number(value[9:], "口语材料")
        book = db.session.get(SpeakingBook, book_id)
        if not book or book.is_deleted or not book.is_active:
            raise ValueError("口语材料不可用")
        start = _number(form.get("speaking_phrase_start"), "起始句", 1)
        end = _number(form.get("speaking_phrase_end"), "结束句", book.phrase_count)
        phrases = (
            SpeakingPhrase.query.filter_by(book_id=book_id)
            .filter(SpeakingPhrase.sequence.between(start, end))
            .all()
        )
        if start > end or not phrases:
            raise ValueError("口语句子范围无效")
        fields = {
            "speaking_book_id": book_id,
            "speaking_phrase_start": start,
            "speaking_phrase_end": end,
            "grading_mode": "material",
        }
        return _generic(
            f"{book.title} · 第{start}–{end}句",
            fields,
            ["speaking", f"speaking_book:{book_id}", fields],
            {"source": "material", **fields},
            [(p.id, p.sequence, p.phrase) for p in phrases],
        )
    material = db.session.get(MaterialBank, _number(value, "材料"))
    if not material or material.is_deleted or not material.is_active:
        raise ValueError("材料不可用")
    ids = _ids(form.get("question_ids") or [])
    questions = Question.query.filter_by(material_id=material.id).all()
    if not questions or set(ids) - {q.id for q in questions}:
        raise ValueError("所选材料题目已失效")
    fields = {
        "material_id": material.id,
        "question_ids": json.dumps(ids) if ids else None,
        "grading_mode": "material",
    }
    return _generic(
        material.title,
        fields,
        ["material", f"material:{material.id}", fields],
        {"source": "material", **fields},
        [(q.id, q.content, q.reference_answer) for q in questions if not ids or q.id in ids],
    )


def _reading(form):
    value = str(form.get("reading_test_id") or "")
    number = form.get("reading_passage_number")
    assigned = None
    # Picker selections recheck the current ranking; an existing task keeps its
    # canonical immutable ID when a later weekly refresh removes the entry.
    if "@" in value:
        from services.exam_sprint_catalog import sprint_assignment

        assigned = sprint_assignment(resources._root(), "reading", value)
        if not assigned:
            raise ValueError("热榜阅读不可用，请重新选题")
        value, number = assigned["id"], assigned["passage"]
    if number not in (None, ""):
        prepared = resources.prepare_resource(
            "reading_passage", {"test_id": value, "passage_number": number}
        )
        if assigned:
            fields = {
                "reading_test_id": value,
                "reading_passage_number": prepared["selection"]["passage_number"],
                "grading_mode": "reading_test",
                "category": assigned["category"],
            }
            result = _generic(
                assigned["detail"],
                fields,
                ["cambridge_reading_test", value, fields],
                prepared["duplicate_payload"],
                prepared["content_hash"],
            )
            result["coverage_units"] = prepared["coverage_units"]
            return result
        return prepared
    source = resources._reading_payload(value)
    if not source.get("passages"):
        raise ValueError("阅读内容不可用")
    fields = {
        "reading_test_id": value,
        "reading_passage_number": None,
        "grading_mode": "reading_test",
    }
    out = _generic(
        source.get("title") or value,
        fields,
        ["cambridge_reading_test", value, fields],
        {"source": "reading", "reading_test_id": value},
        source,
    )
    out["coverage_units"] = [
        {
            "subject": "reading",
            "test_id": source.get("id") or value,
            "unit_number": None,
            "whole": True,
        }
    ]
    return out


def _jijing_assignment(value):
    from api.teacher_practice_catalog import (
        build_listening_jijing_assignment,
        load_listening_jijing_part,
    )
    from services.exam_sprint_student import load_student_ninefen_listening
    from services.practice_library_offline import load_offline_test_ids

    root = resources._root()
    directory = root / "static/listening_jijing"
    if value.startswith("ninefen_"):
        payload = load_student_ninefen_listening(root, value)
        if not payload:
            raise ValueError("听力机经不可用，请重新选题")
        assigned = {
            "id": value,
            "detail": f"7天热榜 · {payload['source_version_title']} · Part {payload['part_number']}",
            "category": "雅思-听力-7天热榜",
        }
    else:
        # sprint: is a new picker selection and must still belong to the current list.
        assigned = build_listening_jijing_assignment(directory, value, app_root=root)
        if not assigned:
            raise ValueError("听力机经不可用，请重新选题")
        canonical = assigned["id"]
        payload = (
            load_student_ninefen_listening(root, canonical)
            if canonical.startswith("ninefen_")
            else load_listening_jijing_part(directory, canonical)[0]
        )
    offline = load_offline_test_ids(directory)
    if (
        not payload
        or payload.get("hidden_from_catalog")
        or assigned["id"] in offline
        or str(payload.get("id") or "").strip() in offline
    ):
        raise ValueError("听力机经已下线或不可用，请重新选题")
    return assigned, payload


def _listening(form):
    value = str(form.get("listening_exercise_id") or "")
    kind = form.get("listening_resource_type") or "intensive"
    if kind == "cambridge_test":
        return resources.prepare_resource(
            "listening_test",
            {"test_id": value, "section_number": form.get("listening_section_number") or None},
        )
    if kind == "jijing":
        assigned, payload = _jijing_assignment(value)
        fields = {
            "listening_exercise_id": assigned["id"],
            "listening_resource_type": "jijing",
            "grading_mode": "image",
            "category": assigned["category"],
        }
        return _generic(
            assigned["detail"],
            fields,
            ["listening_jijing", assigned["id"], {}],
            {"source": "listening", **fields},
            [assigned, payload],
        )
    if kind != "intensive":
        raise ValueError("听力类型无效")
    prepared = resources.prepare_resource(
        "intensive",
        {"exercise_id": value, "training_mode": form.get("listening_training_mode") or "system"},
    )
    ids = _ids(form.get("question_ids") or [], minimum=0)
    if not ids:
        return prepared
    source = resources._intensive_payload(value)
    segments = [s for p in source.get("parts", []) for s in p.get("segments", [])]
    available = set(range(len(segments)))
    if set(ids) - available:
        raise ValueError("精听句子范围已变化，请重新选择")
    fields = {
        "listening_exercise_id": value,
        "listening_resource_type": "intensive",
        "listening_training_mode": prepared["selection"]["training_mode"],
        "question_ids": json.dumps(ids),
        "grading_mode": "image",
    }
    return _generic(
        prepared["title"],
        fields,
        [
            "intensive_listening",
            value,
            {"listening_training_mode": fields["listening_training_mode"]},
        ],
        {"source": "listening", **fields},
        prepared["content_hash"],
    )


def prepare_form(form):
    if not isinstance(form, dict):
        raise ValueError("任务内容格式无效")
    source = form.get("task_source") or form.get("source")
    if source == "reading_study":
        from services.reading_study_task_resources import build_snapshot as build_study_snapshot
        from services.reading_study_task_resources import prepare_snapshot

        return prepare_snapshot(build_study_snapshot(form.get("passage_id")))
    if source == "material":
        return _material(form)
    if source == "reading":
        return _reading(form)
    if source == "listening":
        return _listening(form)
    if source == "question_type":
        return resources.prepare_resource(
            "question_type",
            {k: form.get(k) for k in ("subject", "standard_type", "group_ids", "pace")},
        )
    if source == "writing":
        snap = build_snapshot(form.get("writing_resource_type"), form.get("writing_resource_id"))
        fields = {"grading_mode": "writing_practice", "question_ids": dump_snapshot(snap)}
        return _generic(
            snap["title"],
            fields,
            plan_resource(snap),
            {
                "source": "writing",
                "writing_resource_type": snap["writing_resource_type"],
                "writing_resource_id": snap["writing_resource_id"],
            },
            snap,
        )
    if source != "custom":
        raise ValueError("请选择任务类型")
    title, category = str(form.get("detail") or "").strip(), str(form.get("category") or "").strip()
    if not title or not category or len(title) > 200 or len(category) > 32:
        raise ValueError("请填写有效的类别和任务内容（内容最多200字）")
    return _generic(
        title,
        {"grading_mode": "image", "category": category},
        ["freeform", None, {}],
        {"source": "custom"},
        [category, title],
    )


def form_from_task(task):
    from services.task_assignment_history import _repeat_payload

    data = _repeat_payload(task)
    data["material_id"] = data.pop("material_value")
    if data["source"] == "question_type":
        data.update(
            subject=data["question_type_subject"],
            standard_type=data["question_type_standard_type"],
            group_ids=data["question_type_group_ids"],
            pace=data["question_type_pace"],
        )
    return data


def prepare_from_task(task):
    """Makeup preserves an existing precision-reading assignment's immutable content."""
    if task.grading_mode == "reading_study":
        from services.reading_study_task_resources import prepare_snapshot, task_snapshot

        return prepare_snapshot(task_snapshot(task))
    return prepare_form(form_from_task(task))


def create(profile, prepared, actor_id, target, minutes, note, key):
    if prepared["kind"] != "daily_generic":
        return resources.create_resource_task(
            profile, prepared, actor_id, target, minutes, note, key
        )
    fields = dict(prepared["fields"])
    resource_type, resource_id, metadata = prepared["binding"]
    category = fields.pop("category", None) or {
        "writing_exercise": "雅思-写作-练习",
        "writing_mother_topic": "雅思-写作-母题",
        "speaking": "口语素材朗读",
        "material": "材料练习",
        "dictation": "词汇学习",
        "cambridge_reading_test": "雅思-阅读-整套",
        "listening_jijing": "雅思-听力-机经",
        "intensive_listening": "雅思-听力-精听",
    }.get(resource_type, "学习任务")
    plan = resources._plan(profile, date.fromisoformat(target), actor_id)
    token = (
        secrets.token_urlsafe(24)
        if fields.get("reading_test_id")
        or fields.get("listening_exercise_id")
        or resource_type == "reading_study"
        else None
    )
    if fields.get("reading_test_id") or resource_type == "reading_study":
        fields["reading_access_token"] = token
    if resource_type == "reading_study":
        # No first score exists yet; bypass Task's legacy numeric default.
        fields["accuracy"] = null()
    if fields.get("listening_exercise_id"):
        fields["listening_access_token"] = token
    order = (
        db.session.query(func.max(PlanItem.order_index)).filter_by(plan_id=plan.id).scalar() or 0
    )
    parts = category.split("-", 2)
    item = PlanItem(
        plan=plan,
        exam_system=parts[0],
        module=parts[1] if len(parts) > 1 else "学习",
        task_name=parts[-1],
        custom_title=prepared["title"][:128],
        instructions=note,
        order_index=order + 1,
        resource_type=resource_type,
        resource_id=resource_id,
        resource_metadata=json.dumps(metadata, ensure_ascii=False),
        access_token=token,
        planned_minutes=minutes,
        student_status=PlanItem.STUDENT_PENDING,
        review_status=PlanItem.REVIEW_PENDING,
    )
    db.session.add(item)
    db.session.flush()
    task = Task(
        date=target,
        student_name=profile.full_name,
        category=category,
        detail=prepared["title"][:200],
        status="pending",
        note=note,
        created_by=actor_id,
        plan_item_id=item.id,
        planned_minutes=minutes,
        assignment_idempotency_key=key,
        **fields,
    )
    record_assignment(task, item)
    db.session.add(task)
    db.session.flush()
    return task
