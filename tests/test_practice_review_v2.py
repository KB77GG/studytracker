"""Result tools must stay inside eligible app papers, without changing writable scopes."""

import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import test_practice_listening_v2 as listening
from tests import test_practice_reading_v2 as reading

FLAG = "PRACTICE_APP_REVIEW_V2_ENABLED"
HISTORY = {
    "practice_return": "/practice/app/#review-all?needs=1&at=42",
    "practice_source": "practice_library",
    "history_attempt": "42",
}


class ReviewViewTest(unittest.TestCase):
    def views(self):
        for name, cls in (
            ("reading", reading.ReadingViewTest),
            ("listening", listening.ListeningViewTest),
        ):
            view = cls()
            view.setUp()
            yield name, view.render

    def test_default_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.py"
            config.write_bytes((reading.ROOT / "config.py").read_bytes())
            for value in (None, "", "1", "1 ", "true", "0"):
                with patch.dict(os.environ, {FLAG: value} if value else {}, clear=True):
                    self.assertIs(
                        getattr(runpy.run_path(str(config))["Config"], FLAG), value == "1"
                    )

    def test_result_tools_and_read_only_history(self):
        for kind, render in self.views():
            for query in (reading.ENTRY, HISTORY):
                page = render(query=query, gates={FLAG: True})
                self.assertIn("data-review-v2", page)
                self.assertIn(f"/static/js/review_{kind}.js", page)
                self.assertIn(f"/static/css/review_{kind}.css", page)
                self.assertEqual("listening_intensive.js" in page, kind == "listening")
                self.assertEqual(f"data-{kind}-v2" in page, query is reading.ENTRY)
                self.assertEqual(f"/static/js/{kind}_v2.js" in page, query is reading.ENTRY)
                for gate in [reading.UI, reading.LIBRARY, FLAG]:
                    for value in (None, False, 1, "true"):
                        self.assertNotIn(
                            "data-review-v2", render(query=query, gates={FLAG: True, gate: value})
                        )

    def test_listening_tools_are_scoped_by_source_for_results_and_history(self):
        view = listening.ListeningViewTest()
        view.setUp()
        for query in (listening.ENTRY, HISTORY):
            for test in (listening.CAMBRIDGE, listening.JFDR):
                with self.subTest(query=query, test=test):
                    page = view.render(test=test, query=query, gates={FLAG: True})
                    for marker in (
                        "data-review-v2",
                        "review_pair_data.js?v=pwa2e1",
                        "review_pairs.js?v=pwa2e1",
                        "review_pairs.css?v=pwa2e2",
                        "paper.js?v=pwa2e2",
                        "globalThis.ListeningClipPlayer?.create?.(",
                        'id="audio"',
                        'id="transcriptPanel"',
                        "playCompleteSection(",
                    ):
                        self.assertIn(marker, page)
                    for marker in (
                        "data-cambridge-review",
                        "listening_intensive.js",
                        "review_listening.js?v=pwa2e2",
                        "review_listening.css?v=pwa2e2",
                        'data-view="dictation"',
                        'id="dictationView"',
                        'data-group-audio="range"',
                        "播放定位片段",
                    ):
                        self.assertEqual(marker in page, test == listening.CAMBRIDGE, marker)
                    legacy = view.render(test=test, query=query, gates={FLAG: False})
                    self.assertEqual("listening_v2.js?v=pwa2e2" in page, query is listening.ENTRY)
                    self.assertNotIn("pwa2e2", legacy)
                    self.assertNotIn("review_pairs.js", legacy)
                    self.assertIn('data-view="dictation"', legacy)
                    for kwargs in (
                        {"ua": "MicroMessenger miniProgram"},
                        {"paper_mode": "classroom"},
                    ):
                        self.assertEqual(
                            view.render(test=test, query=query, gates={FLAG: True}, **kwargs),
                            view.render(test=test, query=query, gates={FLAG: False}, **kwargs),
                        )

    def test_restricted_contexts_keep_previous_output(self):
        for kind, render in self.views():
            for kwargs in (
                {"paper_owner": ""},
                {"student_desk": False},
                {"paper_mode": "staff"},
                {"eligible": False},
                {"paper_mode": "classroom"},
                {"ua": "MicroMessenger miniProgram"},
                {"practice_context": {**reading.TASK, "embed_review": True}},
                {"practice_context": {**reading.TASK, "staff_view": True}},
            ):
                for query in (reading.ENTRY, HISTORY):
                    with self.subTest(kind=kind, query=query, kwargs=kwargs):
                        before = render(query=query, gates={FLAG: False}, **kwargs)
                        self.assertEqual(render(query=query, gates={FLAG: True}, **kwargs), before)

    def test_history_entry_is_unambiguous(self):
        for _, render in self.views():
            for extra in (
                {"history_attempt": ["42", "43"]},
                {"history_attempt": "0"},
                {"history_attempt": "-2"},
                {"practice_source": "reading_tests"},
                {"practice_source": ["practice_library"] * 2},
                {"practice_return": "/practice#review"},
                {"practice_return": "/practice/app/#review-no"},
                {"practice_return": [HISTORY["practice_return"]] * 2},
            ):
                self.assertNotIn(
                    "data-review-v2", render(query={**HISTORY, **extra}, gates={FLAG: True})
                )
