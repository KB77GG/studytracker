"""静态音频响应头测试。

安卓微信 MediaPlayer 依据首次 200 响应的 Accept-Ranges 判断能否 seek，
缺失时精听单句 seek 会退化成从头播放整段（iOS AVPlayer 不受影响）。
"""

import tempfile
import unittest
from pathlib import Path

from app import app
from tests import practice_material_fixture as material

AUDIO_PATH = "/static/listening/sound.mp3"


class StaticAudioHeadersTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        material.linked_student(self)  # the recordings are for people who have signed in
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, app, "static_folder", app.static_folder)
        app.static_folder = folder.name
        path = Path(folder.name, "listening/sound.mp3")
        path.parent.mkdir()
        path.write_bytes(bytes(2048))

    def test_plain_200_advertises_accept_ranges(self):
        resp = self.client.get(AUDIO_PATH)
        try:
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.headers.get("Accept-Ranges"), "bytes")
        finally:
            resp.close()

    def test_range_request_still_returns_206(self):
        resp = self.client.get(AUDIO_PATH, headers={"Range": "bytes=0-1023"})
        try:
            self.assertEqual(resp.status_code, 206)
            self.assertEqual(resp.headers.get("Accept-Ranges"), "bytes")
            self.assertTrue(resp.headers.get("Content-Range", "").startswith("bytes 0-1023/"))
        finally:
            resp.close()

    def test_non_audio_200_untouched(self):
        # Werkzeug 3.2 names ranges for every file. What counts is that this page adds nothing.
        with app.test_request_context("/static/js/page.js"):
            resp = app.process_response(app.response_class("text", mimetype="text/javascript"))
        self.assertIsNone(resp.headers.get("Accept-Ranges"))


if __name__ == "__main__":
    unittest.main()
