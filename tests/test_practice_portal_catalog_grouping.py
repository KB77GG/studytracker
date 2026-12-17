"""刷题门户按题库分组后的入口与非 IELTS 区域回归测试。"""

import unittest
from unittest.mock import patch

from app import app
from tests import practice_material_fixture as material


class PracticePortalCatalogGroupingTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_ielts_catalogs_keep_all_six_direct_entries(self):
        material.linked_student(self)
        response = self.client.get("/practice")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)

        self.assertEqual(html.count('class="practice-subject"'), 3)
        self.assertIn('class="practice-subject__name">剑雅真题</h3>', html)
        self.assertIn('class="practice-subject__tag">含 9 分达人</span>', html)
        self.assertIn('class="practice-subject__name">机经</h3>', html)
        self.assertIn('class="practice-subject__name">精听</h3>', html)

        catalog = html.split('<section class="practice-subjects"', 1)[1].split('id="toeflPractice"', 1)[0]
        for path in (
            "/listening/tests",
            "/reading/tests",
            "/writing/",
            "/listening/jijing",
            "/reading/jijing",
            "/listening",
        ):
            self.assertEqual(catalog.count(f'href="{path}"'), 1)

    def test_toefl_tasks_and_identity_sections_remain_available(self):
        material.linked_student(self)
        response = self.client.get("/practice")
        html = response.get_data(as_text=True)

        self.assertIn('id="practiceAssignedTasks"', html)
        self.assertIn('id="practiceIdentityForm"', html)
        self.assertIn('id="toeflPractice"', html)
        self.assertIn('href="/toefl/mock"', html)

    def test_legacy_toefl_catalog_redirects_to_new_workbench(self):
        response = self.client.get("/toefl/tests")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/toefl/mock")
        self.assertEqual(self.client.get("/toefl/tests/legacy").status_code, 200)

    def test_guest_and_name_only_sessions_require_account_or_classroom_even_on_classic(self):
        material.classic(self)
        for name in (None, "Guest"):
            with self.subTest(name=name):
                if name:
                    with self.client.session_transaction() as session:
                        session["practice_student_name"] = name
                response = self.client.get("/practice")
                self.assertEqual(response.status_code, 200)
                html = response.get_data(as_text=True)
                self.assertIn('href="/login?next=/practice"', html)
                self.assertIn('href="/classroom?next=/practice"', html)
                self.assertNotIn('id="practiceIdentityForm"', html)
                self.assertNotIn('id="practiceAssignedTasks"', html)
                self.assertNotIn('class="practice-subject"', html)

    def test_classroom_mode_still_bypasses_student_binding(self):
        with (
            patch("app._practice_staff_mode", return_value=True),
            patch("app._practice_staff_label", return_value="课堂讲题"),
            patch("app._practice_staff_hint", return_value="只做本地判分"),
        ):
            response = self.client.get("/practice")
        html = response.get_data(as_text=True)

        self.assertIn('data-practice-staff-mode="1"', html)
        self.assertIn('data-staff-name="课堂讲题"', html)
        self.assertIn('data-staff-hint="只做本地判分"', html)
        self.assertIn('id="practiceIdentityForm" hidden', html)


if __name__ == "__main__":
    unittest.main()
