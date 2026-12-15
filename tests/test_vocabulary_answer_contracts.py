"""Whole-meaning and frozen-choice grading through the real task/review routes."""

import json
import subprocess
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from dictation_answers import is_chinese_answer_correct
from models import (
    DictationBook,
    DictationRecord,
    DictationWord,
    User,
    VocabularyLearningQuestion,
    VocabularyReviewAttempt,
    VocabularyReviewItem,
    db,
)
from services.vocabulary_mastery import (
    _grade_recall,
    build_meaning_recall_options,
    ensure_mastery,
    ensure_word_sense,
    public_recall_snapshot,
)
from tests import test_practice_vocabulary_routes as fixture


class ChineseAnswerContractTest(unittest.TestCase):
    def test_pos_suffixes_partial_overlap_and_legacy_audio_do_not_create_ambiguous_options(self):
        rows = [
            SimpleNamespace(id=i, word=w, core_meaning_zh=m, accepted_answers=None)
            for i, (w, m) in enumerate([
                ("record n.", "记录；唱片"), ("record v.", "录制；记载"),
                ("archive", "记录；档案"), ("disc", "唱片；圆盘"),
            ], 1)
        ]
        item = SimpleNamespace(
            id=31, word_id=1, book_id=7, question_id="q1",
            question_snapshot_json=json.dumps({"mode": "audio_to_zh", "prompt": {}}),
            answer_payload_json=json.dumps({"answer": "记录；唱片", "answer_type": "chinese"}),
        )
        for options in (
            build_meaning_recall_options(rows[0], rows[:1], "tiny"),
            build_meaning_recall_options(rows[0], rows, "pos"),
            public_recall_snapshot(item, {7: rows})["options"],
        ):
            labels = {option["label"] for option in options}
            self.assertGreaterEqual(len(labels), 3)
            self.assertIn("记录；唱片", labels)
            self.assertFalse(labels.intersection({"录制；记载", "记录；档案", "唱片；圆盘"}))

    def test_meaning_choices_exclude_duplicate_labels_other_senses_and_listed_meanings(self):
        rows = [
            SimpleNamespace(id=i, word=word, core_meaning_zh=meaning)
            for i, (word, meaning) in enumerate([
                ("bank", "银行；钱庄"), ("Bank", "河岸"), ("other", "钱庄"),
                ("duplicate", "银行;钱庄"), ("cash", "现金"), ("cash2", "n. 现金"),
                ("card", "卡片"), ("clock", "钟表"),
            ])
        ]
        options = build_meaning_recall_options(rows[0], rows, "bank")
        self.assertEqual(len(options), 4)
        self.assertEqual(
            {o["label"].removeprefix("n. ") for o in options},
            {"银行；钱庄", "现金", "卡片", "钟表"},
        )

    def test_negation_and_unlisted_substrings_are_not_equivalent(self):
        for typed, expected in (
            ("不合理", "合理"), ("不可见", "可见"), ("不知道", "知道"),
            ("无限", "有限"), ("看不见", "看见"), ("没有用", "有用"),
            ("这是合理的", "合理"), ("词", "单词"), ("有限", "无限"),
        ):
            with self.subTest(typed=typed, expected=expected):
                self.assertFalse(is_chinese_answer_correct(typed, expected))

    def test_complete_meanings_keep_pos_punctuation_and_list_variants(self):
        for typed in ("自行车", "脚踏车", " 自行车。 ", "n. 自行车", "脚踏车；自行车",
                      "自行车;脚踏车", "自行车，脚踏车", "自行车 / 脚踏车"):
            with self.subTest(typed=typed):
                self.assertTrue(is_chinese_answer_correct(typed, "n. 自行车；脚踏车"))
        for typed in ("", "自行车；汽车", "不是自行车", "脚踏车和汽车"):
            self.assertFalse(is_chinese_answer_correct(typed, "自行车；脚踏车"))

    def test_frozen_choices_use_complete_labels_or_real_ids(self):
        options = [
            {"id": "correct", "label": "可见；看得见"},
            {"id": "opposite", "label": "不可见"},
            {"id": "partial", "label": "可见"},
        ]
        for typed in ("correct", "可见；看得见", "可见;看得见"):
            self.assertTrue(is_chinese_answer_correct(typed, "可见；看得见", options=options))
        for typed in ("opposite", "partial", "不可见", "可见", "wrong-id", "看得见"):
            self.assertFalse(is_chinese_answer_correct(typed, "可见；看得见", options=options))
        self.assertFalse(is_chinese_answer_correct("可见", "可见", options=options[:2]))

    def test_unupdated_reading_client_keeps_one_listed_sense_but_not_a_distractor(self):
        options = [
            {"id": "correct", "label": "可见；看得见"},
            {"id": "opposite", "label": "不可见"},
            {"id": "partial", "label": "可见"},
        ]
        item = SimpleNamespace(
            question_snapshot_json=json.dumps({"mode": "en_to_zh", "options": options}),
            answer_payload_json=json.dumps({"answer_type": "chinese", "answer": "可见；看得见"}),
        )
        for answer in ("看得见", "correct", "可见；看得见"):
            self.assertTrue(_grade_recall(item, answer))
        for answer in ("不可见", "可见", "partial", "opposite", "看得见而且很快"):
            self.assertFalse(_grade_recall(item, answer))
        item.question_snapshot_json = json.dumps({"mode": "audio_to_zh", "options": options})
        self.assertFalse(_grade_recall(item, "看得见"))

    def test_legacy_no_option_snapshot_accepts_explicit_text_without_substrings(self):
        for options in (None, []):
            self.assertTrue(is_chinese_answer_correct("看得见", "可见；看得见", options=options))
            self.assertFalse(is_chinese_answer_correct("不可见", "可见；看得见", options=options))
        item = SimpleNamespace(
            question_snapshot_json=json.dumps({"mode": "audio_to_zh", "options": []}),
            answer_payload_json=json.dumps({"answer_type": "chinese", "answer": "可见"}),
        )
        self.assertTrue(_grade_recall(item, "可见"))
        self.assertFalse(_grade_recall(item, "不可见"))

    def test_examples_are_not_meaning_alternatives_or_student_authored_synonyms(self):
        meaning = "光滑的（如丝绸、玻璃）"
        for typed in ("光滑的", meaning, "光滑的(如丝绸、玻璃)"):
            self.assertTrue(is_chinese_answer_correct(typed, meaning))
        for typed in ("玻璃", "丝绸", "光滑的（如汽车）", "不光滑的"):
            self.assertFalse(is_chinese_answer_correct(typed, meaning))
        self.assertTrue(is_chinese_answer_correct("光滑的", "光滑的（例如丝绸、玻璃）；平滑的"))
        self.assertTrue(is_chinese_answer_correct("光滑的", "光滑的（ 如丝绸、玻璃 ）"))
        self.assertTrue(is_chinese_answer_correct("平滑的", "光滑的（例如丝绸、玻璃）；平滑的"))
        self.assertFalse(is_chinese_answer_correct("合理", "（不）合理"))
        self.assertTrue(is_chinese_answer_correct("不合理", "（不）合理"))
        self.assertFalse(is_chinese_answer_correct("玻璃", "材料【丝绸、玻璃】"))
        self.assertFalse(is_chinese_answer_correct("合理", "合理的"))


