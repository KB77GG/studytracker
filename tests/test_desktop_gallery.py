"""Render the desktop and browser entrances without importing the application or a config."""

import base64
import hashlib
import re
import unittest
from pathlib import Path
from unittest.mock import Mock

from flask import Flask, render_template

ROOT = Path(__file__).resolve().parents[1]
HOME = "/practice/desktop/"


class DesktopGalleryTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__, root_path=str(ROOT))
        self.app.add_url_rule("/login", "login", lambda: "")
        self.app.add_url_rule("/classroom", "classroom_gate", lambda: "")
        self.app.add_url_rule("/writing/", "writing_library.index", lambda: "")
        self.app.config.update(
            PRACTICE_APP_UI_V2_ENABLED=True, PRACTICE_VOCABULARY_WEB_ENABLED=True
        )
        self.ticket = Mock(return_value={"csrf": "synthetic"})

    def login(self, desktop=True, qr=False, error=None, next_url=None):
        with self.app.test_request_context(HOME if desktop else "/login"):
            return render_template(
                "login.html",
                desktop_home=HOME if desktop else None,
                next_url=HOME if desktop else next_url,
                practice_install_enabled=lambda: True,
                practice_qr_login_entry=self.ticket,
                practice_desktop_qr=lambda: qr,
                get_flashed_messages=lambda: [error] if error else [],
            )

    def desk(self, path=HOME):
        desktop = path == HOME
        with self.app.test_request_context(path):
            return render_template(
                "practice/desk.html",
                desktop_home=HOME if desktop else None,
                desktop_version=("0.1.0", "0.2.0"),
                subject="",
                app_window=path != "/practice",
                practice_install_eligible=lambda: not desktop,
                paper_name="合成学生",
                paper_owner="synthetic",
                greeting="晚上好",
                calendar="12月26日　星期六",
                today="2026-12-26",
            )

    def test_password_toggle_matches_the_electron_script_policy(self):
        policy = (ROOT / "desktop/src/main/session.ts").read_text()
        for qr in (False, True):
            page = self.login(qr=qr)
            blocks = re.findall(r"<script>(.*?)</script>", page, re.S)
            self.assertEqual(len(blocks), 1)
            digest = hashlib.sha256(blocks[0].encode()).digest()
            self.assertIn("'sha256-" + base64.b64encode(digest).decode() + "'", policy)
            self.assertEqual("desktop_login_focus.js?v=" in page, qr)

    def test_password_login_does_not_require_qr_or_atlas(self):
        page = self.login(error="合成报错 <test>")
        self.ticket.assert_not_called()
        for text in (
            "desktop_gallery.css?v=",
            "desktop_login.css?v=",
            "Sage <i>Path</i>",
            'action="/login"',
            'name="next" value="/practice/desktop/"',
            'autocomplete="username"',
            'autocomplete="current-password"',
            'id="passwordToggle"',
            'role="alert"',
            "请核对账号和密码",
        ):
            self.assertIn(text, page)
        for text in (
            "合成报错",
            "login-atlas",
            "schools.json",
            "qrLogin",
            "/classroom",
            "practice_account.js",
        ):
            self.assertNotIn(text, page)

    def test_desktop_qr_still_uses_its_ticket_and_return_path(self):
        page = self.login(qr=True)
        self.ticket.assert_called_once_with()
        for text in (
            'data-next="/practice/desktop/"',
            'data-logout="/practice/desktop/logout"',
            'id="qrLoginRefresh"',
            'id="qrLoginBack"',
            "practice_qr_login.js",
            'name="password"',
        ):
            self.assertIn(text, page)

    def test_gallery_is_absent_from_web_and_pwa(self):
        for path in ("/practice", "/practice/app/"):
            login = self.login(desktop=False, next_url=path)
            desk = self.desk(path)
            self.assertIn("js/login-atlas.js", login)
            self.assertIn("css/practice_qr_login.css", login)
            self.assertIn("/reading/tests", desk)
            for text in ("desktop_", "gallery-name", "gallery-login", "desk-jump"):
                self.assertNotIn(text, desk + login)

    def test_desk_navigation_and_account_are_local(self):
        page = self.desk()
        for text in (
            "desktop_gallery.css?v=",
            "desktop_desk.css?v=",
            "desktop_tasks.css?v=",
            "desktop_desk_nav.js?v=",
            "desktop_tasks.js?v=",
            "desktop_desk.js?v=",
            'aria-controls="practiceAssignedTasks"',
            'aria-controls="deskReviews"',
            'aria-controls="examSchedule"',
            'href="/practice/desktop/logout"',
            "有新版 0.2.0",
        ):
            self.assertIn(text, page)
        for text in ("/practice/app/", "/reading/tests", "/classroom", "https://", "http://"):
            self.assertNotIn(text, page)


if __name__ == "__main__":
    unittest.main()
