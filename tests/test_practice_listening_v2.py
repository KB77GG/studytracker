"""Isolated template checks using synthetic paper data, no application startup."""

import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask, render_template

from services.ielts_exam_payload import build_simulation_payload

ROOT = Path(__file__).resolve().parents[1]
UI = "PRACTICE_APP_UI_V2_ENABLED"
LIBRARY = "PRACTICE_APP_LIBRARY_V2_ENABLED"
LISTENING = "PRACTICE_APP_LISTENING_V2_ENABLED"
READING = "PRACTICE_APP_READING_V2_ENABLED"
APP = "/practice/app/"
ENTRY = {"practice_source": "practice_library", "practice_return": APP}
TASK = {"task_type": "assigned_task", "can_write": True, "task_id": 123}
CAMBRIDGE = {"id": "ielts10_test1", "source": "idictation_xyy", "title": "Test"}
JFDR = {"id": "jfdr6_test1", "source": "《9分达人雅思听力真题还原及解析6》", "title": "Test"}


class ListeningViewTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__, root_path=str(ROOT))
        for path, name in (
            ("/listening/test/<test_id>", "listening_test_practice"),
            ("/other", "other"),
            ("/practice", "practice_library"),
            ("/listening/tests", "listening_test_index"),
            ("/sprint", "exam_sprint.index"),
            ("/writing/", "writing_library.index"),
        ):
            self.app.add_url_rule(path, name, lambda: "")

    def render(self, *, query=None, gates=None, test=CAMBRIDGE, path=None, eligible=True, ua="", **kwargs):
        self.app.config.update({UI: True, LIBRARY: True, LISTENING: True, READING: False, **(gates or {})})
        with self.app.test_request_context(
            path or "/listening/test/" + test["id"],
            query_string=ENTRY if query is None else query,
            headers={"User-Agent": ua},
        ):
            data = {
                "practice_source": "listening_test",
                "paper_owner": "synthetic",
                "practice_install_eligible": lambda: eligible,
                "student_desk": True,
                "test": test,
                **kwargs,
            }
            return render_template("listening/test_practice.html", **data)

    def test_config_accepts_only_literal_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.py"
            path.write_bytes((ROOT / "config.py").read_bytes())
            for value in (None, "", "1", " 1", "1 ", "0", "true", "yes"):
                with self.subTest(value=value), patch.dict(
                    os.environ, {LISTENING: value} if value is not None else {}, clear=True
                ):
                    self.assertIs(getattr(runpy.run_path(str(path))["Config"], LISTENING), value == "1")

    def test_all_gates_are_required_and_reading_is_independent(self):
        legacy = self.render(gates={LISTENING: False})
        self.assertIn('src="/static/js/paper.js"', legacy)
        self.assertIn("selection-highlight.js", legacy)
        self.assertNotIn("listening_v2", legacy)
        self.assertNotIn("data-listening-v2", legacy)
        self.assertEqual(self.render(gates={READING: True}), self.render())
        for flag in (UI, LIBRARY, LISTENING):
            for value in (False, None, 1, "true", "1"):
                with self.subTest(flag=flag, value=value):
                    self.assertEqual(self.render(gates={flag: value, READING: True}), legacy)

    def test_tablet_mute_snapshot_only_in_v2_practice(self):
        snapshot = "playback: {muted: globalThis.SagePaper?.tabletVolume?.muted ?? audio.muted,"
        self.assertIn(snapshot, self.render())
        self.assertNotIn(snapshot, self.render(gates={LISTENING: False}))
        self.assertNotIn(snapshot, self.render(eligible=False))
        self.assertNotIn(snapshot, self.render(query={"practice_return": "/practice"}))

    def test_non_app_ambiguous_and_cross_subject_entries_are_unchanged(self):
        invalid = (
            "/practice", "/practice/app", "/practice/app/?layout=classic", "/practice/app/other",
            "/practice/app/../", "//outside.invalid/practice/app/", "https://outside.invalid/practice/app/",
            [APP, APP], APP + "#library-reading?book=cambridge-10", APP + "#library-listening-other",
            APP + "#mock", APP + "#review-listening",
        )
        for query in (
            {},
            {"practice_return": APP},
            {"practice_source": "practice_library"},
            {**ENTRY, "practice_source": "listening_tests"},
            {**ENTRY, "practice_source": ["practice_library", "other"]},
            {**ENTRY, "history_attempt": ""},
            {**ENTRY, "history_attempt": "13"},
            *({**ENTRY, "practice_return": value} for value in invalid),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.render(query=query), self.render(gates={LISTENING: False}, query=query))

    def test_special_materials_and_other_channels_keep_original(self):
        for case in (
            {"student_desk": False}, {"eligible": False}, {"paper_owner": ""},
            {"paper_mode": "classroom"}, {"paper_mode": "staff"},
            {"ua": "MicroMessenger miniProgram"}, {"path": "/other"},
            {"practice_source": "listening_jijing"},
            {"test": {**CAMBRIDGE, "source": "jijing"}},
            {"test": {**CAMBRIDGE, "id": "ielts10_test1_s1"}},
            {"test": {**JFDR, "id": "jfdr6_test1_extra"}},
            {"test": {**JFDR, "id": "sprint_1"}},
            {"exam_context": {"exam_name": "Demo", "now": "", "receipt_url": ""}},
            {"practice_context": {"task_type": "question_type_practice"}},
            {"practice_context": {"task_type": "mock_exam_review", "embed_review": True}},
            {"practice_context": {**TASK, "embed_review": True}},
            {"practice_context": {**TASK, "can_write": False}},
            {"practice_context": {**TASK, "read_only": True}},
            {"practice_context": {**TASK, "staff_view": True}},
        ):
            with self.subTest(case=case):
                self.assertEqual(self.render(**case), self.render(gates={LISTENING: False}, **case))

    def test_home_and_library_support_both_series_and_scopes(self):
        for fragment in ("", "#home", "#practiceAssignedTasks", "#tasks", "#library-listening?book=jfdr-6&test=1"):
            for paper in (CAMBRIDGE, JFDR):
                for task in (None, TASK):
                    for scope in (0, 2):
                        query = {**ENTRY, "practice_return": APP + fragment}
                        if task:
                            query["task_id"] = task["task_id"]
                        if scope:
                            query["section"] = scope
                        page = self.render(test=paper, query=query, practice_context=task)
                        for value in (
                            "data-listening-v2", "/static/css/listening_v2.css", "/static/js/listening_v2.js",
                            "practice_resume.js", "practice_delivery.js", "selection-translate.js",
                            'id="practiceExitDialog"', 'id="sectionTabs"', 'id="questionNav"',
                            "if (button.dataset.listeningReady) return;",
                        ):
                            self.assertIn(value, page)
                        self.assertEqual(page.count('<audio id="audio"'), 1)
                        self.assertLess(page.index("paper.js"), page.index("listening_v2.js"))
                        self.assertNotIn("highlight_path || window.location.pathname", page)

    def test_desk_counter_only_in_eligible_app(self):
        def desk(gates=None, eligible=True, path=APP, window=True, ua=""):
            self.app.config.update({UI: True, LIBRARY: True, LISTENING: True, **(gates or {})})
            with self.app.test_request_context(path, headers={"User-Agent": ua}):
                return render_template(
                    "practice/desk.html", subject="", app_window=window, paper_name="Demo",
                    practice_install_eligible=lambda: eligible,
                )

        self.assertIn("data-listening-count-v2", desk())
        self.assertIn("/static/js/desk.js?v=pwa2g", desk())
        self.assertIn("/static/js/desk_v2_library.js?v=pwa2g", desk())
        for plain in (desk({UI: False}), desk(eligible=False), desk(path="/practice"), desk(window=False)):
            self.assertNotIn("?v=pwa2g", plain)
        self.assertNotIn("listening_v2.js", desk())
        for page in (
            desk({UI: False}), desk({LIBRARY: False}), desk({LISTENING: "1"}),
            desk({LISTENING: False, READING: True}), desk(eligible=False), desk(path="/practice"),
            desk(window=False), desk(ua="miniProgram"),
        ):
            self.assertNotIn("data-listening-count-v2", page)
            self.assertNotIn("pwa2d", page)

    def test_safe_paper_keeps_group_shape_and_omits_teaching_content(self):
        questions = [{"id": n + 1070, "number": n, "answer": "C,D", "analysis": "HIDDEN"} for n in (11, 12)]
        group = {"type": 2, "collect_option": {"list": [{"title": "C"}]}, "questions": questions}
        section = {"section": 2, "groups": [group], "transcript": [{"en": "HIDDEN"}]}
        page = self.render(test=build_simulation_payload({**CAMBRIDGE, "sections": [section]}, "listening"))
        self.assertIn('"response_layout": "combined_multi"', page)
        self.assertNotIn("HIDDEN", page)
        self.assertNotIn('"answer": "C,D"', page)
