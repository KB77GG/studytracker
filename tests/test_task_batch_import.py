"""Synthetic tests for paste-a-table batch assignment; no production data."""

import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from flask import Flask, g
from flask_login import LoginManager

from api.task_batch import task_batch_bp
from api.task_planner import task_planner_bp
from models import (
    DictationBook,
    DictationWord,
    PlanItem,
    StudentProfile,
    Task,
    TeacherStudentLink,
    User,
    db,
)
from models_task_planner import TaskPlannerEntry
from services import task_batch_directory as directory
from services import task_batch_import as batch
from services import task_batch_matching as matching
from services import task_batch_progress as progress
from services import task_planner as planner
from services import task_planner_resources as resources
from services.task_date_gate import SHANGHAI, beijing_now

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=SHANGHAI)
KEY = "synthetic-batch-key-0001"


def _items(*labels):
    return [{"id": f"id{index}", "label": label, "selection": {"n": index},
             "_tokens": matching.tokens(label, label=True)} for index, label in enumerate(labels)]


class MatchingTest(unittest.TestCase):
    READING = _items(
        "Cambridge IELTS 18 Test 1 Reading · Passage 1",
        "Cambridge IELTS 18 Test 1 Reading · Passage 2",
        "Cambridge IELTS 18 Test 2 Reading · Passage 1",
        "Cambridge IELTS 18 Test 2 Reading · Passage 2",
        "Cambridge IELTS 18 Test 2 Reading · Passage 3",
        "Cambridge IELTS 8 Test 2 Reading · Passage 1",
        "阅读机经 92 Test 58 · Passage 2",
        "9分达人听力7 Test 6 Part 1",
    )

    def labels(self, result):
        return [row["label"] for row in result["candidates"]]

    def test_common_staff_spellings_resolve_to_one_passage(self):
        for text in ("剑18 T2 P1", "剑雅18 test2 passage1", "C18T2P1", "剑桥雅思 18 Test 2 第1篇",
                     "Cambridge IELTS 18 Test 2 Reading · Passage 1", "id2"):
            result = matching.resolve(self.READING, text)
            self.assertEqual(result["status"], "ok", text)
            self.assertEqual(self.labels(result), ["Cambridge IELTS 18 Test 2 Reading · Passage 1"], text)
        self.assertEqual(self.labels(matching.resolve(self.READING, "机经92 T58 第2篇")),
                         ["阅读机经 92 Test 58 · Passage 2"])
        self.assertEqual(self.labels(matching.resolve(self.READING, "九分达人7 T6 Part1")),
                         ["9分达人听力7 Test 6 Part 1"])

    def test_numbers_after_markers_never_borrow_other_numbers(self):
        result = matching.resolve(self.READING, "剑18 T2")
        self.assertEqual(result["status"], "choose")
        self.assertEqual(len(result["candidates"]), 3)
        self.assertTrue(all("Test 2" in label for label in self.labels(result)))
        self.assertEqual(matching.resolve(self.READING, "剑8 T2 P1")["candidates"][0]["label"],
                         "Cambridge IELTS 8 Test 2 Reading · Passage 1")
        self.assertEqual(matching.resolve(self.READING, "剑18 T1 P3")["status"], "error")

    def test_missing_or_empty_content_is_an_explicit_error(self):
        self.assertEqual(matching.resolve(self.READING, "")["status"], "error")
        self.assertEqual(matching.resolve(self.READING, "· ·")["status"], "error")
        self.assertIn("找不到", matching.resolve(self.READING, "剑19 T1 P1")["message"])

    def test_whole_listening_test_wins_over_sections_without_section_number(self):
        items = _items("Cambridge IELTS 18 Test 2 Listening · 整套 Test",
                       "Cambridge IELTS 18 Test 2 Listening · Section 1",
                       "Cambridge IELTS 18 Test 2 Listening · Section 2")
        self.assertEqual(self.labels(matching.resolve(items, "剑18 T2")),
                         ["Cambridge IELTS 18 Test 2 Listening · 整套 Test"])
        self.assertEqual(self.labels(matching.resolve(items, "剑18 T2 S2")),
                         ["Cambridge IELTS 18 Test 2 Listening · Section 2"])

    def test_dictation_range_and_titles_with_hyphens(self):
        books = [dict(row, selection={"book_id": index, "word_start": 1, "word_end": 50})
                 for index, row in enumerate(_items("四级词汇 Day3", "四级词汇 Day13", "List 5-2"))]
        ranged = matching.resolve_dictation(books, "四级词汇 Day3 1-30")
        self.assertEqual(ranged["status"], "ok")
        self.assertEqual(ranged["candidates"][0]["selection"]["word_end"], 30)
        whole = matching.resolve_dictation(books, "四级 Day3")
        self.assertEqual(whole["candidates"][0]["selection"], {"book_id": 0, "word_start": 1, "word_end": 50})
        self.assertEqual(matching.resolve_dictation(books, "List 5-2")["candidates"][0]["selection"]["word_end"], 50)
        explicit = matching.resolve_dictation(books, "List 5-2 第3-9词")["candidates"][0]["selection"]
        self.assertEqual((explicit["book_id"], explicit["word_start"], explicit["word_end"]), (2, 3, 9))
        self.assertEqual(matching.resolve_dictation(books, "四级词汇 Day3 30-1")["status"], "error")

    def test_mode_column_maps_known_words_and_rejects_others(self):
        selection = matching.apply_mode("dictation", {"dictation_mode": "audio_to_en"}, "看中写英、乱序")
        self.assertEqual(selection, {"dictation_mode": "zh_to_en", "dictation_order": "random"})
        self.assertEqual(matching.apply_mode("intensive", {}, "整句听写"), {"training_mode": "challenge"})
        self.assertEqual(matching.apply_mode("question_type", {}, "考试节奏"), {"pace": "exam"})
        self.assertEqual(matching.apply_mode("reading_passage", {"a": 1}, ""), {"a": 1})
        for kind, mode in (("dictation", "随便"), ("intensive", "快速"), ("reading_passage", "考试")):
            with self.assertRaises(ValueError):
                matching.apply_mode(kind, {}, mode)


