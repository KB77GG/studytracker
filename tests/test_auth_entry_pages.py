import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import app
from tests import practice_material_fixture as material


class AuthEntryPageTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def test_login_page_keeps_compatible_form_and_entry_links(self):
        response = self.client.get("/login?next=/practices")

        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn('action="/login"', page)
        self.assertIn('<label for="username">用户名</label>', page)
        self.assertIn('placeholder="请输入系统用户名"', page)
        self.assertIn('name="username"', page)
        self.assertIn('name="password"', page)
        self.assertIn('name="next" value="/practices"', page)
        self.assertIn('aria-label="显示密码"', page)
        self.assertIn('href="/login?next=/practice"', page)
        self.assertIn('href="/classroom"', page)
        self.assertNotIn("auth-staircase-hero.png", page)
        self.assertIn("js/login-atlas.js", page)
        self.assertIn("brand/atlas/schools.json", page)
        self.assertIn('aria-label="QS 世界大学排名年份"', page)
        self.assertIn('autocomplete="username"', page)
        self.assertIn('autocomplete="current-password"', page)
        self.assertIn('aria-label="网站备案信息"', page)
        self.assertNotIn("登录预览", page)

    def test_student_login_has_a_direct_link_and_preserves_only_local_destinations(self):
        username_page = self.client.get("/login?next=/student/today").get_data(as_text=True)
        self.assertIn('href="/login?mode=student&amp;next=/student/today"', username_page)
        self.assertNotIn('name="student_name"', username_page)
        page = self.client.get("/login?mode=student&next=/student/today").get_data(as_text=True)
        self.assertIn('action="/login?mode=student"', page)
        self.assertIn('href="/login?next=/student/today"', page)
        self.assertIn('name="student_name"', page)
        self.assertIn('placeholder="同名请用系统用户名"', page)
        self.assertNotIn('name="username"', page)
        self.assertIn('name="next" value="/student/today"', page)
        self.assertIn('autocomplete="current-password"', page)
        self.assertIn('href="/classroom"', page)
        self.assertIn('href="/login?mode=student&amp;next=/practice"', page)
        self.assertNotIn('href="/practices"', page)
        practice = self.client.get("/login?mode=student&next=/practice").text
        self.assertIn('name="student_name"', practice)
        self.assertIn('name="next" value="/practice"', practice)
        external = self.client.get("/login?mode=student&next=//example.com/").get_data(as_text=True)
        self.assertNotIn("example.com", external)

    def test_student_failure_does_not_switch_forms_or_reveal_an_account(self):
        page = self.client.post(
            "/login?mode=student",
            data={"student_name": "合成未登记", "password": "fixture-only", "next": "/practice"},
        ).get_data(as_text=True)
        self.assertIn('role="alert"', page)
        self.assertIn("同名请用系统用户名登录", page)
        self.assertIn('action="/login?mode=student"', page)
        self.assertIn('name="next" value="/practice"', page)
        self.assertNotIn("合成未登记", page)
        self.assertNotIn("fixture-only", page)

    def test_login_error_remains_visible_and_accessible(self):
        with patch("services.web_login.User") as user:
            user.query.filter_by.return_value.first.return_value = None
            response = self.client.post(
                "/login",
                data={"username": "__invalid__", "password": "__invalid__"},
            )

        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn('role="alert"', page)
        self.assertIn("登录未成功，请核对账号和密码。同名请用系统用户名。", page)
        self.assertNotIn("__invalid__", page)

    def test_practices_gate_keeps_name_verification_contract(self):
        self.assertEqual(self.client.get("/practices").status_code, 403)
        material.linked_student(self)
        with patch("app._listening_exercise_usage_map", return_value={}):
            response = self.client.get("/practices")

        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn('action="/api/listening/verify"', page)
        self.assertIn('id="studentVerifyForm"', page)
        self.assertIn('name="name"', page)
        self.assertIn('placeholder="请输入姓名"', page)
        self.assertIn('id="mainContent" style="display:none"', page)
        self.assertIn('role="alert"', page)
        self.assertIn('href="/login?next=/practices"', page)
        self.assertIn('brand/auth-staircase-hero.png', page)
        self.assertNotIn("js/login-atlas.js", page)
        self.assertIn('data-practice-hub="section"', page)
        self.assertIn('practice_shell.js', page)

    def test_practices_verify_rejects_a_missing_name(self):
        response = self.client.post("/api/listening/verify", json={"name": ""})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "missing_name")

    def test_practices_verify_keeps_success_session_contract(self):
        profile = SimpleNamespace(id=2, full_name="测试学员", is_deleted=False)
        with patch("services.practice_access.StudentProfile") as student_profile, patch(
            "app.Task"
        ) as task, patch("app.or_", return_value=True):
            student_profile.query.filter_by.return_value.limit.return_value.all.return_value = [profile]
            task.query.filter.return_value.count.return_value = 3

            response = self.client.post(
                "/api/listening/verify",
                json={"name": " 测试学员 "},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {"ok": True, "name": "测试学员", "task_count": 3},
        )
        with self.client.session_transaction() as session:
            self.assertEqual(session["practice_student_name"], "测试学员")


if __name__ == "__main__":
    unittest.main()
