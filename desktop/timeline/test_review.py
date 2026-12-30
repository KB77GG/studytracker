"""Existing behavior and a separate, hypothetical single-sentence release rule."""

import json
import unittest
from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

import existing as source
from proposal import Approval, Binding, Revision, candidate

TEST = "ielts99_test2"
AUDIO = TEST + "_s2.mp3"
JSON = TEST + "_s2.json"
TRACK = "mem/listening/" + AUDIO
SIDE = "mem/listening/" + JSON
OVERRIDE = "data/listening_audio_timeline_overrides.json"
FILES = source.MemoryPath.files


def encoded(data):
    return json.dumps(data, sort_keys=True).encode()


def digest(name):
    return sha256(FILES[name]).hexdigest()


def section(data):
    return data["sections"][-1]


def questions(unit):
    return unit["groups"][0]["questions"]


def task(test=TEST, number=2):
    return SimpleNamespace(
        id=7,
        listening_resource_type="cambridge_test",
        listening_exercise_id=test,
        grading_mode="listening_test",
        reading_test_id=None,
        reading_passage_number=None,
        material_id=None,
        question_ids=json.dumps({"listening_section_number": number}),
    )


class Fixture(unittest.TestCase):
    def setUp(self):
        FILES.clear()
        FILES[TRACK] = b"opaque marker A"
        self.segments = [
            dict(
                text=text,
                translation="sample",
                start=t,
                end=t + 2,
                source_order=i,
                original_start=s,
                original_end=s + 2,
                source_start_time=1000 * (s + 1),
                source_end_time=1000 * (s + 3),
            )
            for i, (text, s, t) in enumerate(
                [("Cobalt kite", 40, 10), ("Amber cube", 60, 20), ("Lime disc", 70, 30)]
            )
        ]
        self.side = dict(id=TEST + "_s2", audio=AUDIO, parts=[{"segments": self.segments}])
        frozen = [
            dict(order=i, en=row["text"], start=row["original_start"], end=row["original_end"])
            for i, row in enumerate(self.segments)
        ]
        group = {
            "questions": [
                dict(
                    id="x9",
                    number=11,
                    start=40,
                    end=42,
                    answer="K",
                    analysis="sample",
                    answer_sentences={"start_time": 40000, "end_time": 42000},
                ),
                dict(id="y8", number=12, start=60, end=62, answer="M"),
            ]
        }
        self.raw = dict(
            id=TEST,
            source="idictation_xyy",
            sections=[
                dict(
                    section=1, audio="other.mp3", groups=[{"questions": [dict(id="11", number=1)]}]
                ),
                dict(section=2, audio=AUDIO, transcript=frozen, groups=[group]),
            ],
        )
        self.prepare()

    def prepare(self):
        source.timeline._versioned_file_sha256.cache_clear()
        source.versions._audio_digest.cache_clear()
        FILES[SIDE] = encoded(self.side)
        self.data = source.versions.prepared(self.raw, "listening")
        self.current = section(self.data)
        self.review = questions(self.current)[0]["audio_review"]
        self.version = source.versions.version(self.data, "listening", 2)


