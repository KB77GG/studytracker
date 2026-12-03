"""Progress engine, student directory and catalog lookup used by the daily desk."""

import unittest

from services import task_batch_directory as directory
from services import task_batch_matching as matching
from services import task_batch_progress as progress
from services import task_planner as planner
from tests.task_progress_support import ProgressFixture


class ModeLabelTest(unittest.TestCase):
    def test_known_labels_map_and_unknown_are_rejected(self):
        selection = matching.apply_mode("dictation", {"dictation_mode": "audio_to_en"}, "看中写英、乱序")
        self.assertEqual(selection, {"dictation_mode": "zh_to_en", "dictation_order": "random"})
        self.assertEqual(matching.apply_mode("intensive", {}, "整句听写"), {"training_mode": "challenge"})
        self.assertEqual(matching.apply_mode("question_type", {}, "考试节奏"), {"pace": "exam"})
        self.assertEqual(matching.apply_mode("reading_passage", {"a": 1}, ""), {"a": 1})
        for kind, mode in (("dictation", "随便"), ("intensive", "快速"), ("reading_passage", "考试")):
            with self.assertRaises(ValueError):
                matching.apply_mode(kind, {}, mode)


class DirectoryAndCatalogTest(ProgressFixture):
    def test_students_have_pinyin_and_mine_flags_and_skip_inactive(self):
        rows = {row["name"]: row for row in directory.students(self.staff_id)}
        self.assertNotIn("停用学生", rows)
        self.assertEqual((rows["合成学生甲"]["initials"], rows["合成学生甲"]["mine"]), ("hcxsj", True))
        self.assertTrue(rows["合成学生乙"]["mine"])
        self.assertTrue(rows["合成学生甲"]["pinyin"].startswith("hechengxuesheng"))
        self.assertFalse(any(row["mine"] for row in directory.students(self.student_user_id)))

    def test_catalog_lookup_by_stable_id(self):
        index = matching.CatalogIndex()
        found = index.by_id("reading_passage", None, "ielts18_test2_reading:3")
        self.assertEqual(found["selection"], {"test_id": "ielts18_test2_reading", "passage_number": 3})
        self.assertEqual(index.by_id("dictation", None, str(self.book.id))["label"], "四级词汇 Day3")
        self.assertIsNone(index.by_id("reading_passage", None, "ielts99_test1_reading:1"))


class ProgressTest(ProgressFixture):
    READING = {"kind": "reading_passage", "unit": "all", "count": 1}

    def picks(self, profile, raw, n, taken=()):
        item = progress._item(raw)
        state = progress._StudentState(profile, list(taken), progress.Sequences(),
                                       progress._Vocabulary(), matching.CatalogIndex())
        result = []
        for _ in range(n):
            pick, problem = state.next(0, item)
            if problem:
                result.append(problem)
                break
            result.append(pick)
        return result

    def test_continues_after_latest_assignment_and_skips_used_content(self):
        self.assign(self.alpha, "reading_passage", self.reading(2, 2), "2026-11-20", "older")
        self.assign(self.alpha, "reading_passage", self.reading(2, 1), "2026-11-28", "latest")
        picks = self.picks(self.alpha, self.READING, 3)
        self.assertEqual([pick["content_id"] for pick in picks],
                         ["ielts18_test2_reading:3", "ielts18_test3_reading:1", "ielts18_test3_reading:2"])
        self.assertIn("2026-11-28", picks[0]["basis"])
        self.assertEqual(picks[1]["basis"], "")

    def test_no_history_needs_a_start_point_and_history_wins_in_its_series(self):
        self.assertIn("起点", self.picks(self.beta, self.READING, 1)[0])
        started = self.picks(self.beta, dict(self.READING, start_id="ielts18_test2_reading:2"), 1)[0]
        self.assertEqual((started["content_id"], started["basis"]), ("ielts18_test2_reading:2", "没有记录，从起点开始"))
        self.assign(self.alpha, "reading_passage", self.reading(1, 1), "2026-11-28", "history")
        continued = self.picks(self.alpha, dict(self.READING, start_id="ielts18_test2_reading:2"), 1)[0]
        self.assertEqual(continued["content_id"], "ielts18_test1_reading:2")

    def test_fixed_passage_taken_rows_and_end_of_series(self):
        self.assign(self.beta, "reading_passage", self.reading(1, 1), "2026-11-28", "p1")
        taken = [{"student_id": self.beta.id, "kind": "reading_passage", "content_id": "ielts18_test2_reading:1"}]
        picks = self.picks(self.beta, dict(self.READING, unit="1"), 3, taken=taken)
        self.assertEqual(picks[0]["content_id"], "ielts18_test3_reading:1")
        self.assertIn("排完", picks[1])

    def test_vocabulary_continues_words_then_next_volume_in_same_series(self):
        self.assign(self.alpha, "dictation", self.words(self.other_book, 1, 5), "2026-11-20", "other")
        self.assign(self.alpha, "dictation", self.words(self.book, 1, 30), "2026-11-25", "day3")
        picks = self.picks(self.alpha, {"kind": "dictation", "unit": "words", "count": 15}, 3)
        self.assertEqual([(pick["content_id"], pick["word_start"], pick["word_end"]) for pick in picks],
                         [(str(self.book.id), 31, 40), (str(self.next_book.id), 1, 15),
                          (str(self.next_book.id), 16, 20)])
        fresh = self.picks(self.beta, {"kind": "dictation", "unit": "words", "count": 10,
                                       "start_id": str(self.other_book.id)}, 1)[0]
        self.assertEqual(fresh["content"], "雅思词汇 List1 · 第1–10词")
        self.assertIn("起始词书", self.picks(self.beta, {"kind": "dictation", "unit": "words", "count": 10}, 1)[0])

    def test_item_validation(self):
        for raw in ({}, dict(self.READING, unit="9"), dict(self.READING, count=9),
                    {"kind": "dictation", "unit": "words", "count": 1201},
                    {"kind": "intensive", "unit": "section", "mode": "快速"}):
            with self.assertRaises(ValueError):
                progress._item(raw)
        self.assertEqual(progress._item({"kind": "question_type", "unit": "reading:all"})["label"], "题型 · 阅读 · 全部题型")
        self.assertEqual(progress._item({"kind": "dictation", "unit": "words", "count": 1200})["count"], 1200)
        self.assertTrue(issubclass(planner.TaskPlannerError, ValueError))


if __name__ == "__main__":
    unittest.main()
