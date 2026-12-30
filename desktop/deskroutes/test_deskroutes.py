"""Real host and private partitions, using only synthetic assignments."""

import re
import sys
import unittest
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE.parent), str(ROOT)]
from deskentry import service as old
from deskentry import test_deskentry as base
from retain.test_retain import rows

from deskroutes.lab import Lab
from deskroutes.render import BOUND, STATIC, template
from deskroutes.service import create_app, page


class RouteTest(unittest.TestCase):
    parent = base.DeskTest
    setUp, tearDown = parent.setUp, parent.tearDown
    login, ok, denied = parent.login, parent.ok, parent.denied
    catalog, post, open_task, write = parent.catalog, parent.post, parent.open_task, parent.write

    def start(self):
        self.lab = self.enterContext(Lab(self.key))
        self.lib = self.lab.library
        self.path = self.lab.paths["a", "zh"]
        self.client = self.lab.client("zh")

    def snapshot(self):
        return self.ok(self.client.get("/routes/snapshot"))

    def pick(self, data, number):
        row = next(
            t for t in data["api"]["/api/practice/tasks"]["groups"]["today"] if t["id"] == number
        )
        p = row["desktop_reading"]
        return dict(
            owner=data["owner"],
            revision=data["revision"],
            id=number,
            path=f"/practice/desktop/reading/{number}/{p['material']}/{p['scope']}",
            mode="review" if row["status"] == "done" else "answer",
            version=p["version"],
            attempt=p.get("attempt"),
        )

    def paper(self, binding):
        return self.client.post("/routes/paper", json=binding)

    def test_opt_in_and_anonymous_page(self):
        for app in (
            create_app(),
            create_app(self.lab, "zh"),
            create_app(self.lab, "en", testing=1),
            create_app(self.lab, "fr", testing=True),
        ):
            self.assertFalse(list(app.url_map.iter_rules()))
        before = old.create_app(self.lab, "zh", testing=True)
        self.assertEqual(before.test_client().get("/").text, old.page())
        self.assertNotIn("data-routes", old.page())
        self.denied(self.client.get("/routes/snapshot"))
        for url in ("/routes/paper", "/routes/check"):
            self.denied(self.client.post(url, json={}))
        doc = self.client.get("/")
        self.assertEqual(doc.text, page())
        self.assertNotRegex(doc.text, "Lantern Pier|<iframe|https?://|demo-[ab]")
        self.assertNotIn("unsafe-inline", doc.headers["Content-Security-Policy"])
        for anchor in (
            'id="desk"',
            'id="content"',
            'id="who"',
            'id="rail"',
            'id="deskFree"',
            'id="loginA"',
        ):
            self.assertEqual(doc.text.count(anchor), 1)
        self.assertIn('data-desktop-home="/practice/desktop/"', template())
        self.assertIn('class="sp-app-header"', doc.text)
        self.assertNotIn('class="deskTop"', doc.text)

    def test_bound_and_static_scripts_unchanged(self):
        paths = set(re.findall(r'(?:href|src)="(/[^"]+\.(?:css|js))"', page()))
        self.assertTrue(STATIC <= paths)
        self.assertEqual(len([p for p in paths if p.endswith(".css")]), 20)
        for url in paths:
            with self.client.get(url) as reply:
                self.assertEqual(reply.status_code, 200, url)
                self.assertTrue(reply.cache_control.no_store and reply.cache_control.private)
                self.assertNotIn("Set-Cookie", reply.headers)
                if url in STATIC:
                    self.assertEqual(reply.data, (ROOT / url[1:]).read_bytes())
                if url == "/host.js":
                    for name in (*BOUND, "desktop_receipt"):
                        self.assertEqual(
                            reply.data.count((ROOT / "static/js" / (name + ".js")).read_bytes()), 1
                        )
        self.assertEqual(self.client.get("/static/js/other.js").status_code, 404)
        self.assertNotIn("app", sys.modules)
        self.assertNotIn("config", sys.modules)

    def test_same_title_separate_drafts_and_receipts_without_edits(self):
        self.login()
        home = self.catalog()
        before = rows(self.path)
        data = self.snapshot()
        self.assertEqual(len(data["api"]), 5)
        items = [self.ok(self.paper(self.pick(data, i))) for i in (41, 42, 43, 44)]
        self.assertEqual(len({p["title"] for p in items}), 1)
        self.assertEqual(len({p["passage"] for p in items}), 1)
        for item in items[:2]:
            self.assertTrue({"correct", "answer", "round"}.isdisjoint(item))
        self.assertEqual(
            [(p["binding"]["attempt"], p["round"], p["answer"]) for p in items[2:]],
            [(86, 2, 2), (87, 1, 1)],
        )
        self.assertEqual(rows(self.path), before)
        self.assertTrue(self.post("/check", home)["ok"])
        self.assertIsNone(self.catalog()["taskResume"])
        self.assertEqual(self.client.post("/routes/submit", json={}).status_code, 404)

    def test_no_inference_from_id_title_or_older_attempt(self):
        self.login()
        data = self.snapshot()
        review = self.pick(data, 43)
        for patch in (
            dict(attempt=85),
            dict(attempt=87),
            dict(attempt=None),
            dict(attempt=86.0),
            dict(mode="answer"),
            dict(path=self.pick(data, 41)["path"]),
            dict(id=44),
            dict(id=101),
            dict(id=52),
            dict(owner="demo-b-zh"),
            dict(version=True),
            dict(revision="old"),
            dict(answer=1),
        ):
            for url in ("/routes/check", "/routes/paper"):
                reply = self.client.post(url, json=review | patch)
                self.assertIn(reply.status_code, (400, 409))
                self.assertNotIn("answer", reply.text)
        self.assertEqual(
            self.paper(self.pick(data, 41) | dict(mode="review", attempt=86)).status_code, 409
        )
        self.assertEqual(self.client.post("/study", json=review).status_code, 400)
        self.assertEqual(self.client.get("/routes/snapshot?owner=b").status_code, 400)
        self.assertEqual(
            self.client.post(
                "/routes/paper", data='{"id":43,"id":41}', content_type="application/json"
            ).status_code,
            400,
        )

    def test_revoke_replace_and_require_new_selection(self):
        self.login()
        data = self.snapshot()
        original = self.pick(data, 43)
        self.lab.papers.change(43, "next")
        self.assertEqual(self.paper(original).status_code, 409)
        data = self.snapshot()
        self.assertEqual(self.paper(original | dict(revision=data["revision"])).status_code, 409)
        current = self.ok(self.paper(self.pick(data, 43)))
        self.assertEqual((current["answer"], current["round"]), (0, 3))
        prior = self.pick(data, 42)
        self.lab.papers.change(42, "replace")
        data = self.snapshot()
        self.assertEqual(self.paper(prior | dict(revision=data["revision"])).status_code, 409)
        self.lab.papers.change(42, "withdraw")
        self.assertEqual(self.paper(self.pick(data, 42)).status_code, 409)
        self.assertNotIn(
            42, [r["id"] for r in self.snapshot()["api"]["/api/practice/tasks"]["groups"]["today"]]
        )

    def test_missing_or_mismatched_original_is_never_replaced(self):
        self.login()
        review = self.pick(self.snapshot(), 43)
        original = self.lab.papers.receipts[86]
        for patch in (
            dict(account="b"),
            dict(task=44),
            dict(version=2),
            dict(scope=1),
            dict(material="unrelated"),
        ):
            self.lab.papers.receipts[86] = replace(original, **patch)
            self.assertEqual(self.paper(review).status_code, 409)
            self.assertEqual(self.client.get("/routes/snapshot").status_code, 409)
        del self.lab.papers.receipts[86]
        self.assertEqual(self.paper(review).status_code, 409)

    def test_session_language_exam_and_stale_snapshot(self):
        self.login()
        old_binding = self.pick(self.snapshot(), 43)
        self.login(lang="en")
        self.assertEqual(self.paper(old_binding).status_code, 409)
        en = self.pick(self.snapshot(), 43)
        self.login()
        self.assertEqual(self.paper(old_binding).status_code, 409)
        self.login("b")
        self.assertEqual(self.paper(old_binding).status_code, 409)
        self.assertEqual(self.ok(self.paper(self.pick(self.snapshot(), 52)))["answer"], 0)
        self.lab.exam("a", True)
        self.client = self.lab.client("en")
        self.denied(self.paper(en))
        self.denied(self.client.get("/routes/snapshot"))
        self.login("b")
        self.lab.expire("zh")
        self.denied(self.client.get("/routes/snapshot"))
