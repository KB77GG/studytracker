"""Exercise the release receipt path with invented questions, tags and audio only."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clip_lab import Bench, lab, sha

from models import Task, db
from services import desktop_listening_clips as clips
from services import practice_versions


class OriginalCues(unittest.TestCase):
    def setUp(self):
        # Deliberately put each answer INSIDE a three-line window. The marker
        # positions have fractions below the quiz's centisecond precision.
        self.samples = [(i + 1) * 44100 + 123 for i in range(59)]
        self.tags = 'xmpDM:frameRate="f44100" ' + " ".join(
            f'xmpDM:startTime="{s}"' for s in self.samples
        )
        self.questions = []
        for n, i in enumerate(clips._ROWS, 1):
            self.questions.append(
                dict(
                    number=n,
                    id=n,
                    title=f"Observation {i}",
                    answer=f"item{n}",
                    options=[],
                    start=i,
                    end=i + 3,
                    answer_sentences=dict(
                        start_time=i * 1000, end_time=(i + 3) * 1000, lyc_index=[i - 1, i + 2]
                    ),
                )
            )
        self.unit = dict(
            section=1,
            title="Field notes",
            audio="ielts18_test1_s1.mp3",
            groups=[dict(type=1, title="Complete", questions=self.questions)],
            transcript=[
                dict(start=i + 1, end=i + 2, order=i, en=f"Gauge {i} records wind.", cn=f"观测 {i}")
                for i in range(58)
            ],
        )

    def test_other_recording_bad_markers_and_wrong_question(self):
        tags = self.tags.encode()
        self.assertFalse(clips._original_links(self.unit, "0" * 64, tags))
        for bad in (tags[:-1], tags.replace(b"44100", b"48000"), tags + tags):
            self.assertFalse(clips._original_links(self.unit, clips._MEDIA, bad))
        self.questions[0]["id"] = 99
        self.questions[1]["start"] += 0.01
        self.questions[2]["answer_sentences"]["end_time"] += 1
        self.questions[3]["answer_sentences"]["lyc_index"] = [0, 1]
        links = clips._original_links(self.unit, clips._MEDIA, tags)
        self.assertEqual([r.qid for r in links], [str(n) for n in range(5, 11)])

    def test_release_submission_and_reopen(self):
        tmp = tempfile.TemporaryDirectory(dir=lab.WORK)
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        d = Bench(folder, approved=False)
        with d.app.app_context():
            self.addCleanup(db.engine.dispose)
        d.app.testing = False
        track = d.audio / self.unit["audio"]
        lab.ffmpeg(
            folder,
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=270:duration=325.85:sample_rate=44100",
            "-metadata",
            "comment=" + self.tags,
            "-b:a",
            "64k",
            "-write_xing",
            "0",
            str(track),
        )
        segments = [
            dict(
                text=r["en"],
                translation=r["cn"],
                source_start_time=r["start"] * 1000,
                source_end_time=r["end"] * 1000,
                start=r["start"] + 0.1,
                end=r["end"] - 0.11,
            )
            for r in self.unit["transcript"]
        ]
        side = track.with_suffix(".json")
        side.write_text(
            json.dumps(dict(id=track.stem, audio=track.name, parts=[dict(segments=segments)]))
        )
        paper = dict(
            id="ielts18_test1",
            source="idictation_xyy",
            title="Weather",
            answer_rules="fixture",
            sections=[self.unit],
        )
        d.app.extensions["practice_loaders"]["listening"] = lambda key: (paper, None, key)
        with d.app.app_context():
            task = db.session.get(Task, 8)
            task.listening_exercise_id = paper["id"]
            task.question_ids = json.dumps(dict(listening_section_number=1))
            db.session.commit()
            version = practice_versions.desktop_listening_section(paper, 1)[1]
        path = "/practice/desktop/listening/8/ielts18_test1/1"
        answers = {str(n): f"item{n}" for n in range(1, 11) if n != 4}
        answers["2"] = "incorrect"
        with patch.multiple(clips, _VERSION=version, _MEDIA=sha(track), _SIDECAR=sha(side)):
            initial = d.get(path)
            self.assertEqual(initial.status_code, 200)
            self.assertNotIn(b"answer_clips", initial.data)
            self.assertNotIn(b"item10", initial.data)
            saved = d.client.post(
                path + "/submit",
                base_url=lab.BASE,
                headers=lab.CLIENT,
                json=dict(
                    task_id=8,
                    owner_key=d.owner,
                    section_number=1,
                    round_id="r1",
                    material_version=version,
                    answers=answers,
                    duration_seconds=20,
                    redo=False,
                ),
            ).json
            for response in (saved, d.get(path + "/submission").json):
                self.assertEqual(response["submission"]["correct_count"], 8)
                self.assertEqual(response["submission"]["answers"], answers)
                for n, i in enumerate(clips._ROWS, 1):
                    link = response["answer_clips"][str(n)]
                    self.assertEqual(link["row_index"], i)
                    self.assertEqual(link["start"], self.samples[i] / 44100)
                    self.assertEqual(link["end"], self.samples[i + 1] / 44100)
            for pin in ("_MEDIA", "_SIDECAR", "_VERSION"):
                with patch.object(clips, pin, "0" * 64):
                    review = d.get(path + "/submission").json
                    self.assertNotIn("answer_clips", review)
                    self.assertEqual(review["review"], saved["review"])
                    self.assertEqual(review["submission"], saved["submission"])
