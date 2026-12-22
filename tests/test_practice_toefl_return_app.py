"""PWA-2G. Use the practice-web-batch1 private SQLite runner and synthetic catalog."""

from unittest.mock import patch

from tests import test_practice_channel_isolation_app as channel

CATALOG = "/toefl/mock"
RETURN = "/practice/app/#mock"
SOURCE = ("practice_source", "practice_library")
GATES = ("PRACTICE_APP_UI_V2_ENABLED", "PRACTICE_APP_LIBRARY_V2_ENABLED")
PAPERS = [
    {
        "title": "Synthetic practice",
        "counts": {"questions": 2, "auto": 1, "manual": 1, "blocked": 0},
        "release_ready": True,
        "start_url": "/toefl/mock/synthetic",
    }
]


class ToeflDeskReturnTest(channel._AppCase):
    def setUp(self):
        super().setUp()
        settings = self.config("w5_on")
        settings.update(dict.fromkeys(GATES, True))
        settings["PRACTICE_PWA_USER_IDS"] = str(self.ids["plain"])
        for override in (patch.dict(self.app.config, settings), patch("api.toefl_mock.public_catalog", return_value=PAPERS)):
            override.start()
            self.addCleanup(override.stop)

    def student(self, key="plain"):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = str(self.ids[key])
            session["_fresh"] = True
        return client

    def page(self, client, target=RETURN, *, source=SOURCE, extra=(), headers=None):
        query = [source, ("practice_return", target), *extra]
        return client.get(CATALOG, query_string=query, headers=headers)

    def test_fixed_tabs_reuse_catalog_and_omit_external_assets(self):
        for key in ("plain", "w5"):
            client = self.student(key)
            ordinary = client.get(CATALOG).get_data(as_text=True)
            self.assertIn('href="/practice"', ordinary)
            self.assertNotIn("deskCatalogBack", ordinary)
            for tab in ("mock", "library-reading", "library-listening"):
                target = "/practice/app/#" + tab
                response = self.page(client, target)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.cache_control.no_store)
                self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
                page = response.get_data(as_text=True)
                self.assertIn(f'id="deskCatalogBack" href="{target}"', page)
                self.assertNotRegex(page, r'(?:href|src)="(?:https?:)?//')
                self.assertEqual("desk_v2_library.js" in page, tab != "mock")
                for link in ("/toefl/mock/history", "/toefl/mock/synthetic", "/toefl/tests/legacy"):
                    self.assertIn(f'href="{link}"', page)
                self.assertEqual(page.split('<section class="mock-library">')[1].split("</section>")[0],
                                 ordinary.split('<section class="mock-library">')[1].split("</section>")[0])

    def test_eligibility_and_wechat_fallback(self):
        for key in ("desktop", "teacher"):
            self.assertNotIn(b"deskCatalogBack", self.page(self.student(key)).data)
        for key in ("plain", "w5"):
            client = self.student(key)
            for gate in (*GATES, "PRACTICE_DESK_ENABLED", "PRACTICE_INSTALL_ENABLED"):
                with patch.dict(self.app.config, {gate: False}):
                    self.assertNotIn(b"deskCatalogBack", self.page(client).data)
            for agent in ("MicroMessenger", "miniProgram"):
                response = self.page(client, headers={"User-Agent": agent})
                self.assertNotIn(b"deskCatalogBack", response.data)
                self.assertIn(b'href="/practice"', response.data)

    def test_other_and_ambiguous_navigation_preserves_plain_page(self):
        client = self.student()
        for target in ("", "//example.invalid", "/practice", RETURN + "?book=cambridge-9", "/practice/app/#words"):
            self.assertNotIn(b"deskCatalogBack", self.page(client, target).data)
        for extra in (SOURCE, ("practice_return", RETURN), ("layout", "classic"), ("task_id", "11")):
            self.assertNotIn(b"deskCatalogBack", self.page(client, extra=[extra]).data)
        response = self.page(client, source=("practice_source", "reading_tests"))
        self.assertNotIn(b"deskCatalogBack", response.data)
