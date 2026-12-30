"""Render synthetic vocabulary documents without starting the business application."""

import unittest
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = "practice/vocabulary_task.html"
HOME = "/practice/desktop/"


def render(daily=False, desktop=True, v2=True):
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    boot = dict(
        task_id="review" if daily else 7,
        task=dict(title="今日错词复习" if daily else "沿海地貌 · 第 1–6 词"),
        stage="booting",
        api_base=HOME + "words/" + ("review" if daily else "tasks/7"),
        study_v2=v2,
        review_only=daily,
        identity_key="synthetic",
    )
    if desktop:
        boot.update(
            desktop=True,
            return_label="返回学习桌",
            return_url=HOME,
            review_url=HOME + "words/review",
        )
    return env.get_template(TEMPLATE).render(
        boot_data=boot,
        paper_owner="synthetic",
        url_for=lambda endpoint, filename, **kw: f"/{endpoint}/{filename}",
    )


class DesktopWords(unittest.TestCase):
    def test_desktop_resources_and_native_exit(self):
        for daily in (True, False):
            page = render(daily)
            for resource in (
                "css/desktop_gallery.css",
                "css/desktop_word_gallery.css",
                "css/desktop_word_view.css",
                "js/desktop_word_view.js",
                "js/desktop_words.js",
            ):
                self.assertEqual(page.count("/static/" + resource), 1, resource)
                self.assertTrue((ROOT / "static" / resource).is_file())
            self.assertIn(f'href="{HOME}" data-practice-back', page)
            self.assertEqual("data-vocabulary-review" in page, not daily)
            self.assertNotIn("practice_shell.js", page)
            self.assertLess(page.index("desktop_word_view.js"), page.index("word_study_v2.js"))

    def test_web_and_installed_web_keep_their_shell(self):
        for daily in (True, False):
            for v2 in (True, False):
                page = render(daily, False, v2)
                self.assertNotIn("desktop_", page)
                self.assertNotIn("data-desktop-words", page)
                self.assertIn("practice_shell.js", page)
                self.assertEqual("word_study_v2.js" in page, v2)
                self.assertIn("Alt + R", page)


if __name__ == "__main__":
    unittest.main()