class ParsingTest(unittest.TestCase):
    def test_header_maps_reordered_columns_and_line_numbers(self):
        text = "# 说明行\n内容\t学生\t日期\n\n剑18 T2 P1\t张三\t12/3\n剑18 T2 P2\t李四\t\n"
        rows = batch.parse_table(text)
        self.assertEqual([row["row_no"] for row in rows], [4, 5])
        self.assertEqual(rows[0]["cells"]["student"], "张三")
        self.assertEqual(rows[0]["cells"]["content"], "剑18 T2 P1")
        self.assertEqual(rows[1]["cells"]["date"], "")

    def test_default_order_pipes_and_csv(self):
        pipe = batch.parse_table("张三 | 明天 | 阅读 | 剑18 T2 P1 | 25 | 限时")[0]["cells"]
        self.assertEqual((pipe["kind"], pipe["minutes"], pipe["note"]), ("阅读", "25", "限时"))
        csv_row = batch.parse_table('张三,明天,词汇,"四级 Day3 1-30",20')[0]["cells"]
        self.assertEqual(csv_row["content"], "四级 Day3 1-30")

    def test_rows_from_text(self):
        rows = batch.rows_from_text("张三\t明天\t阅读\t剑18 T2 P1\t\t限时")
        self.assertEqual(rows, [{"row_no": 1, "student": "张三", "date": "明天", "kind": "阅读",
                                 "content": "剑18 T2 P1", "minutes": "", "note": "限时", "mode": ""}])

    def test_row_limit(self):
        with self.assertRaises(planner.TaskPlannerError):
            batch.parse_table("\n".join(["张三\t明天\t阅读\t剑18 T2 P1"] * (batch.MAX_ROWS + 1)))

    def test_dates(self):
        today = date(2026, 12, 1)
        cases = {"2026-12-03": date(2026, 12, 3), "2026/12/3": date(2026, 12, 3), "12/3": date(2026, 12, 3),
                 "12月3日": date(2026, 12, 3), "1/5": date(2027, 1, 5), "明天": date(2026, 12, 2),
                 "后天": date(2026, 12, 3), "": date(2026, 12, 9)}
        for text, expected in cases.items():
            self.assertEqual(batch.parse_date(text, date(2026, 12, 9), today), expected, text)
        for text in ("2/30", "下周", "2026-13-01"):
            with self.assertRaises(ValueError):
                batch.parse_date(text, None, today)
        with self.assertRaises(ValueError):
            batch.parse_date("", None, today)

    def test_kinds(self):
        self.assertEqual(batch.parse_kind("阅读"), ("reading_passage", None))
        self.assertEqual(batch.parse_kind("question_type"), ("question_type", None))
        self.assertEqual(batch.parse_kind(" 听力 Section "), ("listening_test", None))
        self.assertEqual(batch.parse_kind("单词"), ("dictation", None))
        self.assertEqual(batch.parse_kind("听力题型"), ("question_type", "listening"))
        for value in ("", "写作"):
            with self.assertRaises(ValueError):
                batch.parse_kind(value)


class BatchFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name in ("reading_tests", "reading_jijing", "listening_tests", "listening"):
            (self.root / "static" / name).mkdir(parents=True)
        self.app = Flask(__name__)
        self.app.config.update(
            TESTING=True, SECRET_KEY="synthetic-batch", SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SQLALCHEMY_DATABASE_URI=f"sqlite:///{self.tmp.name}/test.db", TASK_PLANNER_ROOT=str(self.root),
        )
        db.init_app(self.app)
        login = LoginManager(self.app)
        login.user_loader(lambda user_id: db.session.get(User, int(user_id)))
        self.app.register_blueprint(task_planner_bp)
        self.app.register_blueprint(task_batch_bp)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        users = [User(username=f"synthetic-{i}", password_hash="test", role=role)
                 for i, role in enumerate(("assistant", "student", "student", "student"))]
        db.session.add_all(users)
        db.session.flush()
        self.staff_id = users[0].id
        self.student_user_id = users[1].id
        users[3].is_active = False
        self.alpha = StudentProfile(full_name="合成学生甲", user_id=users[1].id)
        self.beta = StudentProfile(full_name="合成学生乙", user_id=users[2].id, primary_teacher_id=self.staff_id)
        self.gone = StudentProfile(full_name="停用学生", user_id=users[3].id)
        self.book = DictationBook(title="四级词汇 Day3", created_by=self.staff_id, word_count=40, is_active=True)
        self.next_book = DictationBook(title="四级词汇 Day4", created_by=self.staff_id, word_count=20, is_active=True)
        self.other_book = DictationBook(title="雅思词汇 List1", created_by=self.staff_id, word_count=20, is_active=True)
        db.session.add_all([self.alpha, self.beta, self.gone, self.book, self.next_book, self.other_book])
        db.session.flush()
        db.session.add(TeacherStudentLink(teacher_id=self.staff_id, student_id=self.alpha.id))
        for book, total in ((self.book, 40), (self.next_book, 20), (self.other_book, 20)):
            db.session.add_all([DictationWord(book_id=book.id, sequence=i, word=f"w{book.id}-{i}",
                                              translation=f"释义{i}") for i in range(1, total + 1)])
        db.session.commit()
        for test, passages in ((1, (1, 2)), (2, (1, 2, 3)), (3, (1, 2, 3))):
            self.write_reading(f"ielts18_test{test}_reading", f"Cambridge IELTS 18 Test {test} Reading", passages)
        resources._cached_groups.cache_clear()
        self.network = patch("requests.sessions.Session.request",
                             side_effect=AssertionError("External network forbidden"))
        self.network.start()
        self.client = self.app.test_client()

    def tearDown(self):
        self.network.stop()
        db.session.remove()
        db.engine.dispose()
        self.context.pop()
        self.tmp.cleanup()

    def write_reading(self, test_id, title, passages):
        payload = {"id": test_id, "title": title, "passages": [{
            "passage": number,
            "content": {"paragraphs": [{"text": "The tree is green and grows beside a lake."}]},
            "groups": [{"group_id": f"g{number}", "type": 1, "desc": "TRUE FALSE NOT GIVEN", "questions": [{
                "id": f"q{number}", "number": number, "title": "The tree is green.", "answer": "TRUE",
                "options": [{"key": key, "text": key} for key in ("TRUE", "FALSE", "NOT GIVEN")]}]}],
        } for number in passages]}
        path = self.root / "static/reading_tests" / f"{test_id}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")

    def assign(self, profile, kind, selection, day, key):
        prepared = resources.prepare_resource(kind, selection)
        task = resources.create_resource_task(profile, prepared, self.staff_id, day, 20, "", key)
        db.session.commit()
        return task

    def reading(self, test, passage):
        return {"test_id": f"ielts18_test{test}_reading", "passage_number": passage}

    def words(self, book, start, end):
        return {"book_id": book.id, "word_start": start, "word_end": end, "vocabulary_goal": "reading",
                "dictation_mode": "audio_to_en", "dictation_order": "sequence"}

    def rows(self, value):
        return batch.rows_from_text(value) if isinstance(value, str) else value

    def preview(self, value, key=KEY):
        return batch.build_preview(self.rows(value), key, self.staff_id, now=NOW)

    def commit(self, value, preview_hash, key=KEY):
        return batch.commit(self.rows(value), key, preview_hash, self.staff_id, now=NOW)

    def statuses(self, preview):
        return {row["row_no"]: row["status"] for row in preview["rows"]}

    def messages(self, preview, row_no):
        return " ".join(next(row for row in preview["rows"] if row["row_no"] == row_no)["messages"])

    def generate(self, items, students=None, start="2026-12-02", end="2026-12-03", **extra):
        payload = {"student_ids": [self.alpha.id] if students is None else students, "start_date": start, "end_date": end,
                   "items": items, **extra}
        return progress.generate(payload, self.staff_id, now=NOW)


