"""PWA-2G. Run with the practice-web-batch1 private SQLite runner and synthetic accounts."""

from unittest.mock import patch

from tests import test_practice_channel_isolation_app as channel

# Reuse the D0 fixture's student outside W5. No Electron flags are set.
PWA = "desktop"
LIST = "PRACTICE_PWA_USER_IDS"
APP = "/practice/app/"
MANIFEST = APP + "manifest.webmanifest"
PAPERS = (
    ("/reading/test/ielts10_test1_reading", "reading", b"data-reading-v2"),
    ("/listening/test/ielts10_test1", "listening", b"data-listening-v2"),
    ("/listening/jijing", "listening", b"practice_source=practice_library"),
    ("/listening/jijing/jijing_10_test_22_part_1_1663", "listening", b"data-jijing-pairs"),
)
SHARED = (
    "/api/practice/recent",
    "/api/practice/library/reading",
    "/api/practice/library/listening",
    "/api/practice/saved-words",  # Fallback when the V2 words view is off or unavailable.
)
PRIVATE = ("/api/practice/app/words", "/api/practice/app/word-history")
MINI = {"User-Agent": "MicroMessenger miniProgram"}
STUDY = "/practice/vocabulary/review"


def entry(subject):
    return {"practice_source": "practice_library", "practice_return": APP + "#library-" + subject}


