"""Installed student entry. Always use the private SQLite runner."""

import json
import os
import re
import runpy
import struct
import sys
import tempfile
import unittest
from html import unescape
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from models import StudentProfile, User, db

START = "/practice/app/"
MANIFEST = START + "manifest.webmanifest"


class PracticeInstallTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = getattr(sys.modules.get("config"), "Config", None)
        if "practice-batch1-tests-" not in getattr(config, "SQLALCHEMY_DATABASE_URI", ""):
            raise unittest.SkipTest("Run with practice-web-batch1-20261126/run_tests.py")
        cls.app = sys.modules["app"].app

    def setUp(self):
        self.ids = {}
        with self.app.app_context():
            for name in (
                "a",
                "b",
                "unlisted",
                "missing",
                "inactive",
                "deleted",
                "teacher",
                "parent",
            ):
                user = User(
                    username=uuid4().hex,
                    password_hash="unused",
                    is_active=name != "inactive",
                    role=name if name in ("teacher", "parent") else User.ROLE_STUDENT,
                )
                db.session.add(user)
                db.session.flush()
                self.ids[name] = user.id
                if name not in ("missing", "teacher", "parent"):
                    db.session.add(
                        StudentProfile(
                            user_id=user.id,
                            full_name="合成安装" + name,
                            is_deleted=name == "deleted",
                        )
                    )
            db.session.commit()
        self.listed = ",".join(str(uid) for key, uid in self.ids.items() if key != "unlisted")
        self.original = self.app.config.copy()
        self.addCleanup(self.cleanup)
        self.app.config.update(PRACTICE_DESK_ENABLED=True, PRACTICE_DESK_USER_IDS=self.listed)
        self.client = self.app.test_client()

    def cleanup(self):
        self.app.config.pop("PRACTICE_INSTALL_ENABLED", None)
        self.app.config.update(self.original)
        with self.app.app_context():
            ids = list(self.ids.values())
            StudentProfile.query.filter(StudentProfile.user_id.in_(ids)).delete()
            User.query.filter(User.id.in_(ids)).delete()
            db.session.commit()

    def login(self, name):
        with self.client.session_transaction() as session:
            session.clear()
            session["_user_id"] = str(self.ids[name])
            session["_fresh"] = True

    def unavailable(self):
        response = self.client.get(MANIFEST)
        self.assertEqual(response.status_code, 404)
        self.assertTrue(response.cache_control.no_store)
        self.assertNotIn(b"standalone", response.data)
        self.assertEqual(self.client.head(MANIFEST).status_code, 404)

    def test_real_config_switch_is_explicitly_opt_in(self):
        # Config loads .env next to itself. Only execute a copy in an empty directory.
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.py"
            config.write_bytes((Path(__file__).resolve().parents[1] / "config.py").read_bytes())
            for raw in (None, "0", "true", "1"):
                values = {} if raw is None else {"PRACTICE_INSTALL_ENABLED": raw}
                with patch.dict(os.environ, values, clear=True):
                    self.assertIs(
                        runpy.run_path(str(config))["Config"].PRACTICE_INSTALL_ENABLED, raw == "1"
                    )

    def test_default_and_classic_still_use_existing_web(self):
        self.login("a")
        self.assertFalse(self.app.config.get("PRACTICE_INSTALL_ENABLED"))
        page = self.client.get("/practice")
        self.assertIn(b"/static/js/desk.js", page.data)
        self.assertNotIn(b"practice_install", page.data)
        self.assertNotIn(START.encode(), page.data)
        self.assertNotIn(b"data-install-style", page.data)
        self.assertEqual(self.client.get("/practice?layout=classic").status_code, 200)
        self.assertEqual(self.client.get(START).location, "/practice")
        for url in (
            "/reading/test/ielts10_test1_reading?passage=1",
            "/listening/test/ielts10_test1?section=1",
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(b"paper_connection.js", response.data)
            self.assertNotIn(b"manifest.webmanifest", response.data)
        self.unavailable()

    def test_both_switches_and_current_web_student_required(self):
        self.login("a")
        for enabled, desk, listed in (
            (False, True, self.listed),
            ("1", True, self.listed),
            (True, False, self.listed),
            (True, True, ""),
            (True, True, self.listed + ",bad"),
            (True, True, str(self.ids["b"])),
        ):
            self.app.config.update(
                PRACTICE_INSTALL_ENABLED=enabled,
                PRACTICE_DESK_ENABLED=desk,
                PRACTICE_DESK_USER_IDS=listed,
            )
            self.unavailable()
            self.assertEqual(self.client.get(START).location, "/practice")
            self.assertNotIn(b"practice_install", self.client.get("/practice").data)
        self.app.config.update(PRACTICE_DESK_USER_IDS=self.listed)
        for name in ("missing", "inactive", "unlisted", "deleted", "teacher", "parent"):
            self.login(name)
            self.unavailable()
            self.assertEqual(self.client.get(START, follow_redirects=True).status_code, 200)
            self.assertNotIn(b"practice_install", self.client.get("/practice").data)
        self.login("a")
        self.app.config.update(PRACTICE_CLASSROOM_CHECK=lambda: True)
        self.unavailable()
        self.assertEqual(self.client.get(START).location, "/practice")

    def test_launch_login_and_fallback_discard_user_supplied_targets(self):
        self.app.config.update(PRACTICE_INSTALL_ENABLED=True, PRACTICE_QR_LOGIN_ENABLED=True)
        self.unavailable()
        redirected = self.client.get(START + "?next=//invalid&task=123&token=synthetic")
        login = urlsplit(redirected.location)
        self.assertFalse(login.netloc)
        self.assertEqual(login.path, "/login")
        self.assertEqual(parse_qs(login.query), {"next": [START], "entry": ["qr"]})
        self.assertIn(b"qrLoginToggle", self.client.get(redirected.location).data)
        self.app.config.update(PRACTICE_QR_LOGIN_ENABLED=False)
        self.assertNotIn(b"qrLoginToggle", self.client.get(START, follow_redirects=True).data)
        self.login("a")
        self.assertEqual(
            self.client.get(START + "?layout=classic").location, "/practice?layout=classic"
        )
        self.assertNotIn(b"practice_install", self.client.get("/practice?layout=classic").data)

    def test_manifest_stable_per_origin_fresh_page_and_icons(self):
        self.app.config.update(PRACTICE_INSTALL_ENABLED=True)
        manifests = []
        for name in ("a", "b"):
            self.login(name)
            home = self.client.get("/practice")
            self.assertIn((START + "#install").encode(), home.data)
            self.assertIn(b"<style data-install-style>", home.data)
            self.assertNotIn(b"practice_install.css", home.data)
            page = self.client.get(START)
            self.assertEqual(page.status_code, 200)
            self.assertTrue(page.cache_control.no_store)
            self.assertIn(("合成安装" + name).encode(), page.data)
            self.assertIn(b'crossorigin="use-credentials"', page.data)
            self.assertNotIn(b"serviceWorker", page.data)
            response = self.client.get(MANIFEST)
            self.assertEqual(response.mimetype, "application/manifest+json")
            self.assertIn("Cookie", response.vary)
            self.assertTrue(response.cache_control.private and response.cache_control.no_store)
            manifests.append(json.loads(response.data))
        self.assertEqual(*manifests)
        data = manifests[0]
        for key in ("id", "scope", "start_url"):
            self.assertEqual(data[key], START)
        self.assertEqual(data["display"], "standalone")
        self.assertEqual({i["sizes"] for i in data["icons"]}, {"192x192", "512x512"})
        for icon in data["icons"]:
            size = int(icon["sizes"].split("x")[0])
            self.assertTrue(icon["src"].startswith("/static/brand/practice-"))
            with self.client.get(icon["src"]) as image:
                self.assertEqual(image.mimetype, "image/png")
                self.assertEqual(struct.unpack(">II", image.data[16:24]), (size, size))
        self.assertEqual(
            self.client.head(MANIFEST, headers={"X-Practice-Owner": "stale"}).status_code, 409
        )
        self.app.config.update(PRACTICE_INSTALL_ENABLED=False)
        self.unavailable()
        self.assertEqual(self.client.get(START).location, "/practice")
        self.assertIn(b"/static/js/desk.js", self.client.get("/practice").data)

    def test_install_logout_clears_session_and_has_only_one_login_target(self):
        self.app.config.update(PRACTICE_INSTALL_ENABLED=True, PRACTICE_QR_LOGIN_ENABLED=True)
        self.login("a")
        with self.client.session_transaction() as session:
            session.update(practice_student_name="合成", paper_media={"sample": []})
        response = self.client.get(START + "logout?next=/tasks&entry=anything")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.cache_control.no_store)
        with self.client.session_transaction() as session:
            for key in ("_user_id", "practice_student_name", "practice_room", "paper_media"):
                self.assertNotIn(key, session)
        self.assertTrue(
            any(
                h.startswith("classroom_unlocked=;") for h in response.headers.getlist("Set-Cookie")
            )
        )
        dest = urlsplit(response.location)
        self.assertFalse(dest.netloc)
        self.assertEqual(dest.path, "/login")
        self.assertEqual(parse_qs(dest.query), {"next": [START], "entry": ["qr"]})
        self.assertIn(b"qrLoginToggle", self.client.get(response.location).data)
        for name, enabled in (("a", False), ("unlisted", True)):
            self.login(name)
            self.app.config.update(PRACTICE_INSTALL_ENABLED=enabled)
            self.assertEqual(self.client.get(START + "logout").location, "/login")
            with self.client.session_transaction() as session:
                self.assertNotIn("_user_id", session)
        self.login("a")
        self.assertEqual(self.client.get("/logout?next=/practice/app/").location, "/login")

    def test_install_failed_password_keeps_qr_and_standard_login_stays_standard(self):
        self.app.config.update(PRACTICE_INSTALL_ENABLED=True, PRACTICE_QR_LOGIN_ENABLED=True)
        page = self.client.get(START, follow_redirects=True)

        def target(response):
            return unescape(re.search(r'<form [^>]*action="([^"]+)"', response.text)[1])

        form = target(page)
        self.assertEqual(urlsplit(form).path, "/login")
        self.assertEqual(parse_qs(urlsplit(form).query), {"entry": ["qr"], "next": [START]})
        for _ in range(2):
            page = self.client.post(form, data={"username": "missing-synthetic", "next": "/tasks"})
            self.assertIn(b"auth-entry__error", page.data)
            self.assertIn(b"qrLoginToggle", page.data)
            self.assertIn(b'data-next="/practice/app/"', page.data)
            self.assertEqual(target(page), form)
        self.app.config.update(PRACTICE_QR_LOGIN_ENABLED=False)
        self.assertNotIn(b"qrLoginToggle", self.client.post(form).data)
        self.app.config.update(PRACTICE_QR_LOGIN_ENABLED=True)
        self.assertNotIn(b"qrLoginToggle", self.client.get("/login").data)
        self.assertEqual(target(self.client.get("/login")), "/login")
        self.assertEqual(target(self.client.get("/login?entry=qr&next=/practice")), "/login")
        self.app.config.update(PRACTICE_INSTALL_ENABLED=False)
        self.assertNotIn(b"qrLoginToggle", self.client.post(form).data)
        self.assertIn(b"qrLoginToggle", self.client.get("/login?entry=qr&next=/practice").data)

    def test_paper_network_helper_is_optional_and_limited_to_ordinary_pilot(self):
        from flask import render_template

        self.app.config.update(PRACTICE_INSTALL_ENABLED=True)
        for name in ("a", "unlisted"):
            self.login(name)
            for url in (
                "/reading/test/ielts10_test1_reading?passage=1",
                "/listening/test/ielts10_test1?section=1",
            ):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                if name == "a":
                    self.assertIn(
                        b'<script async src="/static/js/paper_connection.js', response.data
                    )
                    self.assertNotIn(b"practice_install.js", response.data)
                    self.assertNotIn(
                        b"paper_connection.js", self.client.get(url + "&layout=classic").data
                    )
                else:
                    self.assertNotIn(b"paper_connection.js", response.data)
        self.login("a")
        with self.client:
            self.client.get("/reading/test/ielts10_test1_reading?passage=1")
            for extra in (
                {"exam_context": True},
                {"practice_context": {"embed_review": True}},
                {"practice_context": {"task_type": "mock_exam_review"}},
            ):
                body = render_template("practice/_account.html", student_desk=True, **extra)
                self.assertNotIn("paper_connection.js", body)
