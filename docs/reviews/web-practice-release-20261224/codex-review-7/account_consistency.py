"""Synthetic, isolated product checks only. Run from the candidate checkout."""

import sys
import unittest
from pathlib import Path

root = Path.cwd()
sys.path[:0] = [str(root), str(root / "tests")]
import test_account_binding as fixture


class Consistency(unittest.TestCase):
    def setUp(self):
        self.case = fixture.AccountBinding()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.save = fixture.db.session.commit

    def test_second_child_and_inactive_link(self):
        c = self.case
        a, b = c.child("A"), c.child("B")
        parent, link = c.parent_of(a.full_name)
        fixture.db.session.add(
            fixture.ParentStudentLink(parent_id=parent.id, student_name=b.full_name, is_active=True)
        )
        self.save()
        self.assertEqual([c.report(parent, i.id)[0] for i in (a, b)], [200, 200])
        link.is_active = False
        self.save()
        self.assertEqual([c.report(parent, i.id)[0] for i in (a, b)], [403, 200])
        b.is_deleted = True
        self.save()
        replacement = c.child("B")
        self.assertEqual([c.report(parent, i.id)[0] for i in (b, replacement)], [403, 403])

    def test_disabled_teacher_sign_in(self):
        c = self.case
        teacher = c.user("T", fixture.User.ROLE_TEACHER, openid="t")
        teacher.is_active = False
        self.save()
        self.assertEqual(c.grading(teacher)[0], 403)
        with fixture.patch.object(fixture.wechat, "get_wechat_session", return_value={"openid": "t"}):
            res = c.client.post("/api/wechat/login", json={"code": "synthetic"})
        self.assertFalse(
            res.get_json().get("ok"), "Disabled account still gets a successful sign-in response"
        )

    def test_report_and_child_directory_consistent(self):
        c = self.case
        a = c.child("A")
        parent, _ = c.parent_of(a.full_name)
        a.is_deleted = True
        self.save()
        self.assertEqual(c.report(parent, a.id)[0], 403)
        status, answer = c.ask("miniprogram/parent/children", parent)
        self.assertEqual(status, 200)
        self.assertFalse(
            any(child["has_profile"] for child in answer["children"]),
            "Deleted profile remains listed as available",
        )


if __name__ == "__main__":
    unittest.main()
