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
from services.recording_proof import LIST_VERSION, NOTHING, Transcript, together, transcript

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
UNTIMED = "没有最后一句的时间，文件头也没有帧数"
BANK = script.ROOT / "static"


class TranscriptTest(unittest.TestCase):
    """What a transcript tells: (the latest time in it, whether that is the end of its last)."""

    def test_only_the_time_of_the_last_sentence_tells_that_nothing_is_missing(self):
        first = {"start_time": 400, "end_time": 9000}
        for name, last, told in (
            ("timed", {"start_time": 9100, "end_time": 58000}, (58, True)),
            ("no times", {}, (9, False)),
            ("as the import writes it", {"start_time": 0, "end_time": 0}, (9, False)),
            ("no end", {"start_time": 9100, "end_time": None}, (9, False)),
            ("no length", {"start_time": 58000, "end_time": 58000}, (58, False)),
            ("ends before it starts", {"start_time": 58000, "end_time": 9500}, (9.5, False)),
            ("no numbers", {"start_time": "9100", "end_time": "58000"}, (9, False)),
            ("not a time", {"start_time": 9100, "end_time": float("nan")}, (9, False)),
            ("never ends", {"start_time": 9100, "end_time": float("inf")}, (9, False)),
            ("less than nothing", {"start_time": -9, "end_time": -8}, (9, False)),
            ("not a sentence", "Good bye.", (9, False)),
            ("spoken at the same time", {"start_time": 7000, "end_time": 8000}, (9, True)),
            ("a time from the middle", {"start_time": 7000, "end_time": 7900}, (9, False)),
        ):
            with self.subTest(name):
                self.assertEqual(transcript([first, last]), told)
        self.assertEqual(transcript([]), NOTHING)
        self.assertEqual(transcript([{}, first]), (9, True))
        for row, told in (({"start": 0.5, "end": 9}, (9, True)), ({"end": True}, NOTHING)):
            self.assertEqual(transcript([row], "start", "end", 1), told)

    def test_several_transcripts_of_one_recording(self):
        early, late = Transcript(9, True), Transcript(58, True)
        self.assertEqual(together([late, early]), late)
        self.assertEqual(together([early, late, Transcript(3, False)]), (58, False))

    @unittest.skipUnless((BANK / "listening_jijing/parts").is_dir(), "without the question bank")
    def test_the_question_bank_has_these_times(self):
        """Where they are missing, somebody has to listen: this tells how often."""
        told = script.named(BANK)
        self.assertGreater(len(told), 600)
        doubtful = {name.rsplit("/")[-1] for name, one in told.items() if not one.whole}
        self.assertEqual(
            doubtful, {"jijing_53_test_76_part_3_1785.mp3", "jijing_60_test_7_part_4_1606.mp3"}
        )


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
                rows = [{"start": 0.5, "end": 3}, {"start": 3, "end": ends[name]}]
                spoken = (self.static / "listening" / name).with_suffix(".json")
                spoken.write_text(json.dumps({"parts": [{"segments": rows}]}))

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
            "cut-plain.mp3": (plain[: len(plain) // 2], 11.5, "原文说到 11.5 秒"),
            "cut-untimed.mp3": (plain[: len(plain) // 2], 0, UNTIMED),
            "hole.mp3": (plain[:third] + bytes(third) + plain[2 * third :], 11.5, "解码出错"),
            "page.mp3": (b"<html>404</html>" * 99, 11.5, "没有可以解码的声音"),
            "empty.mp3": (b"", 11.5, "文件缺失"),
            "cut.wav": (self.raw("wave.wav")[:99999], 11.5, "文件比文件头写的短"),
            "nothing-known.mp3": (plain, None, UNTIMED),
        }
        self.paper(
            {name: raw for name, (raw, _end, _reason) in cases.items()},
            {name: end for name, (_raw, end, _reason) in cases.items() if end is not None},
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

    def test_the_count_of_the_encoder_is_enough(self):
        self.paper({"song.mp3": self.raw("counted.mp3")}, {"song.mp3": 0})
        self.run_script("--write", code=0)
        [row] = self.listed()["song.mp3"]
        self.assertEqual(row["proof"], "header")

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

    def test_a_list_by_earlier_rules_is_checked_again(self):
        """They took any time in a transcript for that of the last sentence."""
        plain = self.raw("plain.mp3")
        cut = plain[: len(plain) // 2]
        sound = {"song.mp3": plain, "cut.mp3": cut, "heard.mp3": cut + b"0"}
        self.paper(sound, {"song.mp3": 11, "cut.mp3": 0})
        rows = {
            "listening/"
            + name: [
                {
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "bytes": len(raw),
                    "seconds": 12,
                    "proof": "heard" if name == "heard.mp3" else "transcript",
                }
            ]
            for name, raw in sound.items()
        }
        earlier = json.dumps({"schema_version": 1, "recordings": rows})
        self.list.parent.mkdir()
        self.list.write_text(earlier)
        said = self.run_script(code=1)
        self.assertIn("以前的规则", said)
        self.assertIn("可以加入  listening/song.mp3", said)
        self.assertIn("待核  listening/cut.mp3：" + UNTIMED, said)
        self.assertIn("清单已有或不用加入 1，可以加入 1，待核 1", said)
        self.assertEqual(self.list.read_text(), earlier)
        self.run_script("--write", code=1)
        self.assertEqual(json.loads(self.list.read_text())["schema_version"], LIST_VERSION)
        self.assertEqual(set(self.listed()), {"song.mp3", "heard.mp3"})
        self.assertNotIn("以前的规则", self.run_script(code=1))

    def test_a_list_by_earlier_rules_without_anything_new(self):
        self.list.parent.mkdir()
        self.list.write_text(json.dumps({"schema_version": 1, "recordings": {}}))
        self.run_script(code=1)
        self.run_script("--write", code=0)
        self.assertEqual(json.loads(self.list.read_text())["schema_version"], LIST_VERSION)
        self.assertNotIn("以前的规则", self.run_script(code=0))

    def test_parts_of_the_question_bank(self):
        part = {
            "audio": {"local_path": "audio/part.mp3"},
            "content": [{"end_time": 5000}, {"end_time": 11000}, {}],
        }
        (self.static / "listening_jijing/parts/part.json").write_text(json.dumps(part))
        (self.static / "listening_jijing/audio").mkdir()
        target = self.static / "listening_jijing/audio/part.mp3"
        whole = self.raw("plain.mp3")
        target.write_bytes(whole[: len(whole) // 2])
        self.assertIn("原文说到 11.0 秒", self.run_script(code=1))
        target.write_bytes(whole)
        self.assertIn(UNTIMED, self.run_script(code=1))
        del part["content"][-1]
        (self.static / "listening_jijing/parts/part.json").write_text(json.dumps(part))
        self.run_script("--write", code=0)
        self.assertIn("listening_jijing/audio/part.mp3", self.list.read_text())

    def weekly(self, sound):
        """Weekly parts {name: (recording, end of the last sentence)}. {name: its new name}

        0 for a transcript of which only the first sentence has a time, None for one without any.
        """
        assets, papers = self.root / "state/assets", self.root / "state/content/listening"
        named = {}
        for folder in (assets, papers):
            folder.mkdir(parents=True, exist_ok=True)
        for number, (name, (raw, end)) in enumerate(sound.items()):
            named[name] = hashlib.sha256(raw).hexdigest() + ".mp3"
            (assets / named[name]).write_bytes(raw)
            first = {} if end is None else {"start_time": 400, "end_time": 3000}
            rows = [first, {"start_time": 3000, "end_time": round(end * 1000)} if end else {}]
            part = {"audio": {"local_path": script.WEEKLY + named[name]}, "content": rows}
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
            "cut-plain": (plain[: len(plain) // 2], 11.5, "原文说到 11.5 秒"),
            "cut-untimed": (plain[: len(plain) // 4], 0, UNTIMED),
            "hole": (plain[:third] + bytes(third) + plain[2 * third :], 7, "中间有 4.0 秒不能播放"),
            "page": (b"<html>404</html>" * 99, 11.5, "没有可以播放的声音"),
            "nothing-known": (plain[: len(plain) // 3], None, UNTIMED),
        }
        named = self.weekly(good | {name: case[:2] for name, case in bad.items()})
        state = ["--state", str(self.root / "state")]
        said = self.run_script(*state, code=1)
        self.assertIn(f"不用加入 {len(good)}，可以加入 0，待核 {len(bad)}", said)
        app = Flask(__name__, static_folder=str(self.static))
        folder = self.root / "state/assets"
        with app.app_context(), patch.dict(os.environ, EXAM_SPRINT_STATE_DIR=str(folder.parent)):
            for name, (_raw, end, reason) in bad.items():
                told = Transcript(end or 3, bool(end))
                with self.subTest(name):
                    self.assertRegex(said, f"待核  assets/{named[name]}：.*{reason}")
                    self.assertRaises(ValueError, recordings.seconds, folder / named[name], told)
            for name, (_raw, end) in good.items():
                told = Transcript(end or 0, bool(end))
                with self.subTest(name):
                    self.assertNotIn(named[name], said)
                    self.assertGreater(recordings.seconds(folder / named[name], told), 11.9)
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
            self.assertIn(f"待核  assets/{named['variable-plain']}：{UNTIMED}", said)
            (self.root / "state/content/listening" / name).unlink()
        (folder / named["plain"]).write_bytes(counted)
        self.assertIn("导入以后变了", self.run_script(*state, code=1))


if __name__ == "__main__":
    unittest.main()
