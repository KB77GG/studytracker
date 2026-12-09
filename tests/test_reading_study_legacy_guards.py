"""Legacy APIs cannot mutate Reading Study bindings or bypass sentence submissions."""

import time
from unittest.mock import patch

import jwt

from api.miniprogram import mp_bp
from api.students import api_bp
from models import PlanEvidence, PlanItem, PlanItemSession, StudyPlan, Task, User, db
from tests.task_progress_support import NOW, ProgressFixture


class ReadingStudyLegacyGuardsTest(ProgressFixture):
    def setUp(self):
        super().setUp()
        self.app.register_blueprint(mp_bp)
        self.app.register_blueprint(api_bp)
        db.session.get(User, self.staff_id).role = User.ROLE_TEACHER
        self.clock = patch("services.task_date_gate._local_now", return_value=NOW)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        plan = StudyPlan(
            student_id=self.alpha.id,
            plan_date=NOW.date(),
            status=StudyPlan.STATUS_PUBLISHED,
            created_by=self.staff_id,
        )
        self.item = PlanItem(
            plan=plan,
            exam_system="雅思",
            module="阅读",
            task_name="合成精读任务",
            resource_type="reading_study",
            resource_id="synthetic_p1",
            access_token="synthetic-task-token",
        )
        self.task = Task(
            plan_item=self.item,
            created_by=self.staff_id,
            student_name=self.alpha.full_name,
            date=NOW.date().isoformat(),
            category="雅思-阅读-精读",
            detail="合成精读任务",
            grading_mode="reading_study",
            question_ids="frozen-snapshot-sentinel",
            reading_access_token="synthetic-task-token",
        )
        db.session.add(self.task)
        db.session.commit()

    def headers(self, user_id):
        stamp = int(time.time())
        token = jwt.encode(
            {"sub": str(user_id), "iat": stamp, "exp": stamp + 3600},
            self.app.config["SECRET_KEY"],
            algorithm="HS256",
        )
        return {"Authorization": f"Bearer {token}"}

    def snapshot(self):
        return {
            model.__tablename__: {
                column.name: getattr(row, column.name) for column in model.__table__.columns
            }
            for model, row in ((Task, self.task), (PlanItem, self.item))
        }

    def test_mini_teacher_edit_cannot_change_article_date_or_any_frozen_fields(self):
        original = self.snapshot()
        for route in ("homework", "homework/quick-practice"):
            response = self.client.patch(
                f"/api/miniprogram/teacher/{route}/{self.task.id}",
                json={"source_type": "custom", "detail": "Replaced", "date": "2026-12-02"},
                headers=self.headers(self.staff_id),
            )
            self.assertEqual(response.status_code, 409, response.json)
            self.assertEqual(response.json["error"], "reading_study_managed")
            self.assertEqual(self.snapshot(), original)

    def test_mini_teacher_authorization_precedes_resource_guard(self):
        route = f"/api/miniprogram/teacher/homework/{self.task.id}"
        self.assertEqual(self.client.patch(route, json={}).status_code, 401)
        self.assertEqual(
            self.client.patch(
                route, json={}, headers=self.headers(self.student_user_id)
            ).status_code,
            403,
        )
        other = User(
            username="other-synthetic-teacher", password_hash="test", role=User.ROLE_TEACHER
        )
        db.session.add(other)
        db.session.commit()
        response = self.client.patch(route, json={}, headers=self.headers(other.id))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json["error"], "forbidden_task")

    def test_student_generic_actions_cannot_submit_reset_time_or_add_evidence(self):
        original = self.snapshot()
        for action in ("timer/start", "submit", "reset", "evidence"):
            response = self.client.post(
                f"/api/v1/students/plan-items/{self.item.id}/{action}",
                json={"manual_minutes": 30, "comment": "bypass", "text": "bypass"},
                headers=self.headers(self.student_user_id),
            )
            self.assertEqual(response.status_code, 409, response.json)
            self.assertEqual(response.json["error"], "reading_study_managed")
            self.assertEqual(self.snapshot(), original)
        self.assertEqual(PlanItemSession.query.count(), 0)
        self.assertEqual(PlanEvidence.query.count(), 0)

    def test_student_ownership_is_checked_before_resource_guard(self):
        route = f"/api/v1/students/plan-items/{self.item.id}/submit"
        self.assertEqual(self.client.post(route, json={}).status_code, 401)
        response = self.client.post(route, json={}, headers=self.headers(self.beta.user_id))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json["error"], "forbidden")

    def test_ordinary_task_still_supports_teacher_edit_and_student_submission(self):
        self.task.grading_mode = "manual"
        self.task.question_ids = None
        self.item.resource_type = "custom"
        db.session.commit()
        response = self.client.patch(
            f"/api/miniprogram/teacher/homework/{self.task.id}",
            json={"detail": "Edited ordinary task", "category": "自定义"},
            headers=self.headers(self.staff_id),
        )
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(self.task.detail, "Edited ordinary task")
        response = self.client.post(
            f"/api/v1/students/plan-items/{self.item.id}/submit",
            json={"manual_minutes": 20},
            headers=self.headers(self.student_user_id),
        )
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(self.item.student_status, PlanItem.STUDENT_SUBMITTED)
