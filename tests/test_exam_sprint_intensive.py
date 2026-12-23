"""Sentence-level intensive listening: timelines, version binding and storage."""

import copy
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path

from services.exam_sprint import content_digest
from services.exam_sprint_intensive import (
    IntensiveError,
    bound_document,
    build_document,
    canonical_bytes,
    legacy_sentences,
    load_document,
    manifest_entry,
    mp3_duration,
    mp3_measure,
    official_sentences,
    save_document,
    validate_document,
)
from tests.intensive_fixtures import (
    FRAME,
    SENTENCES,
    IntensiveState,
    listening_exam,
    mp3_seconds,
    synthetic_mp3,
)

PART_ID = "2102711231451271169"


def audio_record(raw, path="/practice/sprint/assets/x.mp3"):
    return {
        "path": path,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "byte_count": len(raw),
        "duration_seconds": mp3_duration(raw),
    }


class Mp3DurationTests(unittest.TestCase):
    def test_frame_walk_counts_audio_frames_and_skips_xing_and_id3(self):
        raw = synthetic_mp3(10)
        self.assertAlmostEqual(mp3_duration(raw), mp3_seconds(raw), places=2)
        xing = bytearray(FRAME)
        xing[36:40] = b"Xing"
        self.assertAlmostEqual(mp3_duration(bytes(xing) + raw[20:]), mp3_seconds(raw), places=2)

    def test_what_is_missing_between_the_frames(self):
        """Before the first and after the last one there may be anything: tags, a cover, padding."""
        second = FRAME * 38  # nearly
        whole, empty = second * 10, bytes(len(second))
        for name, raw, lost in (
            ("whole", whole, 0),
            (
                "padding and a tag",
                b"ID3\x03" + bytes(6) + empty * 3 + whole + b"TAG" + bytes(125),
                0,
            ),
            ("something at the end", whole + empty * 3, 0),
            ("one hole", second * 4 + empty * 3 + second * 3, 3),
            ("two holes", second * 3 + empty * 2 + second + empty + second * 3, 3),
        ):
            with self.subTest(name):
                duration, missing = mp3_measure(raw)
                self.assertAlmostEqual(missing, lost, delta=0.05)
                self.assertAlmostEqual(duration, 10 - missing if lost else 10, delta=0.1)

    def test_garbage_and_too_short_audio_are_rejected(self):
        for raw in (b"", b"not audio" * 100, FRAME * 3, "text"):
            with self.subTest(raw=type(raw)), self.assertRaises(IntensiveError) as caught:
                mp3_duration(raw)
            self.assertEqual(caught.exception.code, "audio_invalid")


class OfficialTimelineTests(unittest.TestCase):
    def test_sentences_are_ordered_seconds_with_whitespace_insensitive_text_check(self):
        exam, _answers = listening_exam(
            [("Come back [laughs] .", 0.5, 2.0), ("Next one.", 2.1, 3.0)]
        )
        segments = json.loads(exam["data"]["parts"][0]["articleJson"])["segments"]
        segments[0]["text"] = "Come back [laughs]. Next one."
        exam["data"]["parts"][0]["articleJson"] = json.dumps({"segments": segments})
        rows = official_sentences(exam, PART_ID)
        self.assertEqual([(r["start"], r["end"]) for r in rows], [(0.5, 2.0), (2.1, 3.0)])
        self.assertTrue(all(r["cn"] is None for r in rows))

    def mutate(self, change):
        exam, _answers = listening_exam()
        article = json.loads(exam["data"]["parts"][0]["articleJson"])
        change(article["segments"][0])
        exam["data"]["parts"][0]["articleJson"] = json.dumps(article)
        return exam

    def test_reversed_out_of_segment_misordered_or_non_finite_windows_fail(self):
        cases = {
            "reversed": lambda s: s["sentences"][1].update(start_time=3.8, end_time=1.9),
            "out_of_segment": lambda s: s["sentences"][2].update(end_time=9.0),
            "misordered_index": lambda s: s["sentences"][1].update(sentence_index=5),
            "backwards": lambda s: s["sentences"][2].update(start_time=0.5, end_time=1.0),
            "boolean_time": lambda s: s["sentences"][0].update(start_time=True),
        }
        for name, change in cases.items():
            with self.subTest(name), self.assertRaises(IntensiveError) as caught:
                official_sentences(self.mutate(change), PART_ID)
            self.assertEqual(caught.exception.code, "official_timeline_invalid")
        with self.assertRaises(IntensiveError) as caught:
            official_sentences(
                self.mutate(lambda s: s["sentences"][0].update(start_time=math.inf)), PART_ID
            )
        self.assertEqual(caught.exception.code, "official_timeline_invalid")

    def test_missing_sentences_and_text_drift_have_distinct_codes(self):
        with self.assertRaises(IntensiveError) as caught:
            official_sentences(self.mutate(lambda s: s.pop("sentences")), PART_ID)
        self.assertEqual(caught.exception.code, "official_timeline_missing")
        with self.assertRaises(IntensiveError) as caught:
            official_sentences(self.mutate(lambda s: s.update(text="Different words.")), PART_ID)
        self.assertEqual(caught.exception.code, "transcript_mismatch")
        with self.assertRaises(IntensiveError) as caught:
            official_sentences(listening_exam()[0], "999")
        self.assertEqual(caught.exception.code, "source_part_missing")

    def test_stretched_first_word_is_trimmed_from_word_timing_and_recorded(self):
        exam, _answers = listening_exam(
            [("Now listen carefully.", 20.0, 46.0), ("Next.", 46.2, 47.0)]
        )
        article = json.loads(exam["data"]["parts"][0]["articleJson"])
        words = article["segments"][0]["words"]
        words[0].update(start_time=20.0, end_time=44.5)
        exam["data"]["parts"][0]["articleJson"] = json.dumps(article)
        adjustments = []
        rows = official_sentences(exam, PART_ID, adjustments)
        self.assertEqual(rows[0]["start"], 43.3)
        self.assertEqual(rows[0]["end"], 46.0)
        self.assertEqual(
            adjustments,
            [{"index": 0, "field": "start", "from": 20.0, "to": 43.3, "reason": "stretched_word"}],
        )


