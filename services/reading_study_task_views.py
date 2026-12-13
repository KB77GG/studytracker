"""Read-only student links and parent summaries for assigned Reading Study."""

from types import SimpleNamespace
from urllib.parse import urlencode

from services.reading_study_task_resources import task_snapshot


def belongs_to_profile(task_or_item, profile):
    """Require profile identity for Reading Study; leave legacy task policy intact."""
    if getattr(task_or_item, "resource_type", None) == "reading_study":
        item = task_or_item
    elif getattr(task_or_item, "grading_mode", None) == "reading_study":
        item = getattr(task_or_item, "plan_item", None)
    else:
        return True
    plan = getattr(item, "plan", None)
    student_id = getattr(profile, "id", None)
    return bool(
        student_id is not None
        and not getattr(profile, "is_deleted", False)
        and item is not None
        and not getattr(item, "is_deleted", False)
        and plan is not None
        and not getattr(plan, "is_deleted", False)
        and plan.student_id == student_id
    )


def manual_change_guard(task, data=None):
    """Prevent legacy grading/submission from replacing sentence-based results."""
    if (
        getattr(task, "grading_mode", None) != "reading_study"
        and getattr(task, "resource_type", None) != "reading_study"
    ):
        return None
    if isinstance(data, dict):
        protected = {"date", "student_name", "category", "status", "accuracy", "completion_rate"}
        changed = False
        for key in protected.intersection(data):
            old, new = getattr(task, key, None), data[key]
            if key in {"accuracy", "completion_rate"}:
                try:
                    same = (old is None and new in (None, "")) or float(old) == float(new)
                except (ValueError, TypeError):
                    same = False
            else:
                same = str(old or "").strip() == str(new or "").strip()
            changed = changed or not same
        if not changed:
            return None
    from flask import jsonify

    return jsonify(
        ok=False,
        error="reading_study_managed",
        message="精读进度由学生逐句提交自动同步；调整学生、文章或日期请重新布置任务。",
    ), 409


def assignment_url(task):
    try:
        snapshot = task_snapshot(task)
    except ValueError:
        return None
    item = task.plan_item
    token = task.reading_access_token
    if not item or item.is_deleted or not token or token != item.access_token:
        return None
    return f"/reading/study/{snapshot['test_id']}?{urlencode({'task_id': task.id, 'token': token})}"


def practice_task_payload(task):
    from services.reading_study_tasks import task_completion
    from services.task_date_gate import task_date_access

    url = assignment_url(task)
    if not url:
        return None
    try:
        progress = task_completion(task)
    except ValueError:
        return None
    status = (
        "done"
        if progress["completed"]
        else (
            "in_progress" if progress["submitted_count"] or progress["skipped_count"] else "pending"
        )
    )
    projected = SimpleNamespace(
        date=task.date, status=status, homework_role=getattr(task, "homework_role", None),
        plan_item=getattr(task, "plan_item", None),
    )
    access = task_date_access(projected)
    return {
        "id": task.id,
        "category": "精读",
        "source_label": "阅读精读",
        "title": task.detail or "阅读精读",
        "url": url,
        "date": task.date or "",
        "status": status,
        "raw_status": status,
        "display_status": access.state,
        **access.as_dict(),
        "accuracy": round(float(task.accuracy or 0), 1) if progress["completed"] else None,
        "completion_rate": progress["completion_rate"],
        "note": task.note or "",
    }


def task_report(task, *, include_items=False):
    from models_reading_study_tasks import ReadingStudyTaskAttempt
    from services.reading_study_tasks import task_completion

    try:
        snapshot = task_snapshot(task)
        task_completion(task)
    except ValueError:
        return {
            "kind": "reading_study",
            "summary": {},
            "items": [],
            "accuracy": None,
            "accuracy_label": "首次标注得分",
            "summary_text": "精读任务内容待核查",
        }
    rows = ReadingStudyTaskAttempt.query.filter_by(
        task_id=task.id,
        student_id=task.plan_item.plan.student_id,
        passage_id=snapshot["passage_id"],
    ).all()
    expected = set(snapshot["sentence_ids"])
    rows = [row for row in rows if row.sentence_id in expected]
    submitted = [row for row in rows if row.attempt_count > 0]
    skipped = sum(row.attempt_count == 0 for row in rows)
    scores = [row.first_score for row in submitted if row.first_score is not None]
    total = len(expected)
    count = len(submitted)
    report = {
        "kind": "reading_study",
        "summary": {
            "assigned_total": total,
            "attempted_total": count,
            "correct_total": 0,
            "wrong_total": 0,
            "pending_total": total - count,
            "skipped_total": skipped,
            "mastered_total": 0,
        },
        "items": [],
        "accuracy": round(sum(scores) / len(scores), 1) if scores else None,
        "accuracy_label": "首次标注得分",
        "summary_text": f"精读逐句提交 {count}/{total} 句 · 直接看解析或跳过 {skipped} 句（不计完成）",
        "completed": bool(total) and count == total,
    }
    if include_items:
        indexed = {row.sentence_id: row for row in rows}
        for index, sentence in enumerate(snapshot["payload"]["sentences"], 1):
            row = indexed.get(sentence["id"])
            done = bool(row and row.attempt_count > 0)
            report["items"].append(
                {
                    "id": sentence["id"],
                    "number": str(index),
                    "prompt": sentence["sentence"],
                    "student_answer": (
                        f"已独立提交 {row.attempt_count} 次"
                        + ("（首次提交前看过解析）" if row.skipped_before_submit else "")
                        if done
                        else "直接看解析，尚未提交"
                        if row
                        else "未作答"
                    ),
                    "correct_answer": "逐句标注并提交，不设分数门槛",
                    "result_status": "submitted" if done else "unanswered",
                    "result_label": "已提交" if done else "未提交",
                    "score": row.first_score if done else None,
                }
            )
    return report