class BatchPreviewTest(BatchFixture):
    TABLE = (
        "学生\t日期\t类型\t内容\t分钟\t备注\n"
        "合成学生甲\t12/3\t阅读\t剑18 T2 P1\t25\t先限时\n"   # 2 ok
        "合成学生甲\t12/2\t词汇\t四级词汇 Day3 1-20\t\t\n"   # 3 ok
        "合成学生乙\t12/3\t阅读\t剑18 T2\t\t\n"               # 4 choose
        "合成学生丙\t12/3\t阅读\t剑18 T1 P1\t\t\n"            # 5 unknown student
        "合成学生乙\t2027/6/1\t阅读\t剑18 T1 P1\t\t\n"        # 6 beyond 90 days
        "合成学生甲\t12/4\t阅读\t剑18 T2 P1\t\t\n"            # 7 duplicate of row 2
        "合成学生乙\t12/3\t写作\t剑18 T1 P1\t\t\n"            # 8 unknown kind
        "合成学生乙\t12/3\t词汇\t四级词汇 Day3 30-60\t\t\n"   # 9 range beyond book
        "合成学生乙\t\t阅读\t剑18 T1 P2\t\t\n"                # 10 missing date
    )

    def test_each_row_reports_its_own_status_and_reason(self):
        preview = self.preview(self.TABLE)
        self.assertEqual(self.statuses(preview), {2: "ok", 3: "ok", 4: "choose", 5: "error", 6: "error",
                                                  7: "error", 8: "error", 9: "error", 10: "error"})
        row2 = preview["rows"][0]
        self.assertEqual((row2["student_id"], row2["date"], row2["kind"], row2["content_id"]),
                         (self.alpha.id, "2026-12-03", "reading_passage", "ielts18_test2_reading:1"))
        self.assertEqual(row2["title"], "Cambridge IELTS 18 Test 2 Reading · Passage 1")
        self.assertEqual((preview["rows"][1]["word_start"], preview["rows"][1]["word_end"]), (1, 20))
        self.assertEqual(len(preview["rows"][2]["candidates"]), 3)
        self.assertIn("找不到学生", self.messages(preview, 5))
        self.assertIn("90天", self.messages(preview, 6))
        self.assertIn("与第2行内容重复", self.messages(preview, 7))
        self.assertIn("无法识别", self.messages(preview, 8))
        self.assertTrue(self.messages(preview, 9))
        self.assertIn("请填写日期", self.messages(preview, 10))
        self.assertEqual(preview["summary"], {"ok": 2, "choose": 1, "error": 6, "done": 0, "total": 9,
                                              "students": 1, "first_date": "2026-12-02",
                                              "last_date": "2026-12-03"})
        self.assertEqual(Task.query.count(), 0)
        public = batch.public_preview(preview)
        self.assertFalse(any(key.startswith("_") for row in public["rows"] for key in row))

    def test_grid_rows_use_picked_ids_and_word_range(self):
        rows = [
            {"row_no": 1, "student_id": self.beta.id, "date": "2026-12-03", "kind": "reading_passage",
             "content_id": "ielts18_test2_reading:2"},
            {"row_no": 2, "student_id": self.beta.id, "date": "2026-12-03", "kind": "dictation",
             "content_id": str(self.book.id), "word_start": 5, "word_end": 9, "mode": "看中写英"},
            {"row_no": 3, "student_id": self.beta.id, "date": "2026-12-03", "kind": "dictation",
             "content_id": "ielts18_test2_reading:2"},
            {"row_no": 4, "student_id": self.beta.id, "date": "2026-12-03", "kind": "dictation",
             "content_id": str(self.book.id), "word_start": 9, "word_end": 5},
            {"row_no": 5, "student_id": self.gone.id, "date": "2026-12-03", "kind": "reading_passage",
             "content_id": "ielts18_test3_reading:1"},
        ]
        preview = self.preview(rows)
        self.assertEqual(self.statuses(preview), {1: "ok", 2: "ok", 3: "error", 4: "error", 5: "error"})
        self.assertEqual(preview["rows"][0]["student_name"], "合成学生乙")
        self.assertEqual(preview["rows"][1]["title"], "四级词汇 Day3 · 第5–9词")
        self.assertIn("重新选择", self.messages(preview, 3))
        self.assertIn("起始词序不能大于结束词序", self.messages(preview, 4))
        self.assertIn("停用", self.messages(preview, 5))

    def test_ambiguous_row_is_resolved_by_picking_a_candidate(self):
        row = {"row_no": 1, "student": "合成学生乙", "date": "12/3", "kind": "阅读", "content": "剑18 T2"}
        candidates = self.preview([row])["rows"][0]["candidates"]
        picked = self.preview([dict(row, content_id=candidates[1]["id"])])["rows"][0]
        self.assertEqual((picked["status"], picked["content_id"]), ("ok", "ielts18_test2_reading:2"))

    def test_existing_tasks_and_pending_auto_push_entries_block_rows(self):
        self.assign(self.alpha, "reading_passage", self.reading(2, 1), "2026-11-28", "existing-task")
        entry = planner.save_entry({"student_id": self.beta.id, "target_date": "2026-12-05", "kind": "reading_passage",
                                    "selection": self.reading(2, 3), "planned_minutes": 20}, self.staff_id, now=NOW)
        planner.confirm_entry(entry.id, entry.version, self.staff_id, now=NOW)
        preview = self.preview("合成学生甲\t12/3\t阅读\t剑18 T2 P1\n合成学生乙\t12/3\t阅读\t剑18 T2 P3\n"
                               "合成学生甲\t12/3\t阅读\t剑18 T2 P3")
        self.assertEqual(self.statuses(preview), {1: "error", 2: "error", 3: "ok"})
        self.assertIn("2026-11-28 已布置过", self.messages(preview, 1))
        self.assertIn(f"安排#{entry.id}", self.messages(preview, 2))

    def test_request_validation(self):
        good = [{"row_no": 1, "student_id": self.alpha.id, "date": "2026-12-03", "kind": "reading_passage",
                 "content_id": "ielts18_test2_reading:1"}]
        for rows, key in ((good, "short"), ([], KEY), ({"rows": 1}, KEY), (good * 2, KEY),
                          ([dict(good[0], row_no=n) for n in range(1, batch.MAX_ROWS + 2)], KEY)):
            with self.assertRaises(planner.TaskPlannerError):
                self.preview(rows, key=key)


