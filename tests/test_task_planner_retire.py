"""Retiring automatic task planning on synthetic data; no production data or network."""

import json
from unittest.mock import patch

from models import Task, User, db
from models_task_planner import (
    TaskPlannerEntry,
    TaskPlannerEvent,
    TaskPlannerSeries,
    TaskPlannerStudent,
)
from services import task_planner as planner
from services import task_planner_retire as retire
from tests.test_followup import DAY
from tests.test_followup_assign import YESTERDAY, AssignBase


class RetireTest(AssignBase):
    def setUp(self):
        super().setUp()
        self.source = self.task(self.alpha, YESTERDAY, "pending", passage=1, test=1)
        self.series(self.alpha, self.source)
        db.session.add(
            TaskPlannerStudent(student_id=self.alpha.id, enabled=True, updated_by=self.staff_id)
        )
        self.ready = TaskPlannerEntry(
            student_id=self.beta.id,
            target_date=DAY,
            kind="reading_passage",
            title="合成待发阅读",
            selection_json="{}",
            prepared_json="{}",
            status="ready",
            created_by=self.staff_id,
            updated_by=self.staff_id,
        )
        db.session.add(self.ready)
        db.session.commit()

    def test_dry_run_reports_without_writing(self):
        result = retire.retire(self.staff_id)
        self.assertFalse(result["applied"])
        self.assertEqual(result["enabled_students"], [self.alpha.id])
        self.assertEqual([s["name"] for s in result["series"]], ["合成精读线"])
        self.assertEqual([e["id"] for e in result["entries"]], [self.ready.id])
        db.session.refresh(self.ready)
        self.assertEqual(self.ready.status, "ready")
        self.assertTrue(db.session.get(TaskPlannerStudent, self.alpha.id).enabled)

    def test_apply_cancels_everything_once_and_frees_old_auto_tasks(self):
        before = self.plan()["previous"]["tasks"][0]
        self.assertFalse(before["can_makeup"], "still part of an active line")
        result = retire.retire(self.staff_id, apply=True)
        self.assertTrue(result["applied"])
        self.assertFalse(db.session.get(TaskPlannerStudent, self.alpha.id).enabled)
        self.assertEqual({s.status for s in TaskPlannerSeries.query.all()}, {"cancelled"})
        statuses = {e.id: e.status for e in TaskPlannerEntry.query.all()}
        self.assertEqual(statuses[self.ready.id], "cancelled")
        self.assertIn("published", statuses.values(), "published arrangements stay as they were")
        db.session.refresh(self.source)
        self.assertEqual(self.source.status, "pending")
        self.assertEqual(Task.query.count(), 1)
        self.assertEqual(
            TaskPlannerEvent.query.filter_by(detail=retire.NOTE).count(), 2, "disable + cancel"
        )
        self.assertEqual(TaskPlannerEvent.query.filter_by(action="series_cancel").count(), 1)
        after = self.plan()["previous"]["tasks"][0]
        self.assertEqual((after["can_makeup"], after["label"]), (True, "没做"))
        event_count = TaskPlannerEvent.query.count()
        again = retire.retire(self.staff_id, apply=True)
        self.assertEqual(
            (again["enabled_students"], again["series"], again["entries"]), ([], [], [])
        )
        self.assertEqual(TaskPlannerEvent.query.count(), event_count)

    def test_series_only_cancellation_has_traceable_audit(self):
        TaskPlannerStudent.query.update({"enabled": False})
        self.ready.status = "cancelled"
        line = TaskPlannerSeries.query.one()
        line.version = 7
        db.session.commit()
        before_count = TaskPlannerEvent.query.count()

        result = retire.retire(self.staff_id, apply=True)

        self.assertEqual((result["enabled_students"], result["entries"]), ([], []))
        self.assertEqual(len(result["series"]), 1)
        self.assertEqual(TaskPlannerEvent.query.count(), before_count + 1)
        event = TaskPlannerEvent.query.filter_by(action="series_cancel").one()
        self.assertEqual((event.student_id, event.actor_id), (line.student_id, self.staff_id))
        self.assertIsNone(event.entry_id)
        self.assertEqual(
            json.loads(event.detail),
            {
                "reason": retire.NOTE,
                "series_id": line.id,
                "previous_status": "ready",
                "previous_version": 7,
                "status": "cancelled",
                "version": 8,
            },
        )

    def test_all_pending_states_cancel_but_published_and_cancelled_stay_unchanged(self):
        def values(row):
            return {column.name: getattr(row, column.name) for column in row.__table__.columns}

        for status in ("draft", "blocked", "failed", "cancelled"):
            db.session.add(
                TaskPlannerEntry(
                    student_id=self.beta.id,
                    target_date=DAY,
                    kind="reading_passage",
                    title="合成安排",
                    selection_json="{}",
                    prepared_json="{}",
                    status=status,
                    version=4,
                    last_error="合成旧记录",
                    created_by=self.staff_id,
                    updated_by=self.staff_id,
                )
            )
        db.session.commit()
        unchanged = {
            row.id: values(row)
            for row in TaskPlannerEntry.query.filter(
                TaskPlannerEntry.status.in_(("published", "cancelled"))
            ).all()
        }
        before_task = values(self.source)
        versions = {row.id: row.version for row in TaskPlannerEntry.query.all()}

        result = retire.retire(self.staff_id, apply=True)

        self.assertEqual(
            {row["status"] for row in result["entries"]}, {"draft", "ready", "blocked", "failed"}
        )
        for item in result["entries"]:
            row = db.session.get(TaskPlannerEntry, item["id"])
            self.assertEqual((row.status, row.last_error), ("cancelled", ""))
            self.assertEqual(row.version, versions[row.id] + 1)
            self.assertEqual(
                TaskPlannerEvent.query.filter_by(entry_id=row.id, action="cancel").count(), 1
            )
        for entry_id, before in unchanged.items():
            self.assertEqual(values(db.session.get(TaskPlannerEntry, entry_id)), before)
        db.session.refresh(self.source)
        self.assertEqual(values(self.source), before_task)

    def test_mid_transaction_failure_rolls_back_changes_and_audits(self):
        def snapshot():
            return {
                model.__tablename__: [
                    tuple(getattr(row, column.name) for column in model.__table__.columns)
                    for row in model.query.order_by(*model.__table__.primary_key.columns).all()
                ]
                for model in (
                    TaskPlannerStudent,
                    TaskPlannerSeries,
                    TaskPlannerEntry,
                    TaskPlannerEvent,
                    Task,
                )
            }

        before = snapshot()
        record_event = planner._event

        def fail_after_flush(*args, **kwargs):
            record_event(*args, **kwargs)
            db.session.flush()
            raise RuntimeError("synthetic failure after database writes")

        with patch.object(planner, "_event", side_effect=fail_after_flush):
            with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
                retire.retire(self.staff_id, apply=True)

        self.assertEqual(snapshot(), before)

    def test_requires_a_staff_account(self):
        student_user = User.query.filter_by(id=self.student_user_id).one()
        with self.assertRaises(planner.TaskPlannerError):
            retire.retire(student_user.id, apply=True)
        self.assertTrue(db.session.get(TaskPlannerStudent, self.alpha.id).enabled)
