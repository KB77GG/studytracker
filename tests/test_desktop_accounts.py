"""Desktop channel only. Render local templates with invented student and paper data."""

import re
import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace

from flask import render_template

HERE = Path(__file__).resolve().parent
HOME = "/practice/desktop/"


class DesktopAccountsTest(unittest.TestCase):
    def setUp(self):
        self.views = runpy.run_path(str(HERE / "test_desktop_gallery.py"))["DesktopGalleryTest"]()
        self.views.setUp()

    def closed(self, reason, anonymous=False, paper=None, error=None):
        with self.views.app.test_request_context(HOME):
            return render_template(
                "practice/desktop_closed.html",
                reason=reason,
                current_user=SimpleNamespace(is_anonymous=anonymous),
                attempt=dict(id=8, correct_count=3, total_count=4),
                paper_owner="synthetic",
                paper=paper,
                get_flashed_messages=lambda: [error] if error else [],
            )

    def test_password_failure_and_reentry_never_echo_the_account(self):
        for qr in (False, True):
            page = self.views.login(qr=qr, error="synthetic-user <private>")
            self.assertNotIn("synthetic-user", page)
            self.assertIn('<label for="username">姓名或用户名</label>', page)
            self.assertIn('placeholder="同名请用系统用户名"', page)
            self.assertIn("请核对账号和密码", page)
            self.assertIn("原账号", page)
            self.assertIn("退出应用后", page)
            self.assertNotIn("应用未退出", page)
            self.assertEqual("qrLogin" in page, qr)
        web = self.views.login(desktop=False, error="original <message>")
        self.assertIn("original &lt;message&gt;", web)
        self.assertNotIn("原账号", web)
        self.assertNotIn("退出应用", web)

    def test_sign_out_is_native_even_without_the_sidebar_or_any_script(self):
        page = self.views.desk()
        header = re.search(r'<header class="sp-app-header">(.+?)</header>', page, re.S)[1]
        self.assertIn('href="/practice/desktop/logout"', header)
        self.assertNotIn("hidden", re.search(r'<a [^>]+logout"[^>]*>', header)[0])
        for text in (
            "当前学生",
            "合成学生",
            "已交",
            "本人账号",
            "未交",
            "原账号",
            "退出应用",
            "换人",
        ):
            self.assertIn(text, page)
        for path in ("/practice", "/practice/app/"):
            self.assertNotIn(HOME, self.views.desk(path))
        self.assertNotIn("会清除草稿", page)
        self.assertIn("退出应用后", page)
        self.assertIn("换账号后看不到", page)

    def test_all_account_bound_views_use_the_existing_owner_guard(self):
        words = runpy.run_path(str(HERE / "test_desktop_word_gallery.py"))["render"]
        pages = [self.views.desk(), self.closed("changed")]
        for daily in (False, True):
            pages.append(words(daily))
            self.assertNotIn("practice_account.js", words(daily, False))
        for kind in ("reading", "listening"):
            fixture = runpy.run_path(str(HERE / f"test_desktop_{kind}_gallery.py"))
            for receipt in (None, 8):
                pages.append(fixture["render"](fixture["sample"](), receipt))
        for page in pages:
            self.assertEqual(page.count("practice_account.js"), 1)
            self.assertRegex(page, r'practice_account\.js[^>]+data-owner="synthetic"')

    def test_closed_contracts_keep_their_titles_and_recovery_actions(self):
        for reason, title in (
            ("desktop_not_enabled", "尚未开通桌面学习桌"),
            ("desktop_students_only", "请使用有效的学生账号"),
            ("desktop_paused", "桌面端暂停使用"),
            ("client_upgrade_required", "请更新桌面端"),
            ("changed", "成绩已保留 · 原版材料不可用"),
            ("words_unavailable", "当前无法进入词汇练习"),
            ("listening_unavailable", "当前无法打开这节听力"),
            ("reading_unavailable", "当前无法打开这篇阅读"),
        ):
            page = self.closed(reason)
            self.assertIn(f"<h1>{title}</h1>", page)
            self.assertIn(HOME, page)
            self.assertIn("desktop_gallery.css", page)
            self.assertIn("/static/brand/desktop-gallery/gallery.png", page)
            self.assertIn(":focus-visible", page)
            self.assertNotRegex(page, r"https?://|#006e67")
            if reason != "changed":
                self.assertNotIn("回执 #8", page)
                self.assertNotIn("synthetic", page)
        for reason in ("desktop_paused", "client_upgrade_required"):
            page = self.closed(reason, anonymous=True, error="private-detail")
            for tag in (
                'action="/login"',
                'name="username"',
                'name="password"',
                "重新检查",
                "登录并继续考试",
                'role="alert"',
            ):
                self.assertIn(tag, page)
            self.assertNotIn("private-detail", page)
            self.assertIn(HOME + "exams/9", self.closed(reason, paper=9))
            self.assertIn(HOME + "logout", self.closed(reason))

    def test_failed_exam_sign_in_keeps_the_original_notice_and_check_link(self):
        from flask import request

        for reason, heading in (
            ("desktop_paused", "桌面端暂停使用"),
            ("client_upgrade_required", "请更新桌面端"),
        ):
            with self.views.app.test_request_context("/login", method="POST"):
                request.desktop_home = HOME
                request.desktop_closed = reason
                page = render_template(
                    "login.html",
                    current_user=SimpleNamespace(is_anonymous=True),
                    get_flashed_messages=lambda: ["private-detail"],
                )
                for text in (heading, "重新检查", "登录并继续考试", "请核对账号和密码"):
                    self.assertIn(text, page)
                self.assertNotIn("private-detail", page)
                self.assertIn('aria-label="姓名或用户名"', page)
                self.assertIn("同名请用系统用户名", page)
                self.assertNotIn("qrLogin", page)


if __name__ == "__main__":
    unittest.main()
