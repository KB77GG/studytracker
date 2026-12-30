"""Same D43 process for both languages. Reopen a fresh Lab on the same private device."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deskroutes import test_deskroutes as routes
from taskcare import test_taskcare as care


class Editions(unittest.TestCase):
    desk = routes.RouteTest
    setUp, start, tearDown = desk.setUp, desk.start, desk.tearDown
    login, write, post, catalog = desk.login, desk.write, desk.post, desk.catalog
    ok, denied, open_task = desk.ok, desk.denied, desk.open_task
    choose, restart, study = care.CareTest.choose, care.CareTest.restart, care.CareTest.study

    def test_distinct_retention_and_exam_revocation(self):
        zh = self.login()
        self.choose("keep")
        self.write(self.study(), "select", id="s08")
        self.write(self.open_task(), "select", id="s09")
        en = self.login(lang="en")
        self.assertFalse(self.catalog()["retained"])
        self.write(self.study(), "select", id="s17")
        self.write(self.open_task(), "select", id="s18")
        self.assertEqual(self.catalog()["taskResume"]["position"], 18)
        self.ok(zh.post("/logout", json={}))
        self.denied(zh.get("/routes/snapshot"))
        self.ok(en.get("/routes/snapshot"))
        self.login("b")
        self.assertIsNone(self.catalog()["resume"])
        self.assertIsNone(self.catalog()["taskResume"])
        zh = self.login()
        self.assertEqual(self.catalog()["taskResume"]["position"], 9)
        self.lab.exam("a", True)
        for client in (zh, en):
            self.denied(client.get("/catalog?scope=free"))
            self.denied(client.get("/routes/snapshot"))
        self.login("b", "en")
        self.ok(self.client.get("/routes/snapshot"))
        self.lab.exam("a", False)
        self.denied(zh.get("/routes/snapshot"))
        self.login(lang="en")
        self.assertEqual(self.study()["state"]["current"], "s17")
        self.restart()
        self.assertEqual(self.lab.sessions, {})
        self.login()
        self.assertEqual(self.study()["state"]["current"], "s08")
        self.assertEqual(self.catalog()["taskResume"]["position"], 9)
        self.login(lang="en")
        self.assertIsNone(self.catalog()["resume"])
        self.assertIsNone(self.catalog()["taskResume"])


if __name__ == "__main__":
    unittest.main()
