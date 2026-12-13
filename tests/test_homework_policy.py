"""Assignment windows and the one-time upgrade on a legacy SQLite database."""

import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import create_engine, inspect

from services.homework_migration import ensure_homework_schema
from services.homework_policy import assignment_group, assignment_note
from services.task_date_gate import (
    SHANGHAI,
    TaskDateGateError,
    assert_task_write_allowed,
    bounded_task_session_end,
    task_date_access,
)
from services.task_planner_recovery import _source_still_open


class HomeworkMigrationTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 13, 3, tzinfo=SHANGHAI)
        self.engine = create_engine("sqlite:///:memory:")
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as conn:
            for statement in (
                "CREATE TABLE user (id INTEGER PRIMARY KEY, role TEXT)",
                "INSERT INTO user VALUES (1,'teacher'),(2,'assistant'),(3,'admin')",
                """CREATE TABLE study_plan (id INTEGER PRIMARY KEY, plan_date DATE,
                   published_by INTEGER, created_by INTEGER, is_deleted INTEGER DEFAULT 0)""",
                """INSERT INTO study_plan VALUES
                   (1,'2026-12-13',1,2,0),(2,'2026-12-11',1,1,0),(3,'2026-12-14',1,1,1)""",
                """CREATE TABLE plan_item (id INTEGER PRIMARY KEY, plan_id INTEGER,
                   is_deleted INTEGER DEFAULT 0)""",
                """INSERT INTO plan_item VALUES
                   (1,1,0),(2,1,0),(3,1,0),(4,2,0),(5,3,0),(6,1,0),(7,1,1)""",
                """CREATE TABLE task (id INTEGER PRIMARY KEY, date TEXT, created_by INTEGER,
                   plan_item_id INTEGER, assignment_idempotency_key TEXT, status TEXT,
                   cancelled_at TEXT, grading_mode TEXT, note TEXT)""",
                """INSERT INTO task (id,date,created_by,plan_item_id,assignment_idempotency_key,status) VALUES
                   (1,'2026-12-11',1,NULL,NULL,'pending'),
                   (2,'2026-12-12',1,NULL,NULL,'progress'),
                   (3,'2026-12-13',1,1,NULL,'pending'),
                   (4,'2026-12-13',2,2,NULL,'pending'),
                   (5,'2026-12-14',1,NULL,NULL,'pending'),
                   (6,'2026-12-13',3,NULL,'daily:makeup:x','pending'),
                   (7,'2026-12-13',3,NULL,NULL,'pending'),
                   (8,'2026-12-13',1,4,NULL,'pending'),
                   (9,'2026-12-13',1,5,NULL,'pending'),
                   (10,'2026-12-13',1,6,NULL,'cancelled'),
                   (11,'2026-12-13',1,7,NULL,'pending'),
                   (12,'2026-12-13',99,NULL,NULL,'pending')""",
                """INSERT INTO task (id,date,created_by,grading_mode,note) VALUES
                   (13,'2026-12-13',1,'question_type_practice','学生自主题型专项')""",
            ):
                conn.exec_driver_sql(statement)

    def roles(self, table):
        with self.engine.connect() as conn:
            return dict(conn.exec_driver_sql(f"SELECT id, homework_role FROM {table}").all())

    def test_cutover_at_three_preserves_expired_rows_and_mixed_authors(self):
        self.assertEqual(ensure_homework_schema(self.engine, self.now), (6, 3))
        self.assertEqual(
            self.roles("task"),
            {
                1: None,
                2: None,
                3: "teacher",
                4: "assistant",
                5: "teacher",
                6: "assistant",
                7: "teacher",
                8: None,
                9: None,
                10: None,
                11: None,
                12: None,
                13: "self",
            },
        )
        self.assertEqual(
            self.roles("plan_item"),
            {
                1: "teacher",
                2: "assistant",
                3: "teacher",
                4: None,
                5: None,
                6: None,
                7: None,
            },
        )
        frozen = self.roles("task")
        with self.engine.begin() as conn:
            conn.exec_driver_sql("UPDATE user SET role='assistant' WHERE id=1")
        self.assertEqual(ensure_homework_schema(self.engine, self.now - timedelta(days=2)), (0, 0))
        self.assertEqual(self.roles("task"), frozen)

    def test_yesterday_is_included_up_to_the_last_second(self):
        ensure_homework_schema(self.engine, self.now - timedelta(seconds=1))
        self.assertIsNone(self.roles("task")[1])
        self.assertEqual(self.roles("task")[2], "teacher")

    def test_failure_rolls_back_columns_and_can_be_retried(self):
        with patch("services.homework_migration._snapshot", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                ensure_homework_schema(self.engine, self.now)
        for table in ("task", "plan_item"):
            self.assertNotIn(
                "homework_role", {c["name"] for c in inspect(self.engine).get_columns(table)}
            )
        self.assertEqual(ensure_homework_schema(self.engine, self.now), (6, 3))


class HomeworkWindowTest(unittest.TestCase):
    def setUp(self):
        self.teacher = SimpleNamespace(date="2026-12-27", homework_role="teacher", status="pending")
        self.cutoff = datetime(2027, 1, 3, 3, tzinfo=SHANGHAI)

    def test_week_crosses_year_and_bounds_timer_and_makeup(self):
        teacher = self.teacher
        self.assertEqual(assignment_group(teacher, "assistant"), "teacher")
        self.assertEqual(assignment_note(teacher), "老师布置 · 7 天有效 · 01月03日 03:00 截止")
        self.assertEqual(task_date_access(teacher, self.cutoff - timedelta(days=8)).state, "future")
        active = assert_task_write_allowed(teacher, self.cutoff - timedelta(days=3))
        self.assertFalse(active.is_grace_period)
        before = self.cutoff - timedelta(seconds=1)
        self.assertTrue(assert_task_write_allowed(teacher, before).is_grace_period)
        self.assertTrue(_source_still_open([(None, teacher)], before))
        self.assertFalse(_source_still_open([(None, teacher)], self.cutoff))
        with self.assertRaises(TaskDateGateError) as raised:
            assert_task_write_allowed(teacher, self.cutoff)
        self.assertIn("01月03日 03:00", raised.exception.message)
        self.assertEqual(
            bounded_task_session_end(teacher, before, self.cutoff + timedelta(hours=1)),
            datetime(2027, 1, 2, 19),
        )

    def test_only_a_weekly_snapshot_gets_seven_days(self):
        for role in ("assistant", "self", None):
            task = SimpleNamespace(
                date=self.teacher.date, homework_role=role, creator=SimpleNamespace(role="teacher")
            )
            deadline = self.cutoff - timedelta(days=6)
            self.assertTrue(task_date_access(task, deadline - timedelta(seconds=1)).can_write)
            self.assertFalse(task_date_access(task, deadline).can_write)
            self.assertNotIn("7 天", assignment_note(task))
        for prefix in ("daily:new:", "daily:makeup:", "planner:"):
            self.assertEqual(
                assignment_group(SimpleNamespace(assignment_idempotency_key=prefix + "x"), "admin"),
                "assistant",
            )

    def test_workflow_permissions_still_apply(self):
        self.teacher.status = "done"
        inside = self.cutoff - timedelta(days=2)
        self.assertTrue(task_date_access(self.teacher, inside).read_only)
        self.assertTrue(
            task_date_access(self.teacher, inside, allow_completed_today=True).can_write
        )
        self.assertTrue(
            task_date_access(self.teacher, self.cutoff, allow_completed_today=True).read_only
        )
        self.teacher.status = "submitted"
        self.assertEqual(task_date_access(self.teacher, inside).workflow_status, "submitted")
        self.assertTrue(task_date_access(self.teacher, self.cutoff).read_only)
