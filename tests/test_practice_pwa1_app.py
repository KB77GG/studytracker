"""PWA-1 pilot matrix on one app: every flag preset, every surface, one table.

Run only with docs/reviews/practice-web-batch1-20261126/run_tests.py (temporary SQLite,
synthetic accounts, network denied). The presets are the ones in
docs/reviews/student-practice-pwa1-20261219/PWA_1_PLAN.md (D = desk, L = list, I = install,
Q = QR sign-in). Each preset is checked on the four surfaces that the pilot touches: the
install entry, the manifest, the QR sign-in entry and the mini program's capability field.
The last two tests pin what must NOT change when the pilot is switched on: pages of
accounts outside the pilot and the published mini program's home payload.
"""

import re
import sys
import unittest
from uuid import uuid4

from models import StudentProfile, User, db

START = "/practice/app/"
MANIFEST = START + "manifest.webmanifest"
TODAY = "/api/miniprogram/student/tasks/today"
KEYS = ("PRACTICE_DESK_ENABLED", "PRACTICE_DESK_USER_IDS", "PRACTICE_INSTALL_ENABLED", "PRACTICE_QR_LOGIN_ENABLED")
# Values that legitimately differ between two renders of the same page.
VOLATILE = (
    re.compile(r'(data-csrf|name="csrf_token" value|content)="[A-Za-z0-9_\-.:]{20,}"'),
    re.compile(r"\b\d{1,2}:\d{2}(:\d{2})?\b"),
)


