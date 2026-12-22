"""Extra tests run only after export to the synthetic private runner."""

import unittest

from flask import render_template

from tests import test_practice_desk_v2 as desk
from tests import test_practice_listening_v2 as listening
from tests import test_practice_reading_v2 as reading


class Isolation(unittest.TestCase):
    def test_d111_views(self):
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
            self.assertNotRegex(page, r"/static/(?:js|css)/desktop_")
            self.assertNotIn("data-desktop-reading", page)
            self.assertNotIn("data-desktop-listening", page)
            self.assertNotIn("data-desktop-words", page)
            self.assertNotIn("data-desktop-exam", page)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(
        cls(name)
        for cls in [Isolation]
        for name in loader.getTestCaseNames(cls)
        if name.startswith("test_d111_")
    )
