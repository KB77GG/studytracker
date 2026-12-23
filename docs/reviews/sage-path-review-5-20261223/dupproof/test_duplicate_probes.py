"""Observed behaviour at 5b7820ec. Passing means the edge case reproduces."""
import threading
from datetime import datetime, timedelta
from unittest.mock import patch

from services import mock_exam_duplicates as duplicates
from services import mock_exam_sitting as sitting
from tests.test_mock_exam_duplicates import DuplicateTest


class DuplicateProbes(DuplicateTest):
    def old_order(self):
        return self.order(self.other, [self.first])

    def apply_order(self, order):
        response = self.teacher.post(self.url() + "/duplicates", json=order)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.facts(self.first)["status"], "replaced")
        self.assertEqual(self.facts(self.other)["status"], "in_progress")
        return response.status_code

    def test_changed_back(self):
        order = self.old_order()
        before = duplicates._answered[self.first]
        for value in ("FALSE", "TRUE"):
            self.assertEqual(self.draft("listening", {"1": value}), 200)
        self.assertGreater(duplicates._answered[self.first], before)
        print("changed_back: saves=200,200 void=", self.apply_order(order))

    def test_arrived_before_void(self):
        order = self.old_order()
        ready, release = threading.Event(), threading.Event()
        original = sitting.begin_write
        result = []

        def pause_student_before_write():
            if threading.current_thread() is student:
                ready.set()
                release.wait(10)
            return original()

        def submit_draft():
            client = self.s.app.test_client()
            response = client.put(self.s.api_url + "/draft/listening", json={"answers": {"1": "FALSE"}})
            result.append((response.status_code, response.json.get("code")))

        student = threading.Thread(target=submit_draft)
        with patch.object(sitting, "begin_write", pause_student_before_write):
            student.start()
            try:
                self.assertTrue(ready.wait(5))
                code = self.apply_order(order)
            finally:
                release.set()
                student.join(15)
        self.assertFalse(student.is_alive())
        self.assertEqual(result, [(409, "duplicate")])
        print("arrived_first: void=", code, "student=", result)

    def test_writing_three_minutes_past_deadline(self):
        self.submit("listening")
        self.page("reading")
        self.submit("reading")
        self.page("writing")
        self.post("save-writing-draft", essay_task1="One two three", essay_task2="Four five six")
        now = datetime.utcnow()
        self.alter(self.first, writing_started_at=now - timedelta(minutes=63),
                   writing_deadline_at=now - timedelta(minutes=3))
        order = self.old_order()
        code = self.apply_order(order)
        self.assertEqual(self.facts(self.first)["writing_essay_task1"], "One two three")
        print("writing_elapsed: void=", code, "draft retained")