class PracticePwa1MatrixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = getattr(sys.modules.get("config"), "Config", None)
        if "practice-batch1-tests-" not in getattr(config, "SQLALCHEMY_DATABASE_URI", ""):
            raise unittest.SkipTest("Run with practice-web-batch1-20261126/run_tests.py")
        cls.app = sys.modules["app"].app

    def setUp(self):
        self.ids = {}
        suffix = uuid4().hex[:8]
        with self.app.app_context():
            for name, role, bound, profile in (
                ("a", User.ROLE_STUDENT, True, True),
                ("b", User.ROLE_STUDENT, True, True),
                ("c", User.ROLE_STUDENT, True, True),
                ("teacher", User.ROLE_TEACHER, True, False),
                ("parent", User.ROLE_PARENT, True, False),
                ("admin", User.ROLE_ADMIN, False, False),
            ):
                user = User(
                    username=f"pwa1_{name}_{suffix}",
                    password_hash="synthetic-unused",
                    role=role,
                    is_active=True,
                    wechat_openid=f"synthetic-openid-pwa1-{name}-{suffix}" if bound else None,
                )
                db.session.add(user)
                db.session.flush()
                self.ids[name] = user.id
                if profile:
                    db.session.add(StudentProfile(user_id=user.id, full_name=f"PWA矩阵{name}{suffix}"))
            db.session.commit()
        self.saved = {key: self.app.config.get(key) for key in KEYS}
        self.addCleanup(self.cleanup)

    def cleanup(self):
        for key, value in self.saved.items():
            if value is None:
                self.app.config.pop(key, None)
            else:
                self.app.config[key] = value
        with self.app.app_context():
            ids = list(self.ids.values())
            StudentProfile.query.filter(StudentProfile.user_id.in_(ids)).delete()
            User.query.filter(User.id.in_(ids)).delete()
            db.session.commit()

    # ---- helpers ----

    def preset(self, desk, listed, install, qr):
        users = listed if isinstance(listed, str) else ",".join(str(self.ids[k]) for k in listed)
        self.app.config.update(
            PRACTICE_DESK_ENABLED=desk,
            PRACTICE_DESK_USER_IDS=users,
            PRACTICE_INSTALL_ENABLED=install,
            PRACTICE_QR_LOGIN_ENABLED=qr,
        )
        from services import practice_qr_login

        practice_qr_login.reset_limits()

    def browser(self, name=None):
        client = self.app.test_client()
        if name:
            with client.session_transaction() as session:
                session["_user_id"] = str(self.ids[name])
                session["_fresh"] = True
        return client

    def bearer(self, name):
        from api.auth_utils import issue_token

        with self.app.app_context():
            _, token = issue_token(db.session.get(User, self.ids[name]))
        return {"Authorization": "Bearer " + token}

    def surfaces(self, name):
        """What one actor sees on the four pilot surfaces under the current preset."""
        client = self.browser(name if name != "anonymous" else None)
        launch = client.get(START)
        target = launch.headers.get("Location", "")
        app = launch.status_code == 200 and b"data-app-window" in launch.data
        manifest = client.get(MANIFEST).status_code
        login = self.browser().get("/login", query_string={"next": START, "entry": "qr"})
        qr_app = b'id="qrLoginToggle"' in login.data
        designated = self.browser().get("/login", query_string={"next": "/practice", "entry": "qr"})
        qr_designated = b'id="qrLoginToggle"' in designated.data
        capability = None
        if name in ("a", "b", "c"):
            response = self.app.test_client().get(TODAY, headers=self.bearer(name))
            self.assertEqual(response.status_code, 200, response.data[:200])
            capability = response.get_json().get("practice_qr_login")
        return {
            "app": app,
            "launch": target.split("?")[0] if not app else START,
            "manifest": manifest,
            "qr_app": qr_app,
            "qr_designated": qr_designated,
            "capability": capability,
        }

    @staticmethod
    def stable(data: bytes) -> str:
        text = data.decode("utf-8", "replace")
        for pattern in VOLATILE:
            text = pattern.sub("<v>", text)
        return text

    # ---- tests ----

    def test_every_preset_on_every_surface(self):
        off = {"app": False, "manifest": 404, "qr_app": False, "qr_designated": False}
        presets = {
            "F0": ((False, "", False, False), {"a": {**off, "launch": "/practice", "capability": False}}),
            "F1-desk-off": ((False, ("a",), True, True), {"a": {**off, "launch": "/practice", "capability": False}}),
            "F1-empty-list": ((True, "", True, True), {"a": {**off, "launch": "/practice", "capability": False}}),
            "F1-malformed-list": ((True, "{a},x{b}", True, True), {"a": {**off, "launch": "/practice", "capability": False}}),
            "F2": ((True, ("a",), False, False), {"a": {**off, "launch": "/practice", "capability": False}}),
            "F3": ((True, ("a",), True, False), {"a": {"app": True, "launch": START, "manifest": 200,
                                                        "qr_app": False, "qr_designated": False, "capability": False}}),
            "F4": ((True, ("a",), False, True), {"a": {**off, "launch": "/practice", "qr_designated": True, "capability": True}}),
            "F5": ((True, ("a",), True, True), {"a": {"app": True, "launch": START, "manifest": 200,
                                                       "qr_app": True, "qr_designated": True, "capability": True}}),
            "F6": ((True, ("a", "b"), True, True), {"b": {"app": True, "launch": START, "manifest": 200,
                                                            "qr_app": True, "qr_designated": True, "capability": True}}),
        }
        for name, (flags, expected) in presets.items():
            desk, listed, install, qr = flags
            if isinstance(listed, str) and "{" in listed:
                listed = listed.format(a=self.ids["a"], b=self.ids["b"])
            with self.subTest(preset=name):
                self.preset(desk, listed, install, qr)
                for actor, want in expected.items():
                    self.assertEqual(self.surfaces(actor), want, f"{name} {actor}")
                # Outside the list nothing ever changes, whatever the flags.
                c = self.surfaces("c")
                self.assertFalse(c["app"], name)
                self.assertEqual(c["manifest"], 404, name)
                self.assertFalse(c["capability"], name)
                for staff in ("teacher", "parent", "admin", "anonymous"):
                    seen = self.surfaces(staff)
                    self.assertFalse(seen["app"], f"{name} {staff}")
                    self.assertEqual(seen["manifest"], 404, f"{name} {staff}")

    def test_revoking_one_student_the_list_or_everything(self):
        self.preset(True, ("a", "b"), True, True)
        self.assertTrue(self.surfaces("a")["app"])
        self.preset(True, ("b",), True, True)  # revoke A
        self.assertEqual(self.surfaces("a")["manifest"], 404)
        self.assertFalse(self.surfaces("a")["capability"])
        self.assertTrue(self.surfaces("b")["app"])
        self.preset(True, "", True, True)  # revoke the list
        for name in ("a", "b"):
            self.assertEqual(self.surfaces(name), {"app": False, "launch": "/practice", "manifest": 404,
                                                   "qr_app": False, "qr_designated": False, "capability": False})

    def test_manifest_status_table_for_returning_tabs(self):
        self.preset(True, ("a", "b"), True, True)
        a = self.browser("a")
        owner = re.search(rb'data-owner="([^"]+)"', a.get(START).data)
        self.assertIsNotNone(owner, "the app page names its owner for the returning-tab check")
        owner = owner.group(1).decode()
        cases = [
            (a, "GET", None, 200),
            (a, "HEAD", owner, 200),
            (a, "HEAD", "synthetic-other-owner", 409),
            (self.browser("b"), "HEAD", owner, 409),
            (self.browser(), "HEAD", owner, 401),
            (self.browser(), "HEAD", None, 404),
            (self.browser(), "GET", None, 404),
            (self.browser("c"), "HEAD", owner, 404),
            (self.browser("teacher"), "HEAD", owner, 404),
        ]
        for client, method, header, status in cases:
            headers = {"X-Practice-Owner": header} if header is not None else {}
            response = client.open(MANIFEST, method=method, headers=headers)
            self.assertEqual(response.status_code, status, (method, header is not None, status))
            self.assertIn("no-store", response.headers.get("Cache-Control", ""))
        self.preset(True, ("a", "b"), False, True)  # install off: a signed-out tab is just gone
        self.assertEqual(self.browser().head(MANIFEST, headers={"X-Practice-Owner": owner}).status_code, 404)

    def test_install_flag_leaves_pages_outside_the_pilot_unchanged(self):
        # /login?next=...&entry=qr is the pilot's own QR entry (by address, for anyone who opens
        # it) and is covered by the preset matrix above, so it is not part of this comparison.
        pages = ("/practice", "/practice?layout=classic", "/login", "/login?next=/practice",
                 "/reading/tests", "/student/today", "/classroom")
        renders = {}
        for name, flags in (("F2", (True, ("a",), False, False)), ("F5", (True, ("a",), True, True))):
            self.preset(*flags)
            renders[name] = {}
            for actor in ("c", "teacher", "anonymous"):
                client = self.browser(None if actor == "anonymous" else actor)
                for page in pages:
                    response = client.get(page)
                    renders[name][(actor, page)] = (response.status_code, response.headers.get("Location"),
                                                    self.stable(response.data))
        for key, before in renders["F2"].items():
            with self.subTest(page=key):
                self.assertEqual(renders["F5"][key], before)

    def test_mini_program_home_payload_differs_only_by_the_capability_field(self):
        payloads = {}
        for name, flags in (("F0", (False, "", False, False)), ("F5", (True, ("a",), True, True))):
            self.preset(*flags)
            payloads[name] = {
                actor: self.app.test_client().get(TODAY, headers=self.bearer(actor)).get_json()
                for actor in ("a", "c")
            }
        self.assertEqual(payloads["F0"]["c"], payloads["F5"]["c"], "students outside the pilot see the same payload")
        before, after = dict(payloads["F0"]["a"]), dict(payloads["F5"]["a"])
        self.assertEqual((before.pop("practice_qr_login"), after.pop("practice_qr_login")), (False, True))
        self.assertEqual(before, after, "every other field keeps its value")


if __name__ == "__main__":
    unittest.main()
