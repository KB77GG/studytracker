"""Exercise the release receipt path with invented questions, tags and audio only."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clip_lab import Bench, lab, sha

from models import Task, db
from services import practice_versions


class AlignedClips(unittest.TestCase):
    def setUp(self):
        # No embedded cue tags. Unequal groups, one ambiguous blank, a repeated
        # key in two rows, two choices sharing a sentence, and a broad choice.
        offsets = list(range(2, 32, 3))
        self.questions = []
        for n, i in enumerate(offsets, 1):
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
            audio="ielts9_test2_s1.mp3",
            groups=[dict(type=1, title="Complete", questions=self.questions)],
            transcript=[
                dict(start=i + 1, end=i + 2, order=i, en=f"Gauge {i} records wind.", cn=f"观测 {i}")
                for i in range(58)
            ],
        )

        lines = self.unit["transcript"]
        for number, i in enumerate(offsets, 1):
            if number != 2:
                lines[i]["en"] += f" item{number}."
        lines[offsets[2] - 1]["en"] += " item3."
        for n in [4, 5, 6]:
            self.questions[n - 1].update(answer="A", options=[dict(key="A", text="Gauge")])
        for n in [4, 5]:
            self.questions[n - 1].update(start=12, end=13)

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
            "sine=frequency=270:duration=68.8:sample_rate=44100",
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
            id="ielts9_test2",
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
        path = "/practice/desktop/listening/8/ielts9_test2/1"
        answers = {str(n): f"item{n}" for n in range(1, 11) if n != 4}
        answers.update({"2": "incorrect", "5": "A", "6": "A"})
        d.index.write_text(
            json.dumps({track.name: dict(sha256=sha(track), timeline=sha(side), duration=69)})
        )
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
            found = response["answer_clips"]
            self.assertEqual(set(found), set(map(str, range(1, 11))))
            self.assertEqual(found["4"], found["5"])
            for n in range(1, 11):
                clip = found[str(n)]
                if n in [2, 3, 6]:
                    self.assertEqual(clip["kind"], "passage")
                    self.assertNotIn("row_index", clip)
                    self.assertEqual(clip["end_row_index"] - clip["start_row_index"], 2)
                else:
                    self.assertEqual(clip["kind"], "sentence")
                    self.assertEqual(clip["row_index"], 11 if n == 5 else 3 * n - 1)
                    self.assertEqual(clip["end_row_index"], clip["row_index"])
