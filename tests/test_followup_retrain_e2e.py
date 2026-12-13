"""Follow-up review through real routes and student grading on disposable data."""

import unittest

from models import AuditLogEntry, StudentProfile, Task, db
from models_followup import FollowupStudent
from services.teacher_homework_progress import makeup_status_labels
from tests.recovery_e2e_support import RecoverySandbox


class FollowupRetrainJourneyTest(unittest.TestCase):
    def setUp(self):
        self.s = RecoverySandbox()
        self.addCleanup(self.s.close)
        with self.s.app.app_context():
            db.session.add(FollowupStudent(student_id=self.s.student_id))
            db.session.commit()

    def check(self, rows):
        return self.s.staff("/api/followup/assign/preview", {"rows": rows})["rows"]

    def publish(self, rows):
        checked = self.check(rows)
        self.assertTrue(all(row["status"] == "ok" for row in checked), checked)
        payload = {
            "rows": rows,
            "fingerprints": {row["id"]: row["fingerprint"] for row in checked},
        }
        result = self.s.staff("/api/followup/assign/commit", payload)["results"]
        self.assertTrue(all(row["status"] == "published" for row in result), result)
        return result, payload

    def reading(self, draft):
        return {
            "id": draft,
            "action": "new",
            "student_id": self.s.student_id,
            "date": self.s.now.date().isoformat(),
            "form": {
                "source": "reading",
                "reading_test_id": "ielts10_test1_reading",
                "reading_passage_number": 1,
            },
        }

    def test_unfinished_legacy_duplicate_makeup_can_be_answered_without_touching_history(self):
        from services import task_daily_resources as adapters

        s = self.s
        source = self.publish([self.reading("unfinished_source_01")])[0][0]["task_id"]
        with s.app.app_context():
            prepared = adapters.prepare_from_task(db.session.get(Task, source))
            legacy = adapters.create(
                db.session.get(StudentProfile, s.student_id),
                prepared,
                s.users["assistant"],
                "2026-10-31",
                20,
                "合成旧重复记录",
                "synthetic-legacy-duplicate",
            )
            db.session.commit()
            old_id = legacy.id
        before = s.original_snapshot([old_id, source])
        s.set_time("2026-11-02T10:00:00+08:00")
        row = {
            "id": "unfinished_makeup_01",
            "action": "makeup",
            "student_id": s.student_id,
            "source_task_id": source,
            "date": "2026-11-02",
        }
        result, payload = self.publish([row])
        made = result[0]["task_id"]
        self.assertIn(made, [task["id"] for task in s.tasks() if task["can_write"]])
        self.assertNotIn(made, [task["id"] for task in s.tasks("other")])
        self.assertEqual(s.submit(made)["result"]["correct"], 13)
        with s.app.app_context():
            originals = Task.query.filter(Task.id.in_([old_id, source])).all()
            labels = makeup_status_labels(originals)
            self.assertIn("已补做", labels[source])
            self.assertIn("13/13", labels[source])
            self.assertEqual(labels[old_id], "同题已完成")
        self.assertEqual(s.original_snapshot([old_id, source]), before)
        retry = s.staff("/api/followup/assign/commit", payload)["results"][0]
        self.assertEqual((retry["status"], retry["task_id"]), ("done", made))
        self.assertFalse(s.outbound_attempts)

    def test_completed_makeup_can_be_reviewed_without_changing_original_answers(self):
        s = self.s
        original = self.publish([self.reading("followup_original_01")])[0][0]["task_id"]
        original_before = s.original_snapshot([original])
        s.set_time("2026-11-02T10:00:00+08:00")
        makeup = {
            "id": "followup_makeup_01",
            "action": "makeup",
            "student_id": s.student_id,
            "source_task_id": original,
            "date": "2026-11-02",
        }
        repeated = self.publish([makeup])[0][0]["task_id"]
        self.assertEqual(s.submit(repeated)["result"]["correct"], 13)
        self.assertEqual(s.original_snapshot([original]), original_before)
        history_before = s.original_snapshot([original, repeated])

        s.set_time("2026-11-03T10:00:00+08:00")
        review = self.reading("followup_review_01")
        conflict = self.check([review])[0]
        self.assertEqual(conflict["status"], "error", conflict)
        self.assertTrue(conflict["can_repeat"], conflict)
        review["form"].update(confirm_repeat=True, force_reason="合成验收：完成补做后复习")
        result, payload = self.publish([review])
        reviewed = result[0]["task_id"]
        self.assertEqual(s.original_snapshot([original, repeated]), history_before)
        self.assertIn(reviewed, [row["id"] for row in s.tasks() if row["can_write"]])
        self.assertNotIn(reviewed, [row["id"] for row in s.tasks("other")])
        with s.app.app_context():
            audit = AuditLogEntry.query.filter_by(
                entity_type="task", entity_id=reviewed, field="assignment_repeat"
            ).one()
            self.assertIn(repeated, audit.metadata_payload["source_task_ids"])
        # A new answer and score belong to the new task; earlier records remain byte-for-byte.
        self.assertEqual(s.submit(reviewed, correct=False)["result"]["correct"], 0)
        self.assertEqual(s.original_snapshot([original, repeated]), history_before)
        again = s.staff("/api/followup/assign/commit", payload)["results"]
        self.assertEqual(again[0]["status"], "done", again)
        self.assertEqual(again[0]["task_id"], reviewed)
        self.assertFalse(s.outbound_attempts)


if __name__ == "__main__":
    unittest.main()
