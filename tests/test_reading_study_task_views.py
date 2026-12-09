"""Task website links, immutable results and legacy-write boundaries."""

import json

from models import Task, db
from services.reading_study_task_views import (
    assignment_url,
    manual_change_guard,
    practice_task_payload,
    task_report,
)
from services.web_practice_tasks import web_practice_required
from tests.test_reading_study_tasks import TaskFixture


class ReadingStudyTaskViewsTest(TaskFixture):
    def test_student_payload_reads_real_completion_even_with_stale_status(self):
        self.task.status = "done"
        self.task.completion_rate = 100
        db.session.commit()
        payload = practice_task_payload(self.task)
        self.assertEqual(payload["status"], "pending")
        self.assertEqual(payload["completion_rate"], 0)
        self.assertTrue(payload["can_write"])
        self.assertIn(f"task_id={self.task.id}", payload["url"])
        self.assertEqual(payload["category"], "精读")
        self.task_submit()
        self.assertEqual(practice_task_payload(self.task)["completion_rate"], 50)

    def test_parent_report_never_counts_skips_as_completed_or_exposes_tokens(self):
        self.task_submit(action="skip")
        report = task_report(self.task, include_items=True)
        self.assertFalse(report["completed"])
        self.assertEqual(report["summary"]["attempted_total"], 0)
        self.assertEqual(report["summary"]["pending_total"], 2)
        self.assertEqual(report["summary"]["skipped_total"], 1)
        self.assertEqual(report["items"][0]["result_status"], "unanswered")
        self.task_submit()
        report = task_report(self.task, include_items=True)
        self.assertEqual(report["summary"]["attempted_total"], 1)
        self.assertEqual(report["summary"]["skipped_total"], 0)
        self.assertEqual(report["accuracy_label"], "首次标注得分")
        self.assertIn("首次提交前看过解析", report["items"][0]["student_answer"])
        self.assertNotIn("test-task-token", json.dumps(report))
        self.assertNotIn("first_result_json", json.dumps(report))

    def test_generic_edits_can_update_notes_but_never_rewrite_student_or_results(self):
        with self.app.test_request_context():
            self.assertIsNone(manual_change_guard(self.task, {"note": "Teacher note"}))
            self.assertIsNone(
                manual_change_guard(self.task, {"status": "pending", "accuracy": "0"})
            )
            for data in (
                {"status": "done"},
                {"completion_rate": 100},
                {"accuracy": 100},
                {"student_name": "Another student"},
                {"date": "2099-01-01"},
                {"category": "Custom"},
            ):
                response, status = manual_change_guard(self.task, data)
                self.assertEqual(status, 409)
                self.assertEqual(response.json["error"], "reading_study_managed")
            self.assertEqual(manual_change_guard(self.task.plan_item)[1], 409)
            self.assertIsNone(manual_change_guard(Task(grading_mode="custom")))

    def test_invalid_link_still_blocks_generic_completion_and_requests_website(self):
        self.assertIn("/reading/study/", assignment_url(self.task))
        self.task.plan_item.access_token = "different-token"
        db.session.commit()
        self.assertIsNone(assignment_url(self.task))
        self.assertIsNone(practice_task_payload(self.task))
        self.assertEqual(web_practice_required(self.task)["error"], "web_practice_required")
        self.assertIsNone(web_practice_required(self.task)["web_practice"]["url"])