class BatchCommitTest(BatchFixture):
    TEXT = ("合成学生甲\t12/3\t阅读\t剑18 T2 P1\t25\t先限时\n"
            "合成学生乙\t12/5\t词汇\t四级词汇 Day3 1-20\t15\t\t看中写英\n"
            "没有这个人\t12/3\t阅读\t剑18 T1 P1")

    def test_publishes_only_checked_rows_as_real_tasks_and_is_idempotent(self):
        preview = self.preview(self.TEXT)
        result = self.commit(self.TEXT, preview["preview_hash"])
        self.assertEqual(result["summary"], {"published": 2, "failed": 0, "done": 0, "skipped": 1})
        reading = Task.query.filter_by(student_name="合成学生甲").one()
        self.assertEqual((reading.date, reading.reading_test_id, reading.reading_passage_number,
                          reading.planned_minutes, reading.note, reading.created_by),
                         ("2026-12-03", "ielts18_test2_reading", 1, 25, "先限时", self.staff_id))
        self.assertTrue(reading.assignment_idempotency_key.startswith(f"batch:{KEY}:1:"))
        self.assertEqual(PlanItem.query.count(), 2)
        words = Task.query.filter_by(student_name="合成学生乙").one()
        self.assertEqual((words.date, words.dictation_word_start, words.dictation_word_end, words.dictation_mode),
                         ("2026-12-05", 1, 20, "zh_to_en"))
        again = self.commit(self.TEXT, preview["preview_hash"])
        self.assertEqual(again["summary"], {"published": 0, "failed": 0, "done": 2, "skipped": 1})
        self.assertEqual(Task.query.count(), 2)
        self.assertEqual(self.statuses(self.preview(self.TEXT)), {1: "done", 2: "done", 3: "error"})
        fresh = self.preview(self.TEXT, key="another-batch-key-0002")
        self.assertEqual(self.statuses(fresh), {1: "error", 2: "error", 3: "error"})

    def test_changed_rows_or_state_after_check_is_refused(self):
        preview = self.preview(self.TEXT)
        with self.assertRaises(batch.PreviewChanged) as raised:
            self.commit(self.TEXT.replace("25", "30"), preview["preview_hash"])
        self.assertEqual(raised.exception.status, 409)
        self.assertIn("rows", raised.exception.preview)
        self.assign(self.alpha, "reading_passage", self.reading(2, 1), "2026-12-03", "someone-else")
        with self.assertRaises(batch.PreviewChanged):
            self.commit(self.TEXT, preview["preview_hash"])
        self.assertEqual(Task.query.count(), 1)

    def test_publish_rechecks_under_lock(self):
        preview = self.preview("合成学生甲\t12/3\t阅读\t剑18 T2 P1")
        db.session.rollback()
        self.assign(self.alpha, "reading_passage", self.reading(2, 1), "2026-12-02", "raced-task")
        result = batch._publish_row(preview["rows"][0], self.staff_id, NOW)
        self.assertEqual(result["status"], "failed")
        self.assertIn("已布置过", result["message"])
        self.assertEqual(Task.query.count(), 1)

    def test_unexpected_error_rolls_back_only_that_row(self):
        text = "合成学生甲\t12/3\t阅读\t剑18 T2 P1\n合成学生乙\t12/3\t阅读\t剑18 T2 P2"
        preview = self.preview(text)
        original = resources.create_resource_task
        calls = []

        def flaky(profile, *args, **kwargs):
            calls.append(profile.full_name)
            if len(calls) == 1:
                raise RuntimeError("disk full")
            return original(profile, *args, **kwargs)

        with patch.object(resources, "create_resource_task", side_effect=flaky), \
                patch.object(self.app.logger, "exception"):
            result = self.commit(text, preview["preview_hash"])
        self.assertEqual([row["status"] for row in result["results"]], ["failed", "published"])
        self.assertEqual(Task.query.one().student_name, "合成学生乙")

    def test_batch_task_makes_overlapping_auto_push_entry_wait(self):
        text = "合成学生甲\t12/3\t阅读\t剑18 T2 P1"
        self.commit(text, self.preview(text)["preview_hash"])
        entry = planner.save_entry({"student_id": self.alpha.id, "target_date": "2026-12-04", "kind": "reading_passage",
                                    "selection": self.reading(2, 1), "planned_minutes": 20}, self.staff_id, now=NOW)
        with self.assertRaises(planner.TaskPlannerError) as raised:
            planner.confirm_entry(entry.id, entry.version, self.staff_id, now=NOW)
        self.assertEqual(raised.exception.code, "duplicate_assignment")
        self.assertEqual(TaskPlannerEntry.query.one().status, "draft")


