"""Run only in the isolated export prepared by run.sh. Assertions describe expected behavior."""

import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from models import MockExam, db
from scripts import check_listening_recordings as checker
from services import mock_exam_recordings as recordings
from services.exam_sprint_papers import compose_sprint_paper, save_sprint_paper
from services.exam_sprint_store import save_converted_documents
from services.ninefen_assets import cache_unit_media
from tests import test_mock_exam_replacement as replacement
from tests import test_ninefen_content as source
from tests import test_practice_desktop_exam_app as desktop


def install_cut_sprint(state, exam_id):
    # The file is already incomplete when imported. Its cached name matches these bytes.
    raw = Path("synthetic.mp3").read_bytes()
    cut = raw[:len(raw) // 2]
    groups, selections = [], []
    for number in range(1, 5):
        data, answers = source.paper("listening", multiple=True)
        data["data"]["id"] = str(90000 + number)
        part = data["data"]["parts"][0]
        part.update(partNum=f"Part {number}", total=10)
        kind = "fill-in-the-blank"
        extra = [source.question(i, kind, "103") for i in range(3, 11)]
        answers.update({q["id"]: "a" for q in extra})
        part["groups"].append(dict(id="103", partId=part["id"], type=kind,
                                   questions=extra, description="Write ONE WORD ONLY."))
        manifest, _ = cache_unit_media(data, state/"assets", state/"media",
                                      fetcher=lambda *a, **kw: (cut, "audio/mpeg"))
        if number == 1:
            song = state/"assets"/Path(manifest["media_map"][source.AUDIO]).name
            try:
                checker.check(song, None)
            except checker.Doubt as exc:
                print("Offline check rejects:", exc)
            else:
                raise AssertionError("Synthetic half recording did not trigger the offline check")
        converted = source.convert(data, answers, media_map=manifest["media_map"])
        rec = save_converted_documents(state, converted)[0]
        rec.update(subject="listening", assets=[
            {k: a[k] for k in ("filename", "sha256", "byte_count")} for a in manifest["assets"]
        ])
        selection = rec["target_id"]
        item = dict(mapping=rec, selection_id=selection, source_id=rec["source_id"], title="Item")
        groups.append(dict(part=number, items=[item]))
        selections.append(selection)
    paper = compose_sprint_paper(state, "listening", selections, catalog={"groups": groups})
    assert paper["question_count"] == 40
    db.session.get(MockExam, exam_id).listening_test_id = save_sprint_paper(state, paper)
    db.session.commit()


class Teacher(replacement.RecordingTest):
    def test_audio(self):
        self.begin("listening")
        (self.s.root / recordings.LIST).unlink()
        with self.s.app.app_context():
            install_cut_sprint(self.s.root / "state", self.template)
        before = self.everything()
        res = self.teacher.post(self.base + "/replace", json=self.order())
        print("Teacher replacement HTTP", res.status_code, "created", bool(res.json.get("replacement")))
        self.assertEqual(res.status_code, 409)
        self.assertEqual(self.everything(), before)


class Desktop(desktop.Exam):
    def test_audio(self):
        root = Path(self.app.static_folder).parent
        (root / recordings.LIST).unlink()
        with patch.dict(os.environ, EXAM_SPRINT_STATE_DIR=str(root)):
            with self.app.app_context():
                install_cut_sprint(root, self.exam)
            def call(action, **values):
                return self.client.post(f"{self.path}/listening/{action}", base_url=desktop.LAB,
                                        headers=self.headers, json={"page": "b"*32, **values})
            result = call("prepare", pledge=True, sound=True)
            if result.status_code == 200:
                result = call("start", proof=result.json["proof"])
            print("Desktop HTTP", result.status_code, "durations", result.json.get("durations"))
            self.assertEqual(result.status_code, 409)

    def check_wait(self, action):
        self.reading()
        self.post("save", answers={"q1": "wrong"})
        self.nearly_over(1)
        with closing(sqlite3.connect(self.engine.url.database, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            before = time.monotonic()
            try:
                reply = self.post(action, status=503, answers={"q1": "April"})
            finally:
                other.execute("ROLLBACK")
        elapsed = round(time.monotonic() - before, 2)
        expired = self.post("expire")
        score = self.reading_score()
        print(action, "HTTP 503", reply.get("error"), elapsed, "s, auto", expired["auto"], "score", score)
        self.assertEqual(score, 1, "The correct answer arrived before the deadline")

    def test_save(self):
        self.check_wait("save")

    def test_submit(self):
        self.check_wait("submit")