class LegacyTimelineTests(unittest.TestCase):
    def test_millisecond_rows_convert_exactly_including_0_500_1000_1500(self):
        part = {
            "content": [
                {"en_text": "A.", "start_time": 0, "end_time": 500},
                {"en_text": "B.", "start_time": 500, "end_time": 1000},
                {"en_text": "C.", "start_time": 1000, "end_time": 1500},
                {"en_text": "D.", "cn_text": "丁", "start_time": 1500, "end_time": 2500},
            ]
        }
        rows = legacy_sentences(part)
        self.assertEqual(
            [(r["start"], r["end"]) for r in rows], [(0, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.5)]
        )
        self.assertEqual([r["cn"] for r in rows], [None, None, None, "丁"])

    def test_reversed_float_or_missing_text_rows_fail(self):
        for row in (
            {"en_text": "A.", "start_time": 900, "end_time": 100},
            {"en_text": "A.", "start_time": 0.5, "end_time": 1.0},
            {"en_text": "", "start_time": 0, "end_time": 100},
        ):
            with self.subTest(row=row), self.assertRaises(IntensiveError) as caught:
                legacy_sentences({"content": [row]})
            self.assertEqual(caught.exception.code, "legacy_timeline_invalid")

    def test_row_ending_after_next_start_is_clipped_and_recorded(self):
        adjustments = []
        rows = legacy_sentences(
            {
                "content": [
                    {"en_text": "One.", "start_time": 0, "end_time": 9000},
                    {"en_text": "Two.", "start_time": 2000, "end_time": 3000},
                ]
            },
            adjustments,
        )
        self.assertEqual(rows[0]["end"], 2.0)
        self.assertEqual(adjustments[0]["reason"], "overruns_next_start")


class BuildDocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fx = IntensiveState(Path(self.tmp.name))
        self.addCleanup(self.fx.close)
        self.part = json.loads(
            (
                self.fx.state / "content" / "listening" / f"{self.fx.ninefen['target_id']}.json"
            ).read_text()
        )

    def test_native_document_binds_question_audio_and_transcript_versions(self):
        doc = build_document(
            self.fx.ninefen, self.part, audio_record(self.fx.audio), exam=self.fx.exam
        )
        self.assertEqual(doc["timing"], {"source": "official_sentences", "unit": "seconds"})
        self.assertEqual(doc["target"]["target_sha256"], self.fx.ninefen["target_sha256"])
        self.assertEqual(doc["audio"]["sha256"], self.fx.audio_sha)
        self.assertEqual([s["text"] for s in doc["sentences"]], [t for t, _a, _b in SENTENCES])
        validate_document(doc)
        self.assertEqual(canonical_bytes(doc), canonical_bytes(copy.deepcopy(doc)))

    def test_native_requires_the_exact_source_version(self):
        changed = copy.deepcopy(self.fx.exam)
        changed["data"]["title"] = "Updated V3"
        for exam, code in ((None, "source_exam_missing"), (changed, "source_version_mismatch")):
            with self.subTest(code), self.assertRaises(IntensiveError) as caught:
                build_document(self.fx.ninefen, self.part, audio_record(self.fx.audio), exam=exam)
            self.assertEqual(caught.exception.code, code)

    def test_timeline_past_the_audio_end_is_rejected(self):
        short = synthetic_mp3(3.0)
        with self.assertRaises(IntensiveError) as caught:
            build_document(self.fx.ninefen, self.part, audio_record(short), exam=self.fx.exam)
        self.assertEqual(caught.exception.code, "timeline_exceeds_audio")

    def test_legacy_keeps_its_own_track_unless_official_audio_bytes_are_identical(self):
        part = json.loads((self.fx.legacy_root / "parts" / "legacy_demo_p1.json").read_text())
        audio = audio_record(self.fx.legacy_audio, "audio/legacy_demo_p1.mp3")
        legacy = {
            **self.fx.legacy,
            "source_content_sha256": self.fx.digest,
            "source_part_id": PART_ID,
        }
        # Same source version, different track bytes: official times are not used.
        doc = build_document(legacy, part, audio, exam=self.fx.exam, official_audio="f" * 64)
        self.assertEqual(doc["timing"]["source"], "legacy_part_content")
        self.assertEqual(doc["sentences"][1]["start"], 0.5)
        self.assertEqual(doc["stats"]["chinese_count"], 2)
        same = build_document(
            legacy, part, audio, exam=self.fx.exam, official_audio=audio["sha256"]
        )
        self.assertEqual(same["timing"]["source"], "official_sentences")

    def test_only_the_final_legacy_row_may_be_fitted_to_the_audio_end(self):
        part = json.loads((self.fx.legacy_root / "parts" / "legacy_demo_p1.json").read_text())
        part["content"][-1]["end_time"] = 11000
        doc = build_document(
            self.fx.legacy, part, audio_record(self.fx.legacy_audio, "audio/x.mp3")
        )
        self.assertEqual(doc["sentences"][-1]["end"], doc["audio"]["duration_seconds"])
        self.assertEqual(doc["adjustments"][-1]["reason"], "after_audio_end")
        part["content"][-1].update(start_time=8990, end_time=11000)
        dropped = build_document(
            self.fx.legacy, part, audio_record(self.fx.legacy_audio, "audio/x.mp3")
        )
        self.assertEqual(len(dropped["sentences"]), 3)
        part["content"][2].update(start_time=9500, end_time=9700)
        part["content"][3].update(start_time=9800, end_time=9900)
        with self.assertRaises(IntensiveError) as caught:
            build_document(self.fx.legacy, part, audio_record(self.fx.legacy_audio, "audio/x.mp3"))
        self.assertEqual(caught.exception.code, "timeline_exceeds_audio")


class StoreAndBindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fx = IntensiveState(Path(self.tmp.name))
        self.addCleanup(self.fx.close)
        part_path = self.fx.state / "content" / "listening" / f"{self.fx.ninefen['target_id']}.json"
        self.part_bytes = part_path.read_bytes()
        audio = audio_record(self.fx.audio, json.loads(self.part_bytes)["audio"]["local_path"])
        self.doc = build_document(
            self.fx.ninefen, json.loads(self.part_bytes), audio, exam=self.fx.exam
        )
        self.digest = save_document(self.fx.state, self.doc)
        self.entry = manifest_entry(self.digest, self.doc)

    def bound(self, entry=None, **kwargs):
        return bound_document(
            self.fx.root,
            self.fx.legacy_root,
            self.fx.state,
            self.fx.ninefen["target_id"],
            entry or self.entry,
            **kwargs,
        )

    def test_documents_are_content_addressed_immutable_and_reused(self):
        self.assertEqual(save_document(self.fx.state, copy.deepcopy(self.doc)), self.digest)
        self.assertEqual(
            load_document(self.fx.state, self.digest)["transcript_sha256"],
            self.doc["transcript_sha256"],
        )
        self.assertEqual(self.bound()["target"]["target_id"], self.fx.ninefen["target_id"])

    def test_tampered_document_or_symlink_is_never_served(self):
        path = self.fx.state / "intensive" / "listening" / f"{self.digest}.json"
        path.write_bytes(path.read_bytes().replace(b"harbour", b"harbor!"))
        with self.assertRaises(IntensiveError):
            load_document(self.fx.state, self.digest)
        path.unlink()
        path.symlink_to(self.fx.state / "assets" / f"{self.fx.audio_sha}.mp3")
        with self.assertRaises(IntensiveError):
            load_document(self.fx.state, self.digest)

    def test_question_version_audio_version_and_manifest_drift_are_rejected(self):
        changed = self.part_bytes.replace(b"Synthetic unit V2", b"Synthetic unit V9")
        with self.assertRaises(IntensiveError) as caught:
            self.bound(part_bytes=changed)
        self.assertEqual(caught.exception.code, "target_invalid")
        # A different audio file at the same path (wrong-version audio).
        asset = self.fx.state / "assets" / f"{self.fx.audio_sha}.mp3"
        original = asset.read_bytes()
        asset.write_bytes(original[:-417] + bytes([0xFF, 0xFB, 0x90, 0x00]) + b"\1" * 413)
        with self.assertRaises(IntensiveError) as caught:
            self.bound()
        self.assertEqual(caught.exception.code, "audio_invalid")
        asset.write_bytes(original)
        self.assertTrue(self.bound())
        for key in ("transcript_sha256", "audio_sha256", "target_sha256"):
            with self.subTest(key), self.assertRaises(IntensiveError):
                self.bound({**self.entry, key: "e" * 64})


if __name__ == "__main__":
    unittest.main()
