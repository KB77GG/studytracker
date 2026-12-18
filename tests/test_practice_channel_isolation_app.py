"""W6 D0-4: channel isolation regression tests (web / Electron / iPad PWA / mini program).

Today one list, ``PRACTICE_DESK_USER_IDS``, decides the study desk, the iPad install and the
QR sign-in. W6 adds an Electron client; its admission must not change what the same student
sees on the ordinary website or in the published mini program. These tests pin that:

* ``ChannelCensusTest`` lists every place that reads the desk list today (the nine
  dependency points of the W6 review). A new reader fails the census, so channel logic can
  only be added deliberately (update the census and the design in d0/CHANNEL_ISOLATION.md).
* ``ChannelInvarianceTest`` (private-config runner) compares response shapes across
  students x configurations x client markers. It must pass now and after D1: students
  outside a list, requests without the desktop marker, and every mini program response
  keep their production-default shape whatever W5 flags, future desktop keys or spoofed
  desktop headers are present.
* ``DesktopChannelSpecTest`` holds the D1 acceptance rules for the desktop channel, one
  group per capability (entry, eligibility, pause, min_version, qr, dual_list). Each group is
  skipped until ``services/practice_channel.CAPABILITIES`` declares it, so D1 enables them
  one by one; ``DesktopCapabilityGateTest`` runs now and checks the declarations.

Synthetic users only; run through docs/reviews/practice-web-batch1-20261126/run_tests.py.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import re
import sys
import unittest
import uuid
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DESKTOP_MARKERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537.36 StudyTrackerDesktop/0.1.0 Electron/33",
    "X-StudyTracker-Client": "desktop/0.1.0",
}
OFF = {
    "PRACTICE_DESK_ENABLED": False,
    "PRACTICE_DESK_USER_IDS": "",
    "PRACTICE_INSTALL_ENABLED": False,
    "PRACTICE_QR_LOGIN_ENABLED": False,
}
WEB_PATHS = (
    "/practice",
    "/listening/tests",
    "/reading/tests",
    "/student/today",
    "/api/practice/library",
    "/api/practice/recent",
    "/api/practice/saved-words",
    "/api/practice/tasks",
    "/practice/app/",
    "/practice/app/manifest.webmanifest",
)
DESK_SURFACES = {  # where the W5 list legitimately changes a listed student's own web pages
    "/practice",
    "/listening/tests",
    "/reading/tests",
    "/student/today",
    "/api/practice/library",
    "/api/practice/recent",
    "/api/practice/saved-words",
    "/practice/app/",
    "/practice/app/manifest.webmanifest",
}

# Every reader of the desk list, as (file, stripped source line). Keep in step with
# d0/CHANNEL_ISOLATION.md section 1.
CENSUS_PATTERN = re.compile(
    r"desk_user_ids\(|study_desk\.(enabled|participant)\(|practice_qr_login\.eligible\("
    r"|practice_install_eligible\(|\bparticipant\(\)"
)
CENSUS = {
    ("app.py", '"student_desk": bool(profile and study_desk.enabled()),'),
    ("app.py", "if study_desk.enabled():"),
    ("api/study_desk.py", "def participant():"),
    ("api/study_desk.py", "ids = practice_access.desk_user_ids()"),
    ("api/study_desk.py", 'return request.args.get("layout") != "classic" and participant()'),
    ("api/study_desk.py", "if not participant():"),
    ("api/miniprogram.py", '"practice_qr_login": practice_qr_login.eligible(user) is not None,'),
    ("api/practice_install.py", "practice_access.desk_user_ids()"),
    ("api/practice_install.py", "and study_desk.participant()"),
    ("services/practice_qr_login.py", "practice_access.desk_user_ids()"),
    ("services/practice_qr_login.py", "if str(user.id) not in practice_access.desk_user_ids():"),
    ("services/practice_access.py", "def desk_user_ids() -> frozenset[str]:"),
    ("templates/practice/desk.html", "{% set install_offer = not subject and practice_install_eligible() %}"),
    ("templates/practice/_account.html", "and practice_install_eligible is defined and practice_install_eligible() %}"),
}
CENSUS_COUNTS = {("app.py", "if study_desk.enabled():"): 3}


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.title, self._title = [], "", False

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self._title = tag == "title"

    def handle_endtag(self, tag):
        self._title = False if tag == "title" else self._title

    def handle_data(self, data):
        if self._title:
            self.title += data.strip()


def structure(value, depth=0):
    if depth > 5:
        return "…"
    if isinstance(value, dict):
        return {str(k): structure(v, depth + 1) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, list):
        return [structure(value[0], depth + 1)] if value else []
    return type(value).__name__


def shape(response):
    out = [response.status_code, response.mimetype]
    location = response.headers.get("Location")
    if location:
        parts = urlsplit(location)
        out.append(parts.path + "?" + ",".join(sorted(parse_qs(parts.query))))
    if response.mimetype == "application/json":
        out.append(json.dumps(structure(response.get_json(silent=True)), sort_keys=True))
    elif response.mimetype == "text/html" and response.status_code < 300:
        parser = _Tags()
        parser.feed(response.get_data(as_text=True))
        out.append(parser.title)
        out.append(hashlib.sha256(" ".join(parser.tags).encode()).hexdigest()[:16])
    return tuple(out)


class ChannelCensusTest(unittest.TestCase):
    """Source census; needs no app."""

    def test_every_desk_list_reader_is_known(self):
        found = {}
        for base in ("app.py", "api", "services", "templates", "static/js"):
            path = ROOT / base
            files = [path] if path.is_file() else [p for p in path.rglob("*") if p.suffix in (".py", ".html", ".js")]
            for file in files:
                if "vendor" in file.parts:
                    continue
                for line in file.read_text(encoding="utf-8").splitlines():
                    if CENSUS_PATTERN.search(line):
                        key = (str(file.relative_to(ROOT)), line.strip())
                        found[key] = found.get(key, 0) + 1
        unknown = sorted(set(found) - CENSUS)
        missing = sorted(CENSUS - set(found))
        self.assertEqual(
            unknown,
            [],
            "new reader of the desk list: route it through the channel design (CHANNEL_ISOLATION.md)",
        )
        self.assertEqual(missing, [], "census entry gone: update CENSUS and CHANNEL_ISOLATION.md")
        for key, count in CENSUS_COUNTS.items():
            self.assertEqual(found[key], count, key)


class _AppCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module = sys.modules.get("app")
        config = sys.modules.get("config")
        uri = str(getattr(getattr(config, "Config", None), "SQLALCHEMY_DATABASE_URI", ""))
        if not module or "practice-batch1-tests-" not in uri:
            raise unittest.SkipTest("Use docs/reviews/practice-web-batch1-20261126/run_tests.py")
        cls.app = module.app

    def setUp(self):
        from models import StudentProfile, Task, User, db
        from services.task_date_gate import beijing_today

        suffix = uuid.uuid4().hex[:10]
        self.ids, self.tasks, self.user_ids, self.task_ids, self.profile_ids = {}, {}, [], [], []
        with self.app.app_context():
            teacher = User(
                username=f"chan_teacher_{suffix}", password_hash="synthetic", role=User.ROLE_TEACHER, is_active=True
            )
            db.session.add(teacher)
            db.session.flush()
            self.user_ids.append(teacher.id)
            self.ids["teacher"] = teacher.id
            for key in ("plain", "w5", "desktop", "both"):
                user = User(
                    username=f"chan_{key}_{suffix}",
                    password_hash="synthetic",
                    role=User.ROLE_STUDENT,
                    is_active=True,
                    wechat_openid=f"synthetic-channel-{key}-{suffix}",
                )
                db.session.add(user)
                db.session.flush()
                profile = StudentProfile(full_name=f"渠道合成学生{key}{suffix}", user_id=user.id)
                db.session.add(profile)
                db.session.flush()
                task = Task(
                    student_name=profile.full_name,
                    category="写作",
                    detail="渠道隔离合成任务",
                    date=beijing_today().isoformat(),
                    status="pending",
                    created_by=teacher.id,
                    practice_student_id=profile.id,
                )
                db.session.add(task)
                db.session.flush()
                self.ids[key], self.tasks[key] = user.id, task.id
                self.user_ids.append(user.id)
                self.task_ids.append(task.id)
                self.profile_ids.append(profile.id)
            db.session.commit()
        self.addCleanup(self._cleanup)
        self.tokens = {}

    def _cleanup(self):
        from models import PracticeQrLogin, StudentProfile, Task, User, db

        with self.app.app_context():
            PracticeQrLogin.query.filter(PracticeQrLogin.user_id.in_(self.user_ids)).delete(
                synchronize_session=False
            )
            Task.query.filter(Task.id.in_(self.task_ids)).delete(synchronize_session=False)
            StudentProfile.query.filter(StudentProfile.id.in_(self.profile_ids)).delete(synchronize_session=False)
            User.query.filter(User.id.in_(self.user_ids)).delete(synchronize_session=False)
            db.session.commit()

    def config(self, name):
        listed_w5 = ",".join(str(self.ids[k]) for k in ("w5", "both"))
        listed_desktop = ",".join(str(self.ids[k]) for k in ("desktop", "both"))
        configs = {
            "off": dict(OFF),
            "w5_on": {
                **OFF,
                "PRACTICE_DESK_ENABLED": True,
                "PRACTICE_DESK_USER_IDS": listed_w5,
                "PRACTICE_INSTALL_ENABLED": True,
                "PRACTICE_QR_LOGIN_ENABLED": True,
            },
        }
        # Keys the D1 desktop channel will read (CHANNEL_ISOLATION.md section 3).
        configs["desktop_keys"] = {
            **configs["w5_on"],
            "PRACTICE_DESKTOP_ENABLED": True,
            "PRACTICE_DESKTOP_USER_IDS": listed_desktop,
            "PRACTICE_DESKTOP_ADMISSION_PAUSED": False,
        }
        configs["desktop_only"] = {
            **OFF,
            "PRACTICE_QR_LOGIN_ENABLED": True,
            "PRACTICE_DESKTOP_ENABLED": True,
            "PRACTICE_DESKTOP_USER_IDS": listed_desktop,
            "PRACTICE_DESKTOP_ADMISSION_PAUSED": False,
        }
        return configs[name]

    def bearer(self, key):
        from api.auth_utils import issue_token
        from models import User, db

        if key not in self.tokens:
            with self.app.app_context():
                _, self.tokens[key] = issue_token(db.session.get(User, self.ids[key]))
        return {"Authorization": "Bearer " + self.tokens[key]}

    def web(self, key, config, markers=None):
        """Shapes of the student's web surfaces under one configuration."""
        out = {}
        with patch.dict(self.app.config, self.config(config)):
            client = self.app.test_client()
            with client.session_transaction() as session:
                session["_user_id"] = str(self.ids[key])
                session["_fresh"] = True
            for path in WEB_PATHS:
                out[path] = shape(client.get(path, headers=markers or {}))
        return out

    def mini(self, key, config, markers=None):
        out, capability = {}, None
        with patch.dict(self.app.config, self.config(config)):
            client = self.app.test_client()
            headers = {**self.bearer(key), **(markers or {})}
            for path in (
                "/api/miniprogram/student/tasks/today",
                f"/api/miniprogram/student/tasks/{self.tasks[key]}",
                "/api/miniprogram/student/stats",
                "/api/miniprogram/student/task-history",
            ):
                response = client.get(path, headers=headers)
                out[path] = shape(response)
                if path.endswith("/today"):
                    capability = (response.get_json(silent=True) or {}).get("practice_qr_login")
        return out, capability


