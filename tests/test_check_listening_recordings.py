"""The list of checked recordings: real encoders and decoders, synthetic sound."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from scripts import check_listening_recordings as script
from services import mock_exam_recordings as recordings

TONE = ["-f", "lavfi", "-i", "sine=frequency=440:duration=12"]
# Half a minute of which the first part is silent, so that the first frames are small ones.
SPEECH = [
    "-f",
    "lavfi",
    "-i",
    "anoisesrc=d=24:c=pink:r=44100:seed=123",
    "-af",
    "adelay=12000:all=1",
]
KINDS = {
    "plain.mp3": (12, [*TONE, "-b:a", "128k", "-write_xing", "0"]),
    "counted.mp3": (12, [*TONE, "-b:a", "128k"]),
    "variable.mp3": (36, [*SPEECH, "-q:a", "3"]),
    "variable-plain.mp3": (36, [*SPEECH, "-q:a", "3", "-write_xing", "0"]),
    "low.mp3": (12, [*TONE, "-ac", "1", "-ar", "22050", "-b:a", "48k"]),
    "wave.wav": (12, [*TONE, "-ac", "1", "-ar", "8000"]),
}


# On CI these must run: without ffmpeg they fail there instead of being skipped.
@unittest.skipUnless(os.getenv("CI") or shutil.which("ffprobe"), "needs ffmpeg")
class CheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        running = [
            subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", *how, str(cls.made / name)])
            for name, (_seconds, how) in KINDS.items()
        ]
        assert not any(process.wait(60) for process in running)

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.static, self.list = self.root / "static", self.root / "data/listening_recordings.json"
        for folder in ("listening", "listening_tests", "listening_jijing/parts"):
            (self.static / folder).mkdir(parents=True)

    def paper(self, sound, ends=()):
        """A paper whose parts have these recordings, and transcripts which end there."""
        parts = [{"section": n, "audio": name} for n, name in enumerate(sound, 1)]
        path = self.static / "listening_tests/synthetic.json"
        path.write_text(json.dumps({"id": "synthetic", "sections": parts}))
        for name, raw in sound.items():
            (self.static / "listening" / name).write_bytes(raw)
            if name in ends:
                rows = [{"start": 0.5, "end": ends[name] / 2}, {"start": 1, "end": ends[name]}]
                transcript = (self.static / "listening" / name).with_suffix(".json")
                transcript.write_text(json.dumps({"parts": [{"segments": rows}]}))

    def run_script(self, *arguments, code):
        said = io.StringIO()
        with redirect_stdout(said):
            result = script.main(
                ["--static", str(self.static), "--list", str(self.list), "--jobs", "4", *arguments]
            )
        self.assertEqual(result, code, said.getvalue())
        return said.getvalue()

    def listed(self):
        found = json.loads(self.list.read_text())["recordings"]
        return {name.split("/")[1]: rows for name, rows in found.items()}

    def raw(self, name):
        return (self.made / name).read_bytes()

    def test_whole_recordings_of_every_kind(self):
        """Among them the one which a header estimate took for 74 seconds."""
        # The speaker has finished before the recording ends, which is normal.
        self.paper(
            {name: self.raw(name) for name in KINDS},
            {name: seconds - 4 for name, (seconds, _how) in KINDS.items()},
        )
        said = self.run_script(code=1)
        self.assertIn("可以加入 6，待核 0", said)
        self.assertFalse(self.list.exists())  # a look changes nothing
        self.run_script("--write", code=0)
        app = Flask(__name__, static_folder=str(self.static))
        for name, (seconds, _how) in KINDS.items():
            with self.subTest(name), app.app_context():
                [row] = self.listed()[name]
                self.assertAlmostEqual(row["seconds"], seconds, delta=0.1)
                path = self.static / "listening" / name
                self.assertEqual(recordings.seconds(path), row["seconds"])
                stat = path.stat()
                measured = recordings._measured(path, stat.st_size, stat.st_mtime_ns)
                self.assertAlmostEqual(measured[0], seconds, delta=0.1)
        self.assertIn("清单已有或不用加入 6，可以加入 0，待核 0", self.run_script(code=0))

    def test_damaged_original_is_not_listed(self):
        counted, plain = self.raw("counted.mp3"), self.raw("plain.mp3")
        third = len(plain) // 3
        cases = {
            "cut.mp3": (counted[: len(counted) // 2], None, "文件头记录的是 12.0 秒"),
            "cut-plain.mp3": (plain[: len(plain) // 2], 11.5, "最后一句在 11.5 秒"),
            "hole.mp3": (plain[:third] + bytes(third) + plain[2 * third :], 11.5, "解码出错"),
            "page.mp3": (b"<html>404</html>" * 99, 11.5, "没有可以解码的声音"),
            "empty.mp3": (b"", 11.5, "文件缺失"),
            "cut.wav": (self.raw("wave.wav")[:99999], 11.5, "文件比文件头写的短"),
            "nothing-known.mp3": (plain, None, "没有原文时间轴，文件头也没有帧数"),
        }
        self.paper(
            {name: raw for name, (raw, _end, _reason) in cases.items()},
            {name: end for name, (_raw, end, _reason) in cases.items() if end},
        )
        said = self.run_script("--write", code=1)
        for name, (_raw, _end, reason) in cases.items():
            with self.subTest(name):
                self.assertRegex(said, f"待核  listening/{name}：.*{reason}")
        self.assertFalse(self.list.exists())

    def test_somebody_who_heard_it_decides(self):
        name = "listening/nothing-known.mp3"
        self.paper({"nothing-known.mp3": self.raw("plain.mp3")})
        self.assertIn("--accept", self.run_script("--write", code=1))
        self.run_script("--write", "--accept", name, code=0)
        [row] = self.listed()["nothing-known.mp3"]
        self.assertEqual(row["proof"], "heard")

    def test_another_version_joins_the_first(self):
        """A server may keep a copy with a seek index: other bytes, the same sound."""
        self.paper({"song.mp3": self.raw("plain.mp3")}, {"song.mp3": 11})
        self.run_script("--write", code=0)
        self.paper({"song.mp3": self.raw("counted.mp3")})
        self.assertIn("清单里没有这一版  listening/song.mp3", self.run_script(code=1))
        self.run_script("--write", code=0)
        self.assertEqual(len(self.listed()["song.mp3"]), 2)
        app = Flask(__name__, static_folder=str(self.static))
        for kind in ("plain.mp3", "counted.mp3"):
            self.paper({"song.mp3": self.raw(kind)})
            with self.subTest(kind), app.app_context():
                seconds = recordings.seconds(self.static / "listening/song.mp3")
                self.assertAlmostEqual(seconds, 12, delta=0.1)

    def test_parts_of_the_question_bank(self):
        part = {
            "audio": {"local_path": "audio/part.mp3"},
            "content": [{"end_time": 5000}, {"end_time": 11000}],
        }
        (self.static / "listening_jijing/parts/part.json").write_text(json.dumps(part))
        (self.static / "listening_jijing/audio").mkdir()
        target = self.static / "listening_jijing/audio/part.mp3"
        whole = self.raw("plain.mp3")
        target.write_bytes(whole[: len(whole) // 2])
        self.assertIn("最后一句在 11.0 秒", self.run_script(code=1))
        target.write_bytes(whole)
        self.run_script("--write", code=0)
        self.assertIn("listening_jijing/audio/part.mp3", self.list.read_text())

    def weekly(self, sound):
        """Weekly parts {name: (recording, end of its last sentence)}. {name: its new name}"""
        assets, papers = self.root / "state/assets", self.root / "state/content/listening"
        named = {}
        for folder in (assets, papers):
            folder.mkdir(parents=True, exist_ok=True)
        for number, (name, (raw, end)) in enumerate(sound.items()):
            named[name] = hashlib.sha256(raw).hexdigest() + ".mp3"
            (assets / named[name]).write_bytes(raw)
            row = {} if end is None else {"start_time": 400, "end_time": round(end * 1000)}
            part = {"audio": {"local_path": script.WEEKLY + named[name]}, "content": [row]}
            (papers / f"ninefen_{number}_p1.json").write_text(json.dumps(part))
        return named

    def test_weekly_parts_are_judged_as_the_exams_do(self):
        """With recordings of a real encoder. The exam looks at the file itself, without a list."""
        counted, plain = self.raw("counted.mp3"), self.raw("plain.mp3")
        third = len(plain) // 3
        good = {
            "plain": (plain, 11.5),
            "counted": (counted, None),
            "variable": (self.raw("variable.mp3"), None),
            "variable-plain": (self.raw("variable-plain.mp3"), 35),
            "low": (self.raw("low.mp3"), 11.5),
        }
        bad = {
            "cut": (counted[: len(counted) // 2], None, "文件头记录的是 12.0 秒"),
            "cut-plain": (plain[: len(plain) // 2], 11.5, "最后一句在 11.5 秒"),
            "hole": (plain[:third] + bytes(third) + plain[2 * third :], 7, "中间有 4.0 秒不能播放"),
            "page": (b"<html>404</html>" * 99, 11.5, "没有可以播放的声音"),
            "nothing-known": (plain[: len(plain) // 3], None, "没有原文时间轴，文件头也没有帧数"),
        }
        named = self.weekly(good | {name: case[:2] for name, case in bad.items()})
        state = ["--state", str(self.root / "state")]
        said = self.run_script(*state, code=1)
        self.assertIn(f"不用加入 {len(good)}，可以加入 0，待核 {len(bad)}", said)
        app = Flask(__name__, static_folder=str(self.static))
        folder = self.root / "state/assets"
        with app.app_context(), patch.dict(os.environ, EXAM_SPRINT_STATE_DIR=str(folder.parent)):
            for name, (_raw, end, reason) in bad.items():
                with self.subTest(name):
                    self.assertRegex(said, f"待核  assets/{named[name]}：.*{reason}")
                    self.assertRaises(ValueError, recordings.seconds, folder / named[name], end)
            for name, (_raw, end) in good.items():
                with self.subTest(name):
                    self.assertNotIn(named[name], said)
                    self.assertGreater(recordings.seconds(folder / named[name], end), 11.9)
            heard = "assets/" + named["nothing-known"]
            self.run_script(*state, "--write", "--accept", heard, code=1)
            self.assertEqual(list(json.loads(self.list.read_text())["recordings"]), [heard])
            self.assertAlmostEqual(recordings.seconds(self.root / "state" / heard), 4, delta=0.1)
        self.assertNotIn(heard, self.run_script(*state, code=1))
        # Another version of the same part brings the same recording, but a transcript without times.
        part = {"audio": {"local_path": script.WEEKLY + named["variable-plain"]}, "content": [{}]}
        for name in ("ninefen_0_p2.json", "ninefen_9_p2.json"):
            (self.root / "state/content/listening" / name).write_text(json.dumps(part))
            said = self.run_script(*state, code=1)
            self.assertIn(f"待核  assets/{named['variable-plain']}：没有原文时间轴", said)
            (self.root / "state/content/listening" / name).unlink()
        (folder / named["plain"]).write_bytes(counted)
        self.assertIn("导入以后变了", self.run_script(*state, code=1))


if __name__ == "__main__":
    unittest.main()