class PayloadMemoTest(BatchFixture):
    def test_file_cache_is_opt_in_and_scoped_to_one_call(self):
        first = resources._reading_payload("ielts18_test1_reading")
        self.write_reading("ielts18_test1_reading", "Renamed Outside Memo", (1, 2))
        self.assertEqual(resources._reading_payload("ielts18_test1_reading")["title"], "Renamed Outside Memo")
        self.assertIsNot(first, resources._reading_payload("ielts18_test1_reading"))
        with resources.payload_memo():
            inside = resources._reading_payload("ielts18_test1_reading")
            self.write_reading("ielts18_test1_reading", "Changed During Memo", (1, 2))
            self.assertIs(resources._reading_payload("ielts18_test1_reading"), inside)
            with self.assertRaises(ValueError):
                resources._reading_payload("missing_reading")
        self.assertEqual(resources._reading_payload("ielts18_test1_reading")["title"], "Changed During Memo")


class DirectoryTest(BatchFixture):
    def test_students_have_pinyin_and_mine_flags_and_skip_inactive(self):
        rows = {row["name"]: row for row in directory.students(self.staff_id)}
        self.assertNotIn("停用学生", rows)
        self.assertEqual((rows["合成学生甲"]["initials"], rows["合成学生甲"]["mine"]), ("hcxsj", True))
        self.assertTrue(rows["合成学生乙"]["mine"])
        self.assertTrue(rows["合成学生甲"]["pinyin"].startswith("hechengxuesheng"))
        self.assertFalse(any(row["mine"] for row in directory.students(self.student_user_id)))

    def test_search_ranks_matches_and_marks_used_content(self):
        self.assign(self.alpha, "reading_passage", self.reading(2, 2), "2026-11-28", "used-one")
        items = directory.search("reading_passage", "剑18 T2", student_id=self.alpha.id)
        self.assertEqual([item["id"] for item in items],
                         [f"ielts18_test2_reading:{n}" for n in (1, 2, 3)])
        self.assertEqual([bool(item["used"]) for item in items], [False, True, False])
        self.assertEqual(len(directory.search("阅读", "", limit=4)), 4)
        self.assertEqual(directory.search("dictation", "Day4")[0]["label"], "四级词汇 Day4")
        options = directory.options()
        self.assertIn("考试节奏", options["modes"]["question_type"])
        self.assertEqual(options["units"]["reading_passage"][0]["id"], "all")


