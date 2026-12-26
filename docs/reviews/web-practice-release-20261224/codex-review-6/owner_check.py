"""From repository root, use Python -IB. No application import or persistent data."""

import ast
import contextlib
import io
import json
import secrets
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from flask import Flask
from sqlalchemy import func

from models import PlanItem, StudentProfile, StudyPlan, Task, User, db
from scripts import check_practice_release as gate

# Only the deployed synchronisation helpers. No imports or startup code from app.py.
source = subprocess.check_output(["git", "show", "f1160de9:app.py"], text=True)
only = {
    "_normalize_task_category",
    "_is_dictation_plan_resource",
    "_plan_category_for_resource",
    "_safe_plan_date",
    "_ensure_student_profile_for_task",
    "_ensure_study_plan_for_task",
    "_task_resource_binding",
    "_task_resource_binding_from_task",
    "_plan_status_from_task_status",
    "_create_plan_item_shadow_for_task",
    "_sync_plan_item_from_task",
}
env = dict(
    db=db,
    StudentProfile=StudentProfile,
    Task=Task,
    PlanItem=PlanItem,
    StudyPlan=StudyPlan,
    date=date,
    datetime=datetime,
    func=func,
    json=json,
    WRITING_TASK_TYPE="writing_practice",
)
for node in ast.parse(source).body:
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        key = node.targets[0].id
        if key.startswith("PLAN_RESOURCE_"):
            env[key] = ast.literal_eval(node.value)
    if isinstance(node, ast.FunctionDef) and node.name in only:
        assert not node.decorator_list
        exec(compile(ast.Module(body=[node], type_ignores=[]), "baseline_helpers", "exec"), env)


def check(which):
    out = io.StringIO()
    before = database.read_bytes()
    with contextlib.redirect_stdout(out):
        report = gate.first.Report()
        gate.homework(report, database)
        gate.namesakes(report)
        code = report.end()
    print(which, "homework gate", code, "warnings", report.questions)
    print("owners", [p.id for p in profiles if gate.practice_access.owns(task, p)])
    assert database.read_bytes() == before
    return code


with tempfile.TemporaryDirectory() as folder:
    app = Flask("synthetic", root_path=folder)
    database = Path(folder) / "synthetic.db"
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + str(database)
    db.init_app(app)
    with app.app_context():
        db.create_all()
        teacher = User(username="fixture", role=User.ROLE_TEACHER, password_hash="N/A")
        profiles = [StudentProfile(id=i, full_name="Synthetic") for i in (11, 22)]
        for p in profiles:
            account = User(username=f"synthetic-{p.id}", role=User.ROLE_STUDENT)
            account.set_password(secrets.token_urlsafe(24))
            p.user = account
        db.session.add_all([teacher, *profiles])
        db.session.flush()
        task = Task(
            date=gate.beijing_today().isoformat(),
            student_name=profiles[1].full_name,
            created_by=teacher.id,
            grading_mode="reading_test",
            reading_test_id="example",
            reading_access_token=secrets.token_urlsafe(16),
        )
        db.session.add(task)
        db.session.commit()
        print("intended owner", profiles[1].id)
        check("before")
        # f1160de9 templates/tasks.html:5283-5294 does not send a profile ID.
        env["_sync_plan_item_from_task"](task)
        db.session.commit()
        code = check("after")
        assert "app" not in sys.modules
        assert code or gate.practice_access.owns(task, profiles[1]), "Wrong owner passed preflight"
