"""Weekly parts whose recordings were cut, before or after their import.

The import, the composed paper, the replacement and the start in the desktop app are the real ones.
"""

import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch

from models import MockExam, MockExamSession, db
from services import mock_exam_recordings as recordings
from services.mock_exam_library import load as library
from tests import sprint_paper_fixture as weekly
from tests import test_mock_exam_replacement as browser
from tests import test_practice_desktop_exam_app as desktop

LONG = 60  # seconds
WHOLE = weekly.song(LONG)
COUNTED = weekly.song(LONG, count=True, variable=True)  # half of it takes a third of the bytes


def half(raw):
    return raw[: len(raw) // 2]


NOTHING = "没有最后一句的时间，文件头也没有帧数"
# {name: (the recording at its import, the ends of its sentences, what a teacher reads)}
DOUBTFUL = {
    "cut, and the encoder had counted": (
        half(COUNTED),
        None,
        "只有 37.5 秒，文件头记录的是 59.9 秒",
    ),
    "cut, and the transcript goes on": (half(WHOLE), 58, "只有 30.0 秒，原文说到 58.0 秒"),
    "cut before the last words": (weekly.song(56.8), 58, "只有 56.8 秒，原文说到 58.0 秒"),
    "nothing tells": (half(WHOLE), None, NOTHING),
    "cut, and only the first sentence has a time": (half(WHOLE), [10, None], NOTHING),
    "cut, and the last sentence has no length": (half(WHOLE), [10, (25, 25)], NOTHING),
    "cut before it was encoded": (
        weekly.song(LONG / 2, count=True),
        [58, None],
        "只有 30.0 秒，原文说到 58.0 秒",
    ),
    "a hole": (
        WHOLE[: len(WHOLE) // 3] + bytes(len(WHOLE) // 3) + WHOLE[len(WHOLE) // 3 * 2 :],
        30,
        "中间有 20.0 秒不能播放",
    ),
}
GOOD = {
    "variable bit rate, counted": (COUNTED, None),
    "variable bit rate, with a transcript": (weekly.song(LONG, variable=True), 58),
    "both": (COUNTED, 58),
    "the last sentence ends a little after the sound": (WHOLE, LONG + 0.9),
    "counted, and only the first sentence has a time": (COUNTED, [10, None]),
    "only the first sentence has no time": (WHOLE, [None, (10, 58)]),
    "the sentence before ends later": (WHOLE, [(10, 58), (56, 57)]),
}


class ImportedCase:
    """Three parts are whole. What is said of the third one decides."""

    def paper(self, raw, end):
        return weekly.install(self.folder, (WHOLE, 58), (COUNTED, 58), (raw, end), (WHOLE, 59))

    def asset(self, raw):
        return self.state / "assets" / (hashlib.sha256(raw).hexdigest() + ".mp3")

    def heard(self, raw):
        """Somebody listened to it until the end, and put it on the list."""
        path = self.folder / recordings.LIST
        content = json.loads(path.read_text())
        row = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "seconds": 30}
        content["recordings"]["assets/" + self.asset(raw).name] = [row]
        path.write_text(json.dumps(content))


class ReplacementTest(ImportedCase, browser.ReplacementTest):
    def setUp(self):
        super().setUp()
        self.folder, self.state = self.s.root, self.s.root / "state"
        self.begin("listening")

    def choose(self, raw, end):
        with self.s.app.app_context():
            name = self.paper(raw, end)
            db.session.get(MockExam, self.template).listening_test_id = name
            db.session.commit()

    def refuses(self, reason):
        clock = self.clock()
        error = self.refused("paper")
        self.assertIn("听力第 3 部分的录音" + reason, error)
        self.assertIn("原场继续，没有任何改动", error)
        self.assertEqual((self.old()["status"], self.clock()), ("in_progress", clock))
        self.assertEqual(self.draft("listening", {"1": "FALSE"}), 200)

    def test_the_old_sitting_stays_when_nothing_shows_that_it_is_whole(self):
        for name, (raw, end, reason) in DOUBTFUL.items():
            with self.subTest(name):
                self.choose(raw, end)
                self.refuses("待核，" + reason)

    def test_it_was_whole_when_it_was_imported(self):
        self.choose(COUNTED, 58)
        for name, raw in {"cut": half(COUNTED), "another one": weekly.song(LONG + 1)}.items():
            with self.subTest(name):
                self.asset(COUNTED).write_bytes(raw)
                error = self.refused("paper")
                self.assertRegex(error, "听力第 [23] 部分的录音和核验过的原件不一致")
        self.asset(COUNTED).write_bytes(COUNTED)
        self.replace()

    def test_what_somebody_has_heard(self):
        raw, end, reason = DOUBTFUL["nothing tells"]
        self.choose(raw, end)
        self.refuses("待核，" + reason)
        self.heard(raw)
        self.replace()

    def test_the_panel_tells_before_the_choice(self):
        shown = {}
        untimed = "cut, and only the first sentence has a time"
        for name, (raw, end) in {
            "nothing tells": DOUBTFUL["nothing tells"][:2],
            "one sentence tells": (weekly.song(LONG / 3), DOUBTFUL[untimed][1]),
            **{name: GOOD[name] for name in ("variable bit rate, counted", "both")},
        }.items():
            with self.s.app.app_context():
                shown[self.paper(raw, end)] = name
        catalog = {
            "listening": lambda: [{"id": key, "label": name} for key, name in shown.items()],
            "reading": list,
            "writing": list,
        }
        self.s.app.extensions["mock_exam_catalog"] = catalog
        page = self.panel()
        self.assertIn("nothing tells · 录音待核<", page)
        self.assertIn("one sentence tells · 录音待核<", page)
        self.assertIn("variable bit rate, counted<", page)
        self.assertIn("both<", page)
        self.heard(DOUBTFUL["nothing tells"][0])
        page = self.panel()
        self.assertIn("nothing tells<", page)
        self.assertIn("one sentence tells · 录音待核<", page)


class WholeTest(ImportedCase, browser.ReplacementTest):
    def setUp(self):
        super().setUp()
        self.folder, self.state = self.s.root, self.s.root / "state"

    def test_a_whole_one_is_taken(self):
        for name, (raw, end) in GOOD.items():
            with self.subTest(name), self.s.app.app_context():
                exam = db.session.get(MockExam, self.template)
                exam.listening_test_id = self.paper(raw, end)
                self.assertIsNone(recordings.obstacle(exam, library))
                db.session.commit()
        self.begin("listening")
        self.replace()


class DesktopTest(ImportedCase, desktop.Exam):
    def setUp(self):
        super().setUp()
        self.folder = Path(self.app.static_folder).parent
        self.state = self.folder / "weekly-state"
        self.enterContext(patch.dict(os.environ, EXAM_SPRINT_STATE_DIR=str(self.state)))

    def choose(self, raw, end):
        with self.app.app_context():
            db.session.get(MockExam, self.exam).listening_test_id = self.paper(raw, end)
            db.session.commit()

    def clock(self):
        with self.app.app_context():
            row = db.session.get(MockExamSession, self.sid)
            return row.listening_started_at, row.listening_deadline_at

    def test_no_clock_starts_when_nothing_shows_that_it_is_whole(self):
        for name, (raw, end, _reason) in DOUBTFUL.items():
            with self.subTest(name):
                self.choose(raw, end)
                self.assertEqual(self.prepare(status=409)["error"], "material_unavailable")
                self.assertEqual(self.clock(), (None, None))

    def test_cut_between_preparation_and_start(self):
        self.choose(COUNTED, 58)
        proof = self.prepare()["proof"]
        self.asset(COUNTED).write_bytes(half(COUNTED))
        self.post("start", 409, proof=proof)
        self.assertEqual(self.clock(), (None, None))

    def test_a_whole_one_starts_with_its_length(self):
        self.choose(COUNTED, None)
        found = self.start()
        self.assertEqual([round(length) for length in found["durations"]], [LONG] * 4)

    def test_what_runs_goes_on(self):
        """The recording was heard and on the list. The list changes during the exam."""
        raw, end, _reason = DOUBTFUL["nothing tells"]
        listed = self.folder / recordings.LIST
        before = listed.read_text()
        self.addCleanup(listed.write_text, before)
        self.choose(raw, end)
        self.heard(raw)
        self.start()
        listed.write_text(before)
        self.assertEqual(round(self.post("resume")["durations"][2]), LONG // 2)


for case in (ReplacementTest, WholeTest, DesktopTest):
    for name in dir(case):  # these run in their own modules
        if name.startswith("test") and name not in vars(case):
            setattr(case, name, None)
del case