class Existing(Fixture):
    def test_builder_fallback_and_units(self):
        b = source.builder
        rows = [dict(start_time=t, end_time=t + 1500) for t in (1000, 5000, 9000)]
        item = {"ai_central_sentences": {"location_sentence": "1，3"}}
        q = b.build_question(item, content=rows)
        self.assertEqual(
            (q["start"], q["end"], q["answer_sentences"]["lyc_index"]), (1, 10.5, [1, 3])
        )
        self.assertEqual(b.build_question(dict(item, start_time=5000), content=rows)["end"], 0)
        self.assertEqual(
            b.build_question(dict(start_time=50, answer_sentences={"start_time": 0}))["start"], 0.05
        )
        items = [
            dict(id=i, start_time=t, analyze=[dict(type="audio", location={"start_time": 500 + i})])
            for i, t in enumerate([100, 100, 200])
        ]
        self.assertEqual(b.analyze_location_question_ids(items), {0, 1, 2})
        self.assertEqual(b.build_question(items[2], True)["start"], 0.502)

    def test_lcs_with_no_matches_still_produces_intervals(self):
        rows = source.lcs.align_sentences(["red", "green"], [], 12)
        self.assertEqual([(r["start"], r["end"]) for r in rows], [(0, 6), (6, 12)])

    def test_three_windows_and_frozen_copy(self):
        self.assertEqual(
            [self.review[k] for k in ("answer_start", "answer_end", "start", "end")],
            [10, 12, 7, 14],
        )
        group = self.current["groups"][0]["practice_audio"]
        self.assertEqual((group["start"], group["end"]), (2, 25))
        self.assertEqual(section(self.raw)["transcript"][0]["start"], 40)
        self.assertEqual(self.current["transcript"][0]["start"], 10)
        self.assertIsNone(self.review["expected_duration"])
        self.assertEqual(self.review["timeline_fingerprint"], digest(SIDE))

    def test_two_clocks_and_unrelated_track(self):
        self.side.update(audio="cut.mp3", source={"original_audio": AUDIO})
        self.prepare()
        self.assertEqual(
            (self.review["basis"], self.review["answer_start"]), ("source_original", 40)
        )
        self.segments[0].pop("original_start")
        self.prepare()
        self.assertEqual(self.review["answer_start"], 41)
        self.side.pop("source")
        self.prepare()
        self.assertFalse(self.current["audio_timeline"]["available"])
        self.assertFalse(self.review["available"])

    def test_same_name_override_and_media_change(self):
        version = dict(
            id="known",
            timeline_basis="source_original",
            media_duration_seconds=80,
            media_size_bytes=len(FILES[TRACK]),
            media_sha256=digest(TRACK),
        )
        record = dict(
            sidecar=JSON,
            sidecar_sha256=digest(SIDE),
            media_versions=[version],
            default_media_version="known",
        )
        FILES[OVERRIDE] = encoded({"assets": {AUDIO: record}})
        self.prepare()
        self.assertEqual(self.review["answer_start"], 40)
        FILES[TRACK] = b"opaque marker B"
        self.prepare()
        self.assertFalse(self.review["available"])
        del FILES[TRACK]
        self.prepare()
        self.assertTrue(self.review["available"])  # website fixture default only
        self.segments[0]["end"] = 11
        self.prepare()
        self.assertFalse(self.review["available"])

    def test_scope_and_versions(self):
        original = self.version
        self.raw["sections"][0]["title"] = "out of scope"
        self.prepare()
        self.assertEqual(original, self.version)
        FILES[TRACK] = b"opaque marker B"
        self.prepare()
        self.assertTrue(self.review["available"])  # no override, name alone still matches
        self.assertNotEqual(original, self.version)
        FILES[TRACK] = b"opaque marker A"
        self.segments[0]["end"] = 11
        self.prepare()
        self.assertNotEqual(original, self.version)

    def test_failed_mapping_disables_group_not_other_questions(self):
        self.segments[1]["text"] = "unrelated"
        self.prepare()
        self.assertTrue(self.review["available"])
        self.assertFalse(questions(self.current)[1]["audio_review"]["available"])
        self.assertFalse(self.current["groups"][0]["practice_audio"]["available"])

    def test_existing_projection_before_and_after_receipt(self):
        for review in (False, True):
            data = source.paper(self.data, task(), 2, self.version, review=review)
            self.assertEqual(len(data["sections"]), 1)
            unit = section(data)
            self.assertEqual(
                unit["audio"], f"/practice/desktop/listening/7/{TEST}/2/audio/{self.version}"
            )
            self.assertEqual("transcript" in unit, review)
            self.assertEqual("answer" in questions(unit)[0], review)
            self.assertEqual("analysis" in questions(unit)[0], review)
            for key in (
                "audio_timeline",
                "audio_review",
                "practice_audio",
                "answer_sentences",
                "start",
                "end",
            ):
                self.assertNotIn(f'"{key}":', json.dumps(data))
        self.assertIn("audio_review", questions(self.current)[0])

    def test_web_mock_evidence_uses_closed_source_overlap(self):
        q = questions(section(self.raw))[0]
        q["answer_sentences"] = {"start_time": 60000, "end_time": 62000}
        lines = [
            dict(time="sample", text=str(t), translation="", start=t, end=t + 2)
            for t in (40, 58, 60, 62)
        ]
        evidence = source.mock_evidence(q, {"transcript": lines})
        self.assertEqual([e["text"] for e in evidence], ["58", "60", "62"])
        self.prepare()
        self.assertEqual(self.review["answer_start"], 10)

    def test_web_training_and_mock_filters_are_different(self):
        training = section(source.redact(self.data))
        mock = section(source.payloads.build_simulation_payload(self.data, "listening"))
        for unit in (training, mock):
            self.assertNotIn("transcript", unit)
            q = questions(unit)[0]
            self.assertNotIn("audio_review", q)
            self.assertNotIn("answer", q)
            self.assertEqual(q["start"], 40)  # raw number, not a trusted cue
        self.assertIn("practice_audio", training["groups"][0])
        self.assertNotIn("practice_audio", mock["groups"][0])

    def test_nested_unknown_fields_are_not_a_safe_extension(self):
        questions(self.current)[0]["hypothetical_hint"] = {"answer_start": 10}
        data = source.paper(self.data, task(), 2, self.version)
        self.assertIn("hypothetical_hint", questions(section(data))[0])

    def test_task_scope_and_post_fields(self):
        self.assertEqual(source.desk.scope(task()), 2)
        for n in (True, 2.0, "2", None, 0, 5):
            self.assertIsNone(source.desk.scope(task(number=n)))
        for test in ["jfdr6_test1", *(f"ielts12_test{i}" for i in range(5, 9))]:
            self.assertIsNone(source.desk.scope(task(test)))
        item = SimpleNamespace(
            task=task(), kind="listening", scope=2, questions=source.keys(self.raw, 2)
        )
        body = dict(
            task_id=7,
            owner_key="synthetic",
            round_id="r",
            material_version=self.version,
            answers={"x9": "L"},
            duration_seconds=1,
            redo=False,
            section_number=2,
        )
        self.assertTrue(source.valid_body(item, body))
        for change in (
            dict(section_number=1),
            dict(answers={"11": "L"}),
            dict(start=10),
            dict(answers={"x9": 10}),
            dict(redo=True),
            dict(attempt_id=3),
        ):
            self.assertFalse(source.valid_body(item, body | change))
        questions(section(self.raw))[0]["id"] = "11"
        self.assertIsNone(source.keys(self.raw, 2))

    def test_partial_credit_is_one_unit_on_both_revisions(self):
        group = section(self.raw)["groups"][0]
        group.update(type=2, collect_option={"list": [{"title": k} for k in "ABC"]})
        for q in group["questions"]:
            q["answer"] = "A,C"
        self.assertEqual(source.keys(self.raw, 2), {"x9,y8"})
        for scorer in source.scorers:
            units = scorer._listening_units(self.raw, section_number=2)
            grade = scorer._grade_units(units, {"x9,y8": "A,B"})
            (row,) = grade["results"]
            self.assertEqual((row["status"], row["awarded"], row["marks"]), ("partial", 1, 2))
            self.assertEqual(
                (row["ids"], row["section"], grade["wrong_numbers"]), (["x9", "y8"], 1, [11, 12])
            )


