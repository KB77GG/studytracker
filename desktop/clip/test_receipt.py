"""Exercise real desktop request admission, immutable claims, feedback and streaming."""

import copy
import json
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clip_lab import MISSES, PAGE, RECEIPT, RECORDS, Bench, lab

from models import PracticeRound, PracticeSubmissionAttempt, Task, db
from services import desktop_listening_clips as clips
from services import practice_versions

EXPECTED = {
    "q11": dict(row_index=0, start=0, end=2, duration=18),
    "q12": dict(row_index=1, start=6, end=9, duration=18),
}


class Receipts(unittest.TestCase):
    def bench(self, **kwargs):
        tmp = tempfile.TemporaryDirectory(dir=lab.WORK)
        self.addCleanup(tmp.cleanup)
        return Bench(Path(tmp.name), **kwargs)

    def setUp(self):
        self.desk = self.bench()

    def tearDown(self):
        self.assertIsNone(sys.modules["app"])

    def private(self, r):
        self.assertTrue(r.cache_control.no_store and r.cache_control.private)
        self.assertEqual(r.headers["X-StudyTracker-Desktop"], "1")

    def test_paper_pending_post_replay_reopen(self):
        d = self.desk
        before = copy.deepcopy(d.paper)
        for r in (d.get(PAGE), d.get(RECEIPT)):
            self.private(r)
            self.assertEqual(r.status_code, 200)
            for field in (
                b"answer_clips",
                b"row_index",
                b'"audio_review"',
                b'"start":',
                b'"redact"',
                b"harbour",
                b"Monday",
            ):
                self.assertNotIn(field, r.data)
        first = d.post()
        attempt = first.json["attempt_id"]
        for r in (
            first,
            d.post(),
            d.get(RECEIPT + "?round_id=r1"),
            d.get(RECEIPT, {"X-Practice-Receipt": str(attempt)}),
        ):
            self.private(r)
            self.assertEqual(r.status_code, 200)
            data = r.json
            self.assertEqual(data["attempt_id"], attempt)
            self.assertEqual(data["material_version"], d.version)
            self.assertEqual(data["submission"], first.json["submission"])
            self.assertEqual(data["submission"]["answers"], MISSES)
            self.assertEqual(data["submission"]["results"][-1]["status"], "partial")
            self.assertEqual(data.pop("answer_clips"), EXPECTED)
            (section,) = data["review"]["sections"]
            self.assertEqual(section["audio"], d.url)
            self.assertEqual(section["transcript"][1]["en"], d.section["transcript"][1]["en"])
            for key in (
                '"answer_clips"',
                '"row_index"',
                '"start"',
                '"end"',
                '"audio_review"',
                '"audio_timeline"',
                '"practice_audio"',
                '"redact"',
                "fixture.wav",
                "outside1",
            ):
                self.assertNotIn(key, json.dumps(data))
        self.assertEqual(d.paper, before)
        self.assertNotIn(b"answer_clips", d.get(PAGE).data)
        self.assertFalse(d.get(RECEIPT + "?round_id=unrelated").json["received"])
        with d.app.app_context():
            self.assertEqual(PracticeRound.query.count(), 1)
            row = PracticeSubmissionAttempt.query.one()
            self.assertNotIn("answer_clips", row.results_json + row.answers_json)
            self.assertEqual(row.scope_number, 2)

    def test_default_off_and_revocation(self):
        d = self.desk
        saved = d.app.extensions.pop(RECORDS)
        with patch.object(clips.media, "source_identity", side_effect=AssertionError):
            off = d.post().json
            d.app.extensions[RECORDS] = saved
            d.app.testing = False
            self.assertNotIn("answer_clips", d.get(RECEIPT).json)
        d.app.testing = True
        on = d.get(RECEIPT).json
        self.assertEqual(on.pop("answer_clips"), EXPECTED)
        self.assertNotIn("answer_clips", off)
        self.assertEqual(on["review"], off["review"])
        d.app.extensions[RECORDS] = ()
        self.assertNotIn("answer_clips", d.get(RECEIPT).json)

    def test_original_basis_covers_correct_and_incorrect(self):
        d = self.bench(original=True)
        data = d.post(answers={**MISSES, "q11": "Monday"}).json
        self.assertEqual(data["answer_clips"], EXPECTED)
        self.assertEqual(data["submission"]["correct_count"], 2)

    def test_blank_receives_evidence_without_changing_original_or_leaking_links(self):
        d = self.desk
        for data in (d.post(answers={"q12": " "}).json, d.get(RECEIPT).json):
            self.assertEqual(data["answer_clips"], EXPECTED)
            self.assertEqual(data["submission"]["answers"], {"q12": " "})
            self.assertEqual(data["submission"]["correct_count"], 0)
        with d.app.app_context():
            for key in ("sections", "questions"):
                paper = {"sections": [{"groups": [{"questions": [{}]}]}]}
                section = paper["sections"][0]
                target = section if key == "sections" else section["groups"][0]["questions"][0]
                target["answer_clips"] = EXPECTED
                clips.desk.project(paper, db.session.get(Task, 8), 2, d.version)
                self.assertNotIn("answer_clips", json.dumps(paper))

    def test_approval_shared_but_receipts_are_personal(self):
        d = self.desk
        first = d.post().json
        with d.app.app_context():
            task = db.session.get(Task, 8)
            db.session.add(
                Task(
                    id=9,
                    practice_student_id=2,
                    student_name="fixture2",
                    homework_role="teacher",
                    date=task.date,
                    listening_exercise_id=task.listening_exercise_id,
                    listening_resource_type=task.listening_resource_type,
                    grading_mode=task.grading_mode,
                    question_ids=task.question_ids,
                )
            )
            db.session.commit()
        other = d.login(2)
        owner = d.get("/api/practice/identity", client=other).json["owner_key"]
        path = PAGE.replace("/8/", "/9/")
        second = other.post(
            path + "/submit",
            base_url=lab.BASE,
            headers=lab.CLIENT,
            json=dict(
                task_id=9,
                owner_key=owner,
                section_number=2,
                round_id="r1",
                material_version=d.version,
                answers={**MISSES, "q12": "dock"},
                duration_seconds=21,
                redo=False,
            ),
        ).json
        self.assertNotEqual(first["attempt_id"], second["attempt_id"])
        self.assertEqual(first["answer_clips"], second["answer_clips"])
        self.assertNotEqual(first["submission"]["answers"], second["submission"]["answers"])
        self.assertEqual(d.get(path + "/submission").status_code, 403)
        self.assertEqual(d.get(RECEIPT, client=other).status_code, 403)
        self.assertEqual(d.get(RECEIPT).json["submission"]["answers"], MISSES)

    def test_browser_cannot_inject_or_override(self):
        d = self.desk
        for kwargs in [
            dict(answer_clips=EXPECTED),
            dict(answers={"12": "pier"}),
            dict(section_number=True),
            dict(owner_key="wrong"),
            dict(redo=True),
        ]:
            self.assertEqual(d.post(**kwargs).status_code, 400)
        self.assertEqual(d.post(material_version="f" * 64).status_code, 409)
        self.assertFalse(d.get(RECEIPT).json["received"])
        d.post()
        self.assertEqual(d.get(RECEIPT + "?answer_clips=1").status_code, 400)
        self.assertEqual(d.post(round_id="other").status_code, 409)
        self.assertEqual(d.post(answers={}).status_code, 409)

    def test_no_authority_no_fallback(self):
        d = self.desk
        d.post()
        for url in (PAGE, RECEIPT, d.url):
            for r in (
                d.get(url, client=d.login(2)),
                d.get(url, marker=False),
                d.get(url.replace("/2", "/3", 1)),
            ):
                self.assertIn(r.status_code, (403, 404))
                self.assertNotIn(b"answer_clips", r.data)
                self.assertNotIn(b"harbour", r.data)
            owner_denied = d.get(url, {"X-Practice-Owner": "wrong"})
            if url == PAGE:
                self.assertEqual(
                    (owner_denied.status_code, owner_denied.location), (302, "/practice/desktop/")
                )
            else:
                self.assertEqual(owner_denied.status_code, 403)
        self.assertEqual(d.get(RECEIPT, {"X-Practice-Receipt": "99"}).status_code, 409)
        with patch("api.practice_desktop.running", return_value=11):
            for r in (d.get(PAGE), d.get(RECEIPT), d.post(), d.get(d.url)):
                self.assertEqual((r.status_code, r.json["error"]), (409, "exam_active"))
                self.assertNotIn("review", r.json)
        with d.app.app_context():
            PracticeSubmissionAttempt.query.one().submitted_at -= timedelta(days=6)
            db.session.commit()
        for url in (PAGE, RECEIPT, d.url):
            self.assertEqual(d.get(url).status_code, 403)

    def test_cancelled_and_reassigned(self):
        d = self.desk
        d.post()
        with d.app.app_context():
            task = db.session.get(Task, 8)
            task.cancelled_at = task.submitted_at
            db.session.commit()
        self.assertEqual(d.get(RECEIPT).status_code, 403)
        d = self.bench()
        d.post()
        with d.app.app_context():
            task = db.session.get(Task, 8)
            task.practice_student_id = 2
            db.session.commit()
        for client in (d.client, d.login(2)):
            self.assertEqual(d.get(RECEIPT, client=client).status_code, 403)

    def test_legacy_unversioned_only_receipt(self):
        d = self.desk
        d.post()
        with d.app.app_context():
            PracticeRound.query.one().material_version = None
            db.session.commit()
        data = d.get(RECEIPT).json
        self.assertEqual(data["submission"]["answers"], MISSES)
        self.assertIsNone(data["review"])
        self.assertNotIn("answer_clips", data)
        self.assertEqual(d.get(d.url).status_code, 403)

    def test_same_name_replacement_and_axis_change(self):
        d = self.desk
        d.post()
        for path, other in (
            (d.side, d.side.read_bytes() + b" "),
            (d.source, lab.FIXTURE["tone"](510)),
        ):
            old = path.read_bytes()
            path.write_bytes(other)
            self.material_unavailable()
            path.write_bytes(old)
            self.assertEqual(d.get(RECEIPT).json["answer_clips"], EXPECTED)

    def test_same_size_timestamp_replacement(self):
        d = self.desk
        d.post()
        stat = d.source.stat()
        d.source.write_bytes(lab.FIXTURE["tone"](540))
        os.utime(d.source, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        self.assertEqual(d.source.stat().st_size, stat.st_size)
        with d.app.app_context():
            payload = practice_versions.prepared(d.paper, "listening")
            self.assertEqual(practice_versions.version(payload, "listening", 2), d.version)
        self.material_unavailable()

    def material_unavailable(self):
        d = self.desk
        data = d.get(RECEIPT).json
        self.assertEqual(data["submission"]["answers"], MISSES)
        self.assertIsNone(data["review"])
        self.assertEqual(data["review_unavailable"], "material_changed")
        self.assertNotIn("answer_clips", data)
        self.assertEqual(d.get(d.url).status_code, 403)

    def test_manual_only_for_insufficient_approval(self):
        d = self.desk
        d.post()
        _, link = d.records
        variants = [
            dict(section=True),
            dict(section=1),
            dict(test="ielts18_test1"),
            dict(version="0" * 64),
            dict(audio="other.wav"),
            dict(media_digest="0" * 64),
            dict(fingerprint="0" * 64),
            dict(basis="source_original"),
            dict(qid="12"),
            dict(qid="q13", row=2, frozen_row=2, start=11, end=14),
            dict(row=True),
            dict(row=-1),
            dict(row=2),
            dict(frozen_row=True),
            dict(frozen_row=0),
            dict(start="6"),
            dict(start=-1),
            dict(start=9),
            dict(start=6.01),
            dict(end=float("nan")),
            dict(duration=8),
            dict(duration=float("inf")),
        ]
        for records in [(replace(link, **v),) for v in variants] + [
            (link, link),
            (None,),
            ({"qid": "q12"},),
        ]:
            with self.subTest(records=records):
                d.app.extensions[RECORDS] = records
                data = d.get(RECEIPT).json
                self.assertNotIn("answer_clips", data)
                self.assertTrue(data["review"])
        d.app.extensions[RECORDS] = (d.records[0], link, link)
        self.assertEqual(d.get(RECEIPT).json["answer_clips"], {"q11": EXPECTED["q11"]})

    def test_axis_evidence_and_unit_fail_closed(self):
        d = self.desk
        data = d.post().json
        with d.app.app_context():
            prepared = practice_versions.prepared(d.paper, "listening")
        section = prepared["sections"][1]
        projected = data["review"]["sections"][0]
        result = data["submission"]
        link = d.records[1]
        self.assertTrue(clips._match(link, d.section, section, result, projected))
        for obj, field, values in [
            (section["audio_timeline"], "version", [True, 0, 2]),
            (section["audio_timeline"], "expected_duration", [19]),
            (section["transcript"][0], "en", ["VOICE: Board the free shuttle at the harbour!"]),
            (section["transcript"][0], "end", [7, False, 0]),
            (section["groups"][0]["questions"][1]["audio_review"], "evidence", [[], [{}]]),
            (d.section["groups"][0]["questions"][1], "start", [51]),
            (d.section["groups"][0]["questions"][0], "end", [57]),
            (result["results"][1], "section", [True, 2]),
            (result["results"][1], "numbers", [[11], ["12"]]),
            (result["results"][1], "ids", [["12"], ["q12", "q11"]]),
            (result["results"][1], "answer_key", ["12"]),
            (result["results"][1], "status", ["partial", "correct"]),
            (projected["transcript"][1], "en", ["changed"]),
        ]:
            for value in values:
                with self.subTest(field=field, value=value), patch.dict(obj, {field: value}):
                    self.assertFalse(clips._match(link, d.section, section, result, projected))


if __name__ == "__main__":
    unittest.main()
