"""Run from the repository root with the project Python and -IB. Only in-memory data."""

import ast
import json
import secrets
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from flask import Flask, render_template
from jinja2 import ChoiceLoader, DictLoader
from sqlalchemy.orm import joinedload

root = Path.cwd()
sys.path.insert(0, str(root))
from models import (
    ListeningTestSubmission,
    PlanItem,
    ReadingTestSubmission,
    ScoreRecord,
    StudentProfile,
    StudyPlan,
    Task,
    User,
    db,
)
from services import practice_access

# Compile only the report view and its helpers. No app startup, config or routes.
wanted = {
    "_serialize_listening_test_submission",
    "_serialize_reading_test_submission",
    "_build_parent_report",
    "parent_report_view",
}
tree = ast.parse((root / "app.py").read_text(encoding="utf-8"))
tree.body = [fn for fn in tree.body if isinstance(fn, ast.FunctionDef) and fn.name in wanted]
assert {fn.name for fn in tree.body} == wanted
for fn in tree.body:
    fn.decorator_list = []
scope = {
    "defaultdict": defaultdict,
    "datetime": datetime,
    "json": json,
    "date": date,
    "timedelta": timedelta,
    "joinedload": joinedload,
    "render_template": render_template,
    "ScoreRecord": ScoreRecord,
    "ListeningTestSubmission": ListeningTestSubmission,
    "ReadingTestSubmission": ReadingTestSubmission,
    "Task": Task,
    "PlanItem": PlanItem,
    "StudyPlan": StudyPlan,
    "StudentProfile": StudentProfile,
    "practice_access": practice_access,
    "db": db,
}
exec(compile(tree, "app.py", "exec"), scope)
_build_parent_report = scope["_build_parent_report"]
parent_report_view = scope["parent_report_view"]


def beijing_today():
    return date(2026, 12, 24)


scope["beijing_today"] = beijing_today
app = Flask(__name__, template_folder=str(root / "templates"))
app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
app.jinja_loader = ChoiceLoader(
    [
        DictLoader({"base.html": "{% block content_public %}{% endblock %}"}),
        app.jinja_loader,
    ]
)
db.init_app(app)
with app.test_request_context("/"):
    db.create_all()
    if sys.argv[1:] == ["--linked"]:
        teacher = User(username="teacher", role="teacher", password_hash=secrets.token_hex())
        student = StudentProfile(full_name="合成唯一", guardian_view_token=secrets.token_urlsafe())
        db.session.add_all([teacher, student])
        db.session.flush()
        plan = StudyPlan(student_id=student.id, plan_date=beijing_today(), created_by=teacher.id)
        db.session.add(plan)
        db.session.flush()
        item = PlanItem(
            plan_id=plan.id,
            exam_system="ielts",
            module="reading",
            task_name="synthetic",
            planned_minutes=25,
        )
        db.session.add(item)
        db.session.flush()
        db.session.add(
            Task(
                student_name=student.full_name,
                practice_student_id=student.id,
                date=beijing_today().isoformat(),
                category="reading",
                detail="synthetic",
                plan_item_id=item.id,
                planned_minutes=25,
            )
        )
        db.session.flush()
        report = _build_parent_report(student, beijing_today() - timedelta(days=6), beijing_today())
        totals = (report["total_items"], report["planned_minutes_total"])
        print("One linked assignment, 25 minutes. Reported:", totals)
        assert totals == (1, 25), "The linked plan item and task represent only one assignment"
        sys.exit(0)
    first, other = [
        StudentProfile(full_name="合成同名", guardian_view_token=secrets.token_urlsafe())
        for _ in range(2)
    ]
    db.session.add_all([first, other])
    db.session.flush()
    task = Task(
        student_name=other.full_name,
        practice_student_id=other.id,
        date=beijing_today().isoformat(),
        category="synthetic",
        detail="OTHER_PROFILE_TASK",
        student_note="OTHER_PROFILE_NOTE",
    )
    db.session.add(task)
    db.session.flush()
    assert practice_access.owns(task, other) and not practice_access.owns(task, first)
    assert not practice_access.parent_visible(first.full_name, task)
    page = parent_report_view(first.guardian_view_token)
    print("Foreign task shown:", "OTHER_PROFILE_TASK" in page)
    print("Foreign note shown:", "OTHER_PROFILE_NOTE" in page)
    assert "OTHER_PROFILE_TASK" not in page and "OTHER_PROFILE_NOTE" not in page, (
        "A weekly report must not include another profile's task or note"
    )
