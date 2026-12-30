"""Only synthetic Jinja fixtures, no application or external services."""

import re
import runpy
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSS = '<link rel="stylesheet" href="/static/css/desktop_polish.css?v=polish1">'
JS = '<script defer src="/static/js/desktop_polish.js?v=polish1"></script>'


class DesktopPolishTest(unittest.TestCase):
    def test_last_assets_on_all_eight_views(self):
        gallery = runpy.run_path(str(HERE / "test_desktop_gallery.py"))["DesktopGalleryTest"]()
        gallery.setUp()
        words = runpy.run_path(str(HERE / "test_desktop_word_gallery.py"))["render"]
        pages = [gallery.login(), gallery.desk(), words(), words(True)]
        for kind in ("listening", "reading"):
            fixture = runpy.run_path(str(HERE / f"test_desktop_{kind}_gallery.py"))
            for receipt in (None, 27):
                page = fixture["render"](fixture["sample"](), receipt)
                self.assertNotIn("delivery?.send || fetch", page)
                if kind == "reading":
                    self.assertIn("paperResume.delivery.send(practiceContext.submit_url", page)
                pages.append(page)
        for page in pages:
            self.assertEqual(page.count(CSS), 1)
            self.assertEqual(page.count(JS), 1)
            self.assertEqual(re.findall(r'<link rel="stylesheet"[^>]+>', page)[-1], CSS)
            self.assertEqual(re.findall(r"<script[^>]+src=[^>]+></script>", page)[-1], JS)


if __name__ == "__main__":
    unittest.main()
