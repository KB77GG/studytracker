"""Sage Path 1.1 rollout. No app import, database, network or live configuration."""

import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask, render_template

ROOT = Path(__file__).resolve().parents[1]
FLAG = "PRACTICE_APP_UI_V2_ENABLED"
LIBRARY = "PRACTICE_APP_LIBRARY_V2_ENABLED"
APP = "/practice/app/"


class DeskViewTest(unittest.TestCase):
    def test_opt_in_is_literal_one(self):
        with tempfile.TemporaryDirectory() as home:
            # config.py resolves .env next to __file__, never execute the original in place.
            config = Path(home) / "config.py"
            config.write_bytes((ROOT / "config.py").read_bytes())
            for flag in (FLAG, LIBRARY):
                for raw in (None, "", "true", "yes", "0", " 1", "1 ", "1"):
                    with (
                        self.subTest(flag=flag, raw=raw),
                        patch.dict(os.environ, {flag: raw} if raw is not None else {}, clear=True),
                    ):
                        config_class = runpy.run_path(str(config))["Config"]
                        self.assertIs(getattr(config_class, flag), raw == "1")

    def setUp(self):
        self.app = Flask(__name__, root_path=str(ROOT))
        self.app.add_url_rule("/writing/", "writing_library.index", lambda: "")

    def render(self, flag=None, *, library=None, eligible=True, path=APP, window=True, subject=""):
        self.app.config[FLAG] = flag
        self.app.config[LIBRARY] = library
        with self.app.test_request_context(path):
            return render_template(
                "practice/desk.html",
                practice_install_eligible=lambda: eligible,
                paper_name="合成用户",
                subject=subject,
                app_window=window,
            )

    def test_all_gates_required(self):
        original = self.render()
        self.assertIn('/static/js/desk.js?v=w5-2"', original)
        self.assertIn('/static/css/desk.css"', original)
        self.assertNotIn("desk_v2", original)
        for flag in (False, "true", "1", 1):
            self.assertEqual(self.render(flag), original)
        for case in (
            {"eligible": False},
            {"window": False},
            {"path": "/practice"},
            {"path": "/practice?v2=1", "window": False},
            {"subject": "reading"},
            {"path": "/listening/tests", "subject": "listening", "window": False},
        ):
            with self.subTest(**case):
                self.assertEqual(self.render(True, **case), self.render(**case))
                self.assertNotIn("desk_v2", self.render(True, **case))

    def test_app_keeps_identity_installation_and_existing_destinations(self):
        page = self.render(True)
        for marker in (
            "data-app-window",
            "data-desk-v2",
            "/static/css/desk_v2.css",
            "/static/js/desk_v2_rail.js",
            "/static/js/desk_v2.js",
            "/static/js/practice_install.js?v=w5-2",
            "/static/js/practice_account.js?v=w5-2",
            APP + "manifest.webmanifest",
            APP + "logout",
            APP + "#settings",
            "/reading/tests",
            "/listening/tests",
            "/writing/",
            "/practice/question-types",
            'id="installPanel"',
            'id="connectionNote"',
            'id="content" aria-busy="true"',
        ):
            self.assertIn(marker, page)
        self.assertLess(page.index("desk_v2.js"), page.index("/static/js/desk.js"))
        self.assertNotIn("/static/css/desk.css", page)

    def test_library_requires_all_home_gates_and_independent_opt_in(self):
        for flag in (False, True):
            default = self.render(flag)
            self.assertNotIn("library-v2", default)
            self.assertNotIn("desk_v2_library", default)
            self.assertNotIn("#library-", default)
            for value in (0, "true", "1", 1, False):
                self.assertEqual(self.render(flag, library=value), default)
        self.assertEqual(self.render(False, library=True), self.render(False))
        for case in (
            {"eligible": False},
            {"window": False},
            {"path": "/practice"},
            {"path": "/practice?library=1", "window": False},
            {"path": "/reading/tests", "subject": "reading", "window": False},
            {"path": "/listening/tests", "subject": "listening", "window": False},
        ):
            with self.subTest(**case):
                self.assertEqual(self.render(True, library=True, **case), self.render(**case))

    def test_library_reuses_the_shell_and_only_replaces_app_reading_and_listening_links(self):
        page = self.render(True, library=True)
        for marker in (
            "data-desk-v2 data-library-v2",
            "/static/css/desk_v2_library.css",
            "/static/js/desk_v2_library.js",
            'id="librarySearch"',
            'id="rail"',
            'href="#library-reading" data-route="library"',
            'href="#library-reading" data-sub="reading"',
            'href="#library-listening" data-sub="listening"',
            "/writing/",
            "/practice/question-types",
            'id="installPanel"',
            'id="connectionNote"',
            'id="accountActions"',
            APP + "logout",
        ):
            self.assertIn(marker, page)
        self.assertLess(page.index("desk_v2_library.js"), page.index("desk_v2_rail.js"))
        for value in ("/api/practice/library/", "/reading/tests", "/listening/tests"):
            self.assertNotIn(value, page)
