"""W6 D0-5: one student, two devices (browser + desktop client); one device, two students.

The W6 review ran this as a scratch probe; it is now a regression test. Each "device" is its
own test client (own cookie jar, own client-generated round id), as a browser and the
Electron client will be. Rules pinned here:

* the same round sent twice (lost response, or the same round id from another device) is
  answered from the stored receipt and never counted again, whatever answers it carries;
* a second device that starts its own round on an already submitted assignment is refused
  as ``stale_round``; only an explicit redo naming the latest attempt counts as attempt 2,
  and a redo naming an old attempt is refused;
* receipts are read back by round from either device of the same student, never by another
  student;
* when a device changes student, a page still holding the previous student's owner key can
  neither submit (``identity_changed``) nor read the previous student's receipt, and the
  previous student's assignment cannot be written by the new student.

Private-config runner only (docs/reviews/practice-web-batch1-20261126/run_tests.py).
"""

import secrets
import unittest

from models import PracticeSubmissionAttempt, ReadingTestSubmission, Task, db
from tests.test_cambridge_self_practice_app import PAPERS, CambridgeSelfPracticeTest


def load_tests(loader, tests, pattern):
    # Only this module's tests; the imported fixture's own tests run from their module.
    return loader.loadTestsFromNames(
        [f"{__name__}.CrossDeviceRoundsTest.{name}" for name in CrossDeviceRoundsTest.OWN]
    )


class CrossDeviceRoundsTest(CambridgeSelfPracticeTest):
    OWN = (
        "test_two_devices_one_assignment_count_once_and_redo_explicitly",
        "test_receipts_read_back_from_either_device_of_the_same_student_only",
        "test_free_practice_rounds_from_two_devices_stay_separate_records",
        "test_device_that_changes_student_cannot_write_or_read_as_the_old_one",
    )

    def counts(self, task_id):
        with self.app.app_context():
            task = db.session.get(Task, task_id)
            row = ReadingTestSubmission.query.filter_by(task_id=task_id).one_or_none()
            return (
                task.status,
                row.attempt_count if row else None,
                PracticeSubmissionAttempt.query.filter_by(task_id=task_id).count(),
            )

    def owner_key(self, client):
        data = client.get("/api/practice/identity").get_json() or {}
        self.assertTrue(data.get("owner_key"))
        return data["owner_key"]

    def test_two_devices_one_assignment_count_once_and_redo_explicitly(self):
        task_id = self.assignment("reading", 2)
        web, desktop = self.client(), self.client()
        first = secrets.token_hex(12)
        status, data, _ = self.post(web, "reading", 2, "A", round_id=first, task_id=task_id)
        self.assertEqual(status, 200, data)
        self.assertEqual(self.counts(task_id), ("done", 1, 1))

        status, data, _ = self.post(web, "reading", 2, "A", round_id=first, task_id=task_id)
        self.assertEqual((status, data.get("replayed")), (200, True))
        status, data, _ = self.post(desktop, "reading", 2, "C", round_id=first, task_id=task_id)
        self.assertEqual(status, 409, data)
        self.assertEqual(data.get("error"), "round_conflict")
        status, data, _ = self.post(desktop, "reading", 2, "B", task_id=task_id)
        self.assertEqual((status, data.get("error")), (409, "stale_round"))
        self.assertEqual(self.counts(task_id), ("done", 1, 1), "no second count from any retry")

        status, data, _ = self.post(desktop, "reading", 2, "D", task_id=task_id, redo_of=(task_id, 1))
        self.assertEqual(status, 200, data)
        self.assertEqual(self.counts(task_id), ("done", 2, 2))
        status, data, _ = self.post(web, "reading", 2, "E", task_id=task_id, redo_of=(task_id, 1))
        self.assertEqual((status, data.get("error")), (409, "stale_round"), "redo from an old attempt")
        self.assertEqual(self.counts(task_id), ("done", 2, 2))

    def test_receipts_read_back_from_either_device_of_the_same_student_only(self):
        task_id = self.assignment("reading", 2)
        web, desktop, peer = self.client(), self.client(), self.client(self.other)
        round_id = secrets.token_hex(12)
        status, _, body = self.post(web, "reading", 2, "A", round_id=round_id, task_id=task_id)
        self.assertEqual(status, 200)
        query = (
            f"/api/reading/test/{PAPERS['reading']}/submission?round_id={round_id}"
            f"&task_id={task_id}&token={body['token']}&passage=2"
        )
        mine = desktop.get(query)
        self.assertEqual(mine.status_code, 200)
        self.assertTrue(mine.cache_control.no_store)
        self.assertEqual(web.get(query).get_json(), mine.get_json())
        other = peer.get(query)
        self.assertIn(other.status_code, (403, 404))
        self.assertNotIn(b'"answers"', other.data)

    def test_free_practice_rounds_from_two_devices_stay_separate_records(self):
        """Free practice is the student's own record: a second device redoes it explicitly."""
        web, desktop = self.client(), self.client()
        one, two = secrets.token_hex(12), secrets.token_hex(12)
        own, _, _ = self.submit(web, "reading", 2, "A", round_id=one)
        status, data, _ = self.post(desktop, "reading", 2, "B", round_id=two)
        self.assertEqual((status, data.get("error")), (409, "stale_round"))
        status, data, _ = self.post(web, "reading", 2, "A", round_id=one)
        self.assertEqual((status, data.get("replayed")), (200, True))
        again, _, _ = self.submit(desktop, "reading", 2, "B", round_id=two, redo_of=(own, 1))
        self.assertEqual(again, own, "the redo continues the same own record")
        self.assertEqual(self.counts(own)[2], 2, "two rounds, one replay: two attempts")
        self.assertNotIn(own, self.task_ids, "never a teacher assignment")

    def test_device_that_changes_student_cannot_write_or_read_as_the_old_one(self):
        task_id = self.assignment("reading", 2)
        device = self.client()
        old_owner = self.owner_key(device)
        round_id = secrets.token_hex(12)
        status, _, body = self.post(device, "reading", 2, "A", round_id=round_id, task_id=task_id)
        self.assertEqual(status, 200)

        with device.session_transaction() as session:  # the next student signs in here
            session.clear()
            session["_user_id"] = str(self.other)
            session["_fresh"] = True
        self.assertNotEqual(self.owner_key(device), old_owner)
        paper = PAPERS["reading"]
        stale_page = {
            "answers": {"1": "Z"},
            "duration_seconds": 5,
            "passage_number": 2,
            "round_id": secrets.token_hex(12),
            "owner_key": old_owner,
        }
        reply = device.post(f"/api/reading/test/{paper}/submit", json=stale_page)
        self.assertEqual((reply.status_code, reply.get_json().get("error")), (409, "identity_changed"))
        reply = device.post(
            f"/api/reading/test/{paper}/submit",
            json={**stale_page, "task_id": task_id, "token": body["token"], "owner_key": self.owner_key(device)},
        )
        self.assertIn(reply.status_code, (403, 404, 409), reply.get_json())
        receipt = device.get(
            f"/api/reading/test/{paper}/submission?round_id={round_id}&task_id={task_id}"
            f"&token={body['token']}&passage=2&owner_key={old_owner}"
        )
        self.assertIn(receipt.status_code, (403, 404))
        self.assertEqual(self.counts(task_id), ("done", 1, 1), "the first student's record is untouched")


if __name__ == "__main__":
    unittest.main()
