"""Daily desk staff->student journeys on a disposable full-app database."""

import unittest

from tests.recovery_e2e_support import RecoverySandbox


class DailyJourneyTest(unittest.TestCase):
    def setUp(self):
        self.s = RecoverySandbox()
        self.addCleanup(self.s.close)

    def publish(self, rows):
        s = self.s
        preview = s.staff("/api/task-daily/preview", {"rows": rows})["rows"]
        self.assertTrue(all(r["status"] == "ok" for r in preview), preview)
        data = {"rows": rows, "fingerprints": {r["id"]: r["fingerprint"] for r in preview}}
        return s.staff("/api/task-daily/commit", data)["results"], data

    def test_takeover_makeup_real_student_submission_and_other_line_keeps_running(self):
        s = self.s
        line, entries = s.create_line()
        other, _ = s.create_line(passage=2, wait=False, name="独立学习线")
        original = entries[0]["published_task_id"]
        before = s.original_snapshot([original])
        other_before = s.entries(other)
        s.set_time("2026-11-02T10:00:00+08:00")
        rows = [
            dict(
                id="daily_makeup_001",
                action="makeup",
                student_id=s.student_id,
                source_task_id=original,
                date="2026-11-02",
            ),
            dict(id="daily_manual_001", action="manual", student_id=s.student_id, series_id=line),
        ]
        result, payload = self.publish(rows)
        self.assertTrue(all(r["status"] == "published" for r in result), result)
        self.assertEqual(s.entries(other), other_before)
        new_id = next(r["task_id"] for r in result if r["action"] == "makeup")
        self.assertIn(new_id, [r["id"] for r in s.tasks() if r["can_write"]])
        submitted = s.submit(new_id)
        self.assertEqual(
            (submitted["task"]["status"], submitted["result"]["correct"]), ("done", 13)
        )
        self.assertEqual(s.original_snapshot([original]), before)
        replay = s.staff("/api/task-daily/commit", payload)["results"]
        self.assertTrue(all(r["status"] == "done" for r in replay), replay)
        s.set_time("2026-11-03T03:05:00+08:00")
        s.run_due()
        self.assertTrue(all(e["status"] == "cancelled" for e in s.entries(line)[1:]))
        self.assertTrue(
            any(
                e["status"] == "published" and e["target_date"] == "2026-11-03"
                for e in s.entries(other)
            )
        )
        self.assertFalse(s.outbound_attempts)

    def test_existing_recovery_then_daily_makeup_uses_verified_ancestry(self):
        s = self.s
        line, entries = s.create_line()
        s.set_time("2026-11-02T10:00:00+08:00")
        _, recovered = s.recover(line, "2026-11-01")
        latest = recovered["created_task_ids"][0]
        s.set_time("2026-11-03T10:00:00+08:00")
        board = s.staff(
            "/api/task-daily/board", {"student_ids": [s.student_id], "date": "2026-11-03"}
        )
        self.assertEqual([t["id"] for t in board["students"][0]["pending"]], [latest])
        result, _ = self.publish(
            [
                dict(
                    id="daily_makeup_002",
                    action="makeup",
                    student_id=s.student_id,
                    source_task_id=latest,
                    date="2026-11-03",
                ),
                dict(
                    id="daily_manual_002", action="manual", student_id=s.student_id, series_id=line
                ),
            ]
        )
        self.assertTrue(all(r["status"] == "published" for r in result), result)
