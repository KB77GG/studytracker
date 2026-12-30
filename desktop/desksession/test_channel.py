"""In-memory checks at the desktop gate, including an active exam on another client."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import channel as c

from services import practice_channel


class Admission(unittest.TestCase):
    def setUp(self):
        self.app = c.make_app()
        self.client = c.signed(self.app)
        self.owner = self.read(c.IDENTITY).json["owner_key"]

    def read(self, path, client=None, headers=None):
        return (client or self.client).get(
            path, base_url=c.ORIGIN, headers=c.CLIENT | (headers or {})
        )

    def test_account_registration_and_channel(self):
        guest = self.app.test_client()
        self.assertIn('name="password"', self.read(c.HOME, guest).text)
        self.assertEqual(self.read(c.IDENTITY, guest).status_code, 401)
        desk = self.read(c.HOME)
        self.assertIn('data-owner="' + self.owner + '"', desk.text)
        self.assertIn('href="' + c.HOME + 'logout"', desk.text)
        self.assertNotIn('id="deskFree"', desk.text)
        self.assertEqual(self.client.get(c.HOME, base_url=c.ORIGIN).status_code, 404)
        self.assertEqual(self.client.get(c.HOME, headers=c.CLIENT).status_code, 404)
        self.assertEqual(
            self.read(c.IDENTITY, c.signed(self.app, 3)).json["error"], "desktop_not_enabled"
        )
        for url in ("/entry", "/catalog?scope=free", "/routes/snapshot", "/reader.js"):
            self.assertEqual(self.read(url).status_code, 404)
        for url in ("/routes/check", "/study", "/change", "/retain", "/logout"):
            self.assertEqual(
                self.client.post(url, base_url=c.ORIGIN, headers=c.CLIENT).status_code, 404
            )

    def test_exit_relogin_and_owner_scope(self):
        reply = self.read(c.HOME + "logout")
        self.assertEqual((reply.status_code, reply.location), (302, c.HOME))
        self.assertIn('name="password"', self.read(c.HOME).text)
        self.assertEqual(self.read(c.IDENTITY).status_code, 401)
        again = c.signed(self.app)
        self.assertEqual(self.read(c.IDENTITY, again).json["owner_key"], self.owner)
        other = c.signed(self.app, 2)
        self.assertNotEqual(self.read(c.IDENTITY, other).json["owner_key"], self.owner)
        denied = self.read(c.IDENTITY, other, {"X-Practice-Owner": self.owner})
        self.assertEqual((denied.status_code, denied.json["error"]), (403, "desktop_owner_changed"))
        self.assertEqual(self.read(c.IDENTITY, again).status_code, 200)

    def test_pause_and_secure_marker(self):
        with c.patch.dict(self.app.config, PRACTICE_DESKTOP_ADMISSION_PAUSED=True):
            self.assertEqual(self.read(c.HOME).status_code, 503)
            self.assertEqual(self.read(c.IDENTITY).status_code, 200)
        with c.patch.dict(self.app.config, PRACTICE_DESKTOP_MIN_VERSION="9.0.0"):
            self.assertEqual(self.read(c.HOME).status_code, 426)
        self.assertNotIn("X-StudyTracker-Desktop", self.read(c.HOME).headers)
        with c.patch.dict(self.app.config, PRACTICE_DESKTOP_HOSTS="https://" + c.HOST):
            secure = self.client.get(c.HOME, base_url="https://" + c.HOST, headers=c.CLIENT)
            self.assertEqual(secure.headers["X-StudyTracker-Desktop"], "1")
        self.assertEqual(practice_channel.HOME, c.HOME)

    def test_running_precedes_desk_but_not_logout(self):
        peer, other = c.signed(self.app), c.signed(self.app, 2)
        c.running(self.app)
        for changed in (
            {},
            {"PRACTICE_DESKTOP_ADMISSION_PAUSED": True},
            {"PRACTICE_DESKTOP_MIN_VERSION": "9.0.0"},
        ):
            with c.patch.dict(self.app.config, **changed):
                entry = self.read(c.HOME)
                self.assertEqual((entry.status_code, entry.location), (302, c.EXAM))
                refused = self.read(c.IDENTITY, peer)
                self.assertEqual((refused.status_code, refused.json["error"]), (409, "exam_active"))
                self.assertNotIn("X-Desktop-Exam", refused.headers)
                self.assertEqual(
                    self.read(c.EXAM, headers=c.DEVICE).headers["X-Desktop-Exam"], "active"
                )
        self.assertEqual(self.read(c.HOME, other).status_code, 200)
        self.assertEqual(self.read(c.EXAM, other, c.DEVICE).status_code, 403)
        self.assertEqual(self.read(c.EXAM).status_code, 403)
        receipt = self.read(c.HOME + "logout", peer)
        self.assertEqual((receipt.status_code, receipt.location), (302, c.HOME))
        self.assertEqual(self.read(c.IDENTITY, peer).status_code, 401)
        self.assertEqual(self.read(c.HOME).location, c.EXAM)
        c.replace_sitting(self.app)
        self.assertEqual(self.read(c.HOME).location, c.EXAM)
        self.assertEqual(self.read(c.IDENTITY).status_code, 200)
        onward = self.read(c.EXAM, headers=c.DEVICE)
        self.assertEqual(
            (onward.status_code, onward.location, onward.headers["X-Desktop-Exam"]),
            (302, c.HOME + "exams/72", "finished"),
        )
        self.assertNotIn("X-Desktop-Exam", self.read(onward.location, headers=c.DEVICE).headers)


if __name__ == "__main__":
    unittest.main()