class PwaIsolationTest(channel._AppCase):
    def setUp(self):
        super().setUp()
        settings = self.config("w5_on")
        settings[LIST] = f"{self.ids[PWA]},{self.ids['both']}"
        settings["PRACTICE_VOCABULARY_WEB_ENABLED"] = True
        for feature in (
            "UI",
            "LIBRARY",
            "READING",
            "LISTENING",
            "REVIEW",
            "WORDS",
            "WORD_STUDY",
            "WORD_HISTORY",
        ):
            settings[f"PRACTICE_APP_{feature}_V2_ENABLED"] = True
        override = patch.dict(self.app.config, settings)
        override.start()
        self.addCleanup(override.stop)
        self.client = self.student(PWA)

    def student(self, key):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session.update(_user_id=str(self.ids[key]), _fresh=True)
        return client

    def owner(self, client):
        owner = client.get("/api/practice/identity").get_json()["owner_key"]
        self.assertTrue(owner)
        return {"X-Practice-Owner": owner}

    def test_pwa_does_not_depend_on_a_w5_participant_or_offer_qr_to_mini_program(self):
        self.app.config["PRACTICE_DESK_USER_IDS"] = ""
        response = self.client.get(APP)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"data-desk-v2", response.data)
        manifest = self.client.get(MANIFEST)
        self.assertEqual(manifest.status_code, 200)
        self.assertTrue(manifest.cache_control.private and manifest.cache_control.no_store)
        head = self.client.head(MANIFEST, headers=self.owner(self.client))
        self.assertEqual(head.status_code, 200)
        today = self.app.test_client().get(
            "/api/miniprogram/student/tasks/today", headers=self.bearer(PWA)
        )
        self.assertEqual(today.status_code, 200)
        self.assertIs(today.get_json()["practice_qr_login"], False)
        login = self.app.test_client().get(APP, follow_redirects=True)
        self.assertEqual(login.request.path, "/login")
        self.assertNotIn(b"qrLoginToggle", login.data)

    def test_ordinary_web_and_published_mini_program_match_before_and_after_admission(self):
        paths = ("/practice", "/student/today", "/listening/tests", "/reading/tests", STUDY)

        def ordinary(key):
            client = self.student(key)
            result = {}
            for path in (*paths, *(url for url, _, _ in PAPERS)):
                response = client.get(path)
                result[path] = (channel.shape(response), b"paper_connection.js" in response.data)
            return result

        for key in (PWA, "plain", "both", "w5"):
            with self.subTest(student=key):
                with patch.dict(self.app.config, {LIST: ""}):
                    web, mini = ordinary(key), self.mini(key, "w5_on")
                self.assertEqual(ordinary(key), web)
                self.assertEqual(self.mini(key, "w5_on"), mini)
                self.assertIs(mini[1], key in ("w5", "both"))

    def test_w5_only_and_dual_members_retain_legacy_access_without_owner_header(self):
        for key in ("w5", "both"):
            client = self.student(key)
            for membership in (self.app.config[LIST], "", "malformed"):
                with (
                    self.subTest(student=key, membership=membership),
                    patch.dict(self.app.config, {LIST: membership}),
                ):
                    self.assertIn(b"/static/js/desk.js", client.get("/practice").data)
                    self.assertIn(b"/static/js/desk.js", client.get("/practice?layout=desk&layout=classic").data)
                    self.assertNotIn(b"/static/js/desk.js", client.get("/practice?layout=classic&layout=desk").data)
                    self.assertIn(b"data-desk-v2", client.get(APP).data)
                    for url in SHARED:
                        self.assertEqual(client.get(url).status_code, 200, url)

    def test_strict_flags_list_and_revocation_close_the_pwa_only_extension(self):
        headers = self.owner(self.client)
        uid = str(self.ids[PWA])
        invalid = ("", "0" + uid, uid + ",", uid + ",bad", uid + ",０", None, self.ids[PWA])
        gates = ("PRACTICE_DESK_ENABLED", "PRACTICE_INSTALL_ENABLED", "PRACTICE_APP_UI_V2_ENABLED")
        self.assertEqual(self.client.get(APP).status_code, 200)
        configs = [{LIST: raw} for raw in invalid] + [
            {flag: value} for flag in gates for value in (False, 1, "1")
        ]
        for settings in configs:
            with self.subTest(config=settings), patch.dict(self.app.config, settings):
                self.assertEqual(self.client.get(APP).location, "/practice")
                self.assertEqual(self.client.get(MANIFEST).status_code, 404)
                for path in (SHARED[0], *PRIVATE):
                    self.assertEqual(self.client.get(path, headers=headers).status_code, 403, path)
        self.assertEqual(self.client.get(APP).status_code, 200)

    def test_shared_api_requires_membership_and_matching_current_owner(self):
        own = self.owner(self.client)
        other = self.student("plain")
        other_owner = self.owner(other)
        self.assertNotEqual(own, other_owner)
        for path in SHARED:
            with self.subTest(path=path):
                response = self.client.get(path, headers=own)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.is_json)
                self.assertEqual(self.client.get(path).status_code, 403)
                self.assertIn(self.client.get(path, headers=other_owner).status_code, (403, 409))
                self.assertEqual(other.get(path, headers=other_owner).status_code, 403)
        self.assertEqual(other.get(MANIFEST).status_code, 404)

    def test_browser_only_endpoints_and_mini_program_exclusion(self):
        owner = self.owner(self.client)
        for path in PRIVATE:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["owner_key"], owner["X-Practice-Owner"])
        for headers in (MINI, self.bearer(PWA)):
            with self.subTest(channel=next(iter(headers))):
                self.assertNotIn(b"data-desk-v2", self.client.get(APP, headers=headers).data)
                self.assertEqual(self.client.get(MANIFEST, headers=headers).status_code, 404)
                for path in (*PRIVATE, *SHARED):
                    response = self.client.get(path, headers={**headers, **owner})
                    self.assertEqual(response.status_code, 403, path)

    def test_only_explicit_pwa_library_returns_enable_paper_and_review_tools(self):
        for path, subject, marker in PAPERS:
            valid = entry(subject)
            with self.subTest(path=path):
                response = self.client.get(path, query_string=valid)
                self.assertEqual(response.status_code, 200)
                self.assertIn(marker, response.data)
                for query in (
                    {},
                    {"practice_return": APP},
                    {**valid, "practice_source": ["practice_library", "other"]},
                    {**valid, "practice_return": [APP, APP]},
                    {**valid, "practice_return": "/practice/app/other"},
                    {**valid, "layout": "classic"},
                ):
                    ordinary = self.client.get(path, query_string=query)
                    self.assertEqual(ordinary.status_code, 200)
                    self.assertNotIn(marker, ordinary.data)
                    self.assertNotIn(b"paper_connection.js", ordinary.data)
                for headers in (MINI, self.bearer(PWA)):
                    page = self.client.get(path, query_string=valid, headers=headers)
                    self.assertNotIn(marker, page.data)

    def test_word_study_only_uses_explicit_app_return(self):
        query = {"return_to": APP + "#words"}
        response = self.client.get(STUDY, query_string=query)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"data-word-study-v2", response.data)
        self.assertIn(b'href="/practice/app/#words" data-practice-back', response.data)
        for headers in (MINI, self.bearer(PWA)):
            page = self.client.get(STUDY, query_string=query, headers=headers)
            self.assertNotIn(b"data-word-study-v2", page.data)
        self.assertNotIn(b"data-word-study-v2", self.client.get(STUDY).data)
        with patch.dict(self.app.config, {LIST: ""}):
            self.assertNotIn(b"data-word-study-v2", self.client.get(STUDY, query_string=query).data)