class ProgressTest(BatchFixture):
    READING = {"kind": "reading_passage", "unit": "all", "count": 1}

    def contents(self, result):
        return [(row["date"], row["student"], row["content_id"]) for row in result["rows"]]

    def test_continues_after_latest_assignment_and_skips_used_content(self):
        self.assign(self.alpha, "reading_passage", self.reading(2, 2), "2026-11-20", "older")
        self.assign(self.alpha, "reading_passage", self.reading(2, 1), "2026-11-28", "latest")
        result = self.generate([self.READING], end="2026-12-04")
        self.assertEqual([row[2] for row in self.contents(result)],
                         ["ielts18_test2_reading:3", "ielts18_test3_reading:1", "ielts18_test3_reading:2"])
        self.assertIn("2026-11-28", result["rows"][0]["basis"])
        self.assertEqual(result["rows"][1]["basis"], "")
        self.assertEqual(result["warnings"], [])

    def test_students_without_history_need_a_start_point(self):
        self.assign(self.alpha, "reading_passage", self.reading(1, 1), "2026-11-28", "alpha-history")
        result = self.generate([self.READING], students=[self.alpha.id, self.beta.id], end="2026-12-02")
        self.assertEqual(self.contents(result), [("2026-12-02", "合成学生甲", "ielts18_test1_reading:2")])
        self.assertEqual(result["warnings"][0]["student_name"], "合成学生乙")
        started = self.generate([dict(self.READING, start_id="ielts18_test2_reading:2")],
                                students=[self.alpha.id, self.beta.id], end="2026-12-02")
        self.assertEqual(self.contents(started), [("2026-12-02", "合成学生甲", "ielts18_test1_reading:2"),
                                                  ("2026-12-02", "合成学生乙", "ielts18_test2_reading:2")])
        self.assertEqual(started["rows"][1]["basis"], "没有记录，从起点开始")

    def test_fixed_passage_count_weekdays_and_grid_rows(self):
        self.assign(self.beta, "reading_passage", self.reading(1, 1), "2026-11-28", "p1")
        taken = [{"student_id": self.beta.id, "kind": "reading_passage", "content_id": "ielts18_test2_reading:1"}]
        result = self.generate([dict(self.READING, unit="1", count=2)], students=[self.beta.id],
                               start="2026-12-02", end="2026-12-08", weekdays=[2], taken=taken)
        self.assertEqual(self.contents(result), [("2026-12-02", "合成学生乙", "ielts18_test3_reading:1")])
        self.assertIn("排完", result["warnings"][0]["message"])

    def test_vocabulary_continues_words_then_next_volume_in_same_series(self):
        self.assign(self.alpha, "dictation", self.words(self.other_book, 1, 5), "2026-11-20", "other")
        self.assign(self.alpha, "dictation", self.words(self.book, 1, 30), "2026-11-25", "day3")
        result = self.generate([{"kind": "dictation", "unit": "words", "count": 15, "mode": "看中写英"}],
                               end="2026-12-04")
        self.assertEqual([(row["content_id"], row["word_start"], row["word_end"]) for row in result["rows"]],
                         [(str(self.book.id), 31, 40), (str(self.next_book.id), 1, 15),
                          (str(self.next_book.id), 16, 20)])
        self.assertEqual(result["rows"][0]["mode"], "看中写英")
        fresh = self.generate([{"kind": "dictation", "unit": "words", "count": 10,
                                "start_id": str(self.other_book.id)}], students=[self.beta.id], end="2026-12-02")
        self.assertEqual(fresh["rows"][0]["content"], "雅思词汇 List1 · 第1–10词")

    def test_generated_rows_pass_the_normal_checks(self):
        self.assign(self.alpha, "reading_passage", self.reading(2, 1), "2026-11-28", "latest")
        result = self.generate([self.READING, {"kind": "dictation", "unit": "words", "count": 10,
                                               "start_id": str(self.book.id)}])
        rows = [dict(row, row_no=index) for index, row in enumerate(result["rows"], 1)]
        preview = self.preview(rows)
        self.assertEqual(set(self.statuses(preview).values()), {"ok"})
        self.assertEqual(preview["summary"]["ok"], 4)

    def test_request_limits(self):
        for kwargs in ({"end": "2027-01-10"}, {"weekdays": []}, {"start": "2026-11-30"}):
            with self.assertRaises(planner.TaskPlannerError):
                self.generate([self.READING], **kwargs)
        for items in ([], [dict(self.READING, unit="9")], [dict(self.READING, count=9)],
                      [{"kind": "intensive", "unit": "section", "mode": "快速"}]):
            with self.assertRaises(ValueError):
                self.generate(items)
        with self.assertRaises(planner.TaskPlannerError):
            self.generate([self.READING], students=[])


