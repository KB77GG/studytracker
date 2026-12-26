"""Check the ordinary --write path with an artificial WAV and no independent frame count."""

import json
import sys
import unittest
import wave
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path.cwd()))
from scripts import check_listening_recordings as recording


class TranscriptStart(unittest.TestCase):
    def check(self, last, whole):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio = root / "listening"
            audio.mkdir()
            tests = root / "listening_tests"
            tests.mkdir()
            with wave.open(str(audio / "sample.wav"), "wb") as wav:
                wav.setparams((1, 2, 8000, 0, "NONE", "uncompressed"))
                wav.writeframes(b"\x00\x00" * 8000 * 6)
            (tests / "test.json").write_text(
                json.dumps({"sections": [{"section": 1, "audio": "sample.wav"}]})
            )
            rows = [{"start": 0, "end": 2}, last]
            (audio / "sample.json").write_text(json.dumps({"parts": [{"segments": rows}]}))
            output = root / "manifest.json"
            with redirect_stdout(StringIO()):
                rc = recording.main(["--static", str(root), "--list", str(output), "--write"])
            rows = json.loads(output.read_text())["recordings"] if output.exists() else {}
            self.assertEqual((rc, "listening/sample.wav" in rows), (0, True) if whole else (1, False))

    def test_complete(self):
        self.check({"start": 3, "end": 5}, True)

    def test_missing_both(self):
        self.check({}, False)

    def test_missing_start(self):
        self.check({"end": 5}, False)

    def test_invalid_start(self):
        self.check({"start": -1, "end": 5}, False)


if __name__ == "__main__":
    unittest.main()
