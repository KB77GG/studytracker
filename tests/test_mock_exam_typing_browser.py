"""Typing until the time of a web mock exam is up, in Chromium against a server on 127.0.0.1.

The bar must not say "Saved" for anything which the server has not confirmed, and what was changed
five seconds before the end must count. Late answers must not.

Needs node with playwright. Without it the test is skipped, unless PRACTICE_REQUIRE_BROWSER=1.
"""

import io
import json
import os
import shutil
import socketserver
import subprocess
import threading
import time
import unittest
import wave
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

from tests import test_mock_exam_last_seconds as base

TYPES = Path(__file__).parent / "helpers" / "exam_typing.cjs"


def recording(seconds=120):
    sound = io.BytesIO()
    with wave.open(sound, "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", ""))
        audio.writeframes(b"\x00\x01" * 8000 * seconds)
    return sound.getvalue()


class Quiet(WSGIRequestHandler):
    def log_message(self, *args):
        pass


class Loopback(socketserver.ThreadingMixIn, WSGIServer):
    """run_tests.py forbids looking up names, which the server would do for its own."""

    daemon_threads = True

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]
        self.setup_environ()


class TypingTest(base.LastSecondsTest):
    @classmethod
    def setUpClass(cls):
        node = shutil.which("node")
        if not node or subprocess.run([node, "-e", "require('playwright')"]).returncode:
            if os.environ.get("PRACTICE_REQUIRE_BROWSER") == "1":
                raise RuntimeError("node with playwright is required")
            raise unittest.SkipTest("node with playwright is not available")

    def setUp(self):
        super().setUp()
        self.accepted, self.hold, self.slow = [], 0, 0
        self.server = Loopback(("127.0.0.1", 0), Quiet)
        self.server.set_app(self.way)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def way(self, environ, start_response):
        """To the application and back. ``hold``: seconds which the network holds up one save.
        ``slow``: seconds which every receipt takes. The answers are here at once."""
        if environ["PATH_INFO"].endswith("/audio.wav"):
            start_response("200 OK", [("Content-Type", "audio/wav")])
            return [recording()]
        if environ["REQUEST_METHOD"] != "PUT":
            return self.s.app(environ, start_response)
        body = environ["wsgi.input"].read(int(environ["CONTENT_LENGTH"]))
        environ["wsgi.input"], answers = io.BytesIO(body), json.loads(body)["answers"]
        changed = answers["1"] == "TRUE"
        if self.hold and changed:
            held, self.hold = self.hold, 0
            time.sleep(held)
        answers = {key: value for key, value in answers.items() if value}

        def answer(status, headers, *more):
            if status.startswith("200"):
                self.accepted.append(answers)
            return start_response(status, headers, *more)

        receipt = [b"".join(self.s.app(environ, answer))]
        if changed:
            time.sleep(self.slow)
        return receipt

    def type(self, section, stop=0, hold=0, slow=0, start=5):
        self.fresh_sitting()
        self.second_question(section)
        self.begin(section)
        self.accepted, self.hold, self.slow = [], hold, slow
        self.s.expire(section, start + 3)
        url = f"http://127.0.0.1:{self.server.server_port}{self.s.process_url}/{section}"
        done = subprocess.run(
            ["node", str(TYPES), url, str(stop), str(start)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout)

    def test_only_what_counts_looks_saved(self):
        # Typing on until the end, stopping in time, with a save which the network holds up, and
        # without a receipt before the end: for more saves than a browser has connections.
        for section, stop, hold, slow, start in (
            ("reading", 0, 0, 0, 5),
            ("listening", 0, 0, 0, 5),
            ("reading", 1.2, 0, 0, 5),
            ("reading", 0, 2.5, 0, 5),
            ("reading", 0, 0, 12, 11),
            ("listening", 0, 0, 6, 5),
        ):
            with self.subTest(section, stop=stop, hold=hold, slow=slow):
                states = self.type(section, stop, hold, slow, start)
                states = [state for state in states if state["left"] > 0]
                for state in states:
                    if state["label"] == "Saved":
                        shown = {key: value for key, value in state["answers"].items() if value}
                        self.assertIn(shown, self.accepted, state)
                kept, late = self.kept(section)
                self.assertTrue(late)
                # Everything counts except what was typed in the last second.
                second = [state for state in states if state["left"] > 1000][-1]["answers"]["2"]
                self.assertEqual(kept["1"], "TRUE")
                self.assertTrue(second and kept["2"].startswith(second), (kept, second))
                right = kept["2"].strip() == "learning matters"
                self.assertEqual(self.score(section), (1 + right, 2))
                if stop:
                    self.assertEqual((states[-1]["label"], kept["2"]), ("Saved", second))
                print(section, stop, hold, slow, kept, len(self.accepted), "saves", flush=True)


for name in dir(TypingTest):  # those of the base run in their own module
    if name.startswith("test_") and name not in vars(TypingTest):
        setattr(TypingTest, name, None)

if __name__ == "__main__":
    unittest.main()