class BatchRouteTest(BatchFixture):
    def login(self, user_id=None):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user_id or self.staff_id)
            session["_fresh"] = True
        g.pop("_login_user", None)

    def bootstrap(self):
        response = self.client.get("/api/task-batch/bootstrap")
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_requires_staff_login_and_csrf(self):
        self.assertEqual(self.client.get("/api/task-batch/bootstrap").status_code, 401)
        page = self.client.get("/task-planner/batch")
        self.assertEqual((page.status_code, page.headers["Location"]), (302, "/login?next=/task-planner/batch"))
        self.login(self.student_user_id)
        self.assertEqual(self.client.get("/api/task-batch/bootstrap").status_code, 403)
        self.login()
        response = self.client.post("/api/task-batch/preview", json={"rows": []})
        self.assertEqual(response.get_json()["error"], "csrf")

    def test_round_trip_through_every_endpoint(self):
        self.login()
        boot = self.bootstrap()
        self.assertEqual(boot["today"], beijing_now().date().isoformat())
        self.assertIn("合成学生甲", [row["name"] for row in boot["students"]])
        self.assertIn("reading_passage", boot["units"])
        template = self.client.get("/api/task-batch/template.csv")
        self.assertTrue(template.get_data(as_text=True).startswith("﻿学生,日期,类型,内容"))
        headers = {"X-CSRF-Token": boot["csrf_token"]}
        parsed = self.client.post("/api/task-batch/parse", headers=headers,
                                  json={"text": "合成学生甲\t明天\t阅读\t剑18 T2 P1"}).get_json()
        self.assertEqual(parsed["rows"][0]["content"], "剑18 T2 P1")
        found = self.client.get("/api/task-batch/search?kind=reading_passage&q=剑18 T3 P2").get_json()
        self.assertEqual(found["items"][0]["id"], "ielts18_test3_reading:2")
        tomorrow = (beijing_now().date() + timedelta(days=1)).isoformat()
        generated = self.client.post("/api/task-batch/generate", headers=headers, json={
            "student_ids": [self.alpha.id], "start_date": tomorrow, "end_date": tomorrow,
            "items": [{"kind": "reading_passage", "unit": "all", "count": 1,
                       "start_id": "ielts18_test3_reading:1"}]}).get_json()
        self.assertEqual(generated["rows"][0]["content_id"], "ielts18_test3_reading:1")
        rows = [dict(parsed["rows"][0], row_no=1), dict(generated["rows"][0], row_no=2)]
        body = {"rows": rows, "request_key": boot["request_key"]}
        preview = self.client.post("/api/task-batch/preview", json=body, headers=headers).get_json()["preview"]
        self.assertEqual([row["status"] for row in preview["rows"]], ["ok", "ok"])
        stale = self.client.post("/api/task-batch/commit", headers=headers,
                                 json=dict(body, preview_hash="0" * 64))
        self.assertEqual((stale.status_code, stale.get_json()["error"]), (409, "preview_changed"))
        done = self.client.post("/api/task-batch/commit", headers=headers,
                                json=dict(body, preview_hash=preview["preview_hash"])).get_json()
        self.assertEqual(done["summary"]["published"], 2)
        self.assertEqual({task.date for task in Task.query.all()}, {tomorrow})


if __name__ == "__main__":
    unittest.main()
