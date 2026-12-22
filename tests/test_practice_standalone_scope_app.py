"""Manifest scope on the private SQLite runner with synthetic channel fixtures."""

from unittest.mock import patch

from flask import session

from tests import test_practice_channel_isolation_app as channel

START = "/practice/app/"
MANIFEST = START + "manifest.webmanifest"
ORIGIN = "https://desk.example.test:8443"
SETTING = "PRACTICE_STANDALONE_ORIGIN"
PWA = "desktop"  # The channel fixture's student outside W5.


class StandaloneScopeTest(channel._AppCase):
    def setUp(self):
        super().setUp()
        settings = self.config("w5_on")
        settings.update(
            PRACTICE_APP_UI_V2_ENABLED=True,
            PRACTICE_PWA_USER_IDS=f"{self.ids[PWA]},{self.ids['both']},{self.ids['teacher']}",
            PRACTICE_STANDALONE_ORIGIN=ORIGIN,
        )
        override = patch.dict(self.app.config, settings)
        override.start()
        self.addCleanup(override.stop)

    def client(self, student, origin):
        client = self.app.test_client()
        if student:
            with client.session_transaction(base_url=origin) as browser_session:
                browser_session.update(_user_id=str(self.ids[student]), _fresh=True)
        return client

    def manifest(self, student=PWA, origin=ORIGIN, **kwargs):
        response = self.client(student, origin).get(MANIFEST, base_url=origin, **kwargs)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/manifest+json")
        self.assertTrue(response.cache_control.private and response.cache_control.no_store)
        return response.get_json()

    def test_only_scope_changes_for_an_app_only_student_on_the_dedicated_site(self):
        with patch.dict(self.app.config):
            del self.app.config[SETTING]
            original = self.manifest()
        self.assertEqual(original["scope"], START)
        self.assertEqual(original["id"], START)
        self.assertEqual(original["start_url"], START)
        self.assertEqual(original["display"], "standalone")
        for origin in (
            ORIGIN,
            "https://desk.example.test",
            "https://desk.example.test:443",
            "https://192.0.2.15:9443",
        ):
            with self.subTest(origin=origin), patch.dict(self.app.config, {SETTING: origin}):
                self.assertEqual(self.manifest(origin=origin), {**original, "scope": "/"})
                with patch.dict(self.app.config, PRACTICE_DESK_USER_IDS=""):
                    self.assertEqual(self.manifest(origin=origin), {**original, "scope": "/"})

    def test_bracketed_ipv6_requires_the_same_port(self):
        # Werkzeug's cookie jar drops sessions on bracketed IPv6 test URLs.
        self.app.config[SETTING] = "https://[2001:db8::1]:8443"
        for port, scope in ((8443, "/"), (8444, START)):
            origin = f"https://[2001:db8::1]:{port}"
            with self.app.test_request_context(MANIFEST, base_url=origin):
                session.update(_user_id=str(self.ids[PWA]), _fresh=True)
                response = self.app.full_dispatch_request()
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json()["scope"], scope)

    def test_w5_and_overlap_keep_the_launch_scope(self):
        for student in ("w5", "both"):
            with self.subTest(student=student):
                self.assertEqual(self.manifest(student)["scope"], START)

    def test_origin_never_grants_install_access(self):
        for student in (None, "plain", "teacher"):
            with self.subTest(student=student):
                response = self.client(student, ORIGIN).get(MANIFEST, base_url=ORIGIN)
                self.assertEqual(response.status_code, 404)
        for headers in ({"User-Agent": "MicroMessenger miniProgram"}, self.bearer(PWA)):
            response = self.client(PWA, ORIGIN).get(MANIFEST, base_url=ORIGIN, headers=headers)
            self.assertEqual(response.status_code, 404)
        with patch.dict(self.app.config, PRACTICE_APP_UI_V2_ENABLED=False):
            self.assertEqual(
                self.client(PWA, ORIGIN).get(MANIFEST, base_url=ORIGIN).status_code, 404
            )

    def test_request_must_match_without_forwarded_headers_or_query_overrides(self):
        headers = {
            "Forwarded": 'proto=https;host="desk.example.test:8443"',
            "X-Forwarded-Host": "desk.example.test:8443",
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Port": "8443",
            "Origin": ORIGIN,
        }
        hints = dict(headers=headers, query_string={SETTING: ORIGIN, "scope": "/"})
        for origin in (
            "http://desk.example.test:8443",
            "https://desk.example.test:8444",
            "https://desk.example.test",
            "https://desk.example.test.other.test:8443",
        ):
            with self.subTest(origin=origin):
                self.assertEqual(self.manifest(origin=origin, **hints)["scope"], START)
        del self.app.config[SETTING]
        self.assertEqual(self.manifest(**hints)["scope"], START)

    def test_invalid_settings_keep_the_launch_scope(self):
        for value in (
            None,
            True,
            1,
            [ORIGIN],
            "",
            "https://",
            "http://desk.example.test:8443",
            "https://user@desk.example.test:8443",
            "https://desk.example.test:invalid",
            "https://desk.example.test:65536",
            "https://desk..test",
            "https://[invalid",
            " " + ORIGIN,
            ORIGIN + "\n",
            ORIGIN + "/",
            ORIGIN + "/path",
            ORIGIN + "?",
            ORIGIN + "#",
            ORIGIN + "?mode=1",
            ORIGIN + "#section",
        ):
            with self.subTest(value=value), patch.dict(self.app.config, {SETTING: value}):
                self.assertEqual(self.manifest()["scope"], START)

    def test_even_matching_shared_sites_and_invalid_hosts_keep_the_launch_scope(self):
        for host in (
            "studytracker.xin",
            "www.studytracker.xin:8443",
            "STUDYTRACKER.XIN.:9443",
            "9fnnn.com",
            "www.9fnnn.com",
            "-desk.test",
            "192.0.2.999",
        ):
            origin = "https://" + host
            with self.subTest(host=host), patch.dict(self.app.config, {SETTING: origin}):
                self.assertEqual(self.manifest(origin=origin)["scope"], START)
        for host in ("desk.example.test:0", "bad_host.test"):
            origin = "https://" + host
            with self.subTest(host=host), patch.dict(self.app.config, {SETTING: origin}):
                answer = self.client(PWA, origin).get(MANIFEST, base_url=origin)
                # Werkzeug 3.1.8 no longer names such a host, so that nobody is signed in on it.
                if answer.status_code != 404:
                    self.assertEqual(answer.get_json()["scope"], START)

    def test_head_owner_check_is_unchanged(self):
        client = self.client(PWA, ORIGIN)
        owner = client.get("/api/practice/identity", base_url=ORIGIN).get_json()["owner_key"]
        for value, expected in ((owner, 200), ("other", 409)):
            response = client.head(MANIFEST, base_url=ORIGIN, headers={"X-Practice-Owner": value})
            self.assertEqual(response.status_code, expected)
            self.assertTrue(response.cache_control.private and response.cache_control.no_store)
