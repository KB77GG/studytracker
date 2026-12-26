"""A practice task in Chromium against a server on 127.0.0.1: the newest answers stay.

Synthetic papers and a database of its own. Needs node with playwright. Without it the tests are
skipped, unless PRACTICE_REQUIRE_BROWSER=1.
"""

import io
import json
import subprocess
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from models import QuestionTypePracticeAttempt, db
from tests import test_mock_exam_typing_browser as browser
from tests import test_question_type_drafts as base

PAGES = Path(__file__).parent / "helpers" / "draft_pages.cjs"


class BrowserTest(base.BusyTest):
    pace = "training"
    setUpClass = classmethod(browser.TypingTest.setUpClass.__func__)

    def setUp(self):
        super().setUp()
        self.replies, self.slow = [], 0
        self.held, self.free = threading.Event(), threading.Event()
        self.server = browser.Loopback(("127.0.0.1", 0), browser.Quiet)
        self.server.set_app(self.way)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def way(self, environ, start_response):
        """To the application and back. The first save with FALSE gets there once TRUE is stored.
        ``slow``: seconds which the receipts take. The answers are here at once."""
        if environ["PATH_INFO"].endswith("/audio.wav"):
            start_response("200 OK", [("Content-Type", "audio/wav")])
            return [browser.recording()]
        if environ["REQUEST_METHOD"] != "PUT":
            return self.app(environ, start_response)
        body = environ["wsgi.input"].read(int(environ["CONTENT_LENGTH"]))
        environ["wsgi.input"], answers = io.BytesIO(body), json.loads(body)["answers"]
        if answers.get("1") == "FALSE" and not self.held.is_set():
            self.held.set()
            self.free.wait(8)

        def answer(status, headers, *more):
            self.replies.append(
                (int(status[:3]), {key: text for key, text in answers.items() if text})
            )
            return start_response(status, headers, *more)

        receipt = [b"".join(self.app(environ, answer))]
        if answers.get("1") == "TRUE":
            self.free.set()
            time.sleep(self.slow)
        return receipt

    def run_node(self, *args):
        url = f"http://127.0.0.1:{self.server.server_port}{self.address}"
        done = subprocess.run(
            ["node", str(args[0]), url, *args[1:]], capture_output=True, text=True, timeout=40
        )
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout)

    def two_pages(self, subject, where):
        self.fresh_task(subject)
        self.replies, self.held, self.free = [], threading.Event(), threading.Event()
        return self.run_node(PAGES, where)

    def fresh_task(self, subject):
        self.address, self.draft = base.assign(self, self.pace, subject)
        self.assertEqual(self.app.test_client().get(self.address).status_code, 200)

    def kept(self):
        return {
            key: text
            for key, text in self.app.test_client().get(self.draft).json["answers"].items()
            if text
        }

    def test_a_save_which_was_held_up_replaces_nothing_and_its_page_follows(self):
        offer = ["题号 1　服务器 TRUE　原本机 FALSE"]
        # The offer has to be seen. ``covered``: what it hides of the bar at the top, which has the
        # volume and the time.
        saved = {"label": "已保存 HH:MM", "covered": [], "inView": True}
        followed = {"answers": ["TRUE", ""], "offers": offer, **saved}
        for subject in ("listening", "reading"):
            with self.subTest(subject, where="another tab"):
                seen = self.two_pages(subject, "tab")
                self.assertEqual((seen["held"], seen["followed"]), (409, followed))
                newest = {"1": "TRUE", "2": "learning"}
                for step, offers in (("went_on", offer), ("reloaded", offer), ("cleared", None)):
                    self.assertEqual(seen[step]["answers"], ["TRUE", "learning"], step)
                    self.assertEqual(seen[step]["offers"], offers, step)
                self.assertEqual((self.kept(), self.replies[-1]), (newest, (200, newest)))
                self.assertEqual(
                    [one for one in self.replies if one[0] != 200], [(409, {"1": "FALSE"})]
                )
            with self.subTest(subject, where="another device"):
                seen = self.two_pages(subject, "device")
                self.assertEqual((seen["held"], seen["followed"]), (409, followed))
                restored = {"answers": ["FALSE", ""], "offers": None, **saved}
                self.assertEqual((seen["restored"], self.kept()), (restored, {"1": "FALSE"}))
                self.assertEqual([one[0] for one in self.replies], [200, 409, 200])


class DeadlineTest(BrowserTest):
    """A practice task with a deadline has the pages of the mock exams."""

    pace = "exam"

    def test_what_was_changed_before_the_end_counts_without_a_receipt(self):
        for subject in ("listening", "reading"):
            with self.subTest(subject):
                self.fresh_task(subject)
                self.replies, self.slow = [], 6
                self.held.set()  # nothing is held up here
                start = self.draft.replace("/draft?", "/start?")
                self.assertEqual(self.app.test_client().post(start, json={}).status_code, 200)
                with self.app.app_context():
                    attempt = QuestionTypePracticeAttempt.query.order_by(
                        QuestionTypePracticeAttempt.id.desc()
                    ).first()
                    attempt.started_at = datetime.utcnow()
                    attempt.deadline_at = attempt.started_at + timedelta(seconds=8)
                    number = attempt.id
                    db.session.commit()
                states = [state for state in self.run_node(browser.TYPES, "0") if state["left"] > 0]
                second = [state for state in states if state["left"] > 1000][-1]["answers"]["2"]
                with self.app.app_context():
                    attempt = db.session.get(QuestionTypePracticeAttempt, number)
                    kept, result = attempt.answers_json, attempt.results_json
                kept, right = json.loads(kept), json.loads(result)["correct"]
                both = kept["2"].strip() == "learning matters"
                self.assertEqual((kept["1"], right), ("TRUE", 1 + both))
                self.assertTrue(second and kept["2"].startswith(second), (kept, second))
                stored = [answers for status, answers in self.replies if status == 200]
                for state in states:
                    if state["label"] == "Saved":
                        self.assertIn({k: v for k, v in state["answers"].items() if v}, stored)
                print(subject, kept, len(self.replies), "saves", flush=True)


for kind in (BrowserTest, DeadlineTest):  # those of the bases run elsewhere
    for name in dir(kind):
        if name.startswith("test_") and name not in vars(kind):
            setattr(kind, name, None)

if __name__ == "__main__":
    unittest.main()