class VocabularyAnswerRouteContractTest(unittest.TestCase):
    tearDown = fixture.VocabularyWebRoutesTest.tearDown
    _task = fixture.VocabularyWebRoutesTest._task
    _post = fixture.VocabularyWebRoutesTest._post
    _view = fixture.VocabularyWebRoutesTest._view
    _question_payload = fixture.VocabularyWebRoutesTest._question_payload

    def setUp(self):
        fixture.VocabularyWebRoutesTest.setUp(self)
        with self.app.app_context():
            rows = DictationWord.query.order_by(DictationWord.sequence).all()
            for row, lemma, meaning in zip(
                rows, ("visible", "invisible", "bright", "empty"),
                ("可见", "不可见", "明亮", "空的"), strict=True,
            ):
                row.word = lemma
                row.translation = row.core_meaning_zh = meaning
                row.example_en = f"The {lemma} objects were examined closely."
                row.usage_pattern = f"{lemma} objects"
            db.session.commit()

    def _browser_choice(self, question, label):
        index = next(i for i, option in enumerate(question["question"]["options"])
                     if option["label"] == label)
        script = (
            "const C=require('./static/js/practice_vocabulary_core.js');"
            "let s='';process.stdin.on('data',x=>s+=x);process.stdin.on('end',()=>{"
            "const x=JSON.parse(s);console.log(JSON.stringify(C.answerValue(x.q,'',x.index)));});"
        )
        output = subprocess.check_output(
            ["node", "-e", script],
            input=json.dumps({"q": question, "index": index}).encode(),
            cwd=Path(__file__).resolve().parents[1],
        )
        return json.loads(output)

    def _audio_choice(self, *, end=1):
        task_id = self._task("listening", start=1, end=end)
        flow = self._view(task_id)
        for _ in range(20):
            if flow["current_question"]["mode"] == "audio_to_zh":
                return task_id, flow
            self._post("answers", self._question_payload(flow, task_id), task_id)
            flow = self._post("sync", task_id=task_id)["flow"]
        self.fail("audio choice was not reached")

    def _correct_wrong_choice(self, task_id):
        pending = self._post("sync", task_id=task_id)["flow"]
        self.assertTrue(pending["correction_required"])
        question = pending["current_question"]
        answer = self._browser_choice(question, question["revealed_answer"])
        result = self._post("corrections", {
            "learning_question_id": question["learning_question_id"], "answer": answer,
            "queue_token": pending["queue_token"], "attempt_id": "correct-tap",
        }, task_id)
        self.assertTrue(result["feedback"]["correction_is_correct"])

    def _listening_retry(self, task_id, original):
        self._correct_wrong_choice(task_id)
        # One word gets two prompts. The stable shuffle may put either one first.
        flow = self._post("sync", task_id=task_id)["flow"]
        if not flow["retry"]:
            self.assertEqual(flow["current_question"]["mode"], "audio_to_en")
            result = self._post("answers", self._question_payload(flow, task_id), task_id)
            self.assertTrue(result["feedback"]["is_correct"])
            flow = self._post("sync", task_id=task_id)["flow"]
        self.assertTrue(flow["retry"])
        self.assertEqual(flow["current_question"]["question_id"], original["question_id"])
        return flow

    def test_group_wrong_choice_is_recorded_and_correct_retry_does_not_change_first_score(self):
        task_id, flow = self._audio_choice()
        question = flow["current_question"]
        payload = self._question_payload(flow, task_id)
        self.assertEqual(payload["answer"], "可见")
        payload["answer"] = self._browser_choice(question, "不可见")
        first = self._post("answers", payload, task_id)["feedback"]
        self.assertFalse(first["is_correct"])
        replay = self._post("answers", dict(payload, answer="可见"), task_id)["feedback"]
        self.assertTrue(replay["idempotent"])
        self.assertFalse(replay["is_correct"])
        pending = self._listening_retry(task_id, question)
        retry = self._question_payload(pending, task_id)
        retry["answer"] = self._browser_choice(pending["current_question"], "可见")
        self.assertTrue(self._post("answers", retry, task_id)["feedback"]["is_correct"])
        with self.app.app_context():
            row = db.session.get(VocabularyLearningQuestion, question["learning_question_id"])
            self.assertFalse(row.first_is_correct)
            self.assertEqual(row.first_answer, "不可见")
            self.assertTrue(row.retry_is_correct)
            records = DictationRecord.query.filter_by(attempt_id=payload["attempt_id"]).all()
            self.assertEqual(len(records), 1)
            self.assertFalse(records[0].is_correct)

    def test_wrong_listening_retry_is_not_promoted_to_correct(self):
        task_id, flow = self._audio_choice()
        first = self._question_payload(flow, task_id)
        first["answer"] = self._browser_choice(flow["current_question"], "不可见")
        self._post("answers", first, task_id)
        pending = self._listening_retry(task_id, flow["current_question"])
        retry = self._question_payload(pending, task_id)
        retry["answer"] = self._browser_choice(pending["current_question"], "不可见")
        self.assertFalse(self._post("answers", retry, task_id)["feedback"]["is_correct"])
        with self.app.app_context():
            row = db.session.get(VocabularyLearningQuestion, pending["current_question"]["learning_question_id"])
            self.assertFalse(row.first_is_correct)
            self.assertFalse(row.retry_is_correct)

    def test_reading_choices_survive_refresh_and_accept_the_frozen_option_id(self):
        task_id = self._task("reading", start=1, end=1)
        flow = self._view(task_id)
        question = flow["current_question"]
        self.assertEqual(question["mode"], "en_to_zh")
        self.assertNotIn("revealed_answer", question)
        self.assertNotIn("answer", question["question"])
        options = question["question"]["options"]
        self.assertCountEqual([o["label"] for o in options], ["可见", "不可见", "明亮", "空的"])
        with self.app.app_context():
            word = db.session.get(DictationWord, question["word_id"])
            word.core_meaning_zh = "改后释义"
            db.session.commit()
        refreshed = self._post("sync", task_id=task_id)["flow"]["current_question"]
        self.assertEqual(refreshed, question)
        payload = self._question_payload(flow, task_id)
        payload["answer"] = next(o["id"] for o in options if o["label"] == "可见")
        self.assertTrue(self._post("answers", payload, task_id)["feedback"]["is_correct"])

    def test_reading_negative_is_false_in_response_and_first_record(self):
        task_id = self._task("reading", start=1, end=1)
        flow = self._view(task_id)
        self.assertEqual(flow["current_question"]["mode"], "en_to_zh")
        payload = self._question_payload(flow, task_id)
        payload["answer"] = self._browser_choice(flow["current_question"], "不可见")
        first = self._post("answers", payload, task_id)["feedback"]
        self.assertFalse(first["is_correct"])
        with self.app.app_context():
            row = db.session.get(VocabularyLearningQuestion, flow["current_question"]["learning_question_id"])
            self.assertFalse(row.first_is_correct)
            self.assertFalse(DictationRecord.query.filter_by(attempt_id=payload["attempt_id"]).one().is_correct)
        self._correct_wrong_choice(task_id)
        for _ in range(3):
            pending = self._post("sync", task_id=task_id)["flow"]
            if pending["retry"]:
                break
            self._post("answers", self._question_payload(pending, task_id), task_id)
        self.assertTrue(pending["retry"])
        original_options = flow["current_question"]["question"]["options"]
        retry_options = pending["current_question"]["question"]["options"]
        self.assertCountEqual(retry_options, original_options)
        self.assertTrue(all(a["id"] != b["id"] for a, b in zip(original_options, retry_options, strict=True)))
        self.assertEqual(self._post("sync", task_id=task_id)["flow"]["current_question"]["question"]["options"], retry_options)
        self.assertNotIn("revealed_answer", pending["current_question"])
        retry = self._question_payload(pending, task_id)
        retry["answer"] = self._browser_choice(pending["current_question"], "可见")
        self.assertTrue(self._post("answers", retry, task_id)["feedback"]["is_correct"])
        with self.app.app_context():
            row = db.session.get(VocabularyLearningQuestion, flow["current_question"]["learning_question_id"])
            self.assertFalse(row.first_is_correct)
            self.assertTrue(row.retry_is_correct)

    def test_old_reading_task_resumes_with_original_meaning_on_web_and_miniprogram(self):
        task_id = self._task("reading", start=1, end=1)
        flow = self._view(task_id)
        q = flow["current_question"]
        with self.app.app_context():
            row = db.session.get(VocabularyLearningQuestion, q["learning_question_id"])
            snapshot = json.loads(row.question_snapshot_json)
            snapshot["prompt"]["instruction"] = "看英文填写中文释义"
            snapshot["options"] = []
            row.question_snapshot_json = json.dumps(snapshot)
            row.word.core_meaning_zh = "改后释义"
            db.session.commit()
        resumed = self._post("sync", task_id=task_id)["flow"]
        self.assertEqual(resumed["queue_token"], flow["queue_token"])
        current = resumed["current_question"]
        self.assertEqual(q["question_id"], current["question_id"])
        self.assertIn("选择", current["question"]["prompt"]["instruction"])
        mobile = self.client.get(
            f"/api/miniprogram/student/tasks/{task_id}/vocabulary-queue", headers=self.headers
        ).get_json()["current_question"]
        self.assertCountEqual(mobile["question"]["options"], current["question"]["options"])
        self.assertNotIn("改后释义", [o["label"] for o in mobile["question"]["options"]])
        payload = self._question_payload(resumed, task_id)
        payload["answer"] = self._browser_choice(current, "可见")
        self.assertTrue(self._post("answers", payload, task_id)["feedback"]["is_correct"])
        with self.app.app_context():
            row = db.session.get(VocabularyLearningQuestion, q["learning_question_id"])
            self.assertEqual(json.loads(row.question_snapshot_json), snapshot)

    def test_correct_frozen_choice_id_and_label_both_pass_real_routes(self):
        for use_id in (False, True):
            task_id, flow = self._audio_choice()
            question = flow["current_question"]
            correct = next(option for option in question["question"]["options"] if option["label"] == "可见")
            payload = self._question_payload(flow, task_id)
            payload["answer"] = correct["id"] if use_id else self._browser_choice(question, "可见")
            self.assertTrue(self._post("answers", payload, task_id)["feedback"]["is_correct"])

    def test_old_snapshot_without_frozen_options_keeps_safe_label_compatibility(self):
        for label, expected in (("可见", True), ("不可见", False)):
            task_id, flow = self._audio_choice()
            with self.app.app_context():
                row = db.session.get(VocabularyLearningQuestion, flow["current_question"]["learning_question_id"])
                snapshot = json.loads(row.question_snapshot_json)
                snapshot.pop("options", None)
                row.question_snapshot_json = json.dumps(snapshot)
                db.session.commit()
            refreshed = self._post("sync", task_id=task_id)["flow"]
            payload = self._question_payload(refreshed, task_id)
            payload["answer"] = self._browser_choice(refreshed["current_question"], label) if label == "可见" else label
            self.assertEqual(self._post("answers", payload, task_id)["feedback"]["is_correct"], expected)

    def test_old_saved_result_is_replayed_without_regrading_or_rewriting_it(self):
        task_id, flow = self._audio_choice()
        payload = self._question_payload(flow, task_id)
        payload["answer"] = "不可见"
        # Simulate a historical record made by the old substring matcher.
        with patch("services.vocabulary_group_learning.grade_meaning_recall", return_value=True):
            original = self._post("answers", payload, task_id)["feedback"]
        self.assertTrue(original["is_correct"])
        replay = self._post("answers", payload, task_id)["feedback"]
        self.assertTrue(replay["idempotent"])
        self.assertTrue(replay["is_correct"])
        with self.app.app_context():
            rows = DictationRecord.query.filter_by(attempt_id=payload["attempt_id"]).all()
            self.assertEqual(len(rows), 1)
            self.assertTrue(rows[0].is_correct)

    def _review(self, goal="listening"):
        with self.app.app_context():
            user = db.session.get(User, self.student_id)
            word = DictationWord.query.order_by(DictationWord.sequence).first()
            db.session.query(DictationBook).one().default_vocabulary_goal = goal
            mastery = ensure_mastery(user, word, ensure_word_sense(word))
            mastery.meaning_recall_stage = 1
            mastery.meaning_recall_next_due_at = datetime.utcnow() - timedelta(days=1)
            db.session.commit()
        result = self._post("review/claim")["review"]
        return result, result["items"][0]

    def _review_payload(self, review, item, text, attempt):
        payload = {key: item[key] for key in ("review_item_id", "question_id", "word_id", "sense_id", "dimension")}
        payload.update(session_id=review["session_id"], session_token=review["session_token"],
                       queue_token=review["queue_token"], answer=text, attempt_id=attempt)
        return payload

    def _long_meaning(self):
        meaning = "完整中文释义" * 110
        with self.app.app_context():
            word = DictationWord.query.order_by(DictationWord.sequence).first()
            word.core_meaning_zh = None
            word.translation = meaning
            db.session.commit()
        return meaning

    def test_wechat_learning_forgot_requires_explicit_boolean_and_keeps_ordinary_corrections_separate(self):
        for flags, needs_correction in [
            ({}, False), ({"supports_forgot_correction": 1}, False),
            ({"supports_forgot_correction": "true"}, False),
            ({"supports_forgot_correction": True}, True),
        ]:
            task_id = self._task("reading", start=1, end=1)
            flow = self._view(task_id)
            payload = dict(self._question_payload(flow, task_id, forgot=True),
                           task_id=task_id, supports_correction=True, **flags)
            response = self.client.post("/api/dictation/submit", json=payload, headers=self.headers)
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(response.get_json()["correction_required"], needs_correction)
            self.assertEqual(self._post("sync", task_id=task_id)["flow"]["correction_required"], needs_correction)
            url = f"/api/miniprogram/student/tasks/{task_id}/vocabulary-queue?supports_correction=1"
            modern = self.client.get(url + "&supports_forgot_correction=1", headers=self.headers).get_json()
            self.assertEqual(modern["correction_required"], needs_correction)
            old = self.client.get(url, headers=self.headers).get_json()
            self.assertFalse(old["correction_required"])

    def test_stale_ids_are_rejected_before_scoring_or_using_a_correction(self):
        task_id = self._task("reading", start=1, end=1)
        flow = self._view(task_id)
        payload = dict(self._question_payload(flow, task_id), answer="meaning_0000000000000000")
        rejected = self._post("answers", payload, task_id, expected=409)
        self.assertEqual(rejected["error"], "question_not_current")
        self.assertNotIn("revealed_answer", rejected["state"]["current_question"])
        with self.app.app_context():
            self.assertIsNone(DictationRecord.query.filter_by(attempt_id=payload["attempt_id"]).first())
        wrong = self._browser_choice(flow["current_question"], "不可见")
        self._post("answers", dict(payload, answer=wrong), task_id)
        correction = dict(payload, attempt_id="stale-correction")
        self._post("corrections", correction, task_id, expected=409)
        current = self._post("sync", task_id=task_id)["flow"]["current_question"]
        self.assertEqual(current["correction_count"], 0)
        self._correct_wrong_choice(task_id)

    def test_review_stale_ids_are_rejected_without_consuming_attempts(self):
        review, item = self._review("reading")
        payload = self._review_payload(review, item, "meaning_0000000000000000", "stale-review")
        rejected = self._post("review/answers", payload, expected=409)
        self.assertEqual(rejected["error"], "review_question_changed")
        self.assertNotIn("revealed_answer", rejected["current_question"])
        self._post("review/answers", dict(payload, answer=self._browser_choice(item, "不可见")))
        correction = dict(payload, attempt_id="stale-review-correction")
        self._post("review/corrections", correction, expected=409)
        accepted = self._post("review/corrections", dict(correction, answer=self._browser_choice(item, "可见")))
        self.assertEqual(accepted["feedback"]["correction_count"], 1)
        self.assertTrue(accepted["feedback"]["correction_is_correct"])
        self._post("review/settle", payload)

    def test_long_choice_accepts_full_label_and_browser_id_but_not_unrelated_long_input(self):
        meaning = self._long_meaning()
        for as_id in (True, False):
            task_id = self._task("reading", start=1, end=1)
            flow = self._view(task_id)
            payload = self._question_payload(flow, task_id)
            self._post("answers", dict(payload, answer="x" * 201), task_id, expected=400)
            if as_id:
                payload["answer"] = self._browser_choice(flow["current_question"], meaning)
                self.assertTrue(payload["answer"].startswith("meaning_"))
            self.assertTrue(self._post("answers", payload, task_id)["feedback"]["is_correct"])
            with self.app.app_context():
                record = DictationRecord.query.filter_by(attempt_id=payload["attempt_id"]).one()
                self.assertEqual(record.input_mode, "choice" if as_id else "native")
                self.assertEqual(record.student_answer, meaning[:100])

    def test_forgot_long_meaning_correct_then_retest_same_group_without_regrading(self):
        meaning = self._long_meaning()
        task_id = self._task("reading", start=1, end=1)
        flow = self._view(task_id)
        payload = self._question_payload(flow, task_id, forgot=True)
        first = self._post("answers", payload, task_id)["feedback"]
        self.assertTrue(first["correction_required"])
        pending = self._post("sync", task_id=task_id)["flow"]
        self.assertTrue(pending["correction_required"])
        self.assertEqual(pending["current_question"]["revealed_answer"], meaning)
        self._post("answers", dict(payload, attempt_id="skip-correction"), task_id, expected=409)
        correction = dict(payload, answer=meaning, attempt_id="first-correction")
        self.assertTrue(self._post("corrections", correction, task_id)["feedback"]["correction_is_correct"])
        for _ in range(3):
            next_flow = self._post("sync", task_id=task_id)["flow"]
            if next_flow["retry"]:
                break
            self._post("answers", self._question_payload(next_flow, task_id), task_id)
        self.assertTrue(next_flow["retry"])
        self.assertEqual(next_flow["current_question"]["question_id"], payload["question_id"])
        self.assertNotIn("revealed_answer", next_flow["current_question"])
        self._post("answers", self._question_payload(next_flow, task_id), task_id)
        final = self._post("settle", {"queue_token": flow["queue_token"]}, task_id)["settlement"]
        self.assertEqual(final["scored_forgotten_count"], 1)
        self.assertEqual(final["correct_count"], final["total_count"] - 1)

    def test_review_forgot_replay_correct_long_label_then_settle_at_zero(self):
        meaning = self._long_meaning()
        review, item = self._review("reading")
        payload = dict(self._review_payload(review, item, "", "review-forgot"), response_kind="forgot")
        for _ in range(2):
            result = self._post("review/answers", payload)["feedback"]
            self.assertFalse(result["is_correct"])
            self.assertTrue(result["correction_required"])
        self._post("review/settle", payload, expected=409)
        restored = self._post("review/claim")["review"]["items"][0]
        self.assertTrue(restored["correction_required"])
        self.assertNotIn("recall_cue", restored)
        correction = dict(payload, answer=meaning, attempt_id="correct-long")
        saved = self._post("review/corrections", correction)["feedback"]
        self.assertTrue(saved["correction_is_correct"])
        self.assertFalse(saved["correction_required"])
        self.assertEqual(saved["recall_cue"], "visible")
        reloaded = self._post("review/claim")["review"]["items"][0]
        self.assertEqual((reloaded["recall_cue"], reloaded["revealed_answer"]), ("visible", meaning))
        self._post("review/settle", payload)
        with self.app.app_context():
            row = db.session.get(VocabularyReviewItem, item["review_item_id"])
            self.assertEqual((row.first_response_kind, row.first_is_correct, row.correction_count), ("forgot", False, 1))

    def test_review_wrong_then_long_meaning_id_completes_correction_and_settles(self):
        meaning = self._long_meaning()
        review, item = self._review("reading")
        options = item["question"]["options"]
        wrong = next(row["id"] for row in options if row["label"] != meaning)
        payload = self._review_payload(review, item, wrong, "wrong-click")
        first = self._post("review/answers", payload)["feedback"]
        self.assertTrue(first["correction_required"])
        correct = self._browser_choice(item, meaning)
        feedback = self._post("review/corrections", dict(payload, answer=correct, attempt_id="correct-click"))["feedback"]
        self.assertTrue(feedback["correction_is_correct"])
        self.assertNotIn("recall_cue", feedback)
        self._post("review/settle", payload)
        with self.app.app_context():
            saved = VocabularyReviewAttempt.query.filter_by(attempt_id="correct-click").one()
            self.assertEqual((saved.input_mode, saved.student_answer), ("choice", meaning[:100]))

    def test_legacy_audio_review_accepts_rebuilt_id_after_reload(self):
        review, item = self._review()
        with self.app.app_context():
            row = db.session.get(VocabularyReviewItem, item["review_item_id"])
            raw = json.loads(row.question_snapshot_json)
            raw.pop("options", None)
            raw.pop("catalog_options_frozen", None)
            row.question_snapshot_json = json.dumps(raw)
            db.session.commit()
        current = self._post("review/claim")["review"]["items"][0]
        value = self._browser_choice(current, "可见")
        self.assertTrue(value.startswith("meaning_"))
        payload = self._review_payload(review, current, value, "legacy-audio-id")
        self.assertTrue(self._post("review/answers", payload)["feedback"]["is_correct"])
        self._post("review/settle", payload)

    def test_review_wrong_choice_and_correction_rejected_then_correct_id_passes(self):
        review, item = self._review()
        self.assertEqual(item["mode"], "audio_to_zh")
        wrong = self._browser_choice(item, "不可见")
        payload = self._review_payload(review, item, wrong, "contract-review-first")
        self.assertFalse(self._post("review/answers", payload)["feedback"]["is_correct"])
        first_correction = dict(payload, attempt_id="contract-review-correction-1")
        self.assertFalse(self._post("review/corrections", first_correction)["feedback"]["correction_is_correct"])
        correct = next(option for option in item["question"]["options"] if option["label"] == "可见")
        second = dict(payload, attempt_id="contract-review-correction-2", answer=correct["id"])
        self.assertTrue(self._post("review/corrections", second)["feedback"]["correction_is_correct"])
        replay = self._post("review/answers", dict(payload, answer="可见"))["feedback"]
        self.assertTrue(replay["idempotent"])
        self.assertFalse(replay["is_correct"])
        with self.app.app_context():
            row = db.session.get(VocabularyReviewItem, item["review_item_id"])
            self.assertFalse(row.first_is_correct)
            self.assertEqual(row.first_answer, "不可见")
            self.assertEqual(row.correction_count, 2)
            first = VocabularyReviewAttempt.query.filter_by(attempt_id=payload["attempt_id"]).all()
            self.assertEqual(len(first), 1)
            self.assertFalse(first[0].is_correct)

    def test_reading_review_negative_is_not_a_correct_meaning(self):
        review, item = self._review("reading")
        self.assertEqual(item["mode"], "en_to_zh")
        payload = self._review_payload(
            review, item, self._browser_choice(item, "不可见"), "contract-reading-review"
        )
        result = self._post("review/answers", payload)["feedback"]
        self.assertFalse(result["is_correct"])
        current = self._post("review/claim")["review"]["items"][0]
        self.assertTrue(current["correction_required"])
        self.assertEqual(current["question"]["options"], item["question"]["options"])
        corrected = dict(payload, attempt_id="reading-correct", answer=self._browser_choice(current, "可见"))
        self.assertTrue(self._post("review/corrections", corrected)["feedback"]["correction_is_correct"])

    def test_legacy_pending_reading_correction_keeps_original_score_and_answer(self):
        review, item = self._review("reading")
        with self.app.app_context():
            row = db.session.get(VocabularyReviewItem, item["review_item_id"])
            frozen = json.loads(row.question_snapshot_json)
            frozen.pop("options", None)
            frozen.pop("catalog_options_frozen", None)
            row.question_snapshot_json = json.dumps(frozen)
            row.word.core_meaning_zh = "改后释义"
            db.session.commit()
        payload = self._review_payload(review, item, "旧答案", "old-reading")
        self.assertFalse(self._post("review/answers", payload)["feedback"]["is_correct"])
        current = self._post("review/claim")["review"]["items"][0]
        self.assertTrue(current["correction_required"])
        self.assertEqual(current["revealed_answer"], "可见")
        self.assertNotIn("改后释义", [o["label"] for o in current["question"]["options"]])
        answer = self._browser_choice(current, "可见")
        corrected = dict(payload, attempt_id="old-reading-correct", answer=answer)
        self.assertTrue(self._post("review/corrections", corrected)["feedback"]["correction_is_correct"])
        with self.app.app_context():
            row = db.session.get(VocabularyReviewItem, item["review_item_id"])
            self.assertFalse(row.first_is_correct)
            self.assertEqual(row.first_answer, "旧答案")
            self.assertEqual(json.loads(row.question_snapshot_json), frozen)

    def test_legacy_review_without_options_rejects_negative_and_accepts_corrected_label(self):
        review, item = self._review()
        with self.app.app_context():
            row = db.session.get(VocabularyReviewItem, item["review_item_id"])
            frozen = json.loads(row.question_snapshot_json)
            frozen.pop("options", None)
            row.question_snapshot_json = json.dumps(frozen)
            db.session.commit()
        restored = self._post("review/claim")["review"]
        current = restored["items"][0]
        wrong = self._browser_choice(current, "不可见")
        payload = self._review_payload(restored, current, wrong, "contract-old-review-first")
        self.assertFalse(self._post("review/answers", payload)["feedback"]["is_correct"])
        corrected = dict(payload, answer="可见", attempt_id="contract-old-review-correction")
        self.assertTrue(self._post("review/corrections", corrected)["feedback"]["correction_is_correct"])

    def test_legacy_miniprogram_submit_keeps_label_contract_with_correct_grading(self):
        for label, expected in (("不可见", False), ("可见", True)):
            task_id, flow = self._audio_choice()
            payload = self._question_payload(flow, task_id)
            payload.update(task_id=task_id, answer=label, input_mode="native", supports_correction=False)
            response = self.client.post("/api/dictation/submit", json=payload, headers=self.headers)
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(response.get_json()["is_correct"], expected)

    def test_group_choice_label_matches_frozen_answer_with_catalog_whitespace(self):
        for separator, old_snapshot in ((s, old) for s in ("\n", "\r\n", "\t") for old in (False, True)):
            with self.subTest(separator=repr(separator), old_snapshot=old_snapshot):
                with self.app.app_context():
                    word = DictationWord.query.order_by(DictationWord.sequence).first()
                    word.translation = word.core_meaning_zh = f"可见{separator}看得见"
                    db.session.commit()
                task_id, flow = self._audio_choice()
                if old_snapshot:
                    with self.app.app_context():
                        row = db.session.get(VocabularyLearningQuestion, flow["current_question"]["learning_question_id"])
                        snapshot = json.loads(row.question_snapshot_json)
                        snapshot.pop("options", None)
                        row.question_snapshot_json = json.dumps(snapshot)
                        db.session.commit()
                    flow = self._post("sync", task_id=task_id)["flow"]
                payload = self._question_payload(flow, task_id)
                self.assertEqual(payload["answer"], f"可见{separator}看得见")
                # Group legacy presentation can preserve catalog whitespace;
                # both the presented label and the folded old-client label work.
                label = next(option["label"] for option in flow["current_question"]["question"]["options"]
                             if "看得见" in option["label"])
                payload["answer"] = self._browser_choice(flow["current_question"], label)
                result = self._post("answers", payload, task_id)["feedback"]
                self.assertTrue(result["is_correct"])
                with self.app.app_context():
                    row = db.session.get(VocabularyLearningQuestion, flow["current_question"]["learning_question_id"])
                    self.assertTrue(row.first_is_correct)

    def test_review_choice_label_matches_frozen_answer_with_catalog_whitespace(self):
        for separator, old_snapshot in ((s, old) for s in ("\n", "\r\n", "\t") for old in (False, True)):
            with self.subTest(separator=repr(separator), old_snapshot=old_snapshot):
                # Each iteration gets an independent real review session.
                self.tearDown()
                self.setUp()
                with self.app.app_context():
                    word = DictationWord.query.order_by(DictationWord.sequence).first()
                    word.translation = word.core_meaning_zh = f"可见{separator}看得见"
                    db.session.commit()
                review, item = self._review()
                if old_snapshot:
                    with self.app.app_context():
                        row = db.session.get(VocabularyReviewItem, item["review_item_id"])
                        snapshot = json.loads(row.question_snapshot_json)
                        snapshot.pop("options", None)
                        row.question_snapshot_json = json.dumps(snapshot)
                        db.session.commit()
                    review = self._post("review/claim")["review"]
                    item = review["items"][0]
                value = self._browser_choice(item, "可见 看得见")
                payload = self._review_payload(review, item, value, "catalog-whitespace-review")
                result = self._post("review/answers", payload)["feedback"]
                self.assertTrue(result["is_correct"])
                with self.app.app_context():
                    row = db.session.get(VocabularyReviewItem, item["review_item_id"])
                    self.assertTrue(row.first_is_correct)


if __name__ == "__main__":
    unittest.main()
