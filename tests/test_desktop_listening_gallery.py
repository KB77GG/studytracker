"""Render only a synthetic, projected section. No business app, accounts or media."""

import re
import runpy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from flask import Flask, render_template

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TEMPLATE = runpy.run_path(str(ROOT / "services/desktop_listening_template.py"))
PAYLOAD = runpy.run_path(str(ROOT / "services/ielts_exam_payload.py"))
PROJECT = runpy.run_path(str(ROOT / "services/desktop_listening.py"))["project"]
PATH = "/practice/desktop/listening/8/ielts18_test3/2"
HOME = "/practice/desktop/"
NONCE = "b" * 48
VERSION = "f" * 64


def sample(long=False):
    source = runpy.run_path(str(ROOT / "tests/desktop_listening_fixture.py"))["paper"]()
    section = source["sections"][1]
    source["sections"] = [section]
    if long:
        section["transcript"] *= 12
        section["groups"].append(
            dict(
                desc="Questions 15–20\nChoose the correct letter, A, B or C.",
                type=2,
                questions=[
                    dict(
                        id=f"q{i}",
                        number=i,
                        title="What does the guide recommend bringing?"
                        + (" " + "longword" * 25 if i == 19 else ""),
                        options=[
                            dict(title=k, content=v)
                            for k, v in zip(
                                "ABC", ["A notebook", "A sketchbook", "A flask"], strict=True
                            )
                        ],
                        answer="A",
                    )
                    for i in range(15, 21)
                ],
            )
        )
    return source


def payload(source, review=False):
    build = PAYLOAD["build_review_payload" if review else "build_simulation_payload"]
    data = build(source, "listening")
    if not review:
        data["material_version"] = VERSION
    task = SimpleNamespace(id=8, listening_exercise_id=source["id"])
    return PROJECT(data, task, 2, VERSION)


def render(source, receipt=None):
    app = Flask(__name__, root_path=str(ROOT))
    with app.test_request_context(PATH):
        return render_template(
            TEMPLATE["template"](),
            student_desk=True,
            desktop_nonce=NONCE,
            paper_owner="synthetic",
            paper_scope=2,
            practice_source="listening_test",
            practice_source_ref=source["id"],
            test=payload(source),
            practice_context=dict(
                desktop_listening=True,
                task_type="assigned_task",
                task_id=8,
                can_write=not receipt,
                read_only=bool(receipt),
                receipt_attempt=receipt,
                exit_url=HOME,
                submit_url=PATH + "/submit",
                submission_url=PATH + "/submission",
            ),
            practice_navigation=dict(
                identity_mode="student",
                module_root_url=HOME,
                module_exit_url=HOME,
                module_exit_label="返回学习桌",
            ),
        )


class DesktopListeningGalleryTest(unittest.TestCase):
    def test_desktop_scripts_and_nonce(self):
        for receipt in (None, 27):
            html = render(sample(), receipt)
            self.assertIn("data-desktop-listening", html)
            self.assertIn(PATH + "/audio/" + VERSION, html)
            for asset in (
                "desktop_gallery.css",
                "desktop_listening.css",
                "desktop_listening_review.css",
                "listening_intensive.js",
                "desktop_listening_study.js",
                "desktop_listening_gallery.js",
            ):
                self.assertEqual(html.count(asset), 1)
            self.assertLess(
                html.index("listening_v2.js"), html.index("desktop_listening_gallery.js")
            )
            scripts = re.findall(r"<script([^>]*)>", html)
            self.assertEqual([s for s in scripts if "src=" not in s], [f' nonce="{NONCE}"'])
            for key in (
                "Board the",
                "Monday",
                "harbour",
                "Hidden topic",
                "review_listening.js",
                "data-cambridge-review",
                "offline_listening",
                "audio_review",
                "audio_timeline",
                "review_words.js",
                "PracticeScoring.gradeAnswer",
                "/static/listening/",
            ):
                self.assertNotIn(key, html)

    def test_projection_keeps_online_review_untimed(self):
        source = sample()
        section = source["sections"][0]
        section.update(audio_timeline={"available": True})
        section["transcript"][0].update(start=1, end=3)
        section["groups"][0]["questions"][0].update(audio_review={"available": True})
        source["offline_listening"] = {"clips": {}}
        for review in (False, True):
            paper = payload(source, review)
            for key in ("offline_listening", "audio_review", "audio_timeline", "'start'", "'end'"):
                self.assertNotIn(key, str(paper))
            self.assertEqual("Monday" in str(paper), review)

    def test_desktop_only_and_fail_closed_hooks(self):
        for path in (
            "templates/listening/test_practice.html",
            "services/desktop_reading_template.py",
        ):
            self.assertNotIn("desktop_listening", (ROOT / path).read_text())
        source = (ROOT / "templates/listening/test_practice.html").read_text()
        with self.assertRaisesRegex(RuntimeError, "template hook changed"):
            TEMPLATE["_layout"](source.replace("</head>", ""))


if __name__ == "__main__":
    unittest.main()
