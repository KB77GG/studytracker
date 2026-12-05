"""Synthetic-only coordinator checks; the actual deployed CLI runs in subprocesses."""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from models import ReadingTestSubmission, ScoreRecord, StudentProfile, Task, User, db  # noqa: E402
from models_task_planner import (
    TaskPlannerEntry,
    TaskPlannerEvent,
    TaskPlannerSeries,
    TaskPlannerStudent,
)  # noqa: E402
from tests.test_task_planner_retire import RetireTest  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "coordinator", Path(__file__).with_name("execute_retirement.py")
)
coordinator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coordinator)

fixture = RetireTest()
fixture.setUp()
original_umask = os.umask(0o077)
try:
    actor = db.session.get(User, fixture.staff_id)
    actor.role = "admin"
    username = actor.username
    db.session.add(
        ReadingTestSubmission(
            task_id=fixture.source.id,
            student_name=fixture.source.student_name,
            test_id="coordinator-synthetic-reading",
            answers_json='{"1":"TRUE"}',
            results_json='{"1":true}',
            accuracy=87.5,
            ielts_score=7.0,
        )
    )
    db.session.add(
        ScoreRecord(
            student_id=fixture.alpha.id,
            exam_system="IELTS",
            assessment_name="协调器合成成绩",
            taken_on=TaskPlannerSeries.query.first().start_date,
            total_score=7.0,
            component_scores={"reading": 7.0},
            recorded_by=actor.id,
        )
    )
    for number in range(7):
        student = StudentProfile(full_name=f"协调器合成学生{number}")
        db.session.add(student)
        db.session.flush()
        db.session.add(TaskPlannerStudent(student_id=student.id, enabled=True, updated_by=actor.id))
    original_line = TaskPlannerSeries.query.first()
    for number in range(2):
        values = {
            column.name: getattr(original_line, column.name)
            for column in TaskPlannerSeries.__table__.columns
            if column.name not in {"id", "request_key"}
        }
        db.session.add(TaskPlannerSeries(**values, request_key=f"coordinator-synthetic-{number}"))
    for number in range(82):
        task = Task(
            date="2026-12-01",
            student_name="协调器合成保留任务",
            status="completed",
            detail=f"合成{number}",
        )
        db.session.add(task)
        db.session.flush()
        db.session.add(
            TaskPlannerEntry(
                student_id=fixture.alpha.id,
                target_date=original_line.start_date,
                kind="reading_passage",
                title="合成已发布",
                selection_json="{}",
                prepared_json="{}",
                status="published",
                published_task_id=task.id,
                created_by=actor.id,
                updated_by=actor.id,
            )
        )
    for number in range(24):
        db.session.add(
            TaskPlannerEntry(
                student_id=fixture.alpha.id,
                target_date=original_line.start_date,
                kind="reading_passage",
                title="合成待取消",
                selection_json="{}",
                prepared_json="{}",
                status=("draft", "ready", "blocked", "failed")[number % 4],
                created_by=actor.id,
                updated_by=actor.id,
            )
        )
    db.session.commit()
    uri = fixture.app.config["SQLALCHEMY_DATABASE_URI"]
    database = Path(uri.removeprefix("sqlite:///"))
    expected_head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    backup_root = Path(fixture.tmp.name) / "private-backups"
    backup_root.mkdir()
    destination = backup_root / "run"
    real_readonly = coordinator.readonly
    real_run = subprocess.run
    coordinator.APP, coordinator.BACKUPS = ROOT, backup_root

    def mapped_readonly(path):
        return real_readonly(database if path == ROOT / "app.db" else path)

    def command_runner(command, **kwargs):
        if command[:2] == ["git", "diff"]:
            return subprocess.CompletedProcess(command, 0)
        if len(command) > 1 and command[1] == "scripts/retire_task_planner.py":
            wrapper = (
                "import config,runpy,sys; "
                f"config.Config.SQLALCHEMY_DATABASE_URI={uri!r}; "
                "sys.argv=['scripts/retire_task_planner.py']+sys.argv[1:]; "
                "runpy.run_path('scripts/retire_task_planner.py',run_name='__main__')"
            )
            command = [sys.executable, "-c", wrapper, *command[2:]]
        return real_run(command, **kwargs)

    def call(*flags):
        output = io.StringIO()
        argv = [
            "coordinator",
            "--backup-dir",
            str(destination),
            "--expected-head",
            expected_head,
            "--actor",
            username,
            *flags,
        ]
        with (
            patch.object(coordinator, "readonly", mapped_readonly),
            patch.object(coordinator.subprocess, "run", command_runner),
            patch.object(sys, "argv", argv),
            contextlib.redirect_stdout(output),
        ):
            result = coordinator.main()
        return result, json.loads(output.getvalue())

    before_events = TaskPlannerEvent.query.count()
    db.session.rollback()
    code, preflight = call()
    assert code == 0 and preflight["applied"] is False
    assert not destination.exists()
    assert TaskPlannerEvent.query.count() == before_events
    db.session.rollback()
    code, refused = call("--apply", "--expected-entries", "26")
    assert code == 2 and refused["stage"] == "preflight"
    assert not destination.exists()
    assert TaskPlannerEvent.query.count() == before_events
    db.session.rollback()
    code, result = call("--apply")
    assert code == 0 and result["ok"]
    assert result["audit"] == {"disable": 8, "series_cancel": 3, "cancel": 25}
    assert result["changed_tables"] == [] and result["published_after"] == 83
    assert set(result["after"].values()) == {0}
    assert destination.stat().st_mode & 0o777 == 0o700
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in destination.iterdir())
    # Simulate the smaller authorized remainder after earlier staff cancellation.
    db.session.expire_all()
    for setting in TaskPlannerStudent.query.all():
        setting.enabled = True
    TaskPlannerSeries.query.first().status = "ready"
    db.session.commit()
    events_before_subset = TaskPlannerEvent.query.count()
    db.session.rollback()
    destination = backup_root / "subset-run"
    subset_args = ("--expected-enabled", "8", "--expected-series", "1", "--expected-entries", "0")
    code, subset_preflight = call(*subset_args)
    assert code == 0 and subset_preflight["counts"] == {
        "enabled_students": 8,
        "series": 1,
        "entries": 0,
    }
    assert not destination.exists()
    code, subset = call("--apply", *subset_args)
    assert code == 0 and subset["ok"]
    assert subset["audit"] == {"disable": 8, "series_cancel": 1, "cancel": 0}
    assert subset["published_after"] == 83 and subset["changed_tables"] == []
    assert set(subset["after"].values()) == {0}
    db.session.expire_all()
    assert TaskPlannerEvent.query.count() == events_before_subset + 9
    print(
        json.dumps(
            {
                "synthetic_only": True,
                "preflight_no_directory_or_write": True,
                "wrong_counts_refused_before_backup": True,
                "actual_cli_report_apply_report": True,
                "protected_tables": result["protected_tables"],
                "published_unchanged": True,
                "audit_per_change": True,
                "private_permissions": True,
                "authorized_subset_8_1_0": True,
                "subset_audits": 9,
            },
            indent=2,
        )
    )
finally:
    os.umask(original_umask)
    fixture.tearDown()
