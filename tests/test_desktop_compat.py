"""In-process Flask requests only. No application, login manager, storage or network."""

import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask, redirect, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api import practice_desktop as routes  # noqa: E402
from services import practice_channel as channel  # noqa: E402
from services import practice_materials  # noqa: E402

HOST = "127.0.0.1:45555"
HTTP = "http://" + HOST
HTTPS = "https://" + HOST
VERSION = "0.1.0-d17.0"
MARK = {channel.CLIENT: "desktop/" + VERSION}
PROTOCOL = "X-StudyTracker-Desktop"
CHECK = channel.HOME + "compat"
DESK = "https://desk.studytracker.xin"
MAIN = "https://studytracker.xin"


class DesktopCompatTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            TESTING=True, PRACTICE_DESKTOP_HOSTS=HTTPS, PRACTICE_DESKTOP_ENABLED=True
        )
        self.app.register_blueprint(routes.desktop)
        self.app.before_request(practice_materials.protect)
        self.app.after_request(practice_materials.private)
        self.app.add_url_rule(
            "/login", "login", lambda: redirect(request.desktop_home), methods=["GET", "POST"]
        )
        self.app.add_url_rule(
            "/api/practice/identity", "api_practice_identity", lambda: {"ok": True}
        )
        self.app.add_url_rule("/ordinary", "ordinary", lambda: "ordinary")
        self.client = self.app.test_client(use_cookies=False)

    def check(self, status, origin=HTTPS, version=VERSION):
        response = self.client.get(
            CHECK, base_url=origin, headers={channel.CLIENT: "desktop/" + version}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/json")
        self.assertEqual(response.headers.getlist(PROTOCOL), ["1"])
        self.assertTrue(response.cache_control.no_store)
        self.assertNotIn("Set-Cookie", response.headers)
        self.assertEqual(
            response.json, dict(channel="desktop", protocol=1, version=version, status=status)
        )

    def test_read_only_without_admission_session_data_or_storage(self):
        with (
            patch.object(channel, "denial", side_effect=AssertionError),
            patch.object(routes.practice_access, "account_profile", side_effect=AssertionError),
            patch.object(routes.practice_qr_login, "abandon", side_effect=AssertionError),
            patch.object(routes.web_session, "end", side_effect=AssertionError),
        ):
            self.check("ready")
            self.app.config["PRACTICE_DESKTOP_MIN_VERSION"] = "0.1.0"
            self.check("client_upgrade_required")
            self.check("ready", version="0.1.0+dev")
            self.app.config["PRACTICE_DESKTOP_MIN_VERSION"] = "invalid"
            self.check("client_upgrade_required")
            self.app.config["PRACTICE_DESKTOP_ADMISSION_PAUSED"] = True
            self.check("desktop_paused")
            for off in (False, 1, "true", None):
                self.app.config["PRACTICE_DESKTOP_ENABLED"] = off
                self.check("disabled")
                self.assertUnmarked(self.client.get(channel.HOME, base_url=HTTPS, headers=MARK))

    def assertUnmarked(self, response):
        self.assertGreaterEqual(response.status_code, 400)
        self.assertNotIn(PROTOCOL, response.headers)
        self.assertNotIn(b'"protocol"', response.data)

    def test_only_exact_authority_and_scheme_ignore_forwarded_headers(self):
        forwarded = {
            **MARK,
            "X-Forwarded-Host": HOST,
            "X-Forwarded-Proto": "https",
            "Forwarded": "proto=https;host=" + HOST,
        }
        for config, good, wrong in ((HOST, HTTP, HTTPS), (HTTPS, HTTPS, HTTP)):
            self.app.config["PRACTICE_DESKTOP_HOSTS"] = config
            self.check("ready", good)
            for base in (
                wrong,
                good.replace("45555", "45556"),
                good.replace("127.0.0.1", "localhost"),
            ):
                self.assertUnmarked(self.client.get(CHECK, base_url=base, headers=forwarded))
            for raw in ("127.0.0.1:045555", HOST + ".", "127.1:45555", HOST + ", " + HOST):
                # Werkzeug's client parses the port before dispatch for malformed Host values.
                with self.app.test_request_context(CHECK, base_url=good, headers=forwarded):
                    request.environ["HTTP_HOST"] = raw
                    self.assertFalse(channel.dedicated_host())
        for bad in (HTTP, HTTPS + "/", HTTPS + ",", HTTPS + " ", [HTTPS], None, "*"):
            self.app.config["PRACTICE_DESKTOP_HOSTS"] = bad
            self.assertUnmarked(self.client.get(CHECK, base_url=HTTPS, headers=forwarded))
        for port in ("1023", "65536", "01024", "0"):
            base = "https://127.0.0.1:" + port
            self.app.config["PRACTICE_DESKTOP_HOSTS"] = base
            with self.app.test_request_context(CHECK, base_url=HTTPS, headers=MARK):
                request.environ["HTTP_HOST"] = base[8:]
                self.assertFalse(channel.dedicated_host())

    def test_desktop_config_defaults_off_and_reads_only_explicit_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            template = Path(folder) / "config.py"
            template.write_bytes((Path(__file__).resolve().parents[1] / "config.py").read_bytes())
            for raw, enabled in ((None, False), ("0", False), ("true", False), ("1", True)):
                env = {} if raw is None else dict(
                    PRACTICE_DESKTOP_ENABLED=raw,
                    PRACTICE_DESKTOP_HOSTS=DESK,
                    PRACTICE_DESKTOP_USER_IDS="42",
                )
                with patch.dict(os.environ, env, clear=True):
                    cfg = runpy.run_path(str(template))["Config"]
                self.assertIs(cfg.PRACTICE_DESKTOP_ENABLED, enabled)
                self.assertEqual(cfg.PRACTICE_DESKTOP_HOSTS, DESK if raw else "")
                self.assertEqual(cfg.PRACTICE_DESKTOP_USER_IDS, "42" if raw else "")
                self.assertFalse(cfg.PRACTICE_DESK_ENABLED)

    def test_release_host_stays_separate_even_when_closed_or_misconfigured(self):
        self.app.add_url_rule("/phone", "miniprogram.example", lambda: "phone")
        self.app.add_url_rule("/scan", "practice_qr_login.scan", lambda: "scan")
        self.app.config.update(PRACTICE_DESKTOP_USER_IDS="42")
        for setting in ("", MAIN, "http://desk.studytracker.xin", DESK + "/", DESK + "," + MAIN, DESK):
            self.app.config["PRACTICE_DESKTOP_HOSTS"] = setting
            for path in ("/ordinary", "/phone", "/scan"):
                self.assertEqual(self.client.get(path, base_url=DESK, headers=MARK).status_code, 404)
                self.assertEqual(self.client.get(path, base_url=MAIN, headers=MARK).status_code, 200)
            self.assertUnmarked(self.client.get(CHECK, base_url=MAIN, headers=MARK))
            if setting != DESK:
                self.assertUnmarked(self.client.get(CHECK, base_url=DESK, headers=MARK))
                with self.app.test_request_context("/login", base_url=DESK, headers=MARK):
                    self.assertFalse(channel.admits(42))
        self.check("ready", DESK)
        self.app.config["PRACTICE_DESKTOP_ENABLED"] = False
        self.check("disabled", DESK)
        for path in ("/ordinary", "/login", channel.HOME, "/phone"):
            result = self.client.get(path, base_url=DESK)
            self.assertEqual(result.status_code, 404)
            self.assertTrue(result.cache_control.no_store)

    def test_only_local_proxy_can_set_scheme_for_the_exact_desktop_host(self):
        self.app.config.update(PRACTICE_DESKTOP_HOSTS=DESK, PRACTICE_DESKTOP_USER_IDS="42")
        self.app.view_functions["login"] = lambda: request.host_url
        proxied = DESK.replace("https:", "http:")
        forwarded = {**MARK, "X-Forwarded-Proto": "https", "X-Forwarded-Host": "other.test"}
        for proxy in ("127.0.0.1", "::1"):
            result = self.client.post(
                "/login", base_url=proxied, headers=forwarded, environ_overrides={"REMOTE_ADDR": proxy}
            )
            self.assertEqual((result.status_code, result.headers.get(PROTOCOL)), (200, "1"))
            self.assertEqual(result.text, DESK + "/")
        for base, headers, peer in (
            (proxied, MARK, "127.0.0.1"),
            (proxied, forwarded, "192.0.2.5"),
            (proxied, {**forwarded, "X-Forwarded-Proto": "http, https"}, "127.0.0.1"),
            (proxied + ":8443", forwarded, "127.0.0.1"),
        ):
            for path in (CHECK, "/ordinary", "/login"):
                reply = self.client.get(
                    path, base_url=base, headers=headers, environ_overrides={"REMOTE_ADDR": peer}
                )
                self.assertEqual(reply.status_code, 404)
                self.assertUnmarked(reply)
        ordinary = MAIN.replace("https:", "http:")
        headers = {**forwarded, "X-Forwarded-Host": "desk.studytracker.xin"}
        reply = self.client.post("/login", base_url=ordinary, headers=headers)
        self.assertEqual(reply.text, ordinary + "/")
        self.assertNotIn(PROTOCOL, reply.headers)

    def test_release_uses_only_one_active_student_id(self):
        self.app.config.update(PRACTICE_DESKTOP_HOSTS=DESK, PRACTICE_DESKTOP_USER_IDS="42")
        user = SimpleNamespace(id=42, role=channel.User.ROLE_STUDENT, is_active=True)
        with self.app.test_request_context("/login", base_url=DESK, headers=MARK):
            self.assertTrue(channel.password_allowed(user))
            for field, value in (("id", 43), ("role", channel.User.ROLE_TEACHER), ("is_active", False)):
                with patch.object(user, field, value):
                    self.assertFalse(channel.password_allowed(user))
        with self.app.test_request_context("/login", base_url=MAIN, headers=MARK):
            self.assertFalse(channel.password_allowed(user))
        for ids in ("", "42,43", "42,42", "42,x", "042", "*", None, 42):
            self.app.config["PRACTICE_DESKTOP_USER_IDS"] = ids
            self.check("disabled", DESK)
            self.assertUnmarked(self.client.post("/login", base_url=DESK, headers=MARK))

    def test_release_rechecks_the_account_on_each_desk_request(self):
        self.app.config.update(PRACTICE_DESKTOP_HOSTS=DESK, PRACTICE_DESKTOP_USER_IDS="42")
        user = SimpleNamespace(id=42, role=channel.User.ROLE_STUDENT, is_active=True, is_anonymous=False)
        profile = SimpleNamespace(id=1, user_id=user.id)
        with (
            patch.object(channel, "current_user", user),
            patch.object(routes.practice_access, "account_profile", return_value=profile),
            patch.object(routes, "running", return_value=None),
        ):
            for selected, code in (("42", 200), ("43", 403), ("", 404)):
                self.app.config["PRACTICE_DESKTOP_USER_IDS"] = selected
                result = self.client.get("/api/practice/identity", base_url=DESK, headers=MARK)
                self.assertEqual(result.status_code, code)
                self.assertEqual(result.json == {"ok": True}, code == 200)

    def test_wrong_method_credentials_query_and_malformed_markers_have_no_protocol(self):
        for headers in ({}, {**MARK, "Authorization": "synthetic"}, {**MARK, "Cookie": "x=1"}):
            self.assertUnmarked(self.client.get(CHECK, base_url=HTTPS, headers=headers))
        for value in (
            "",
            "web/1.0.0",
            "desktop/0.1",
            "desktop/1.0.0-01",
            "desktop/01.0.0",
            "desktop/1.0.0,desktop/1.0.0",
            "desktop/1.0.0+extra?",
        ):
            self.assertUnmarked(
                self.client.get(CHECK, base_url=HTTPS, headers={channel.CLIENT: value})
            )
        for method in ("HEAD", "OPTIONS", "POST", "PUT"):
            self.assertUnmarked(
                self.client.open(CHECK, base_url=HTTPS, headers=MARK, method=method)
            )
        self.assertUnmarked(self.client.get(CHECK + "?v=1", base_url=HTTPS, headers=MARK))

    def test_dynamic_mark_only_on_the_desktop_including_redirects_and_admission_errors(self):
        for base in (HTTP, "https://127.0.0.1:45554"):
            res = self.client.get("/ordinary", base_url=base, headers=MARK)
            self.assertEqual(res.data, b"ordinary")
            self.assertNotIn(PROTOCOL, res.headers)
            self.assertUnmarked(self.client.get(channel.HOME, base_url=base, headers=MARK))
        self.assertUnmarked(self.client.get(channel.HOME, base_url=HTTPS))
        self.assertUnmarked(self.client.get("/ordinary", base_url=HTTPS, headers=MARK))
        with (
            patch.object(channel, "web_student_context", return_value=True),
            patch.object(channel, "denial", return_value=None),
            patch.object(
                routes.practice_access, "account_profile", return_value=SimpleNamespace(id=1)
            ),
            patch.object(routes, "running", return_value=None),
            patch.object(routes, "replaced_exam", return_value=None),
            patch.object(routes, "next_paper", return_value=None),
            patch.object(routes, "render_template", return_value="closed"),
            patch.object(routes.web_session, "end"),
        ):
            for method, path, code in (
                ("GET", "/login", 302),
                ("POST", "/login", 302),
                ("GET", channel.HOME + "logout", 302),
                ("GET", "/api/practice/identity", 200),
            ):
                res = self.client.open(path, base_url=HTTPS, headers=MARK, method=method)
                self.assertEqual((res.status_code, res.headers.get(PROTOCOL)), (code, "1"))
            self.app.config["PRACTICE_DESKTOP_MIN_VERSION"] = "1.0.0"
            for paused, code in ((False, 426), (True, 503)):
                self.app.config["PRACTICE_DESKTOP_ADMISSION_PAUSED"] = paused
                res = self.client.get(channel.HOME, base_url=HTTPS, headers=MARK)
                self.assertEqual((res.status_code, res.headers.get(PROTOCOL)), (code, "1"))
                res = self.client.get("/api/practice/identity", base_url=HTTPS, headers=MARK)
                self.assertEqual((res.status_code, res.headers.get(PROTOCOL)), (200, "1"))


if __name__ == "__main__":
    unittest.main()
