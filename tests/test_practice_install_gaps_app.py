"""W6 D0-5: W5 install branches that had no test (found in the W5 cross-review / D0 audit).

* A classroom room never opens the installed app or serves its manifest, even after an
  eligible student had been signed in on that browser.
* A returning installed tab that lost its session (HEAD with its owner key) is told 401 so it
  can offer sign-in, only while the install is switched on; otherwise the manifest stays 404.
* The launch keeps no user-supplied target, and ``?layout=classic`` leaves the app window.

Private-config runner only; reuses the PracticeInstallTest fixture (synthetic users).
"""

import unittest

from tests.test_practice_install_app import MANIFEST, START, PracticeInstallTest


def load_tests(loader, tests, pattern):
    return loader.loadTestsFromNames(
        [f"{__name__}.PracticeInstallGapsTest.{name}" for name in PracticeInstallGapsTest.OWN]
    )


class PracticeInstallGapsTest(PracticeInstallTest):
    OWN = (
        "test_classroom_room_never_launches_the_installed_app",
        "test_signed_out_returning_tab_gets_401_only_while_install_is_on",
        "test_launch_query_is_dropped_and_classic_leaves_the_app_window",
    )

    def enter_room(self):
        passcode = self.app.config.get("CLASSROOM_PASSCODE")
        self.assertTrue(passcode, "runner config sets a synthetic classroom passcode")
        reply = self.client.post("/classroom", data={"passcode": passcode, "next": "/practice"})
        self.assertEqual(reply.status_code, 302)

    def test_classroom_room_never_launches_the_installed_app(self):
        self.app.config.update(PRACTICE_INSTALL_ENABLED=True)
        self.login("a")
        self.assertEqual(self.client.get(START).status_code, 200, "eligible before the room")
        self.enter_room()
        launch = self.client.get(START)
        self.assertEqual((launch.status_code, launch.location), (302, "/practice"))
        self.assertTrue(launch.cache_control.no_store)
        self.unavailable()
        self.assertNotIn(START.encode() + b"#install", self.client.get("/practice").data)

    def test_signed_out_returning_tab_gets_401_only_while_install_is_on(self):
        owner = {"X-Practice-Owner": "returning-tab"}
        self.app.config.update(PRACTICE_INSTALL_ENABLED=True)
        self.assertEqual(self.client.head(MANIFEST, headers=owner).status_code, 401)
        self.assertEqual(self.client.head(MANIFEST).status_code, 404)
        self.assertEqual(self.client.get(MANIFEST, headers=owner).status_code, 404)
        self.app.config.update(PRACTICE_INSTALL_ENABLED=False)
        self.assertEqual(self.client.head(MANIFEST, headers=owner).status_code, 404)
        self.app.config.update(PRACTICE_INSTALL_ENABLED=True)
        self.login("unlisted")
        self.assertEqual(self.client.head(MANIFEST, headers=owner).status_code, 404)

    def test_launch_query_is_dropped_and_classic_leaves_the_app_window(self):
        self.app.config.update(PRACTICE_INSTALL_ENABLED=True)
        self.login("a")
        for query in ("?next=https://example.invalid/", "?target=/student/today", "?x=1"):
            with self.subTest(query=query):
                reply = self.client.get(START + query)
                self.assertEqual((reply.status_code, reply.location), (302, START))
        classic = self.client.get(START + "?layout=classic")
        self.assertEqual((classic.status_code, classic.location), (302, "/practice?layout=classic"))


if __name__ == "__main__":
    unittest.main()
