"""Extra tests run only after export to the synthetic private runner."""

import unittest

from flask import render_template

from tests import test_practice_desk_v2 as desk
from tests import test_practice_desktop_exam_app as exam
from tests import test_practice_listening_v2 as listening
from tests import test_practice_reading_v2 as reading


class Thresholds(exam.Exam):
    def test_d110_count(self):
        self.default_policy()
        self.start()
        self.finish_audio()
        trail = []
        for n, ms in enumerate([1999, 2000, 2000, 2000]):
            delay = 20000 - 4000 * n
            trail.extend(
                [
                    dict(type="hidden", client_ts=n * 2 + 1, queued_ms=delay),
                    dict(type="visible", client_ts=n * 2 + 2, queued_ms=delay - ms),
                ]
            )
        for _ in range(2):
            g = self.post("resume", trail=trail)["guard"]
            self.assertEqual((g["leave_count"], g["hidden_seconds"], g["is_locked"]), (3, 6, False))
        self.post("submit", answers={})
        self.section = "reading"
        self.assertFalse(self.start()["guard"]["is_locked"])
        self.offline(20)
        self.assertFalse(self.send("heartbeat", 10)["is_locked"])
        self.assertFalse(self.post("resume")["guard"]["is_locked"])
        self.post("save", answers={"q1": "April"})
        self.send("hidden", 11, 2500)
        self.assertEqual(self.post("save", 409, answers={})["error"], "away")
        self.assertEqual(self.post("submit", 409, answers={})["error"], "away")
        self.assertTrue(self.send("visible", 12)["is_locked"])
        for action in ["save", "submit"]:
            self.assertEqual(self.post(action, 409, answers={})["error"], "locked")

    def test_d110_duration(self):
        self.default_policy()
        self.reading()
        self.offline(80)
        trail = [
            dict(type="hidden", client_ts=1, queued_ms=73000),
            dict(type="visible", client_ts=2, queued_ms=15000),
        ]
        self.assertFalse(self.post("resume", trail=trail)["guard"]["is_locked"])
        trail.extend(
            [
                dict(type="hidden", client_ts=3, queued_ms=13000),
                dict(type="visible", client_ts=4, queued_ms=11000),
            ]
        )
        for _ in range(2):
            g = self.post("resume", 409, trail=trail)["guard"]
            self.assertEqual((g["leave_count"], g["hidden_seconds"], g["is_locked"]), (2, 60, True))


class Isolation(unittest.TestCase):
    def test_d110_views(self):
        d, r, audio = desk.DeskViewTest(), reading.ReadingViewTest(), listening.ListeningViewTest()
        for case in (d, r, audio):
            case.setUp()
        pages = [d.render(True, library=True), d.render(window=False, path="/practice")]
        for view in (r, audio):
            for ua in ("", "MiniProgram"):
                pages.extend([view.render(ua=ua), view.render(query={}, ua=ua)])
        with d.app.test_request_context("/practice/vocabulary/tasks/1"):
            for v2 in (False, True):
                pages.append(
                    render_template(
                        "practice/vocabulary_task.html", boot_data={"task_id": 1, "study_v2": v2}
                    )
                )
        for page in pages:
            self.assertNotIn("desktop_theme.css", page)
            self.assertNotIn("data-desktop-words", page)
            self.assertNotIn("data-desktop-exam", page)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(
        cls(name)
        for cls in [Isolation, Thresholds]
        for name in loader.getTestCaseNames(cls)
        if name.startswith("test_d110_")
    )
