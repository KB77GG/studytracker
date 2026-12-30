"""Check the real desk seams and the inherited authorization boundary offline."""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE.parent), str(ROOT)]
from retain.test_retain import rows
from shelf.test_shelf import binding
from taskcare import service as previous
from taskcare import test_taskcare as old
from taskresume.test_taskresume import pick

from deskentry.lab import Lab
from deskentry.service import create_app, page


class DeskTest(unittest.TestCase):
    base = old.CareTest
    setUp, tearDown = base.setUp, base.tearDown
    login, catalog, post, write = base.login, base.catalog, base.post, base.write
    ok, denied, reject = base.ok, base.denied, base.reject
    open_task, direct = base.open_task, base.direct

    def start(self):
        self.lab = self.enterContext(Lab(self.key))
        self.lib = self.lab.library
        self.path = self.lab.paths["a", "zh"]
        self.client = self.lab.client("zh")

    def test_opt_in_static_only(self):
        for app in (
            create_app(),
            create_app(self.lab, "zh"),
            create_app(self.lab, "zh", testing=1),
            create_app(self.lab, "fr", testing=True),
        ):
            self.assertFalse(list(app.url_map.iter_rules()))
        old_app = previous.create_app(self.lab, "zh", testing=True)
        assets = {"/deskentry.css", "/deskentry.js", "/desktop_tasks.js", "/desktop_desk_nav.js"}
        rules = {r.rule for r in self.client.application.url_map.iter_rules()}
        self.assertEqual(rules, assets | {r.rule for r in old_app.url_map.iter_rules()})
        self.assertNotIn("deskentry", previous.page())
        self.denied(self.client.get("/catalog?scope=free"))
        for path in assets | {"/"}:
            with self.client.get(path) as reply:
                self.assertEqual(reply.status_code, 200)
                self.assertTrue(reply.cache_control.no_store and reply.cache_control.private)
                self.assertNotIn(self.key.encode(), reply.data)
                self.assertNotIn(b"Lantern Pier", reply.data)
                self.assertNotIn("Set-Cookie", reply.headers)
                self.assertNotIn("unsafe-inline", reply.headers["Content-Security-Policy"])
                if path.startswith("/desktop_"):
                    self.assertEqual(reply.data, (ROOT / "static/js" / path[1:]).read_bytes())

    def test_real_desk_contract(self):
        html = page()
        desk = (ROOT / "templates/practice/desk.html").read_text()
        rail = (ROOT / "templates/practice/_desk_v2_rail.html").read_text()
        source = (ROOT / "static/js/desk.js").read_text()
        for name in ("desktop_tasks.js", "desktop_desk_nav.js"):
            self.assertIn(name, desk)
            self.assertEqual(html.count(name), 1)
        for key in ('id="desk"', 'id="content"'):
            self.assertIn(key, desk)
            self.assertIn(key, html)
        for key in ('id="rail"', 'class="desk-jump"', "aria-controls="):
            self.assertIn(key, rail)
            self.assertIn(key, html)
        for event in ("desk-ready", "desk-unavailable"):
            self.assertIn(event, source)
            self.assertIn(event, (HERE / "web/deskentry.js").read_text())
        self.assertNotIn("/practice/", html)
        self.assertNotIn("/api/", html)
        self.assertEqual(html.count('id="signIn"'), 1)
        self.assertEqual(html.count('id="logout"'), 1)

    def test_round_one_is_the_authorized_ordinal_only(self):
        self.login()
        self.write(self.open_task(), "select", id="s05")
        home = self.catalog()
        card = home["taskResume"]
        self.assertEqual(set(card), set("round repeated choice title position total".split()))
        self.assertEqual((card["round"], card["repeated"], card["position"]), (1, False, 5))
        before = rows(self.path)
        self.lab.assignment(102, "cancelled")
        self.assertEqual(self.post("/check", home)["taskResume"], card)
        book = self.direct(home)
        again = self.post("/return", book)
        self.assertEqual(again["taskResume"]["round"], 1)
        self.assertEqual(rows(self.path), before)
        self.lab.assignment(101, "cancelled")
        self.reject(self.client.post("/study", json=pick(again)))
        self.assertIsNone(self.catalog()["taskResume"])

    def test_exam_and_account_switch_invalidate_the_snapshot(self):
        self.login()
        self.write(self.open_task(-1), "select", id="s05")
        home = self.catalog()
        self.lab.exam("a", True)
        self.denied(self.client.post("/check", json=binding(home)))
        self.denied(self.client.post("/study", json=pick(home)))
        self.login("b")
        self.reject(self.client.post("/study", json=pick(home)))
        self.assertIsNone(self.catalog()["taskResume"])
