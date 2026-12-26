"""The visibility audit counts each category on a synthetic file and never writes to it."""

import hashlib
import sqlite3
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from flask import Flask

from models import PlanItem, StudentProfile, StudyPlan, Task, User, db
from scripts.audit_practice_task_visibility import (
    MOVED,
    NARROWED,
    NOBODY,
    SAME,
    audit,
)


class TaskVisibilityAuditTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "copy.db"
        app = Flask(__name__)
        app.config.update(
            SQLALCHEMY_DATABASE_URI=f"sqlite:///{self.path}", SQLALCHEMY_TRACK_MODIFICATIONS=False
        )
        db.init_app(app)
        with app.app_context():
            db.create_all()
            self.ids = self.populate()
            db.session.remove()
            db.engine.dispose()

    def populate(self):
        staff = User(username="audit-staff", password_hash="x", role="teacher")
        db.session.add(staff)
        db.session.flush()

        def profile(name, deleted=False):
            row = StudentProfile(full_name=name, is_deleted=deleted)
            db.session.add(row)
            db.session.flush()
            return row

        def item(owner, deleted=False):
            plan = StudyPlan(
                student_id=owner.id, plan_date=date(2026, 12, 1 + owner.id), created_by=staff.id
            )
            db.session.add(plan)
            db.session.flush()
            row = PlanItem(
                plan_id=plan.id,
                exam_system="ielts",
                module="reading",
                task_name="t",
                is_deleted=deleted,
            )
            db.session.add(row)
            db.session.flush()
            return row.id

        def task(name, plan_item=None, bound=None, cancelled=False):
            row = Task(
                date="2026-12-17",
                student_name=name,
                category="c",
                plan_item_id=plan_item,
                practice_student_id=bound.id if bound else None,
                cancelled_at=datetime(2026, 12, 1) if cancelled else None,
            )
            db.session.add(row)
            db.session.flush()
            return row.id

        a, b = profile("甲"), profile("乙")
        twin, _twin = profile("丙"), profile("丙")
        gone = profile("丁", deleted=True)
        profile("戊")
        profile("戊", deleted=True)
        renamed = profile("己")
        ids = {
            SAME: task("甲"),
            "shared": task("丙"),
            NARROWED: task("丙", bound=twin),
            MOVED: task("甲", plan_item=item(b)),
            "renamed": task("旧名", plan_item=item(renamed)),
            "item": task("甲", plan_item=item(a, deleted=True)),
            "dangling": task("甲", plan_item=987654),
            "bound": task("甲", bound=gone),
            "namesake": task("戊"),
            NOBODY: task("无人"),
        }
        task("甲", cancelled=True)
        db.session.commit()
        return ids

    def digest(self):
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    def test_categories_and_read_only(self):
        before = self.digest()
        report = audit(str(self.path), ids=5)
        self.assertEqual(self.digest(), before)
        self.assertEqual(report["tasks"], 10)
        self.assertEqual(
            report["categories"],
            {
                SAME: 1,
                NARROWED: 1,
                MOVED: 2,
                NOBODY: 1,
                "hidden: name shared by profiles in use": 1,
                "hidden: name shared with a deleted profile": 1,
                "hidden: plan item deleted": 1,
                "hidden: plan link points to a missing plan item": 1,
                "hidden: bound to a missing or deleted profile": 1,
            },
        )
        moved = sorted(report["examples"][MOVED])
        self.assertEqual([found.task for found in moved], [self.ids[MOVED], self.ids["renamed"]])
        self.assertEqual([len(found.named) for found in moved], [1, 0])  # who had it until now
        self.assertEqual(report["students"][NARROWED], 2)
        [narrowed] = report["examples"][NARROWED]
        self.assertEqual((narrowed.date, narrowed.plan), ("2026-12-17", None))
        self.assertEqual(narrowed.owner, min(narrowed.named))
        self.assertFalse(any(audit(str(self.path))["examples"].values()))

    def test_database_from_before_the_new_column(self):
        # Rebuild task as production had it before W0, without practice_student_id.
        conn = sqlite3.connect(self.path)
        try:
            keep = ", ".join(
                row[1]
                for row in conn.execute("PRAGMA table_info(task)")
                if row[1] != "practice_student_id"
            )
            conn.execute("PRAGMA legacy_alter_table = ON")
            conn.execute("ALTER TABLE task RENAME TO task_before")
            conn.execute(f"CREATE TABLE task AS SELECT {keep} FROM task_before")
            conn.execute("DROP TABLE task_before")
            conn.execute("DROP TABLE practice_round")
            conn.execute("UPDATE task SET listening_resource_type = 'jijing' WHERE id % 2")
            conn.commit()
        finally:
            conn.close()
        report = audit(str(self.path))
        self.assertEqual(report["tasks"], 10)
        # Without bindings the bound rows fall back to the name rule.
        self.assertEqual(report["categories"][SAME], 2)
        self.assertNotIn(NARROWED, report["categories"])


if __name__ == "__main__":
    unittest.main()
