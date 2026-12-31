"""W6 D0-4: channel isolation regression tests (web / Electron / iPad PWA / mini program).

The legacy list, ``PRACTICE_DESK_USER_IDS``, decides the study desk, the iPad install and the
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
import tempfile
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
LAB_HOST = "127.0.0.1:43971"
LAB = "http://" + LAB_HOST
LIBRARIES = {
    "/api/practice/library/reading": ("ielts10_test1_reading", "passages"),
    "/api/practice/library/listening": ("ielts10_test1", "sections"),
}
DESK_READS = (*LIBRARIES, "/api/practice/identity", "/api/practice/tasks", "/api/practice/recent",
              "/api/practice/history", "/api/practice/mock-exams")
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
    *LIBRARIES,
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
    *LIBRARIES,
    "/api/practice/recent",
    "/api/practice/saved-words",
    "/practice/app/",
    "/practice/app/manifest.webmanifest",
}

# Every reader of the desk list, as (file, stripped source line). Keep in step with
# d0/CHANNEL_ISOLATION.md section 1.
CENSUS_PATTERN = re.compile(
    r"pwa_user_ids\(|pwa_participant\(|desk_user_ids\(|study_desk\.(enabled|participant)\(|\bapp_words_eligible\(|practice_qr_login\.eligible\("
    r"|practice_install_eligible\(|practice_install\.eligible\(|\bparticipant\(\)"
)
CENSUS = {
    ("app.py", '"student_desk": bool(profile and study_desk.enabled()),'),
    ("app.py", "if study_desk.enabled():"),
    ("api/study_desk.py", "def participant():"),
    ("api/study_desk.py", "ids = practice_access.desk_user_ids()"),
    ("api/study_desk.py", "if participant():"),
    ("api/study_desk.py", "def pwa_participant():"),
    ("api/study_desk.py", "ids = practice_access.pwa_user_ids()"),
    ("api/study_desk.py", "and pwa_participant()"),
    ("api/study_desk.py", "if pwa_participant():"),
    ("services/practice_access.py", "def pwa_user_ids() -> frozenset[str]:"),
    ("api/toefl_mock.py", "and practice_install.eligible()"),
    ("api/study_desk.py", "and practice_install.eligible()"),
    ("api/study_desk.py", "def app_words_eligible():"),
    ("api/study_desk.py", "if not app_words_eligible():"),
    ("api/study_desk.py", "or not app_words_eligible()"),
    (
        "api/practice_vocabulary.py",
        "if study_desk.app_words_eligible() and practice_access.owns(task, student.profile):",
    ),
    (
        "api/practice_vocabulary_review.py",
        'if request.args.getlist("return_to") == [APP_WORDS] and study_desk.app_words_eligible():',
    ),
    ("api/miniprogram.py", '"practice_qr_login": practice_qr_login.eligible(user) is not None,'),
    ("api/practice_install.py", "practice_access.desk_user_ids() or practice_access.pwa_user_ids()"),
    ("api/practice_install.py", "and (study_desk.participant() or study_desk.pwa_participant())"),
    ("services/practice_qr_login.py", "return bool(practice_access.desk_user_ids())"),
    ("services/practice_qr_login.py", "return str(user.id) in practice_access.desk_user_ids()"),
    ("services/practice_access.py", "def desk_user_ids() -> frozenset[str]:"),
    ("templates/practice/desk.html", "{% set install_offer = not subject and practice_install_eligible() %}"),
    ("templates/practice/_account.html", "and practice_install_eligible is defined and practice_install_eligible() %}"),
    (
        "templates/reading/test_practice.html",
        "and practice_install_eligible is defined and practice_install_eligible() %}",
    ),
    (
        "templates/listening/jijing_index.html",
        "and practice_install_eligible is defined and practice_install_eligible() %}",
    ),
    (
        "templates/listening/jijing_part.html",
        "and practice_install_eligible is defined and practice_install_eligible() %}",
    ),
    (
        "templates/listening/test_practice.html",
        "and practice_install_eligible is defined and practice_install_eligible() %}",
    ),
}
CENSUS_COUNTS = {
    ("app.py", "if study_desk.enabled():"): 3,
    ("api/study_desk.py", "if participant():"): 2,
}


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
            "PRACTICE_DESKTOP_HOSTS": LAB_HOST,
            "PRACTICE_DESKTOP_ENABLED": True,
            "PRACTICE_DESKTOP_USER_IDS": listed_desktop,
            "PRACTICE_DESKTOP_ADMISSION_PAUSED": False,
        }
        configs["desktop_closed"] = {
            **configs["desktop_keys"],
            "PRACTICE_DESKTOP_ADMISSION_PAUSED": True,
            "PRACTICE_DESKTOP_MIN_VERSION": "9.0.0",
        }
        configs["desktop_only"] = {
            **OFF,
            "PRACTICE_QR_LOGIN_ENABLED": True,
            "PRACTICE_DESKTOP_QR_ENABLED": True,
            "PRACTICE_DESKTOP_HOSTS": LAB_HOST,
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
    def _web_login(self, name, password, expected=None, *, by_name=True):
        client = self.app.test_client()
        page = client.post(
            "/login?mode=student" if by_name else "/login",
            data={"student_name" if by_name else "username": name, "password": password, "next": "/student/today"},
        )
        with client.session_transaction() as session:
            if expected is None:
                self.assertNotIn("_user_id", session)
                self.assertEqual(page.status_code, 200)
                self.assertIn(b'role="alert"', page.data)
                return
            self.assertEqual(session.get("_user_id"), str(self.ids[expected]))
        self.assertEqual(page.location, "/student/today")
        self.assertEqual(client.get("/logout").location, "/login?mode=student" if by_name else "/login")

    def test_student_name_login_preserves_the_existing_wechat_binding_and_mini_login(self):
        from models import User, db

        headers = self.bearer("plain")
        password = uuid.uuid4().hex
        with self.app.app_context():
            user = db.session.get(User, self.ids["plain"])
            user.set_password(password)
            name = user.student_profile.full_name
            binding = user.wechat_openid, user.auth_token_hash
            db.session.commit()
        self._web_login(name, "")
        self._web_login(name, "wrong")
        self._web_login(f"  {name}  ", password, "plain")
        with self.app.app_context():
            user = db.session.get(User, self.ids["plain"])
            self.assertEqual((user.wechat_openid, user.auth_token_hash), binding)
        task = f"/api/miniprogram/student/tasks/{self.tasks['plain']}"
        self.assertEqual(self.app.test_client().get(task, headers=headers).status_code, 200)

    def test_namesakes_need_usernames_even_if_one_profile_was_deleted(self):
        from models import User, db

        passwords = [uuid.uuid4().hex for _ in range(2)]
        with self.app.app_context():
            users = [db.session.get(User, self.ids[k]) for k in ("plain", "w5")]
            name = users[0].student_profile.full_name
            for user, password in zip(users, passwords, strict=True):
                user.student_profile.full_name = name
                user.set_password(password)
            usernames = [user.username for user in users]
            db.session.commit()
        for key, username, password in zip(("plain", "w5"), usernames, passwords, strict=True):
            self._web_login(name, password)
            self._web_login(username, password, key, by_name=False)
        with self.app.app_context():
            db.session.get(User, self.ids["w5"]).student_profile.is_deleted = True
            db.session.commit()
        self._web_login(name, passwords[0])

    def test_exact_username_has_priority_without_password_fallback_to_a_student(self):
        from models import User, db

        password, other = uuid.uuid4().hex, uuid.uuid4().hex
        with self.app.app_context():
            first = db.session.get(User, self.ids["plain"])
            second = db.session.get(User, self.ids["w5"])
            name = first.username
            second.student_profile.full_name = name
            first.set_password(password)
            second.set_password(other)
            db.session.commit()
        self._web_login(name, password, "plain", by_name=False)
        self._web_login(name, other, by_name=False)
        self._web_login(name, other, "w5")
        self._web_login(name, password)
        with self.app.app_context():
            db.session.get(User, self.ids["plain"]).is_active = False
            db.session.commit()
        self._web_login(name, other, by_name=False)
        self._web_login(name, other, "w5")

    def test_name_requires_a_live_profile_bound_to_an_active_student(self):
        from models import User, db

        password = uuid.uuid4().hex
        with self.app.app_context():
            keys = ("plain", "w5", "desktop", "both")
            users = [db.session.get(User, self.ids[k]) for k in keys]
            names = [u.student_profile.full_name for u in users]
            for user in users:
                user.set_password(password)
            users[0].is_active = False
            users[1].student_profile.is_deleted = True
            users[2].student_profile.user_id = None
            users[3].role = User.ROLE_TEACHER
            db.session.commit()
        for name in names:
            with self.subTest(name=name):
                self._web_login(name, password)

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
                    self.assertEqual(self.web(key, config, DESKTOP_MARKERS), web)
                    self.assertEqual(self.mini(key, config, DESKTOP_MARKERS), self.mini(key, config))
                    other, _ = self.mini(key, config)
                    self.assertEqual(other, mini, "mini program shapes changed")

    def test_closing_the_desktop_channel_is_not_noticed_elsewhere(self):
        for key in ("plain", "w5", "desktop", "both"):
            web, mini = self.web(key, "desktop_keys"), self.mini(key, "desktop_keys")[0]
            for markers in (None, DESKTOP_MARKERS):
                with self.subTest(student=key, markers=bool(markers)):
                    self.assertEqual(self.web(key, "desktop_closed", markers), web)
                    self.assertEqual(self.mini(key, "desktop_closed", markers)[0], mini)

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


class _DesktopCase(_AppCase):
    def setUp(self):
        super().setUp()
        # Exercise both real catalog readers and unit projections with synthetic files only.
        root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "static"
        root.mkdir()  # beside it the exams put their list of checked recordings
        self.addCleanup(setattr, self.app, "static_folder", self.app.static_folder)
        self.app.static_folder = str(root)
        for path, (test_id, units) in LIBRARIES.items():
            folder = root / (path.rsplit("/", 1)[1] + "_tests")
            folder.mkdir()
            unit = {"title": test_id, "groups": [{"questions": [{"number": 1}]}]}
            (folder / (test_id + ".json")).write_text(json.dumps({units: [unit]}))

    def signed_in(self, key, *, base=LAB):
        client = self.app.test_client()
        with client.session_transaction(base_url=base) as session:
            session["_user_id"] = str(self.ids[key])
            session["_fresh"] = True
        return client

    def read(self, client, path, status=200, headers=DESKTOP_MARKERS):
        response = client.get(path, base_url=LAB, headers=headers)
        self.assertEqual(response.status_code, status, path)
        self.assertIn("no-store", response.headers.get("Cache-Control", ""), path)
        if path in DESK_READS:
            self.assertTrue(response.is_json, path)
            data = response.get_json()
            if status != 200:
                self.assertFalse(
                    {"records", "books", "sessions", "groups", "name", "owner_key"} & data.keys()
                )
            elif path in LIBRARIES:
                test = data["books"][0]["tests"][0]
                self.assertEqual(test["id"], LIBRARIES[path][0])
                self.assertEqual(test["question_count"], 1)
                self.assertEqual(test["units"][0]["total"], 1)
                self.assertEqual(test["units"][0]["title"], test["id"])
        return response

    def logout(self, client):
        response = self.read(client, DESKTOP_ENTRY + "logout?next=/student/today", 302)
        self.assertEqual(response.location, DESKTOP_ENTRY)
        self.assertIn(b'name="username"', self.read(client, DESKTOP_ENTRY).data)
        self.read(client, "/api/practice/tasks", 401)


class DesktopChannelSpecTest(_DesktopCase):
    """The nine D1 acceptance rules, enabled per capability."""

    # -- entry: recognising the desktop client before sign-in ----------------------------
    @requires("entry")
    def test_entry_is_recognised_before_sign_in_without_granting_anything(self):
        from models import PracticeQrLogin
        from services import practice_qr_login

        with patch.dict(self.app.config, self.config("desktop_keys")):
            anonymous = self.app.test_client()
            with self.app.app_context():
                before = PracticeQrLogin.query.count()
            with patch.object(practice_qr_login, "entry") as qr_entry:
                html = self.read(anonymous, DESKTOP_ENTRY).get_data(as_text=True)
                qr_entry.assert_not_called()
            self.assertIn('action="/login"', html)
            for field in ('name="username"', 'name="password"', 'type="submit"'):
                self.assertIn(field, html)
            for fragment in (
                "扫码",
                "二维码",
                'id="qrLogin',
                "practice_qr_login.js",
                "/qr-login/",
                "entry=qr",
                "/parent",
                "/classroom",
                "/teacher",
                "托福",
                "安装",
            ):
                self.assertNotIn(fragment, html)
            with anonymous.session_transaction(base_url=LAB) as session:
                self.assertNotIn(practice_qr_login.CSRF_KEY, session)
                self.assertNotIn("_user_id", session)
            for action in ("scan", "confirm", "cancel"):
                path = "/api/practice/qr-login/" + action
                for base in ("http://localhost", LAB):
                    phone = anonymous.post(path, base_url=base, headers=DESKTOP_MARKERS)
                    self.assertEqual(phone.status_code, 401, path)
                    self.assertEqual(phone.json, {"ok": False, "error": "missing_token"})
            with patch.object(practice_qr_login, "create") as create:
                response = anonymous.post(
                    "/api/practice/qr-login/create", base_url=LAB, headers=DESKTOP_MARKERS
                )
                self.assertEqual(response.status_code, 404)
                create.assert_not_called()
            with self.app.app_context():
                self.assertEqual(PracticeQrLogin.query.count(), before)
            for path in DESK_READS:
                self.read(anonymous, path, 401)
            self.read(anonymous, DESKTOP_ENTRY, 404, {})
            self.assertEqual(anonymous.get(DESKTOP_ENTRY, headers=DESKTOP_MARKERS).status_code, 404)
        with patch.dict(self.app.config, self.config("off")):
            self.read(anonymous, DESKTOP_ENTRY, 404)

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
                    for path in DESK_READS:
                        self.read(client, path, expected, markers or {})

    @requires("eligibility")
    def test_unlisted_student_gets_a_closed_page_with_sign_out_and_no_data(self):
        with patch.dict(self.app.config, self.config("desktop_only")):
            client = self.signed_in("plain")
            html = self.read(client, DESKTOP_ENTRY, 403).get_data(as_text=True)
            self.assertIn("/practice/desktop/logout", html)
            self.assertIn("尚未开通", html)
            for fragment in (
                "/api/practice/library",
                "data-owner",
                "渠道合成",
                "desk.js",
                "/classroom",
                "托福",
            ):
                self.assertNotIn(fragment, html)
            self.logout(client)

    @requires("eligibility")
    def test_only_listed_students_pass_and_the_list_is_read_on_every_request(self):
        from models import User, db

        listed = self.config("desktop_only")
        teacher_listed = {
            **listed,
            "PRACTICE_DESKTOP_USER_IDS": f"{listed['PRACTICE_DESKTOP_USER_IDS']},{self.ids['teacher']}",
        }
        with patch.dict(self.app.config, teacher_listed):
            teacher = self.signed_in("teacher")
            for role in (User.ROLE_TEACHER, User.ROLE_PARENT, User.ROLE_ADMIN, User.ROLE_ASSISTANT):
                with self.app.app_context():
                    db.session.get(User, self.ids["teacher"]).role = role
                    db.session.commit()
                self.read(teacher, DESKTOP_ENTRY, 403)
                for path in DESK_READS:
                    api = self.read(teacher, path, 403)
                    self.assertEqual(api.json.get("error"), "desktop_students_only")
            self.logout(teacher)
        client = self.signed_in("desktop")
        with patch.dict(self.app.config, listed):
            self.read(client, DESKTOP_ENTRY)
            for path in DESK_READS:
                self.read(client, path)
        student = str(self.ids["desktop"])
        for user_ids in (
            "",
            f"{student};x",
            "not-a-number",
            f"{student},x",
            f"0,{student}",
            f"{student},",
            f"{student},01",
            f"{student},１",
            str(self.ids["both"]),
            self.ids["desktop"],
            None,
        ):
            with (
                self.subTest(user_ids=user_ids),
                patch.dict(self.app.config, {**listed, "PRACTICE_DESKTOP_USER_IDS": user_ids}),
            ):
                self.read(client, DESKTOP_ENTRY, 403)
                for path in DESK_READS:
                    api = self.read(client, path, 403)
                    self.assertEqual(api.json.get("error"), "desktop_not_enabled")

    # -- pause: admissions stop, the website and mini program do not --------------------
    @requires("pause")
    def test_admission_pause_closes_desktop_channel_only(self):
        config = {**self.config("desktop_only"), "PRACTICE_DESKTOP_ADMISSION_PAUSED": True}
        with patch.dict(self.app.config, config):
            client = self.signed_in("desktop")
            self.assertEqual(
                client.get(
                    "/api/practice/library/reading", base_url=LAB, headers=DESKTOP_MARKERS
                ).status_code,
                403,
            )
            entry = self.app.test_client().get(DESKTOP_ENTRY, base_url=LAB, headers=DESKTOP_MARKERS)
            self.assertEqual(entry.status_code, 503)  # paused notice before sign-in, no QR start
        self.assertEqual(self.web("desktop", "off"), self.web("desktop", "desktop_only"))
        self.assertEqual(self.mini("desktop", "off")[0], self.mini("desktop", "desktop_only")[0])

    # -- min_version: an old client is told to update, nothing else changes -------------
    @requires("min_version")
    def test_client_below_minimum_version_gets_upgrade_answer_only(self):
        config = {**self.config("desktop_only"), "PRACTICE_DESKTOP_MIN_VERSION": "0.1.0"}
        with patch.dict(self.app.config, config):
            self.assertEqual(
                self.app.test_client()
                .get(DESKTOP_ENTRY, base_url=LAB, headers=OLD_CLIENT)
                .status_code,
                426,
            )
            client = self.signed_in("desktop")
            api = client.get("/api/practice/library/reading", base_url=LAB, headers=OLD_CLIENT)
            self.assertEqual(api.status_code, 426)
            self.assertEqual(
                (api.get_json(silent=True) or {}).get("error"), "client_upgrade_required"
            )
            self.assertEqual(
                client.get(
                    "/api/practice/library/reading", base_url=LAB, headers=DESKTOP_MARKERS
                ).status_code,
                200,
            )
            garbled = {**DESKTOP_MARKERS, "X-StudyTracker-Client": "desktop/not-a-version"}
            self.assertEqual(
                client.get(
                    "/api/practice/library/reading", base_url=LAB, headers=garbled
                ).status_code,
                426,
            )
            # Submissions never depend on the channel: an in-flight answer from an old client
            # is not refused by the version gate (the ordinary submit rules apply).
            self.assertNotEqual(
                client.post(
                    f"/api/reading/test/{'ielts10_test1_reading'}/submit",
                    headers=OLD_CLIENT,
                    json={},
                ).status_code,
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

        origin = {"Origin": LAB}

        def browser(markers):
            # The desktop entry page offers the QR option itself (section 3) and issues its token.
            client = self.app.test_client()
            self.assertEqual(
                client.get(DESKTOP_ENTRY, base_url=LAB, headers=markers).status_code, 200
            )
            with client.session_transaction(base_url=LAB) as session:
                client.csrf = session.get(qr.CSRF_KEY)
            return client

        def browser_post(client, path, body, markers):
            return client.post(
                "/api/practice/qr-login" + path,
                base_url=LAB,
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
                created = browser_post(
                    desktop, "/create", {"next": "https://outside.invalid/x"}, DESKTOP_MARKERS
                )
            self.assertEqual(created.status_code, 200, created.get_data(as_text=True)[:200])
            code, ticket = qr.PREFIX + nonce, created.get_json()["ticket"]
            refused = phone_post("plain", "scan", code)
            self.assertEqual(
                (refused.get_json(silent=True) or {}).get("error"), "desktop_not_enabled"
            )
            self.assertEqual(phone_post("desktop", "scan", code).status_code, 200)
            self.assertEqual(phone_post("desktop", "confirm", code).status_code, 200)
            # Same cookie jar without the desktop marker: refused, nothing signed in.
            mismatch = browser_post(desktop, "/consume", {"ticket": ticket}, {})
            self.assertEqual(mismatch.status_code, 409)
            self.assertEqual(
                (mismatch.get_json(silent=True) or {}).get("error"), "channel_mismatch"
            )
            done = browser_post(desktop, "/consume", {"ticket": ticket}, DESKTOP_MARKERS)
            self.assertEqual(done.status_code, 200)
            # The landing page is fixed: an outside "next" is never followed (section 3).
            self.assertEqual(done.get_json().get("redirect"), DESKTOP_ENTRY)

        # Pausing voids a desktop QR request that is not confirmed yet (section 5).
        with patch.dict(self.app.config, self.config("desktop_only")):
            desktop = browser(DESKTOP_MARKERS)
            nonce = secrets.token_urlsafe(24)
            with patch("services.practice_qr_login._new_nonce", return_value=nonce):
                self.assertEqual(
                    browser_post(desktop, "/create", {"next": "/"}, DESKTOP_MARKERS).status_code,
                    200,
                )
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
            self.assertEqual(
                both.get(
                    "/api/practice/library/reading", base_url=LAB, headers=DESKTOP_MARKERS
                ).status_code,
                200,
            )
            self.assertEqual(
                both.get(
                    "/practice/app/manifest.webmanifest", base_url=LAB, headers=DESKTOP_MARKERS
                ).status_code,
                404,
            )
            only_desktop = self.signed_in("desktop", base="http://localhost")
            self.assertEqual(
                only_desktop.get("/practice/app/manifest.webmanifest").status_code, 404
            )
            self.assertEqual(only_desktop.get("/api/practice/library/reading").status_code, 403)
            only_w5 = self.signed_in("w5")
            self.assertEqual(
                only_w5.get(DESKTOP_ENTRY, base_url=LAB, headers=DESKTOP_MARKERS).status_code, 403
            )
            self.assertEqual(
                self.signed_in("w5", base="http://localhost")
                .get("/api/practice/library/reading")
                .status_code,
                200,
            )
        self.assertEqual(self.web("both", "w5_on"), self.web("both", "desktop_keys"))


class DesktopIsolationTest(_DesktopCase):
    """Independent host and multi-list regressions for the D1.2 lab."""

    def test_dedicated_authority_and_precise_marker_required(self):
        config = self.config("desktop_keys")
        client = self.signed_in("both")
        for host in (
            "",
            None,
            "*",
            LAB,
            "127.0.0.1",
            LAB_HOST + ",",
            "127.0.0.1:43972",
            "localhost:43971",
        ):
            with patch.dict(self.app.config, {**config, "PRACTICE_DESKTOP_HOSTS": host}):
                self.read(client, DESKTOP_ENTRY, 404)
        for enabled in (False, 1, "1", "true"):
            with patch.dict(self.app.config, {**config, "PRACTICE_DESKTOP_ENABLED": enabled}):
                self.read(client, DESKTOP_ENTRY, 404)
        with patch.dict(self.app.config, config):
            with patch.dict(self.app.config, PRACTICE_DESKTOP_ENABLED=False):
                self.read(client, DESKTOP_ENTRY, 404)
                for path in DESK_READS:
                    self.read(client, path, 403)
                self.assertEqual(
                    client.post("/login", base_url=LAB, headers=DESKTOP_MARKERS).status_code, 404
                )
            for base in (
                LAB.replace("http:", "https:"),
                "http://127.0.0.1:43970",
                "http://localhost",
            ):
                headers = {**DESKTOP_MARKERS, "X-Forwarded-Host": LAB_HOST}
                self.assertEqual(
                    client.get(DESKTOP_ENTRY, base_url=base, headers=headers).status_code, 404
                )
            for marker in (
                "",
                "desktop",
                "desktop/",
                "desktop/1.0",
                "desktop/01.0.0",
                "desktop/1.0.0-01",
                "Desktop/1.0.0",
                "desktop/1.0.0 ",
                "desktop/1.0.0,desktop/1.0.0",
                "desktop/1.0.０",
            ):
                headers = {**DESKTOP_MARKERS, "X-StudyTracker-Client": marker}
                self.read(client, DESKTOP_ENTRY, 404, headers)
                self.read(client, "/api/practice/tasks", 403, headers)
            self.read(
                client, DESKTOP_ENTRY, 200, {"X-StudyTracker-Client": "desktop/0.1.0-d12.0+lab"}
            )

    def test_dedicated_host_never_borrows_w5_or_pwa_and_rechecks_after_removal(self):
        config = {
            **self.config("desktop_keys"),
            "PRACTICE_APP_UI_V2_ENABLED": True,
            "PRACTICE_PWA_USER_IDS": f"{self.ids['plain']},{self.ids['both']}",
        }
        with patch.dict(self.app.config, config):
            for key in ("plain", "w5", "both", "desktop"):
                client = self.signed_in(key)
                web = self.signed_in(key, base="http://localhost")
                owner = web.get("/api/practice/identity").json["owner_key"]
                headers = {**DESKTOP_MARKERS, "X-Practice-Owner": owner}
                for markers in ({}, DESKTOP_MARKERS):
                    window = web.get("/practice/app/", headers=markers)
                    self.assertEqual(window.status_code, 302 if key == "desktop" else 200)
                    self.assertEqual(b"data-desk-v2" in window.data, key != "desktop")
                    self.assertEqual(
                        b"desk.js" in web.get("/practice", headers=markers).data,
                        key in ("w5", "both"),
                    )
                allowed = key in ("both", "desktop")
                page = self.read(client, DESKTOP_ENTRY, 200 if allowed else 403)
                if allowed:
                    self.assertIn(b"data-desk-v2", page.data)
                    self.assertIn(b"/practice/desktop/logout", page.data)
                    for fragment in (
                        "practice_install.js",
                        "manifest.webmanifest",
                        "/practice/app/",
                        "安装",
                        "托福",
                        "/classroom",
                        "/student/today",
                        "/practice?layout",
                        "/teacher",
                        "/parent",
                    ):
                        self.assertNotIn(fragment, page.get_data(as_text=True))
                    self.assertEqual(
                        self.read(client, "/api/practice/identity").json["owner_key"], owner
                    )
                for path in DESK_READS:
                    self.read(client, path, 200 if allowed else 403, headers)
                    self.read(client, path, 403, {**headers, "X-Practice-Owner": "someone-else"})
                    self.read(client, path, 403, {})
                for path in (
                    "/practice",
                    "/student/today",
                    "/classroom",
                    "/practice/app/",
                    "/practice/app/manifest.webmanifest",
                    "/toefl/mock",
                    "/api/practice/qr-login/status",
                    "/reading/tests",
                    "/listening/tests",
                    "/api/practice/app/words",
                    "/api/practice/saved-words",
                ):
                    denied = self.read(client, path, 404)
                    self.assertNotIn(b"/classroom", denied.data)
                    self.assertNotIn(b'href="/practice"', denied.data)
                with patch.dict(self.app.config, PRACTICE_DESKTOP_USER_IDS=""):
                    self.read(client, DESKTOP_ENTRY, 403)
                    for path in DESK_READS:
                        self.read(client, path, 403, headers)
                    self.assertEqual(
                        web.get("/practice/app/").status_code, 302 if key == "desktop" else 200
                    )

    def test_active_bound_web_student_required(self):
        from models import StudentProfile, User, db

        with patch.dict(self.app.config, self.config("desktop_only")):
            client = self.signed_in("desktop")
            for extra in (self.bearer("plain"), {"User-Agent": "WeChat miniProgram"}):
                for path in (DESKTOP_ENTRY, *DESK_READS):
                    self.read(client, path, 403, {**DESKTOP_MARKERS, **extra})
            with patch.dict(self.app.config, PRACTICE_CLASSROOM_CHECK=lambda: True):
                for path in (DESKTOP_ENTRY, *DESK_READS):
                    self.read(client, path, 403)
            with client.session_transaction(base_url=LAB) as session:
                session["classroom_unlocked"] = True
            self.read(client, DESKTOP_ENTRY, 403)
            client = self.signed_in("desktop")
            for active, deleted in ((True, False), (False, False), (True, True)):
                with self.app.app_context():
                    db.session.get(User, self.ids["desktop"]).is_active = active
                    StudentProfile.query.filter_by(
                        user_id=self.ids["desktop"]
                    ).one().is_deleted = deleted
                    db.session.commit()
                for path in (DESKTOP_ENTRY, *DESK_READS):
                    self.read(client, path, 200 if active and not deleted else 403)

    def test_login_retry_is_per_account_and_expires(self):
        from models import User, db
        from services import web_login

        secret = uuid.uuid4().hex
        with self.app.app_context():
            first, second = (db.session.get(User, self.ids[key]) for key in ("desktop", "both"))
            first.set_password(secret)
            second.set_password(secret)
            names = first.username, second.username
            alias = first.student_profile.full_name
            db.session.commit()
        client = self.app.test_client()
        def login(name, password, peer="192.0.2.17"):
            return client.post("/login", base_url=LAB, headers=DESKTOP_MARKERS,
                               data={"username": name, "password": password},
                               environ_base={"REMOTE_ADDR": peer})

        with patch.dict(self.app.config, self.config("desktop_only")), patch.dict(
            web_login._attempts, clear=True
        ), patch.object(web_login, "_LIMIT", 2), patch.object(web_login, "time") as clock:
            clock.monotonic.return_value = 100
            self.assertEqual(login(names[0], "bad").status_code, 200)
            self.assertEqual(login(names[0], secret).status_code, 302)
            self.logout(client)
            for _ in range(2):
                self.assertEqual(login(" " + names[0], "bad").status_code, 200)
            blocked = login(names[0], secret)
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(login(alias, secret).status_code, 429)
            self.assertEqual(int(blocked.headers["Retry-After"]), web_login._WINDOW)
            self.assertIn("秒后再试", blocked.get_data(as_text=True))
            self.read(client, "/api/practice/identity", 401)
            self.assertEqual(login(names[1], secret).status_code, 302)
            self.logout(client)
            self.assertEqual(login(names[0], secret, "192.0.2.18").status_code, 302)
            self.logout(client)
            clock.monotonic.return_value += web_login._WINDOW
            self.assertEqual(login(names[0], secret).status_code, 302)
            self.logout(client)
            self.assertEqual(login(alias, "bad").status_code, 200)
            self.assertEqual(login(names[0], "bad").status_code, 200)
            self.assertEqual(login(names[0], secret).status_code, 429)

    def test_desk_origin_only_signs_in_the_selected_student(self):
        from models import User, db

        secret = uuid.uuid4().hex
        origin = "https://desk.studytracker.xin"
        with self.app.app_context():
            users = [db.session.get(User, self.ids[key]) for key in ("desktop", "both")]
            for user in users:
                user.set_password(secret)
            allowed, other = (user.username for user in users)
            allowed_name, other_name = (user.student_profile.full_name for user in users)
            db.session.commit()
        client = self.app.test_client()
        settings = dict(self.config("desktop_only"), PRACTICE_DESKTOP_HOSTS=origin,
                        PRACTICE_DESKTOP_USER_IDS=str(self.ids["desktop"]))
        with patch.dict(self.app.config, settings):
            def login(name):
                return client.post("/login", base_url=origin, headers=DESKTOP_MARKERS,
                                   data={"username": name, "password": secret})
            self.assertIn(b'role="alert"', login(other).data)
            self.assertIn(b'role="alert"', login(other_name).data)
            self.assertEqual(client.get("/api/practice/identity", base_url=origin,
                                        headers=DESKTOP_MARKERS).status_code, 401)
            self.assertEqual(login(allowed).location, DESKTOP_ENTRY)
            desk = client.get(DESKTOP_ENTRY, base_url=origin, headers=DESKTOP_MARKERS)
            self.assertIn(b"data-desk-v2", desk.data)
            client = self.app.test_client()
            self.assertEqual(login(allowed_name).location, DESKTOP_ENTRY)
            with client.session_transaction(base_url=origin) as session:
                self.assertEqual(session.get("_user_id"), str(self.ids["desktop"]))

    def test_password_return_and_logout_are_fixed_and_web_is_unchanged(self):
        from models import User, db

        password = uuid.uuid4().hex
        with self.app.app_context():
            student = db.session.get(User, self.ids["desktop"])
            username = student.username
            student.set_password(password)
            db.session.commit()
        with patch.dict(self.app.config, self.config("desktop_only")):
            client = self.app.test_client()
            fields = dict(username=username, password=password, next="/student/today")
            page = client.post(
                "/login?next=/classroom",
                base_url=LAB,
                headers=DESKTOP_MARKERS,
                data={**fields, "password": "bad"},
            )
            self.assertIn(b'role="alert"', page.data)
            self.assertNotIn(b"/classroom", page.data)
            self.read(client, "/api/practice/identity", 401)
            for target in ("/classroom", "https://outside.invalid/", "/practice", "/student/today"):
                response = client.post(
                    "/login?next=" + target, base_url=LAB, headers=DESKTOP_MARKERS, data=fields
                )
                self.assertEqual(response.location, DESKTOP_ENTRY)
                self.assertIn("no-store", response.headers["Cache-Control"])
                self.assertIn(b"data-desk-v2", self.read(client, DESKTOP_ENTRY).data)
                self.logout(client)
            web = self.app.test_client()
            self.assertEqual(
                web.post("/login", headers=DESKTOP_MARKERS, data=fields).location, "/student/today"
            )
            self.assertEqual(web.get("/logout", headers=DESKTOP_MARKERS).location, "/login")


class DesktopPasswordTest(_DesktopCase):
    """One student credential, separate desktop and web navigation and sessions."""

    path = DESKTOP_ENTRY + "password"
    markers = {**DESKTOP_MARKERS, "X-StudyTracker-Password": "1"}
    desktop = {"base_url": LAB, "headers": markers}

    def setUp(self):
        super().setUp()
        from models import AuditLogEntry, User, db
        from tests.test_student_passwords import Form

        self.Form = Form
        self.enterContext(patch.dict(self.app.config, self.config("desktop_only")))
        self.initial, self.new, self.staff = (uuid.uuid4().hex for _ in range(3))
        with self.app.app_context():
            student = db.session.get(User, self.ids["desktop"])
            student.set_password(self.initial)
            self.username, self.openid = student.username, student.wechat_openid
            profile = student.student_profile
            self.name, self.sid = profile.full_name, profile.id
            profile.primary_teacher_id = self.ids["teacher"]
            db.session.get(User, self.ids["teacher"]).set_password(self.staff)
            db.session.commit()
        self.reset = f"/teacher/student-passwords/{self.sid}/reset"

        def clear_events():
            with self.app.app_context():
                AuditLogEntry.query.filter_by(
                    entity_type="student_web_password", entity_id=self.ids["desktop"]
                ).delete()
                db.session.commit()

        self.addCleanup(clear_events)

    def login(self, password, *, desktop=False, by_name=False):
        client = self.app.test_client()
        identifier = self.name if by_name else self.username
        name_mode = by_name and not desktop
        data = {"student_name" if name_mode else "username": identifier, "password": password}
        result = client.post(
            "/login?mode=student" if name_mode else "/login",
            data=data,
            **({"base_url": LAB, "headers": DESKTOP_MARKERS} if desktop else {}),
        )
        self.assertEqual(result.status_code, 302)
        if desktop:
            self.assertEqual(result.location, DESKTOP_ENTRY)
        with client.session_transaction(base_url=LAB if desktop else "http://localhost") as session:
            self.assertEqual(session.get("_user_id"), str(self.ids["desktop"]))
        return client

    def form(self, client):
        page = self.read(client, self.path, headers=self.markers)
        links = re.findall(r'<a\b[^>]*\bhref="([^"]*)"', page.text)
        self.assertEqual(set(links), {DESKTOP_ENTRY})
        self.assertIn(f'action="{self.path}"', page.text)
        fields = self.Form(page).hidden
        self.assertTrue(fields.get("csrf_token"))
        for field in ("current_password", "new_password", "confirm_password"):
            self.assertIn(f'name="{field}"', page.text)
        return dict(
            fields, current_password=self.initial, new_password=self.new, confirm_password=self.new
        )

    def test_change_in_either_channel_keeps_only_the_current_session_and_owner(self):
        from models import Task, User, db

        web = self.login(self.initial, by_name=True)
        desk = self.login(self.initial, desktop=True)
        owner = web.get("/api/practice/identity").json["owner_key"]
        home = self.read(desk, DESKTOP_ENTRY, headers=self.markers).text
        link = f'href="{self.path}"'
        self.assertGreaterEqual(home.count(link), 2)  # account menu and first-use reminder
        self.assertIn("初始密码", home)
        fields = self.form(desk)
        invalid = desk.post(self.path, data={**fields, "csrf_token": ""}, **self.desktop)
        self.assertIn(invalid.status_code, (400, 403, 409))
        self.assertEqual(web.get("/student/today").status_code, 200)
        saved = desk.post(self.path, data=fields, **self.desktop)
        self.assertEqual(saved.location, DESKTOP_ENTRY)
        home = self.read(desk, DESKTOP_ENTRY, headers=self.markers).text
        self.assertIn(link, home)
        self.assertNotIn("初始密码", home)
        self.assertEqual(self.read(desk, "/api/practice/identity").json["owner_key"], owner)
        self.assertEqual(web.get("/student/today").status_code, 302)

        web = self.login(self.new)
        again = uuid.uuid4().hex
        fields = self.Form(web.get("/student/password")).hidden
        fields.update(current_password=self.new, new_password=again, confirm_password=again)
        self.assertEqual(web.post("/student/password", data=fields).location, "/student/today")
        self.assertEqual(web.get("/api/practice/identity").json["owner_key"], owner)
        self.assertIn(b'name="username"', self.read(desk, DESKTOP_ENTRY, headers=self.markers).data)
        desk = self.login(again, desktop=True, by_name=True)
        self.assertEqual(self.read(desk, "/api/practice/identity").json["owner_key"], owner)
        with self.app.app_context():
            student = db.session.get(User, self.ids["desktop"])
            self.assertEqual(student.wechat_openid, self.openid)
            self.assertEqual(student.student_profile.id, self.sid)
            self.assertEqual(db.session.get(Task, self.tasks["desktop"]).practice_student_id, self.sid)

    def test_change_via_local_proxy_keeps_main_site_and_desktop_sessions_separate(self):
        main = "https://studytracker.xin"
        origin = "https://desk.studytracker.xin"
        self.app.config.update(
            PRACTICE_DESKTOP_HOSTS=origin,
            PRACTICE_DESKTOP_USER_IDS=str(self.ids["desktop"]),
        )
        proxy = dict(
            base_url="http://desk.studytracker.xin",
            headers={**self.markers, "X-Forwarded-Proto": "https"},
            environ_overrides={"REMOTE_ADDR": "127.0.0.1"},
        )
        client = self.app.test_client()
        web_login = "/login?mode=student"
        form = {"student_name": self.name, "password": self.initial}
        web = client.post(web_login, base_url=main, data=form)
        self.assertEqual(web.status_code, 302)
        identity = "/api/practice/identity"
        owner = client.get(identity, base_url=main).json["owner_key"]
        self.assertEqual(client.get(identity, **proxy).status_code, 401)
        result = client.post(
            "/login", data={"username": self.name, "password": self.initial}, **proxy
        )
        self.assertEqual(result.location, DESKTOP_ENTRY)
        page = client.get(self.path, **proxy)
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.headers["X-StudyTracker-Desktop"], "1")
        self.assertIn("no-store", page.headers["Cache-Control"])
        self.assertEqual(client.get(self.path, base_url=main).status_code, 404)
        self.assertEqual(client.get("/student/password", **proxy).status_code, 404)
        data = dict(
            self.Form(page).hidden,
            current_password=self.initial, new_password=self.new, confirm_password=self.new,
        )
        with patch.dict(self.app.config, PRACTICE_DESKTOP_ENABLED=False):
            self.assertEqual(client.post(self.path, data=data, **proxy).status_code, 404)
            self.assertEqual(client.get("/student/today", base_url=main).status_code, 200)
        saved = client.post(self.path, data=data, **proxy)
        self.assertEqual(saved.location, DESKTOP_ENTRY)
        self.assertIn(b"desk-saved-password", client.get(DESKTOP_ENTRY, **proxy).data)
        self.assertEqual(client.get(identity, **proxy).json["owner_key"], owner)
        self.assertEqual(client.get("/student/today", base_url=main).status_code, 302)
        form["password"] = self.new
        self.assertEqual(client.post(web_login, base_url=main, data=form).status_code, 302)
        self.assertEqual(client.get(DESKTOP_ENTRY + "logout", **proxy).location, DESKTOP_ENTRY)
        self.assertEqual(client.get(identity, **proxy).status_code, 401)
        self.assertEqual(client.get(identity, base_url=main).json["owner_key"], owner)

    def test_teacher_reset_returns_to_login_then_shows_the_temporary_password_reminder(self):
        desk = self.login(self.initial, desktop=True)
        pending = self.form(desk)
        teacher = self.signed_in("teacher", base="http://localhost")
        fields = self.Form(teacher.get(self.reset)).hidden
        result = teacher.post(self.reset, data=dict(fields, current_password=self.staff))
        self.assertEqual(result.status_code, 200)
        temporary = self.Form(result).temporary
        self.assertTrue(temporary)
        stale = desk.post(self.path, data=pending, **self.desktop)
        self.assertEqual(stale.status_code, 302)
        self.assertEqual(stale.location, DESKTOP_ENTRY)
        page = self.read(desk, DESKTOP_ENTRY, headers=self.markers).text
        self.assertIn('name="username"', page)
        self.assertIn("请用最新密码重新登录", page)
        self.assertIn("老师新发的临时密码", page)
        for secret in (temporary, self.new, self.initial):
            self.assertNotIn(secret, page)
        desk = self.login(temporary, desktop=True, by_name=True)
        home = self.read(desk, DESKTOP_ENTRY, headers=self.markers).text
        self.assertIn("临时密码", home)
        self.assertNotIn("初始密码", home)
        self.assertNotIn(temporary, home)

    def test_old_app_web_and_teacher_routes_remain_separate(self):
        desk = self.login(self.initial, desktop=True)
        web = self.login(self.initial)
        self.assertNotIn(self.path, self.read(desk, DESKTOP_ENTRY).text)
        fields = self.form(desk)
        for method in ("GET", "POST"):
            params = {"method": method, "data": fields if method == "POST" else None}
            old = desk.open(self.path, base_url=LAB, headers=DESKTOP_MARKERS, **params)
            self.assertEqual(old.status_code, 404)
            self.assertEqual(web.open(self.path, headers=self.markers, **params).status_code, 404)
            for path in ("/student/password", "/teacher/student-passwords", self.reset):
                self.assertEqual(desk.open(path, **self.desktop, **params).status_code, 404)
            query = desk.open(self.path + "?source=practice", **self.desktop, **params)
            self.assertIn(query.status_code, (400, 404))
        self.assertEqual(web.get("/student/today").status_code, 200)
        self.login(self.initial, desktop=True)

    def test_admission_is_checked_again_after_the_password_form_opens(self):
        desk = self.login(self.initial, desktop=True)
        data = self.form(desk)
        for setting in (
            {"PRACTICE_DESKTOP_USER_IDS": ""},
            {"PRACTICE_CLASSROOM_CHECK": lambda: True},
            {"PRACTICE_DESKTOP_ADMISSION_PAUSED": True},
        ):
            with patch.dict(self.app.config, setting):
                for method in ("GET", "POST"):
                    denied = desk.open(
                        self.path, method=method, data=data if method == "POST" else None,
                        **self.desktop,
                    )
                    self.assertIn(denied.status_code, (302, 403))
                    if denied.status_code == 302:
                        self.assertEqual(denied.location, DESKTOP_ENTRY)
                    self.assertNotIn(b'name="current_password"', denied.data)
        self.login(self.initial)

    def test_exam_takes_priority_over_an_already_open_password_form(self):
        from datetime import datetime, timedelta

        from models import ExamIntegrityPolicy, MockExam, MockExamSession, db
        from tests import desktop_exam_fixture

        desk = self.login(self.initial, desktop=True)
        data = self.form(desk)

        def clear_exam():
            with self.app.app_context():
                ExamIntegrityPolicy.query.filter_by(exam_ref=str(exam)).delete()
                MockExamSession.query.filter_by(id=sitting).delete()
                MockExam.query.filter_by(id=exam).delete()
                db.session.commit()

        with self.app.app_context():
            exam, sitting = desktop_exam_fixture.seed(self.sid)
            self.addCleanup(clear_exam)
            row = db.session.get(MockExamSession, sitting)
            row.current_section = "listening"
            row.listening_started_at = datetime.now()
            row.listening_deadline_at = row.listening_started_at + timedelta(minutes=30)
            db.session.commit()
        for response in (desk.get(self.path, **self.desktop), desk.post(self.path, data=data, **self.desktop)):
            self.assertEqual(response.status_code, 302)
            self.assertEqual(response.location, DESKTOP_ENTRY)
        home = self.read(desk, DESKTOP_ENTRY, 302, self.markers)
        self.assertEqual(home.location, DESKTOP_ENTRY + f"exams/{sitting}")
        self.login(self.initial)


if __name__ == "__main__":
    unittest.main()
