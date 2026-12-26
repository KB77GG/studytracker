"""Real draft endpoints and Chromium with only the loopback test server reachable."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from tests import test_question_type_draft_browser as base


class Pages(base.BrowserTest):
    test_a_save_which_was_held_up_replaces_nothing_and_its_page_follows = None

    def run_both(self, action, expected):
        script = Path(__file__).with_suffix(".cjs")
        for subject in ("reading", "listening"):
            with self.subTest(subject=subject, action=action):
                self.held.set()
                self.replies = []
                self.fresh_task(subject)
                seen = self.run_node(script, action)
                print(subject, action, [status for status, _ in self.replies], seen)
                self.assertEqual(self.kept(), {"1": expected, "2": "learning matters"})

    def test_reopen(self):
        self.run_both("close", "TRUE")

    def test_repeated_value(self):
        self.run_both("repeat", "FALSE")


if __name__ == "__main__":
    unittest.main()
