"""Synthetic staff assignment -> token-bound practice -> completion regressions."""

import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jinja2 import FileSystemLoader

from config import Config

# The existing route harness imports app. Force its initial DB into memory too;
# every test then receives the harness's own empty SQLite database.
with patch.object(Config, "SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:"):
    from tests import test_task_assignment_routes as routes

from api.task_planner import task_planner_bp
from models import (
    ListeningTestSubmission,
    PlanItem,
    ReadingTestSubmission,
    StudentProfile,
    Task,
    db,
)
from services import task_daily_desk as desk
from services.exam_sprint import publish_snapshot
from services.exam_sprint_catalog import sprint_assignment_options
from services.exam_sprint_store import load_ninefen_document
from services.task_date_gate import beijing_today
from tests.test_exam_sprint_catalog import SprintCatalogFixture


class SprintAssignmentRouteTests(unittest.TestCase):
    def setUp(self):
        self.harness = routes.LegacyTaskAssignmentRouteTest()
        self.harness.setUp()
        self.addCleanup(self.harness.tearDown)
        env = patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("EXAM_SPRINT_STATE_DIR", None)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.fixture = SprintCatalogFixture(temporary.name)
        self.app = self.harness.app
        self.app.root_path = str(self.fixture.root)
        self.app.jinja_loader = FileSystemLoader(Path(__file__).resolve().parents[1] / "templates")
        for subject, rule, function in (
            (
                "reading",
                "/api/reading/test/<test_id>/submit",
                routes.app_module.api_reading_test_submit,
            ),
            (
                "listening",
                "/api/listening/jijing/<part_id>/submit",
                routes.app_module.api_listening_jijing_submit,
            ),
        ):
            self.app.add_url_rule(
                rule, endpoint=f"sprint_{subject}_submit", view_func=function, methods=["POST"]
            )
        self.options = sprint_assignment_options(self.fixture.root)

    def test_staff_picker_renders_both_verified_subjects_without_answers(self):
        self.harness._login()
        response = self.harness.client.get("/tasks")
        self.assertEqual(response.status_code, 200)
        markup = response.get_data(as_text=True)
        self.assertIn('data-listening-filter="exam_sprint"', markup)
        self.assertIn('label="7天热榜 · 阅读"', markup)
        for subject in ("reading", "listening"):
            self.assertIn(f'value="{self.options[subject][0]["id"]}"', markup)
        self.assertNotIn('"answer": "drum"', markup)

    def create(self, subject, **extra):
        row = self.options[subject][0]
        values = (
            {"reading_test_id": row["id"], "reading_passage_number": "3"}
            if subject == "reading"
            else {"listening_exercise_id": row["id"], "listening_resource_type": "jijing"}
        )
        values["date"] = beijing_today().isoformat()
        return self.harness._post(
            idempotency_key=f"sprint-{subject}", task_source=subject, detail="", **values, **extra
        )

    def test_teacher_assignments_bind_canonical_version_and_server_locked_passage(self):
        for subject in ("reading", "listening"):
            response = self.create(subject)
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        with self.app.app_context():
            reading, listening = Task.query.order_by(Task.id).all()
            self.assertEqual(reading.reading_test_id, self.options["reading"][0]["target_id"])
            self.assertEqual(reading.reading_passage_number, 1)
            self.assertEqual(
                listening.listening_exercise_id, self.options["listening"][0]["target_id"]
            )
            self.assertEqual(listening.listening_resource_type, "jijing")
            self.assertEqual(reading.category, "雅思-阅读-7天热榜")
            self.assertEqual(listening.category, "雅思-听力-7天热榜")
            self.assertTrue(reading.reading_access_token)
            self.assertTrue(listening.listening_access_token)

    def test_assignment_revalidates_current_media_before_any_task_write(self):
        item = self.fixture.item("listening")
        audio = next(
            asset for asset in item["mapping"]["assets"] if asset["filename"].endswith(".mp3")
        )
        (self.fixture.state / "assets" / audio["filename"]).unlink()
        response = self.create("listening")
        self.assertNotEqual(response.status_code, 200)
        with self.app.app_context():
            self.assertEqual(Task.query.count(), 0)

    def test_old_assigned_versions_complete_after_the_next_catalog_withdraws_them(self):
        for subject in ("reading", "listening"):
            response = self.create(subject)
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        newer = copy.deepcopy(self.fixture.snapshot)
        for groups in newer["subjects"].values():
            for group in groups:
                for row in group["items"]:
                    row["source_available"] = False
        publish_snapshot(self.fixture.state, newer)
        with self.app.app_context():
            tasks = Task.query.order_by(Task.id).all()
            bindings = [
                ("reading", tasks[0].id, tasks[0].reading_test_id, tasks[0].reading_access_token),
                (
                    "listening",
                    tasks[1].id,
                    tasks[1].listening_exercise_id,
                    tasks[1].listening_access_token,
                ),
            ]
        self.assert_bound_submissions(bindings)

    def test_daily_catalog_tasks_submit_through_existing_student_routes(self):
        self.app.config["TASK_PLANNER_ROOT"] = str(self.fixture.root)
        self.app.register_blueprint(task_planner_bp)
        self.harness._login()
        selections = []
        for subject in ("reading", "listening"):
            response = self.harness.client.get(
                "/api/task-planner/catalog", query_string={"kind": "exam_sprint_" + subject}
            )
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
            selections.append((subject, response.get_json()["items"][0]))

        with self.app.app_context():
            profile = StudentProfile.query.filter_by(full_name=self.harness.student_name).one()
            rows = [
                {
                    "id": "daily_sprint_" + subject,
                    "action": "new",
                    "student_id": profile.id,
                    "date": beijing_today().isoformat(),
                    "minutes": item["planned_minutes"],
                    "form": item["selection"]["form"],
                }
                for subject, item in selections
            ]
            checked = desk.preview(rows, self.harness.staff_id)
            self.assertEqual([row["status"] for row in checked], ["ok", "ok"], checked)
            results = desk.commit(
                rows,
                {row["id"]: row["_fingerprint"] for row in checked},
                self.harness.staff_id,
            )
            self.assertEqual(
                [row["status"] for row in results], ["published", "published"], results
            )
            bindings = []
            for (subject, item), result in zip(selections, results, strict=True):
                task = db.session.get(Task, result["task_id"])
                target = (
                    task.reading_test_id if subject == "reading" else task.listening_exercise_id
                )
                token = (
                    task.reading_access_token
                    if subject == "reading"
                    else task.listening_access_token
                )
                self.assertEqual(target, self.options[subject][0]["target_id"])
                self.assertTrue(token)
                self.assertEqual(task.planned_minutes, item["planned_minutes"])
                plan_item = db.session.get(PlanItem, task.plan_item_id)
                self.assertEqual((plan_item.resource_id, plan_item.access_token), (target, token))
                bindings.append((subject, task.id, target, token))

        # These newly exposed selections retain their assigned version after a refresh.
        newer = copy.deepcopy(self.fixture.snapshot)
        for groups in newer["subjects"].values():
            for group in groups:
                for row in group["items"]:
                    row["source_available"] = False
        publish_snapshot(self.fixture.state, newer)
        self.assert_bound_submissions(bindings)

    def assert_bound_submissions(self, bindings):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = str(self.harness.student_user_id)
            session["_fresh"] = True
        for subject, task_id, target, token in bindings:
            payload = load_ninefen_document(self.fixture.root, subject, target)
            groups = payload["passages"][0]["groups"] if subject == "reading" else payload["groups"]
            key = "questions" if subject == "reading" else "items"
            answers = {
                str(question["id"]): question["answer"]
                for group in groups
                for question in group[key]
            }
            route = (
                f"/api/reading/test/{target}/submit"
                if subject == "reading"
                else f"/api/listening/jijing/{target}/submit"
            )
            if subject == "reading":
                anonymous = self.app.test_client().post(
                    route, json={"task_id": task_id, "token": token, "answers": answers}
                )
                self.assertEqual(anonymous.status_code, 403)
            wrong = client.post(
                route, json={"task_id": task_id, "token": "wrong-token", "answers": answers}
            )
            self.assertEqual(wrong.status_code, 403)
            self.assertEqual(wrong.get_json()["error"], "invalid_token")
            response = client.post(
                route, json={"task_id": task_id, "token": token, "answers": answers}
            )
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
            self.assertTrue(response.get_json()["synced"])
            self.assertEqual(response.get_json()["result"]["correct"], 4)
        with self.app.app_context():
            self.assertEqual(
                [task.status for task in Task.query.order_by(Task.id)], ["done", "done"]
            )
            self.assertEqual(ReadingTestSubmission.query.count(), 1)
            self.assertEqual(ListeningTestSubmission.query.count(), 1)


if __name__ == "__main__":
    unittest.main()
