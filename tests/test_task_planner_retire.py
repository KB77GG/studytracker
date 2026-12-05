"""Retiring automatic task planning on synthetic data; no production data or network."""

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
        after = self.plan()["previous"]["tasks"][0]
        self.assertEqual((after["can_makeup"], after["label"]), (True, "没做"))
        again = retire.retire(self.staff_id, apply=True)
        self.assertEqual(
            (again["enabled_students"], again["series"], again["entries"]), ([], [], [])
        )

    def test_requires_a_staff_account(self):
        student_user = User.query.filter_by(id=self.student_user_id).one()
        with self.assertRaises(planner.TaskPlannerError):
            retire.retire(student_user.id, apply=True)
        self.assertTrue(db.session.get(TaskPlannerStudent, self.alpha.id).enabled)