class Proposed(Fixture):
    def prepare(self):
        super().prepare()
        self.revision = Revision(TEST, 2, self.version, AUDIO, digest(TRACK))
        self.binding = Binding("synthetic", 7, 3, self.revision)
        self.approval = Approval(
            self.revision, "x9", "sidecar_current", digest(SIDE), 35, 0, 10, 12
        )
        grader = source.scorers[-1]
        units = grader._listening_units(self.raw, section_number=2)
        self.unit = grader._grade_units(units, {"x9": "L"})["results"][0]

    def check(self, expected, **changes):
        inputs = dict(
            receipt=self.binding,
            live=self.binding,
            approval=self.approval,
            unit=self.unit,
            section=self.current,
        )
        self.assertEqual(candidate(**(inputs | changes)), expected)

    def test_only_row_and_seconds_within_existing_receipt(self):
        self.check({"x9": {"row_index": 0, "start": 10, "end": 12}})
        self.check({}, approval=None)
        self.check({}, approval=self.approval._replace(start=7, end=14))
        self.check({}, approval=self.approval._replace(row=1))
        self.check({}, approval=self.approval._replace(duration=31))

    def test_approval_is_shared_but_authority_is_not(self):
        other = Binding("second", 8, 4, self.revision)
        self.check(None, live=other)
        self.check({"x9": {"row_index": 0, "start": 10, "end": 12}}, live=other, receipt=other)
        self.check({}, section=self.current | {"transcript": [None]})
        self.check({}, section=self.current | {"transcript": {}})
        self.check({}, unit=None)

    def test_no_authority_or_stale_binding_withholds(self):
        self.check(None, live=None)
        self.check(None, receipt=None)
        self.check(None, section=dict(self.current, section=1))
        self.check(None, section=dict(self.current, audio="another.mp3"))
        for key, value in dict(owner="elsewhere", task=5, attempt=4).items():
            self.check(None, live=self.binding._replace(**{key: value}))
        for key, value in dict(
            test="ielts99_test3", section=3, version="a" * 64, media_digest="b" * 64
        ).items():
            other = self.revision._replace(**{key: value})
            self.check(None, live=self.binding._replace(revision=other))
            self.check({}, approval=self.approval._replace(revision=other))

    def test_no_coercion_even_for_equal_values(self):
        for owner in ("", " ", 1, True):
            b = self.binding._replace(owner=owner)
            self.check(None, live=b, receipt=b)
        for key in ("task", "attempt"):
            b = self.binding._replace(**{key: 1})
            for value in (True, 1.0):
                self.check(None, live=b, receipt=b._replace(**{key: value}))
        for change in (
            dict(test=""),
            dict(test=12),
            dict(section=2.0),
            dict(section=True),
            dict(media_digest=55),
            dict(version=77),
            dict(audio=[]),
        ):
            revision = self.revision._replace(**change)
            b = self.binding._replace(revision=revision)
            self.check(None, live=b, receipt=b)
            self.check({}, approval=self.approval._replace(revision=revision))
        first = self.revision._replace(section=1)
        b = self.binding._replace(revision=first)
        approved = self.approval._replace(revision=first._replace(section=True))
        self.check(
            {},
            live=b,
            receipt=b,
            section=self.current | dict(section=1),
            unit=self.unit | dict(section=0),
            approval=approved,
        )
        self.check({}, approval=self.approval._replace(fingerprint=1))
        self.check({}, approval=self.approval._replace(row=False))

    def test_missing_id_never_uses_display_number(self):
        questions(self.current)[0].pop("id")
        self.check(
            {},
            approval=self.approval._replace(qid="11"),
            unit=self.unit | dict(ids=["11"], answer_key="11"),
        )

    def test_id_is_neither_display_number_nor_group(self):
        for change in (
            dict(ids=["11"]),
            dict(numbers=[12]),
            dict(ids=["x9", "y8"]),
            dict(answer_key="x9,y8"),
            dict(section=2),
            dict(section=True),
        ):
            self.check({}, unit=self.unit | change)
        self.current["groups"][0]["response_layout"] = "combined_multi"
        self.check({})

    def test_no_single_answer_from_separated_segments(self):
        self.segments[0]["text"] = "Cobalt"
        self.segments[2]["text"] = "kite"
        self.prepare()
        self.assertEqual((self.review["answer_start"], self.review["answer_end"]), (10, 32))
        self.assertEqual([r["text"] for r in self.review["evidence"]], ["Cobalt", "kite"])
        self.check({}, approval=self.approval._replace(fingerprint=digest(SIDE), end=32))

    def test_site_picks_nearest_duplicate_but_desk_abstains(self):
        self.segments[2]["text"] = "Guide: Cobalt kite!"
        self.prepare()
        self.assertTrue(self.review["available"])
        self.assertEqual(self.review["answer_start"], 10)
        self.check({}, approval=self.approval._replace(fingerprint=digest(SIDE)))

    def test_untrusted_or_conflicting_timeline(self):
        for change in (
            dict(available=False),
            dict(fingerprint="a" * 64),
            dict(basis="source_original"),
            dict(version=2),
            dict(expected_duration=36),
        ):
            self.check(
                {},
                section=self.current | {"audio_timeline": self.current["audio_timeline"] | change},
            )
        for change in (
            dict(available=False),
            dict(timeline_fingerprint="b" * 64),
            dict(evidence=[]),
            dict(evidence=[{"text": "other", "translation": "sample"}]),
            dict(basis="unknown"),
            dict(expected_duration=34),
            dict(start=11),
            dict(end=11),
        ):
            altered = deepcopy(self.current)
            questions(altered)[0]["audio_review"].update(change)
            self.check({}, section=altered)

    def test_nonfinite_coerced_overlapping_and_wrong_units(self):
        for value in (None, True, "10", -1, 12, 10000, float("nan"), float("inf")):
            altered = deepcopy(self.current)
            questions(altered)[0]["audio_review"]["answer_start"] = value
            self.check({}, section=altered)
        self.current["transcript"][1]["start"] = 11
        self.check({})

    def test_approved_original_clock_requires_matching_basis(self):
        self.side.update(audio="cut.mp3", source={"original_audio": AUDIO})
        self.prepare()
        self.check({})
        self.check(
            {"x9": {"row_index": 0, "start": 40, "end": 42}},
            approval=self.approval._replace(basis="source_original", duration=80, start=40, end=42),
        )

    def test_zero_is_valid_when_explicit_and_bound(self):
        self.segments[0]["start"] = 0
        self.prepare()
        self.check(
            {"x9": {"row_index": 0, "start": 0, "end": 12}},
            approval=self.approval._replace(start=0),
        )