class ChannelInvarianceTest(_AppCase):
    def test_student_outside_every_list_is_unchanged_everywhere(self):
        web, (mini, capability) = self.web("plain", "off"), self.mini("plain", "off")
        self.assertIs(capability, False)
        for config in ("w5_on", "desktop_keys", "desktop_only"):
            for markers in (None, DESKTOP_MARKERS):
                with self.subTest(config=config, markers=bool(markers)):
                    self.assertEqual(self.web("plain", config, markers), web)
                    other, flag = self.mini("plain", config, markers)
                    self.assertEqual(other, mini)
                    self.assertIs(flag, False)

    def test_desktop_admission_never_changes_ordinary_web_or_mini_program(self):
        """The same student, admitted to the desktop channel: browser and mini program as before."""
        for key, baseline_config in (("desktop", "off"), ("both", "w5_on")):
            web = self.web(key, baseline_config)
            mini, _ = self.mini(key, baseline_config)
            for config in ("desktop_keys",) if key == "both" else ("desktop_keys", "desktop_only"):
                with self.subTest(student=key, config=config):
                    self.assertEqual(self.web(key, config), web, "ordinary web changed")
                    other, _ = self.mini(key, config)
                    self.assertEqual(other, mini, "mini program shapes changed")

    def test_desktop_markers_change_nothing_for_students_not_admitted(self):
        for key, config in (("plain", "desktop_keys"), ("w5", "desktop_keys"), ("w5", "w5_on")):
            with self.subTest(student=key, config=config):
                self.assertEqual(self.web(key, config, DESKTOP_MARKERS), self.web(key, config))
                self.assertEqual(self.mini(key, config, DESKTOP_MARKERS), self.mini(key, config))

    def test_mini_program_shapes_ignore_every_list(self):
        """Lists may flip the additive practice_qr_login value, never a response shape."""
        for key in ("plain", "w5", "desktop", "both"):
            baseline, _ = self.mini(key, "off")
            for config in ("w5_on", "desktop_keys", "desktop_only"):
                with self.subTest(student=key, config=config):
                    self.assertEqual(self.mini(key, config)[0], baseline)

    def test_w5_list_changes_only_desk_surfaces_of_the_listed_student(self):
        before, after = self.web("w5", "off"), self.web("w5", "w5_on")
        changed = {path for path in WEB_PATHS if before[path] != after[path]}
        self.assertTrue(changed, "W5 desk should be visible to the listed student")
        self.assertLessEqual(changed, DESK_SURFACES)
        self.assertEqual(self.web("w5", "desktop_keys"), after, "desktop keys altered the W5 PWA")


