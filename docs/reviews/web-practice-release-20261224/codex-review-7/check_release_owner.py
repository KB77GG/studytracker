"""Synthetic preflight tests. Run from the candidate repository root."""

import sys
import tempfile
import unittest
import uuid
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from flask import Flask

from models import PlanItem, StudentProfile, StudyPlan, Task, User, db
from scripts import check_practice_release as gate


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.database = self.directory / "synthetic.db"
        app = Flask(__name__)
        app.config.update(SQLALCHEMY_DATABASE_URI=f"sqlite:///{self.database}")
        db.init_app(app)
        context = app.app_context()
        context.push()
        self.addCleanup(context.pop)
        self.addCleanup(db.engine.dispose)
        self.addCleanup(db.session.remove)
        db.create_all()
        self.now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)  # noqa: UP017

    def access(self, name, *records):
        with (self.directory / name).open("w") as log:
            for hours, url in records:
                at = self.now - timedelta(hours=hours)
                print(
                    f'192.0.2.1 - - [{at:%d/%b/%Y:%H:%M:%S} +0000] "GET {url} HTTP/2.0" 200 5 "-" "synthetic"',
                    file=log,
                )

    def report(self):
        seen = gate.visits([str(self.directory / "access.log*")], "synthetic-probe")
        report = gate.first.Report()
        with redirect_stdout(StringIO()) as output:
            gate.working(report, seen, self.now, True)
            gate.typing(report, self.now, True)
            gate.entries(report, seen, self.now)
            gate.homework(report, self.database)
            gate.parents(report)
            gate.namesakes(report)
            code = report.end()
        return code, output.getvalue()

    def test_renamed_owner(self):
        self.access("access.log", (200, "/"), (0, "/login?synthetic-probe"))
        profile = StudentProfile(full_name="synthetic-new")
        db.session.add(profile)
        db.session.flush()
        plan = StudyPlan(student_id=profile.id, plan_date=gate.beijing_today(), created_by=1)
        db.session.add(plan)
        db.session.flush()
        item = PlanItem(plan_id=plan.id, exam_system="x", module="x", task_name="x")
        db.session.add(item)
        db.session.flush()
        task = Task(
            student_name=profile.full_name,
            date=gate.beijing_today().isoformat(),
            grading_mode="reading_test",
            reading_test_id="ninefen_x",
            plan_item_id=item.id,
        )
        db.session.add(task)
        db.session.commit()
        self.assertEqual(self.report()[0], 1)
        profile.full_name = "synthetic-renamed"
        db.session.commit()
        self.assertTrue(gate.practice_access.owns(task, profile))
        code, text = self.report()
        self.assertEqual(code, 1, text)

    def test_intensive_in_progress(self):
        account = User(username="synthetic", role=User.ROLE_STUDENT)
        account.set_password(uuid.uuid4().hex)
        profile = StudentProfile(full_name="synthetic", user=account)
        task = Task(
            id=1,
            student_name=profile.full_name,
            date=gate.beijing_today().isoformat(),
            listening_exercise_id="synthetic",
            listening_resource_type="intensive",
        )
        db.session.add_all([profile, task])
        db.session.commit()
        self.assertEqual(gate._entry(profile)[0], gate.READY)
        page = "/listening/synthetic?task_id=1"
        ref = "https://practice.invalid" + page
        with (self.directory / "access.log").open("w") as log:
            for minutes, request, source, status in [
                (12000, "GET /", "-", 200),
                (5, "GET " + page, "-", 200),
                (4, "GET /api/student/listening/task/1", ref, 200),
                (3, "POST /api/student/listening/task/1/segment/0", ref, 200),
                (1, "GET /static/listening/synthetic.mp3", ref, 206),
                (0, "GET /login?synthetic-probe", "-", 200),
            ]:
                at = self.now - timedelta(minutes=minutes)
                print(
                    f'192.0.2.1 - - [{at:%d/%b/%Y:%H:%M:%S} +0000] "{request} HTTP/2.0" {status} 5 "{source}" "synthetic"',
                    file=log,
                )
        seen = gate.visits([str(self.directory / "access.log*")], "synthetic-probe")
        self.assertIn(1, seen.tasks)
        code, text = self.report()
        self.assertEqual(code, 1, text)

    def test_control(self):
        self.access("access.log", (200, "/"), (0, "/login?synthetic-probe"))
        self.assertEqual(self.report()[0], 0)
        self.access("access.log", (200, "/"), (1, "/reading/test/x"), (0, "/login?synthetic-probe"))
        self.assertEqual(self.report()[0], 1)

    def test_missing_rotations(self):
        self.access("access.log", (4, "/"), (0, "/login?synthetic-probe"))
        self.access("access.log.8", (200, "/"), (190, "/"))
        code, text = self.report()
        self.assertEqual(code, 1, text)


if __name__ == "__main__":
    unittest.main()
