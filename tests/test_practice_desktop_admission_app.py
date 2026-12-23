"""Pausing the desktop channel stops the next step, not the present one.

An exam which has begun goes on to its end, also after the app was opened anew. Assignments and
word study: see the suites of those pages.
"""

from contextlib import contextmanager
from unittest.mock import patch

from models import MockExamSession, User, db
from tests.test_practice_channel_isolation_app import DESK_READS, DESKTOP_MARKERS, LAB
from tests.test_practice_desktop_exam_app import Exam

HOME = "/practice/desktop/"
CLOSED = {  # why nothing new begins: settings, status of the entrance and of the data
    "desktop_paused": ({"PRACTICE_DESKTOP_ADMISSION_PAUSED": True}, 503, 403),
}
NOTICE = {"desktop_paused": "桌面端暂停使用"}


class DesktopAdmissionTest(Exam):
    @contextmanager
    def closed(self, reason):
        with patch.dict(self.app.config, CLOSED[reason][0]):
            yield CLOSED[reason][1:]

    def every(self):
        for reason in CLOSED:
            with self.subTest(reason), self.closed(reason) as statuses:
                yield (reason, *statuses)

    def notice(self, client, reason):
        page = self.read(client, HOME, CLOSED[reason][1]).get_data(as_text=True)
        self.assertIn(NOTICE[reason], page)
        self.assertIn("studytracker.xin/practice", page)
        self.assertIn('href="/practice/desktop/">重新检查', page)
        for private in ("Synthetic", "渠道合成学生", "data-desk-v2", "/teacher", "qrLogin"):
            self.assertNotIn(private, page)
        return page

    def row(self):
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            return row.status, row.listening_started_at, row.reading_started_at

    def test_nothing_new_begins(self):
        for reason, _, status in self.every():
            self.assertNotIn('name="password"', self.notice(self.client, reason))
            self.assertIn('name="password"', self.notice(self.app.test_client(), reason))
            for path in set(DESK_READS) - {"/api/practice/identity"}:
                self.assertEqual(self.read(self.client, path, status).json["error"], reason)
            page = self.read(self.client, self.path, 302, self.headers)
            self.assertEqual(page.location, HOME)
            refused = self.post("prepare", status, pledge=True, sound=True)
            self.assertEqual(refused["error"], reason)
            self.assertEqual(self.post("start", status, proof="x")["error"], reason)
            self.assertEqual(self.row(), ("in_progress", None, None))
        self.start()  # open again

    def test_requests_for_the_wrong_sitting(self):
        for _, _, status in self.every():
            for sid in ("0", "9" * 15, "9" * 5000, "²", "x"):
                path = f"{HOME}exams/{sid}"
                self.read(self.client, path, 302, self.headers)
                reply = self.client.post(
                    path + "/listening/start", json={}, base_url=LAB, headers=self.headers
                )
                self.assertEqual(reply.status_code, status, sid[:20])

    def go_on(self, reason):
        """Listening begins, the channel closes, and the exam still ends as usual."""
        self.start()
        with self.closed(reason) as (_, status):
            entrance = self.read(self.client, HOME, 302)
            self.assertEqual(entrance.location, self.path)
            self.read(self.client, self.path, 200, self.headers)
            self.post("resume")
            self.post("save", answers={"q11": "Monday"})
            self.send("copy_blocked", 1, signal="cut")
            self.finish_audio()
            self.post("submit", answers={"q11": "Monday", "q13,q14": "A,C"})
            self.section = "reading"
            self.start()
            self.post("submit", answers={})
            self.assertEqual(self.row()[0], "submitted")
            self.read(self.client, self.path, 200, self.headers)  # the receipt
            self.notice(self.client, reason)
            data = self.read(self.client, "/api/practice/mock-exams", status)
            self.assertEqual(data.json["error"], reason)

    def test_exam_goes_on_during_a_pause(self):
        self.go_on("desktop_paused")

    def test_opened_anew_during_an_exam(self):
        """The app keeps no sign-in. Somebody in an exam gets back to it, nobody else gets in."""
        self.start()
        names = {}
        with self.app.app_context():
            for key in ("both", "desktop"):
                user = db.session.get(User, self.ids[key])
                user.set_password("synthetic-pass")
                names[key] = user.username
            db.session.commit()
        for reason, _, status in self.every():
            for key in names:
                client = self.app.test_client()
                self.notice(client, reason)
                signed = client.post(
                    "/login",
                    base_url=LAB,
                    headers=DESKTOP_MARKERS,
                    data={"username": names[key], "password": "synthetic-pass"},
                )
                self.assertEqual((signed.status_code, signed.location), (302, HOME))
                if key == "both":
                    self.assertEqual(self.read(client, HOME, 302).location, self.path)
                    self.read(client, self.path, 200, self.headers)
                else:
                    self.notice(client, reason)
                    self.read(client, "/api/practice/tasks", status)

    def test_open_pages_may_ask_who_is_signed_in(self):
        for _ in self.every():
            self.assertEqual(
                self.read(self.client, "/api/practice/identity").json["owner_key"], self.owner
            )
            self.read(self.signed_in("w5"), "/api/practice/identity", 403)

    def test_only_the_exact_value_opens_the_channel(self):
        for value in (True, None, 0, 1, "", "0", "False"):
            with patch.dict(self.app.config, PRACTICE_DESKTOP_ADMISSION_PAUSED=value):
                self.read(self.client, HOME, 503)
        with patch.dict(self.app.config, PRACTICE_DESKTOP_ADMISSION_PAUSED=False):
            self.read(self.client, HOME)
            del self.app.config["PRACTICE_DESKTOP_ADMISSION_PAUSED"]
            self.read(self.client, HOME)


for name in [n for n in dir(Exam) if n.startswith("test_")]:  # they run in their own module
    if name not in vars(DesktopAdmissionTest):
        setattr(DesktopAdmissionTest, name, None)
del Exam
