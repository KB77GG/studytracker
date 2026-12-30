"""Real Flask entrance, blueprint, session and guard in a private synthesis."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import HOME, OUT, Lab, Priority, c, device


class PriorityChecks(unittest.TestCase):
    def setUp(self):
        key = device.create()
        self.addCleanup(device.destroy, key)
        self.lab = self.enterContext(Lab(key))
        self.d = Priority(self.lab, "en", testing=True)
        choice = self.d.mount("guest")["choice"]
        redirect = self.d.main("/login", c.CLIENT, dict(choice=choice, sample="a"))
        self.assertEqual(redirect["headers"]["Location"], [HOME])
        result = self.d.mount("desk")
        self.assertIn('id="priorityGate"', result["body"])
        self.token = result["token"]

    def test_channel_is_still_closed_to_synthetic_paths(self):
        for path in ["/priority", "/routes/snapshot", "/priority.js", "/exam", "/fixture-journal"]:
            self.assertEqual(self.d.get(path).status_code, 404)
        self.assertEqual(self.d.main(HOME, {})["status"], 404)
        for url in [HOME + "exams/0", HOME + "exams/2?x=1", HOME + "exams/77/reading/submit", OUT]:
            self.assertEqual(self.d.exam(url, c.CLIENT)["state"], "blocked")
        self.assertIsNone(sys.modules["app"])
        self.assertIsNone(sys.modules["config"])

    def test_admission_not_identity(self):
        for name, status in [("pause", 503), ("upgrade", 426), ("channel", 404)]:
            self.d.control(name, [name != "channel"])
            if name != "channel":
                self.assertEqual(self.d.get(c.IDENTITY).status_code, 200)
            self.assertEqual(self.d.main(OUT, c.CLIENT, acknowledge=True)["status"], status)
            self.assertEqual(self.d.check(self.token), "closed")
            self.d.control(name, [name == "channel"])
            self.assertEqual(self.d.check(self.token), "desk")

    def test_same_person_new_login_and_old_ticket(self):
        owner = self.d.get(c.IDENTITY).json["owner_key"]
        self.d.control("relogin", ["a"])
        self.assertEqual(self.d.get(c.IDENTITY).json["owner_key"], owner)
        self.assertEqual(self.d.check(self.token), "changed")
        self.assertEqual(self.d.check(self.token), "stale")
        self.assertEqual(self.d.main(OUT, c.CLIENT, acknowledge=True)["state"], "changed")

    def test_expired_cannot_choose_another_student(self):
        self.d.control("expire", [])
        self.assertEqual(self.d.check(self.token), "expired")
        self.assertNotIn("choice", self.d.mount("guest"))
        self.assertEqual(
            self.d.mock("/retain", "POST", self.token, {"action": "clear"})["state"], "stale"
        )

    def test_active_precedes_pause_and_upgrade(self):
        self.d.control("run", [5023])
        self.d.control("pause", [True])
        self.d.control("upgrade", [True])
        response = self.d.get(c.IDENTITY)
        self.assertEqual((response.status_code, response.json["error"]), (409, "exam_active"))
        self.assertNotIn("X-Desktop-Exam", response.headers)
        self.assertEqual(self.d.mock("/change", "POST", self.token, {})["state"], "exam")
        original = self.d.access()
        self.assertEqual(original["headers"]["Location"], [HOME + "exams/5023"])
        self.assertEqual(self.d.main(OUT, c.CLIENT, acknowledge=True)["state"], "exam")
        self.assertEqual(self.d.get(c.IDENTITY).status_code, 409)
        self.assertEqual(self.d.exam(original["headers"]["Location"][0], c.CLIENT)["status"], 403)

    def test_replaced_old_then_preparation_then_active(self):
        self.d.control("run", [9202])
        self.d.control("replace", [9202, 307])
        self.assertEqual(self.d.get(c.IDENTITY).status_code, 200)
        self.assertEqual(self.d.check(self.token), "exam")
        first = self.d.main(HOME, c.CLIENT)
        self.assertEqual(first["status"], 302)
        path = first["headers"]["Location"][0]
        self.assertEqual(path, HOME + "exams/9202")
        onward = self.d.exam(path, {**c.CLIENT, **c.DEVICE})
        self.assertEqual(onward["headers"]["X-Desktop-Exam"], ["finished"])
        second = onward["headers"]["Location"][0]
        self.assertEqual(second, HOME + "exams/307")
        before = self.d.exam(second, {**c.CLIENT, **c.DEVICE})
        self.assertNotIn("X-Desktop-Exam", before["headers"])
        self.assertIn("考前检查", before["body"])
        self.d.control("activate", [307])
        self.assertEqual(self.d.access()["headers"]["Location"], [second])
        active = self.d.exam(second, {**c.CLIENT, **c.DEVICE})
        self.assertEqual(active["headers"]["X-Desktop-Exam"], ["active"])

    def test_authorization_requires_original_assignment_revision(self):
        snapshot = self.d.mock("/routes/snapshot", "GET", self.token)
        data = json.loads(snapshot["body"])
        binding = {key: data[key] for key in ("revision", "owner")}
        self.assertEqual(self.d.mock("/routes/check", "POST", self.token, binding)["status"], 200)
        self.d.control("paper", [42, "replace"])
        self.assertNotEqual(
            self.d.mock("/routes/check", "POST", self.token, binding)["status"], 200
        )


if __name__ == "__main__":
    unittest.main()
