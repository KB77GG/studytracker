"""Only the review branch's in-memory fixture and simulated message sender are used."""

import sys
import unittest
from pathlib import Path

root = Path.cwd()
sys.path[:0] = [str(root), str(root / "tests")]
import test_parent_ownership as fixture


class TestDelivery(unittest.TestCase):
    def setUp(self):
        self.case = fixture.ParentOwnershipTest()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_disabled_recipient(self):
        c = self.case
        c.profile(fixture.NAME, scheduler_student_id=5)
        c.parent.is_active = False
        fixture.db.session.commit()
        self.assertEqual(c.ask("miniprogram/parent/students")[0], 403)
        sent, _ = c.push(student_name=fixture.NAME, student_id=5)
        self.assertEqual(len(sent), 0, "Disabled account remains in feedback recipients")

    def test_inactive_link(self):
        c = self.case
        c.profile(fixture.NAME, scheduler_student_id=5)
        fixture.ParentStudentLink.query.filter_by(parent_id=c.parent.id).update({"is_active": False})
        fixture.db.session.commit()
        sent, _ = c.push(student_name=fixture.NAME, student_id=5)
        self.assertEqual(len(sent), 0)

    def test_assignment_clash(self):
        c = self.case
        c.profile(fixture.NAME)
        c.feedback(fixture.NAME, number=5)
        sent, _ = c.push(student_name=fixture.NAME, student_id=6)
        _, said = c.ask("miniprogram/parent/feedback", student_name=fixture.NAME)
        self.assertEqual(
            (len(sent), len(said["feedback"])),
            (0, 0),
            "Two distinct scheduler IDs are unresolved for the same name",
        )

    def test_resolved(self):
        c = self.case
        c.profile(fixture.NAME, scheduler_student_id=5)
        c.feedback(fixture.NAME, number=5)
        sent, _ = c.push(student_name=fixture.NAME, student_id=6)
        _, said = c.ask("miniprogram/parent/feedback", student_name=fixture.NAME)
        self.assertEqual((len(sent), len(said["feedback"])), (0, 1))


if __name__ == "__main__":
    unittest.main()