# ---------------------------------------------------------------------------- D1 spec
#
# D1 enables the desktop channel one capability at a time. services/practice_channel.py
# declares what it implements in CAPABILITIES; each declared capability un-skips exactly its
# own spec tests below, and DesktopCapabilityGateTest (always running) refuses a declaration
# whose prerequisites are missing, an unknown name, or desktop keys read anywhere in the
# product before the module exists. Order and rules: d0/CHANNEL_ISOLATION.md sections 2-6.
CAPABILITY_ORDER = ("entry", "eligibility", "pause", "min_version", "qr", "dual_list")
CAPABILITY_NEEDS = {
    "entry": (),
    "eligibility": ("entry",),
    "pause": ("eligibility",),
    "min_version": ("entry",),
    "qr": ("eligibility", "pause"),
    "dual_list": ("eligibility",),
}
DESKTOP_ENTRY = "/practice/desktop/"
OLD_CLIENT = {**DESKTOP_MARKERS, "X-StudyTracker-Client": "desktop/0.0.9"}


def declared_capabilities() -> frozenset:
    if importlib.util.find_spec("services.practice_channel") is None:
        return frozenset()
    module = importlib.import_module("services.practice_channel")
    return frozenset(getattr(module, "CAPABILITIES", ()))


def requires(name):
    return unittest.skipUnless(
        name in declared_capabilities(),
        f"D1 capability {name!r} not declared in services.practice_channel.CAPABILITIES",
    )


