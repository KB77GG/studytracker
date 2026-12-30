"""Server and document fences on one private, synthetic device."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import HOME, OUT, Desk, Lab, c, device


class Authority(unittest.TestCase):
    def setUp(self):
        key = device.create()
        self.addCleanup(device.destroy, key)
        self.lab = self.enterContext(Lab(key))
        self.d = Desk(self.lab, "zh", testing=True)

    def enter(self, sample="a", desk=None):
        d = desk or self.d
        choice = d.mount("guest")["choice"]
        result = d.main("/login", c.CLIENT, dict(choice=choice, sample=sample))
        self.assertEqual((result["status"], result["headers"]["Location"]), (302, [HOME]))
        view = d.mount("desk")
        self.assertEqual(view["state"], "desk")
        self.assertEqual(view["body"].count('id="deskFree"'), 1)
        return d.document

    def test_explicit_only_and_no_extra_desktop_routes(self):
        for flag in (False, None, 1):
            with self.assertRaises(ValueError):
                Desk(self.lab, "zh", testing=flag)
        self.assertEqual(self.d.main(HOME, {})["status"], 404)
        token = self.enter()
        for path in ("/exit.js", "/reader.js", "/routes/snapshot", "/catalog?scope=free"):
            self.assertEqual(self.d.get(path).status_code, 404)
        for path in ("/entry", "/login", "/logout", "/submit", OUT, HOME, "/check?x=1"):
            for method in ("GET", "POST"):
                self.assertEqual(self.d.mock(path, method, token)["state"], "blocked")
        self.assertIsNone(sys.modules["app"])
        self.assertIsNone(sys.modules["config"])

    def test_single_selection_and_window_rebind(self):
        d = self.d
        token = self.enter()
        original = d.round
        self.assertEqual(d.mount("guest")["status"], 403)
        self.assertEqual(d.main("/login", c.CLIENT, dict(sample="b", choice="x"))["status"], 403)
        self.assertEqual(d.round, original)
        d.mount("desk")
        self.assertNotEqual(token, d.document)
        for wrong in (None, token, "demo-a-zh", d.get(c.IDENTITY).json["owner_key"]):
            self.assertEqual(d.mock("/routes/snapshot", "GET", wrong)["status"], 403)
        data = json.loads(d.mock("/routes/snapshot", "GET", d.document)["body"])
        self.assertEqual(data["owner"], "demo-a-zh")
        self.assertEqual(d.round, original)

    def test_same_owner_and_other_account_never_resume_old_request(self):
        for sample in ("a", "b"):
            token = self.enter()
            before = self.d.get(c.IDENTITY).json["owner_key"]
            old = self.d.round
            self.d.control("relogin", [sample])
            self.assertNotEqual(self.d.round, old)
            self.assertEqual(before == self.d.get(c.IDENTITY).json["owner_key"], sample == "a")
            self.assertEqual(self.d.mock("/change", "POST", token, {})["state"], "changed")
            self.assertEqual(self.d.main(OUT, c.CLIENT)["state"], "changed")
            self.assertEqual(self.d.get(c.IDENTITY).status_code, 200)
            self.d.main(OUT, c.CLIENT, acknowledge=True)
            self.assertEqual(self.d.mount("guest")["state"], "expired")
            self.assertIn("choice", self.d.mount("guest", confirmed=True))

    def test_closed_while_identity_ok_and_no_implicit_recovery(self):
        token = self.enter()
        for name, code in (("pause", 503), ("upgrade", 426)):
            self.d.control(name, [True])
            self.assertEqual(self.d.get(c.IDENTITY).status_code, 200)
            self.assertEqual(self.d.get(HOME).status_code, code)
            self.assertEqual(self.d.mock("/routes/snapshot", "GET", token)["state"], "closed")
            self.d.control(name, [False])
            self.assertEqual(self.d.check(token), "stale")
            self.d.mount("desk")
            token = self.d.document

    def test_desktop_logout_does_not_release_the_selector(self):
        token = self.enter()
        self.assertEqual(self.d.main(OUT, c.CLIENT)["headers"], {"Location": [HOME]})
        self.assertEqual(self.d.check(token), "stale")
        self.assertEqual(self.d.get(c.IDENTITY).status_code, 401)
        self.assertIn('name="password"', self.d.get(HOME).text)
        self.assertNotIn("choice", self.d.mount("guest"))
        self.d.control("relogin", ["b"])
        self.assertNotIn("choice", self.d.mount("guest", confirmed=True))

    def test_exam_precedes_signout_and_replacement_precedes_identity(self):
        token = self.enter()
        self.d.control("run", [])
        self.assertEqual(self.d.get(c.IDENTITY).status_code, 409)
        self.assertEqual(self.d.mock("/change", "POST", token, {})["state"], "exam")
        self.assertEqual(self.d.main(OUT, c.CLIENT)["state"], "exam")
        self.d.control("replace", [])
        self.assertEqual(self.d.get(c.IDENTITY).status_code, 200)
        self.assertEqual(self.d.main(OUT, c.CLIENT)["state"], "exam")
        self.assertEqual(self.d.get(HOME).location, c.EXAM)

    def test_two_languages_and_real_channel_disabled(self):
        english = Desk(self.lab, "en", testing=True)
        zh = self.enter()
        en = self.enter("b", english)
        self.assertEqual(english.check(zh), "stale")
        self.assertEqual(self.d.check(en), "stale")
        self.d.control("channel", [False])
        self.assertEqual(self.d.main(OUT, c.CLIENT)["status"], 404)
        self.assertNotIn("choice", self.d.mount("guest", confirmed=True))
        self.assertEqual(english.check(en), "desk")
        self.assertEqual(
            json.loads(english.mock("/routes/snapshot", "GET", en)["body"])["owner"], "demo-b-en"
        )


if __name__ == "__main__":
    unittest.main()
