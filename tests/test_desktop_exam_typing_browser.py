"""Typing until the time of a desktop exam is up, in Chromium against a server on 127.0.0.1.

What the page says is saved must be on the server, and what was typed a second before the end must
count. Chromium stands in for the app, which adds the same headers to every request.

Runs in the private export, like Exam. Needs node with playwright. Without it the test is skipped,
unless PRACTICE_REQUIRE_BROWSER=1.
"""

import io
import json
import mimetypes
import re
import subprocess
import threading
import time
import unittest
from pathlib import Path

from models import MockExamSession, db
from tests import test_mock_exam_typing_browser as web
from tests import test_practice_desktop_exam_app as base
from tests.test_practice_channel_isolation_app import DESKTOP_MARKERS, LAB_HOST

HERE = Path(__file__).resolve().parent
TYPES = HERE / "helpers" / "desktop_exam_typing.cjs"


class DesktopTypingTest(base.Exam):
    @classmethod
    def setUpClass(cls):
        web.TypingTest.setUpClass()
        super().setUpClass()

    def setUp(self):
        super().setUp()
        self.accepted, self.hold, self.slow = [], 0, 0
        self.server = web.Loopback(("127.0.0.1", 0), web.Quiet)
        self.server.set_app(self.way)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.origin = f"127.0.0.1:{self.server.server_port}"

    def way(self, environ, start_response):
        """To the application and back. ``hold``: seconds which the network holds up one save.
        ``slow``: seconds which every receipt takes. The answers are here at once."""
        if re.fullmatch(r"/static/(js|css)/\w+\.\w+", environ["PATH_INFO"]):
            # The static folder of these tests has only their papers.
            name = environ["PATH_INFO"]
            start_response("200 OK", [("Content-Type", mimetypes.guess_type(name)[0])])
            return [(HERE.parent / name[1:]).read_bytes()]
        environ["HTTP_HOST"] = environ.get("HTTP_HOST", "").replace(self.origin, LAB_HOST)
        for name in ("HTTP_ORIGIN", "HTTP_REFERER"):
            if name in environ:
                environ[name] = environ[name].replace(self.origin, LAB_HOST)
        if not environ["PATH_INFO"].endswith("/reading/save"):
            return self.app(environ, start_response)
        body = environ["wsgi.input"].read(int(environ["CONTENT_LENGTH"]))
        environ["wsgi.input"], answers = io.BytesIO(body), json.loads(body)["answers"]
        changed = answers["q1"] == "April"
        if self.hold and changed:
            held, self.hold = self.hold, 0
            time.sleep(held)
        reply = b"".join(self.app(environ, start_response))
        if json.loads(reply).get("saved"):
            self.accepted.append(answers)
        if changed:
            time.sleep(self.slow)
        return [reply]

    def type(self, stop=0, hold=0, slow=0, start=5):
        self.again()
        self.reading()
        self.post("save", answers={"q1": "wrong"})
        self.accepted, self.hold, self.slow = [], hold, slow
        self.nearly_over(start + 3)
        cookie = self.client.get_cookie("session", domain="127.0.0.1").value
        headers = {**DESKTOP_MARKERS, "X-Desktop-Device": "a" * 32}
        page = dict(url=f"http://{self.origin}{self.path}", cookie=cookie, headers=headers)
        done = subprocess.run(
            ["node", str(TYPES), json.dumps(page | {"stop": stop, "start": start})],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout)

    def test_only_what_counts_looks_saved(self):
        # Typing on until the end, stopping in time, with a save which the network holds up, and
        # without a receipt before the end: for more saves than a browser has connections.
        for stop, hold, slow, start in (
            (0, 0, 0, 5),
            (1.2, 0, 0, 5),
            (0, 2.5, 0, 5),
            (0, 0, 9, 8),
            (0, 0, 6, 5),
        ):
            with self.subTest(stop=stop, hold=hold, slow=slow):
                states = self.type(stop, hold, slow, start)
                states = [state for state in states if state["left"] > 0]
                for state in states:
                    if re.match("已保存", state["label"]):
                        self.assertIn(state["answers"], self.accepted, state)
                with self.app.app_context():
                    row = db.session.get(MockExamSession, self.sid)
                    kept = json.loads(row.reading_answers_json)
                    self.assertTrue(row.reading_auto_submitted)
                # Everything counts except what was typed in the last second.
                second = [state for state in states if state["left"] > 1000][-1]["answers"]["q2"]
                self.assertEqual(kept["q1"], "April")
                self.assertTrue(second and kept["q2"].startswith(second), (kept, second))
                if stop:
                    self.assertRegex(states[-1]["label"], "^已保存")
                    self.assertEqual(kept["q2"], second)
                self.assertEqual(self.proctored(), (False, 0, 0))
                print(stop, hold, slow, kept, len(self.accepted), "saves", flush=True)


for name in dir(DesktopTypingTest):  # those of the base run in their own module
    if name.startswith("test_") and name not in vars(DesktopTypingTest):
        setattr(DesktopTypingTest, name, None)

if __name__ == "__main__":
    unittest.main()
