"""Exercise the real CLI against a disposable synthetic SQLite database."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from models import Task, db  # noqa: E402
from models_task_planner import TaskPlannerEvent  # noqa: E402
from tests.test_task_planner_retire import RetireTest  # noqa: E402

fixture = RetireTest()
fixture.setUp()
try:
    uri = fixture.app.config["SQLALCHEMY_DATABASE_URI"]
    from models import User

    actor = db.session.get(User, fixture.staff_id).username
    wrapper = (
        "import config,runpy,sys; "
        f"config.Config.SQLALCHEMY_DATABASE_URI={uri!r}; "
        "sys.argv=['scripts/retire_task_planner.py']+sys.argv[1:]; "
        "runpy.run_path('scripts/retire_task_planner.py',run_name='__main__')"
    )

    def call(*args):
        result = subprocess.run(
            [sys.executable, "-c", wrapper, *args],
            cwd=ROOT,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode, json.loads(result.stdout)

    tasks_before = [
        tuple(getattr(t, c.name) for c in Task.__table__.columns) for t in Task.query.all()
    ]
    events_before = TaskPlannerEvent.query.count()
    db.session.rollback()
    code, dry = call("--actor", actor)
    assert code == 0 and dry["applied"] is False
    assert dry["counts"] == {"enabled_students": 1, "series": 1, "entries": 1}
    assert TaskPlannerEvent.query.count() == events_before
    db.session.rollback()
    code, applied = call("--actor", actor, "--apply")
    assert code == 0 and applied["applied"] is True and applied["counts"] == dry["counts"]
    code, again = call("--actor", actor, "--apply")
    assert code == 0 and set(again["counts"].values()) == {0}
    code, unknown = call("--actor", "synthetic-account-does-not-exist", "--apply")
    assert code == 2 and "error" in unknown
    db.session.expire_all()
    assert TaskPlannerEvent.query.count() == events_before + 3
    tasks_after = [
        tuple(getattr(t, c.name) for c in Task.__table__.columns) for t in Task.query.all()
    ]
    assert tasks_after == tasks_before
    runner = subprocess.run(
        [sys.executable, "-I", "scripts/run_task_planner.py", "--dry-run"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(runner.stdout) == {"retired": True, "published": 0, "failed": 0}
    print(
        json.dumps(
            {
                "synthetic_only": True,
                "dry_run": dry["counts"],
                "apply": applied["counts"],
                "repeat": again["counts"],
                "events_added": 3,
                "published_tasks_unchanged": True,
                "unknown_account_exit": 2,
                "runner_noop": True,
            },
            indent=2,
        )
    )
finally:
    fixture.tearDown()
