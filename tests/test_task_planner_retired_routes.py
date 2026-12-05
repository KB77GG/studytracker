"""Retired planner writes stay closed while shared manual assignment stays usable."""

from unittest.mock import patch

from flask import g
from sqlalchemy import select

from api.task_daily_desk import task_daily_desk_bp
from models import PlanItem, StudyPlan, Task, db
from models_task_planner import (
    TaskPlannerEntry,
    TaskPlannerEvent,
    TaskPlannerRecoveryDecision,
    TaskPlannerSeries,
    TaskPlannerSeriesItem,
    TaskPlannerStudent,
)
from services.task_planner_retire import retire
from tests.task_progress_support import NOW
from tests.test_followup import DAY
from tests.test_followup_assign import YESTERDAY, AssignBase
from tests.test_task_planner import PlannerFixture


class RetiredRouteTest(PlannerFixture):
    def snapshot(self):
        models = (
            TaskPlannerStudent,
            TaskPlannerSeries,
            TaskPlannerSeriesItem,
            TaskPlannerEntry,
            TaskPlannerEvent,
            TaskPlannerRecoveryDecision,
            Task,
            StudyPlan,
            PlanItem,
        )
        return {
            model.__tablename__: db.session.execute(select(model.__table__)).all()
            for model in models
        }

    def test_all_registered_planner_writes_are_gone_without_database_changes(self):
        row = self.ready()
        before = self.snapshot()
        routes = [
            rule
            for rule in self.app.url_map.iter_rules()
            if rule.endpoint.startswith("task_planner.")
            and rule.methods.intersection({"POST", "PATCH", "DELETE"})
        ]
        self.assertTrue(routes)
        for actor in (self.staff_id, self.teacher_id, self.admin_id):
            self.login(actor)
            headers = self.csrf_headers()
            for rule in routes:
                path = str(rule)
                for name in rule.arguments:
                    path = path.replace(f"<int:{name}>", str(row.id))
                for method in rule.methods.intersection({"POST", "PATCH", "DELETE"}):
                    with self.subTest(actor=actor, method=method, path=path):
                        response = self.client.open(
                            path, method=method, json={"version": row.version}, headers=headers
                        )
                        self.assertEqual(response.status_code, 410, response.get_json())
                        self.assertEqual(response.get_json()["error"], "retired")
                        self.assertEqual(self.snapshot(), before)

    def test_retirement_cannot_be_undone_by_old_enable_create_or_publish_requests(self):
        row = self.ready()
        self.login()
        headers = self.csrf_headers()
        retire(self.staff_id, apply=True)
        before = self.snapshot()
        requests = (
            (f"/api/task-planner/students/{self.student_id}/enable", {"enabled": True}),
            ("/api/task-planner/entries", self.data()),
            (f"/api/task-planner/entries/{row.id}/confirm", {"version": row.version}),
            (f"/api/task-planner/entries/{row.id}/publish", {"version": row.version}),
        )
        for path, payload in requests:
            with self.subTest(path=path):
                response = self.client.post(path, json=payload, headers=headers)
                self.assertEqual(response.status_code, 410)
        self.assertEqual(self.snapshot(), before)
        bootstrap = self.client.get("/api/task-planner/bootstrap").get_json()
        self.assertTrue(bootstrap["retired"])
        self.assertIn("已停用", bootstrap["schedule_label"])
        page = self.client.get("/task-planner")
        self.assertEqual((page.status_code, page.headers["Location"]), (302, "/followup"))


class RetiredSharedAssignmentTest(AssignBase):
    def setUp(self):
        super().setUp()
        self.app.register_blueprint(task_daily_desk_bp)
        self.now = patch("services.task_date_gate.beijing_now", return_value=NOW)
        self.board_now = patch("services.followup_board.beijing_now", return_value=NOW)
        self.planner_now = patch("services.task_planner.beijing_now", return_value=NOW)
        self.now.start()
        self.board_now.start()
        self.planner_now.start()

    def tearDown(self):
        self.planner_now.stop()
        self.board_now.stop()
        self.now.stop()
        super().tearDown()

    def post(self, path, payload, headers):
        response = self.client.post(path, json=payload, headers=headers)
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_catalog_makeup_next_and_daily_manual_publish_survive_retirement(self):
        source = self.task(self.alpha, YESTERDAY, "pending", passage=1, test=1)
        self.series(self.alpha, source)
        partial = self.task(self.beta, YESTERDAY, "pending", passage=1, test=3)
        partial.actual_seconds = 300
        db.session.commit()
        self.series(self.beta, partial, key="synthetic_retired_beta")
        retire(self.staff_id, apply=True)
        with self.client.session_transaction() as session:
            session["_user_id"], session["_fresh"] = str(self.staff_id), True
        g.pop("_login_user", None)
        headers = {"X-CSRF-Token": self.client.get("/api/followup/board").get_json()["csrf_token"]}
        catalog = self.client.get("/api/task-planner/catalog?kind=reading_passage")
        self.assertEqual(catalog.status_code, 200)
        self.assertTrue(catalog.get_json()["ok"])
        planned = self.post(
            "/api/followup/assign/plan",
            {"student_ids": [self.alpha.id, self.beta.id], "date": DAY.isoformat()},
            headers,
        )["students"]
        self.assertTrue(planned[0]["previous"]["tasks"][0]["can_makeup"])
        self.assertEqual(len(planned[1]["next"]), 1)
        makeup = self.makeup_row(source)
        checked = self.post("/api/followup/assign/preview", {"rows": [makeup]}, headers)["rows"]
        self.assertEqual(checked[0]["status"], "ok", checked)
        published = self.post(
            "/api/followup/assign/commit",
            {"rows": [makeup], "fingerprints": {makeup["id"]: checked[0]["fingerprint"]}},
            headers,
        )
        self.assertEqual(published["results"][0]["status"], "published")
        custom = {
            "id": "retired_manual_001",
            "action": "new",
            "student_id": self.beta.id,
            "date": DAY.isoformat(),
            "minutes": 15,
            "form": {"source": "custom", "category": "口语练习", "detail": "合成课堂讨论"},
        }
        checked = self.post("/api/task-daily/preview", {"rows": [custom]}, headers)["rows"]
        self.assertEqual(checked[0]["status"], "ok", checked)
        result = self.post(
            "/api/task-daily/commit",
            {"rows": [custom], "fingerprints": {custom["id"]: checked[0]["fingerprint"]}},
            headers,
        )
        self.assertEqual(result["results"][0]["status"], "published")
        self.assertEqual(Task.query.count(), 4)
        db.session.refresh(source)
        self.assertEqual(source.status, "pending")
        self.assertEqual({r.status for r in TaskPlannerSeries.query.all()}, {"cancelled"})