class DesktopCapabilityGateTest(unittest.TestCase):
    """Runs now and in every D1 step: capabilities are declared in order, never implicitly."""

    def test_declared_capabilities_are_known_and_have_their_prerequisites(self):
        declared = declared_capabilities()
        self.assertLessEqual(declared, set(CAPABILITY_ORDER), "unknown capability")
        for name in declared:
            for need in CAPABILITY_NEEDS[name]:
                self.assertIn(need, declared, f"{name} needs {need}")

    def test_desktop_keys_are_read_only_by_the_channel_module(self):
        readers = []
        for path in [ROOT / "app.py", *sorted((ROOT / "api").glob("*.py")), *sorted((ROOT / "services").glob("*.py"))]:
            if path.name == "practice_channel.py":
                continue
            if "PRACTICE_DESKTOP_" in path.read_text(encoding="utf-8"):
                readers.append(str(path.relative_to(ROOT)))
        self.assertEqual(readers, [], "desktop keys must be read through services.practice_channel")


class DesktopChannelSpecTest(_AppCase):
    """D1 acceptance rules, enabled per capability. ChannelInvarianceTest must keep passing."""

    def signed_in(self, key):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = str(self.ids[key])
            session["_fresh"] = True
        return client

    # -- entry: recognising the desktop client before sign-in ----------------------------
    @requires("entry")
    def test_entry_is_recognised_before_sign_in_without_granting_anything(self):
        with patch.dict(self.app.config, self.config("desktop_only")):
            anonymous = self.app.test_client()
            page = anonymous.get(DESKTOP_ENTRY, headers=DESKTOP_MARKERS)
            self.assertEqual(page.status_code, 200)
            self.assertIn("no-store", page.headers.get("Cache-Control", ""))
            html = page.get_data(as_text=True)
            self.assertIn('action="/login"', html)  # account sign-in kept
            self.assertIn("qr", html.lower())  # QR sign-in kept
            self.assertNotIn("/parent", html)  # client is for students only
            # The marker alone opens no data and no desk API.
            self.assertIn(anonymous.get("/api/practice/library", headers=DESKTOP_MARKERS).status_code, (401, 403))
            # A browser without the marker is sent to the ordinary site, not to a desktop page.
            self.assertIn(anonymous.get(DESKTOP_ENTRY).status_code, (302, 404))
        with patch.dict(self.app.config, self.config("off")):
            self.assertEqual(self.app.test_client().get(DESKTOP_ENTRY, headers=DESKTOP_MARKERS).status_code, 404)

    # -- eligibility: the account decides, after sign-in --------------------------------
    @requires("eligibility")
    def test_desk_api_needs_both_desktop_marker_and_desktop_list(self):
        with patch.dict(self.app.config, self.config("desktop_only")):
            for key, markers, expected in (
                ("desktop", DESKTOP_MARKERS, 200),
                ("desktop", None, 403),
                ("plain", DESKTOP_MARKERS, 403),
            ):
                with self.subTest(student=key, markers=bool(markers)):
                    client = self.signed_in(key)
                    self.assertEqual(client.get("/api/practice/library", headers=markers or {}).status_code, expected)

    @requires("eligibility")
    def test_unlisted_student_gets_a_closed_page_with_sign_out_and_no_data(self):
        with patch.dict(self.app.config, self.config("desktop_only")):
            response = self.signed_in("plain").get(DESKTOP_ENTRY, headers=DESKTOP_MARKERS)
            self.assertEqual(response.status_code, 403)
            html = response.get_data(as_text=True)
            self.assertIn("/logout", html)
            self.assertNotIn("/api/practice/library", html)

    @requires("eligibility")
    def test_only_listed_students_pass_and_the_list_is_read_on_every_request(self):
        """CHANNEL_ISOLATION.md section 4: staff never pass (even when listed), a malformed list
        is empty, and removal from the list applies on the next request, not at session expiry."""
        listed = self.config("desktop_only")
        teacher_listed = {**listed, "PRACTICE_DESKTOP_USER_IDS": f"{listed['PRACTICE_DESKTOP_USER_IDS']},{self.ids['teacher']}"}
        with patch.dict(self.app.config, teacher_listed):
            teacher = self.signed_in("teacher")
            self.assertEqual(teacher.get(DESKTOP_ENTRY, headers=DESKTOP_MARKERS).status_code, 403)
            api = teacher.get("/api/practice/library", headers=DESKTOP_MARKERS)
            self.assertEqual(api.status_code, 403)
            self.assertEqual((api.get_json(silent=True) or {}).get("error"), "desktop_students_only")
        client = self.signed_in("desktop")
        with patch.dict(self.app.config, listed):
            self.assertEqual(client.get("/api/practice/library", headers=DESKTOP_MARKERS).status_code, 200)
        for user_ids in ("", f"{self.ids['desktop']};x", "not-a-number"):
            with self.subTest(user_ids=user_ids), patch.dict(
                self.app.config, {**listed, "PRACTICE_DESKTOP_USER_IDS": user_ids}
            ):
                api = client.get("/api/practice/library", headers=DESKTOP_MARKERS)
                self.assertEqual(api.status_code, 403)  # same session, next request: closed
                self.assertEqual((api.get_json(silent=True) or {}).get("error"), "desktop_not_enabled")

    # -- pause: admissions stop, the website and mini program do not --------------------
    @requires("pause")
    def test_admission_pause_closes_desktop_channel_only(self):
        config = {**self.config("desktop_only"), "PRACTICE_DESKTOP_ADMISSION_PAUSED": True}
        with patch.dict(self.app.config, config):
            client = self.signed_in("desktop")
            self.assertEqual(client.get("/api/practice/library", headers=DESKTOP_MARKERS).status_code, 403)
            entry = self.app.test_client().get(DESKTOP_ENTRY, headers=DESKTOP_MARKERS)
            self.assertEqual(entry.status_code, 503)  # paused notice before sign-in, no QR start
        self.assertEqual(self.web("desktop", "off"), self.web("desktop", "desktop_only"))
        self.assertEqual(self.mini("desktop", "off")[0], self.mini("desktop", "desktop_only")[0])

    # -- min_version: an old client is told to update, nothing else changes -------------
    @requires("min_version")
    def test_client_below_minimum_version_gets_upgrade_answer_only(self):
        config = {**self.config("desktop_only"), "PRACTICE_DESKTOP_MIN_VERSION": "0.1.0"}
        with patch.dict(self.app.config, config):
            self.assertEqual(self.app.test_client().get(DESKTOP_ENTRY, headers=OLD_CLIENT).status_code, 426)
            client = self.signed_in("desktop")
            api = client.get("/api/practice/library", headers=OLD_CLIENT)
            self.assertEqual(api.status_code, 426)
            self.assertEqual((api.get_json(silent=True) or {}).get("error"), "client_upgrade_required")
            self.assertEqual(client.get("/api/practice/library", headers=DESKTOP_MARKERS).status_code, 200)
            garbled = {**DESKTOP_MARKERS, "X-StudyTracker-Client": "desktop/not-a-version"}
            self.assertEqual(client.get("/api/practice/library", headers=garbled).status_code, 426)
            # Submissions never depend on the channel: an in-flight answer from an old client
            # is not refused by the version gate (the ordinary submit rules apply).
            self.assertNotEqual(
                client.post(f"/api/reading/test/{'ielts10_test1_reading'}/submit", headers=OLD_CLIENT, json={}).status_code,
                426,
            )

    # -- qr: the QR sign-in is tied to the channel that started it ----------------------
    @requires("qr")
    def test_mini_program_capability_is_any_channel(self):
        _, capability = self.mini("desktop", "desktop_only")
        self.assertIs(capability, True)

    @requires("qr")
    def test_qr_started_on_desktop_needs_a_desktop_listed_phone_and_the_same_channel(self):
        """W4 QR flow (create -> phone scan/confirm -> consume) with a channel recorded on the
        request row: the phone must be on the desktop list, and only the desktop client that
        started it (same cookie jar AND desktop marker) may consume it."""
        import secrets

        import services.practice_qr_login as qr

        origin = {"Origin": "http://localhost"}

        def browser(markers):
            # The desktop entry page offers the QR option itself (section 3) and issues its token.
            client = self.app.test_client()
            self.assertEqual(client.get(DESKTOP_ENTRY, headers=markers).status_code, 200)
            with client.session_transaction() as session:
                client.csrf = session.get(qr.CSRF_KEY)
            return client

        def browser_post(client, path, body, markers):
            return client.post(
                "/api/practice/qr-login" + path,
                json=body,
                headers={"X-CSRF-Token": client.csrf or "", **origin, **markers},
            )

        def phone_post(key, action, code):
            return self.app.test_client().post(
                f"/api/practice/qr-login/{action}", json={"code": code}, headers=self.bearer(key)
            )

        with patch.dict(self.app.config, self.config("desktop_only")):
            desktop = browser(DESKTOP_MARKERS)
            nonce = secrets.token_urlsafe(24)
            with patch("services.practice_qr_login._new_nonce", return_value=nonce):
                created = browser_post(desktop, "/create", {"next": "https://outside.invalid/x"}, DESKTOP_MARKERS)
            self.assertEqual(created.status_code, 200, created.get_data(as_text=True)[:200])
            code, ticket = qr.PREFIX + nonce, created.get_json()["ticket"]
            refused = phone_post("plain", "scan", code)
            self.assertEqual((refused.get_json(silent=True) or {}).get("error"), "desktop_not_enabled")
            self.assertEqual(phone_post("desktop", "scan", code).status_code, 200)
            self.assertEqual(phone_post("desktop", "confirm", code).status_code, 200)
            # Same cookie jar without the desktop marker: refused, nothing signed in.
            mismatch = browser_post(desktop, "/consume", {"ticket": ticket}, {})
            self.assertEqual(mismatch.status_code, 409)
            self.assertEqual((mismatch.get_json(silent=True) or {}).get("error"), "channel_mismatch")
            done = browser_post(desktop, "/consume", {"ticket": ticket}, DESKTOP_MARKERS)
            self.assertEqual(done.status_code, 200)
            # The landing page is fixed: an outside "next" is never followed (section 3).
            self.assertEqual(done.get_json().get("redirect"), DESKTOP_ENTRY)

        # Pausing voids a desktop QR request that is not confirmed yet (section 5).
        with patch.dict(self.app.config, self.config("desktop_only")):
            desktop = browser(DESKTOP_MARKERS)
            nonce = secrets.token_urlsafe(24)
            with patch("services.practice_qr_login._new_nonce", return_value=nonce):
                self.assertEqual(browser_post(desktop, "/create", {"next": "/"}, DESKTOP_MARKERS).status_code, 200)
        paused = {**self.config("desktop_only"), "PRACTICE_DESKTOP_ADMISSION_PAUSED": True}
        with patch.dict(self.app.config, paused):
            scan = phone_post("desktop", "scan", qr.PREFIX + nonce)
            self.assertNotEqual(scan.status_code, 200)
            self.assertEqual((scan.get_json(silent=True) or {}).get("error"), "desktop_paused")

    # -- dual_list: each list keeps its own surface ------------------------------------
    @requires("dual_list")
    def test_each_list_keeps_its_own_surface(self):
        with patch.dict(self.app.config, self.config("desktop_keys")):
            both = self.signed_in("both")
            self.assertEqual(both.get("/api/practice/library", headers=DESKTOP_MARKERS).status_code, 200)
            self.assertEqual(both.get("/practice/app/manifest.webmanifest", headers=DESKTOP_MARKERS).status_code, 404)
            only_desktop = self.signed_in("desktop")
            self.assertEqual(only_desktop.get("/practice/app/manifest.webmanifest").status_code, 404)
            self.assertEqual(only_desktop.get("/api/practice/library").status_code, 403)
            only_w5 = self.signed_in("w5")
            self.assertEqual(only_w5.get(DESKTOP_ENTRY, headers=DESKTOP_MARKERS).status_code, 403)
            self.assertEqual(only_w5.get("/api/practice/library").status_code, 200)
        self.assertEqual(self.web("both", "w5_on"), self.web("both", "desktop_keys"))


if __name__ == "__main__":
    unittest.main()
