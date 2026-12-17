"""owner_filter must select exactly the tasks owns() accepts, through indexed lookups."""

import random
import unittest
from datetime import date, datetime

from flask import Flask
from sqlalchemy import event, text

from models import PlanItem, StudentProfile, StudyPlan, Task, User, db
from services.practice_access import OWNER_INDEX, ensure_owner_index, owner_filter, owns


class PracticeOwnerFilterTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:", SQLALCHEMY_TRACK_MODIFICATIONS=False
        )
        db.init_app(self.app)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.staff = User(username="owner-staff", password_hash="x", role="teacher")
        db.session.add(self.staff)
        db.session.flush()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()

    def profile(self, name, deleted=False):
        row = StudentProfile(full_name=name, is_deleted=deleted)
        db.session.add(row)
        db.session.flush()
        return row

    def item(self, profile, day, *, plan_deleted=False, item_deleted=False):
        plan = StudyPlan.query.filter_by(student_id=profile.id, plan_date=day).one_or_none()
        if plan is None:
            plan = StudyPlan(
                student_id=profile.id, plan_date=day, created_by=self.staff.id, is_deleted=False
            )
            db.session.add(plan)
            db.session.flush()
        plan.is_deleted = plan.is_deleted or plan_deleted
        row = PlanItem(
            plan_id=plan.id,
            exam_system="ielts",
            module="listening",
            task_name="synthetic",
            is_deleted=item_deleted,
        )
        db.session.add(row)
        db.session.flush()
        return row.id

    def task(self, name, *, item=None, bound=None, cancelled=False):
        row = Task(
            date="2026-12-17",
            student_name=name,
            category="synthetic",
            plan_item_id=item,
            practice_student_id=bound.id if bound else None,
            cancelled_at=datetime(2026, 12, 1) if cancelled else None,
        )
        db.session.add(row)
        db.session.flush()
        return row.id

    def selected(self, profile, *, cancelled=False):
        query = Task.query.filter(owner_filter(profile))
        if cancelled:
            query = query.execution_options(include_cancelled_tasks=True)
        return {row.id for row in query}

    def expected(self, profile):
        rows = Task.query.execution_options(include_cancelled_tasks=True).all()
        return {row.id for row in rows if owns(row, profile)}

    def test_each_ownership_rule(self):
        a, b = self.profile("合成甲"), self.profile("合成乙")
        twin1, twin2 = self.profile("同名丙"), self.profile("同名丙")
        gone = self.profile("已删丁", deleted=True)
        shadowed = self.profile("合成戊")
        self.profile("合成戊", deleted=True)
        day, other_day = date(2026, 12, 17), date(2026, 12, 18)
        a_item, b_item = self.item(a, day), self.item(b, day)
        own = {
            a: {
                self.task("任意", item=a_item),
                self.task("任意", item=a_item, bound=a),
                self.task("合成甲", bound=a),
                self.task("合成甲"),
                self.task("合成甲", bound=a, cancelled=True),
            },
            b: {
                self.task("合成甲", item=b_item),
                self.task("合成甲", bound=b),
            },
        }
        nobody = [
            self.task("合成甲", item=a_item, bound=b),
            self.task("合成甲", item=self.item(a, day, item_deleted=True)),
            self.task("合成甲", item=self.item(a, other_day, plan_deleted=True)),
            self.task("合成甲", item=987654, bound=a),
            self.task("同名丙"),
            self.task("合成戊"),
            self.task("已删丁"),
        ]
        db.session.commit()
        cancelled = max(own[a])
        self.assertEqual(self.selected(a, cancelled=True), own[a])
        self.assertEqual(self.selected(a), own[a] - {cancelled})
        self.assertEqual(self.selected(b), own[b])
        for profile in (twin1, twin2, gone, shadowed):
            self.assertEqual(self.selected(profile, cancelled=True), set())
        for task_id in nobody:
            self.assertFalse(any(task_id in self.selected(p) for p in (a, b, twin1, shadowed)))
        self.assertEqual(Task.query.filter(owner_filter(None)).count(), 0)

    def test_matches_owns_on_mixed_synthetic_history(self):
        rng = random.Random(20261217)
        names = ["甲", "乙", "丙", "丙", "丁", "戊"]
        profiles = [self.profile(name, deleted=index == 4) for index, name in enumerate(names)]
        days = [date(2026, 12, day) for day in range(1, 8)]
        items = [
            self.item(
                rng.choice(profiles),
                rng.choice(days),
                plan_deleted=rng.random() < 0.1,
                item_deleted=rng.random() < 0.1,
            )
            for _ in range(40)
        ]
        for _ in range(400):
            self.task(
                rng.choice(names + ["无人"]),
                item=rng.choice(items + [None, None, 424242]),
                bound=rng.choice(profiles + [None, None]),
                cancelled=rng.random() < 0.05,
            )
        db.session.commit()
        for profile in profiles:
            with self.subTest(profile=profile.id):
                self.assertEqual(self.selected(profile, cancelled=True), self.expected(profile))

    def query_plan(self, query):
        # Capture the SQL the ORM really sends, cancelled-task criteria included.
        sent = []

        def capture(_conn, _cursor, statement, parameters, _context, _many):
            sent.append((statement, parameters))

        event.listen(db.engine, "before_cursor_execute", capture)
        try:
            query.all()
        finally:
            event.remove(db.engine, "before_cursor_execute", capture)
        statement, parameters = sent[-1]
        raw = db.engine.raw_connection()
        try:
            rows = raw.cursor().execute("EXPLAIN QUERY PLAN " + statement, parameters)
            return [row[-1] for row in rows]
        finally:
            raw.close()

    def test_lookups_start_from_the_student_not_the_table(self):
        a = self.profile("合成甲")
        self.task("合成甲", item=self.item(a, date(2026, 12, 17)), bound=a)
        db.session.commit()
        sql = db.session.execute(
            text("SELECT sql FROM sqlite_master WHERE name = :name"), {"name": OWNER_INDEX}
        ).scalar()
        self.assertIn("WHERE practice_student_id IS NOT NULL", sql)
        for query in (
            Task.query.filter(owner_filter(a)),
            Task.query.filter(owner_filter(a), Task.date == "2026-12-17"),
        ):
            plan = self.query_plan(query)
            with self.subTest(plan=plan):
                self.assertIn(OWNER_INDEX, " ".join(plan))
                self.assertFalse([step for step in plan if step.startswith("SCAN")])
                self.assertFalse([step for step in plan if "CORRELATED" in step])
                for step in plan:
                    if "_is_deleted" in step or "_cancelled_at" in step:
                        # Only a point lookup of an id the subquery already chose.
                        self.assertIn("rowid=?", step)

    def test_existing_database_gains_index_once(self):
        db.session.execute(text(f"DROP INDEX {OWNER_INDEX}"))
        db.session.commit()
        ensure_owner_index(db.engine)
        ensure_owner_index(db.engine)
        names = {
            row[0]
            for row in db.session.execute(
                text("SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'task'")
            )
        }
        self.assertIn(OWNER_INDEX, names)

    def test_database_without_the_column_is_left_alone(self):
        db.session.remove()
        db.drop_all()
        with db.engine.begin() as conn:
            conn.execute(text("CREATE TABLE task (id INTEGER PRIMARY KEY, student_name TEXT)"))
        ensure_owner_index(db.engine)
        with db.engine.begin() as conn:
            found = conn.execute(
                text("SELECT name FROM sqlite_master WHERE name = :name"), {"name": OWNER_INDEX}
            ).first()
            conn.execute(text("DROP TABLE task"))
        self.assertIsNone(found)


if __name__ == "__main__":
    unittest.main()
