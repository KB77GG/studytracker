"""Render real reading templates in a minimal Flask app, without project config or a DB."""

import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask, render_template

ROOT = Path(__file__).resolve().parents[1]
UI = "PRACTICE_APP_UI_V2_ENABLED"
LIBRARY = "PRACTICE_APP_LIBRARY_V2_ENABLED"
READING = "PRACTICE_APP_READING_V2_ENABLED"
PAPER = "/reading/test/ielts10_test1_reading"
ENTRY = {"practice_source": "practice_library", "practice_return": "/practice/app/"}
TASK = {"task_type": "assigned_task", "can_write": True, "task_id": 123}


class ReadingViewTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__, root_path=str(ROOT))
        for path, name in (
            (PAPER, "reading_test_practice"),
            ("/other", "other"),
            ("/practice", "practice_library"),
            ("/reading/tests", "reading_test_index"),
            ("/reading/jijing", "reading_jijing_index"),
            ("/sprint", "exam_sprint.index"),
        ):
            self.app.add_url_rule(path, name, lambda: "")

    def render(self, *, gates=None, query=None, eligible=True, path=PAPER, ua="", **kwargs):
        self.app.config.update({UI: True, LIBRARY: True, READING: True, **(gates or {})})
        data = {
            "practice_source": "reading_test",
            "paper_owner": "synthetic",
            "practice_install_eligible": lambda: eligible,
            "student_desk": True,
            "test": {"title": "Synthetic", "id": PAPER.split("/")[-1], "source": "idictation_reading"},
            **kwargs,
        }
        with self.app.test_request_context(
            path, query_string=ENTRY if query is None else query, headers={"User-Agent": ua}
        ):
            return render_template("reading/test_practice.html", **data)

    def test_config_requires_literal_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "config.py"
            f.write_bytes((ROOT / "config.py").read_bytes())
            for value in (None, "", "1", " 1", "1 ", "0", "true", "yes"):
                with self.subTest(value=value), patch.dict(
                    os.environ, {READING: value} if value is not None else {}, clear=True
                ):
                    self.assertIs(getattr(runpy.run_path(str(f))["Config"], READING), value == "1")

    def test_every_flag_must_be_true(self):
        original = self.render(gates={READING: False})
        self.assertIn('src="/static/js/paper.js"', original)
        self.assertIn("selection-highlight.js", original)
        self.assertNotIn("reading_v2", original)
        self.assertNotIn("data-reading-v2", original)
        for flag in (UI, LIBRARY, READING):
            for value in (False, None, 1, "true", "1"):
                with self.subTest(flag=flag, value=value):
                    self.assertEqual(self.render(gates={flag: value}), original)

    def test_source_requires_local_app_path_and_unambiguous_parameters(self):
        invalid = (
            "/practice",
            "/practice/app",
            "/practice/app/?layout=classic",
            "/practice/app/other",
            "/practice/app/../",
            "//outside.invalid/practice/app/",
            "https://outside.invalid/practice/app/",
            ["/practice/app/", "/practice"],
        )
        for query in (
            {},
            {"practice_return": "/practice/app/"},
            {"practice_source": "practice_library"},
            {**ENTRY, "practice_source": "reading_tests"},
            {**ENTRY, "practice_source": ["practice_library", "other"]},
            {**ENTRY, "history_attempt": ""},
            {**ENTRY, "history_attempt": "13"},
            *({**ENTRY, "practice_return": value} for value in invalid),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.render(query=query), self.render(gates={READING: False}, query=query))

    def test_non_pilot_non_cambridge_and_special_modes_keep_original(self):
        for case in (
            {"student_desk": False},
            {"eligible": False},
            {"paper_owner": ""},
            {"paper_mode": "classroom"},
            {"paper_mode": "staff"},
            {"ua": "MicroMessenger miniProgram"},
            {"path": "/other"},
            {"practice_source": "reading_jijing"},
            {"test": {"id": "ielts10_test1_reading", "source": "idictation_reading_jijing"}},
            {"test": {"id": "sprint_1", "source": "ninefen"}},
            {"exam_context": {"exam_name": "Demo", "now": "", "receipt_url": ""}},
            {"practice_context": {"task_type": "question_type_practice"}},
            {"practice_context": {"task_type": "mock_exam_review", "embed_review": True}},
            {"practice_context": {**TASK, "embed_review": True}},
            {"practice_context": {**TASK, "can_write": False}},
            {"practice_context": {**TASK, "read_only": True}},
            {"practice_context": {**TASK, "staff_view": True}},
        ):
            with self.subTest(case=case):
                self.assertEqual(self.render(**case), self.render(gates={READING: False}, **case))

    def test_home_library_free_and_assigned_share_paper(self):
        for fragment in ("", "#tasks", "#library-reading?book=cambridge-10&test=1&q=C10+T1&at=4"):
            for task in (None, TASK):
                for scope in ("", "2"):
                    query = {**ENTRY, "practice_return": ENTRY["practice_return"] + fragment}
                    if task:
                        query["task_id"] = task["task_id"]
                    if scope:
                        query["passage"] = scope
                    page = self.render(query=query, practice_context=task)
                    for value in (
                        "data-reading-v2",
                        "/static/css/reading_v2.css",
                        "/static/js/reading_v2.js",
                        "practice_resume.js",
                        "practice_delivery.js",
                        "selection-translate.js",
                        'id="readingSplitter"',
                        'id="practiceExitDialog"',
                        'id="questionNav"',
                    ):
                        self.assertIn(value, page)
                    self.assertLess(page.index("paper.js"), page.index("reading_v2.js"))
                    self.assertNotIn("highlight_path || window.location.pathname", page)
                    self.assertNotIn('addEventListener("click", submitAnswers)', page)
