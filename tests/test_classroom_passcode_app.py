"""The real /classroom route stops guessing after the per-client failure limit."""

import unittest
from contextlib import nullcontext
from unittest.mock import patch
from uuid import uuid4

from app import app
from services import classroom_passcode, practice_materials
from tests import test_practice_channel_isolation_app as channel


class ClassroomPasscodeRouteTest(unittest.TestCase):
    def setUp(self):
        classroom_passcode.reset()
        self.addCleanup(classroom_passcode.reset)
        self.code = uuid4().hex
        setting = patch.dict(app.config, CLASSROOM_PASSCODE=self.code)
        setting.start()
        self.addCleanup(setting.stop)
        self.client = app.test_client()

    def post(self, code, address="203.0.113.9", client=None):
        # nginx appends the address it saw; the first entry is whatever the client sent.
        logged = self.assertLogs(app.logger, "WARNING") if code != self.code else nullcontext()
        with logged:
            return (client or self.client).post(
                "/classroom",
                data={"passcode": code},
                headers={"X-Forwarded-For": "10.0.0.1, " + address},
            )

    def room_open(self, client=None):
        with (client or self.client).session_transaction() as sess:
            return "practice_room" in sess

    def test_guessing_is_refused_after_the_limit(self):
        for _ in range(classroom_passcode.FAILURE_LIMIT):
            response = self.post("0000")
            self.assertEqual(response.status_code, 200)
            self.assertIn("口令不正确", response.get_data(as_text=True))
        blocked = self.post(self.code)
        self.assertEqual(blocked.status_code, 429)
        self.assertIn(classroom_passcode.LOCKED_MESSAGE, blocked.get_data(as_text=True))
        self.assertFalse(self.room_open())
        other = app.test_client()
        self.assertEqual(self.post(self.code, "203.0.113.10", other).status_code, 302)
        self.assertTrue(self.room_open(other))

    def test_the_page_says_what_a_teacher_has_to_know(self):
        page = self.client.get("/classroom").get_data(as_text=True)
        hours = practice_materials.ROOM_LIFETIME // 3600
        self.assertIn(f"{hours} 小时内有效，会退出当前登录的账号", page)
        self.assertNotIn("inputmode", page)  # with digits only a phone could not type every code

    def test_success_clears_earlier_failures(self):
        for _ in range(classroom_passcode.FAILURE_LIMIT - 1):
            self.post("0000")
        self.assertEqual(self.post(self.code).status_code, 302)
        self.client.get("/logout")
        for _ in range(classroom_passcode.FAILURE_LIMIT - 1):
            self.assertEqual(self.post("0000").status_code, 200)
        self.assertEqual(self.post(self.code).status_code, 302)

    def test_without_a_server_code_classroom_mode_stays_closed(self):
        with patch.dict(app.config, CLASSROOM_PASSCODE=""):
            page = self.client.get("/classroom")
            self.assertEqual(page.status_code, 200)
            self.assertIn(classroom_passcode.UNSET_MESSAGE, page.get_data(as_text=True))
            for guess in ("", "0000"):
                with self.assertNoLogs(app.logger, "WARNING"):
                    refused = self.client.post("/classroom", data={"passcode": guess})
                self.assertEqual(refused.status_code, 403)
                self.assertIn(classroom_passcode.UNSET_MESSAGE, refused.get_data(as_text=True))
            self.assertFalse(self.room_open())


class RoomPaperTest(channel._AppCase):
    def test_only_the_room_is_told_to_sign_in(self):
        paper, told = "/reading/test/ielts10_test1_reading", "登录学生账号后，提交会同步"
        room, student = self.app.test_client(), self.app.test_client()
        with patch.dict(self.app.config, CLASSROOM_PASSCODE="synthetic-room"):
            room.post("/classroom", data={"passcode": "synthetic-room"})
            self.assertIn(told, room.get(paper).get_data(as_text=True))
        with student.session_transaction() as session:
            session.update(_user_id=str(self.ids["plain"]), _fresh=True)
        page = student.get(paper).get_data(as_text=True)
        self.assertIn("提交后会同步到练习记录和报告", page)
        self.assertNotIn(told, page)


if __name__ == "__main__":
    unittest.main()
