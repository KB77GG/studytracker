"""Render a single invented desktop assignment without loading app, config or models."""

import re
import runpy
import unittest
from pathlib import Path

from flask import Flask, render_template

ROOT = Path(__file__).resolve().parents[1]
PATH = "/practice/desktop/reading/8/ielts10_test1_reading/2"
HOME = "/practice/desktop/"
NONCE = "a" * 48
TEMPLATE = runpy.run_path(str(ROOT / "services/desktop_reading_template.py"))
PAYLOAD = runpy.run_path(str(ROOT / "services/ielts_exam_payload.py"))


def sample(long=False):
    source = runpy.run_path(str(ROOT / "tests/desktop_reading_fixture.py"))["paper"]()
    unit = source["passages"][1]
    source["passages"] = [unit]
    if long:
        unit["content"]["title"] = "Keeping a record of the rain"
        unit["content"]["paragraphs"] += [
            {
                "label": chr(66 + i),
                "text": (
                    "As the light faded, an observer made a second visit to the station. "
                    "Before the new instruments arrived, the team relied on a single gauge. "
                    "The field notes were checked against the previous year's observations."
                ),
            }
            for i in range(12)
        ]
        unit["groups"].append(
            dict(
                desc="Questions 5–14\nChoose the correct letter, A, B or C.",
                type=1,
                questions=[
                    dict(
                        id=f"q{i}",
                        number=i,
                        title="Which detail is mentioned in the report?"
                        + (" " + "longword" * 24 if i == 7 else ""),
                        options=[
                            dict(key="A", text="A second visit"),
                            dict(key="B", text="New equipment"),
                            dict(key="C", text="A change in the local weather"),
                        ],
                        answer="A",
                        analysis="The observations are recorded in the field notes.",
                        central_sentences=[{"sentence": "The field notes were checked"}],
                    )
                    for i in range(5, 15)
                ],
            )
        )
    return source


def render(source, receipt=None):
    test = PAYLOAD["build_simulation_payload"](source, "reading")
    test.pop("simulation_payload", None)
    test["material_version"] = "f" * 64
    app = Flask(__name__, root_path=str(ROOT))
    with app.test_request_context(PATH):
        return render_template(
            TEMPLATE["template"](),
            student_desk=True,
            desktop_nonce=NONCE,
            paper_owner="synthetic",
            paper_scope=2,
            practice_source="reading_test",
            practice_source_ref=source["id"],
            test=test,
            practice_context=dict(
                desktop_reading=True,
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


class DesktopReadingGalleryTest(unittest.TestCase):
    def test_desktop_assets_and_inline_nonce(self):
        for receipt in (None, 31):
            page = render(sample(), receipt)
            self.assertIn("data-desktop-reading", page)
            for asset in (
                "desktop_gallery.css",
                "desktop_reading.css",
                "desktop_reading_review.css",
                "desktop_reading.js",
            ):
                self.assertEqual(page.count(asset), 1)
            self.assertLess(page.index("reading_v2.js"), page.index("desktop_reading.js"))
            scripts = re.findall(r"<script([^>]*)>", page)
            self.assertEqual([s for s in scripts if "src=" not in s], [f' nonce="{NONCE}"'])
            self.assertNotIn("central_sentences", page)
            self.assertNotIn("gradeReadingTestAnswers", page)
            self.assertNotIn("review_words.js", page)
            self.assertNotIn("/api/reading/test/", page)

    def test_shared_pages_do_not_import_desktop_reading(self):
        for path in (
            "templates/reading/test_practice.html",
            "services/desktop_listening_template.py",
        ):
            source = (ROOT / path).read_text()
            self.assertNotRegex(source, r"desktop_reading(?:_review)?\.(js|css)")

    def test_changed_hook_still_fails_closed(self):
        source = (ROOT / "templates/reading/test_practice.html").read_text()
        for replacement in ("", "</head></head>"):
            with self.assertRaisesRegex(RuntimeError, "template hook changed"):
                TEMPLATE["_layout"](source.replace("</head>", replacement))


if __name__ == "__main__":
    unittest.main()
