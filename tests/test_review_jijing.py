"""Synthetic Jijing views. No service, storage or application initialization."""

import re
import unittest
from html import unescape
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from flask import Flask, render_template

ROOT = Path(__file__).resolve().parents[1]
GATES = {
    f"PRACTICE_APP_{name}_V2_ENABLED": True for name in ("LISTENING", "REVIEW", "UI", "LIBRARY")
}
LIBRARY = {
    "practice_source": "practice_library",
    "practice_return": "/practice/app/#library-listening?q=a&n=1",
}
HISTORY = {**LIBRARY, "practice_return": "/practice/app/#review-listening", "history_attempt": "42"}
PART = {
    "id": "demo",
    "part_title": "Part 1",
    "question_name": "1",
    "audio": {"local_path": "demo.mp3"},
    "groups": [{"items": [{"id": 1, "number": 1, "title": "Locate the park", "start_time": 815}]}],
    "content": [{"en_text": "Find the park", "start_time": 700}],
}
BOOKS = [{"progress": {"done": 0, "total": 1}, "tests": [{"test_name": "A", "parts": [PART]}]}]


class JijingViewTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__, root_path=str(ROOT))
        for path, name in (
            ("/listening/jijing/<part_id>", "listening_jijing_part"),
            ("/listening/jijing", "listening_jijing_index"),
            ("/listening/tests", "listening_test_index"),
            ("/practices", "listening_index"),
            ("/reading/tests", "reading_test_index"),
            ("/practice", "practice_library"),
            ("/sprint", "exam_sprint.index"),
            ("/writing/", "writing_library.index"),
        ):
            self.app.add_url_rule(path, name, lambda: "")

    def render(
        self, page="part", *, query=LIBRARY, eligible=True, headers=None, gates=None, **overrides
    ):
        self.app.config.update({**GATES, **(gates or {})})
        path = "/listening/jijing" + ("/demo" if page == "part" else "")
        with self.app.test_request_context(path, query_string=query, headers=headers):
            data = {
                "practice_source": "listening_jijing",
                "practice_source_ref": "demo",
                "paper_owner": "synthetic",
                "student_desk": True,
                "practice_install_eligible": lambda: eligible,
                "part": PART,
                "catalog": {"part_count": 1},
                "books": BOOKS,
                "jijing_draft_scope": "a" * 32,
                **overrides,
            }
            return render_template(f"listening/jijing_{page}.html", **data)

    def test_catalog_propagates_desk_parent_to_parts_only(self):
        page = self.render("index")
        hrefs = [urlsplit(unescape(href)) for href in re.findall('href="([^"]+)"', page)]
        links = [link for link in hrefs if "practice_return" in parse_qs(link.query)]
        self.assertEqual([link.path for link in links], ["/listening/jijing/demo"])
        self.assertEqual(parse_qs(links[0].query), {key: [value] for key, value in LIBRARY.items()})
        self.assertRegex(page, r'data-practice-home\s+href="/listening/jijing/demo\?')
        self.assertIn("PracticeShell.installListContext", page)

    def test_classic_pages_and_other_channels_are_unchanged(self):
        for page in ("part", "index"):
            legacy = self.render(page, eligible=False)
            self.assertNotIn("review_jijing", legacy)
            if page == "part":
                for original in (
                    "listening_intensive.js",
                    "seekTo(",
                    "定位音频",
                    'data-tab="dictation"',
                ):
                    self.assertIn(original, legacy)
            for gate in GATES:
                for value in (False, "1"):
                    with self.subTest(page=page, gate=gate, value=value):
                        self.assertEqual(self.render(page, gates={gate: value}), legacy)
            for params in (
                {"student_desk": False},
                {"paper_owner": ""},
                {"paper_mode": "classroom"},
                {"paper_mode": "staff"},
                {"practice_context": {"staff_view": True}},
                {"exam_context": {"subject": "demo"}},
                {"headers": {"User-Agent": "MicroMessenger miniProgram"}},
                {"headers": {"Authorization": "synthetic"}},
                {"query": {}},
                {"query": {**LIBRARY, "practice_source": ["practice_library"] * 2}},
                {"query": {**LIBRARY, "practice_return": [LIBRARY["practice_return"]] * 2}},
                {"query": {**LIBRARY, "practice_return": "/practice/app/#library-listening-extra"}},
                {"query": {**LIBRARY, "practice_return": "/practice/app/#mock"}},
                {
                    "query": {
                        **LIBRARY,
                        "practice_return": "https://example.invalid/practice/app/#library-listening",
                    }
                },
                {"query": {**LIBRARY, "practice_source": "listening_jijing"}},
            ):
                with self.subTest(page=page, params=params):
                    self.assertEqual(
                        self.render(page, **params), self.render(page, eligible=False, **params)
                    )

    def test_personal_receipt_only_no_timed_controls(self):
        for page in (
            self.render(),
            self.render(query={**LIBRARY, "practice_return": "/practice/app/#tasks"}),
            self.render(query=HISTORY, jijing_history_attempt=42, jijing_draft_scope=None),
        ):
            self.assertIn("data-jijing-pairs", page)
            self.assertIn('data-tab="analysis" hidden', page)
            self.assertIn('data-tab="transcript"', page)
            self.assertIn('<audio id="audio" controls', page)
            self.assertIn("Find the park", page)
            self.assertLess(page.index("review_pair_data.js"), page.index("review_pairs.js"))
            self.assertLess(page.index("review_pairs.js"), page.index("review_jijing.js"))
            for old in (
                "listening_intensive",
                "listening_clip_player",
                "seekTo(",
                "定位音频",
                "精听",
            ):
                self.assertNotIn(old, page)

    def test_history_id_must_match_server_context_and_unique_request(self):
        for case in (
            {"query": HISTORY},
            {"query": HISTORY, "jijing_history_attempt": 41},
            {"query": {**HISTORY, "history_attempt": ["42", "42"]}, "jijing_history_attempt": 42},
            {"query": {**HISTORY, "history_summary": "3"}, "jijing_history_attempt": 42},
            {"query": {**HISTORY, "history_attempt": ""}},
            {"jijing_draft_scope": None},
            {"jijing_shared_context": "unconfirmed"},
            {"practice_source_ref": "other"},
        ):
            with self.subTest(case=case):
                self.assertNotIn("review_jijing", self.render(**case))
