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
from models import DictationBook, DictationWord, PlanItem, StudentProfile, Task, User, db
from models_task_planner import TaskPlannerEntry
from services import task_batch_import as batch
from services import task_batch_matching as matching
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
        self.alpha = StudentProfile(full_name="合成学生甲", user_id=users[1].id)
        self.beta = StudentProfile(full_name="合成学生乙", user_id=users[2].id)
        self.book = DictationBook(title="四级词汇 Day3", created_by=self.staff_id, word_count=40, is_active=True)
        db.session.add_all([self.alpha, self.beta, self.book])
        db.session.flush()
        db.session.add_all([DictationWord(book_id=self.book.id, sequence=i, word=f"word{i}",
                                          translation=f"释义{i}") for i in range(1, 41)])
        db.session.commit()
        for test, passages in ((1, (1, 2)), (2, (1, 2, 3))):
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

    def preview(self, text, choices=None, key=KEY, default="2026-12-02"):
        return batch.build_preview(text, default, choices, key, self.staff_id, now=NOW)

    def commit(self, text, preview_hash, choices=None, key=KEY, default="2026-12-02"):
        return batch.commit(text, default, choices, key, preview_hash, self.staff_id, now=NOW)

    def statuses(self, preview):
        return {row["row_no"]: row["status"] for row in preview["rows"]}

    def messages(self, preview, row_no):
        return " ".join(next(row for row in preview["rows"] if row["row_no"] == row_no)["messages"])


class BatchPreviewTest(BatchFixture):
    TABLE = (
        "学生\t日期\t类型\t内容\t分钟\t备注\n"
        "合成学生甲\t12/3\t阅读\t剑18 T2 P1\t25\t先限时\n"   # 2 ok
        "合成学生甲\t\t词汇\t四级词汇 Day3 1-20\t\t\n"       # 3 ok (default date)
        "合成学生乙\t12/3\t阅读\t剑18 T2\t\t\n"               # 4 choose
        "合成学生丙\t12/3\t阅读\t剑18 T1 P1\t\t\n"            # 5 unknown student
        "合成学生乙\t2027/6/1\t阅读\t剑18 T1 P1\t\t\n"        # 6 beyond 90 days
        "合成学生甲\t12/4\t阅读\t剑18 T2 P1\t\t\n"            # 7 duplicate of row 2
        "合成学生乙\t12/3\t写作\t剑18 T1 P1\t\t\n"            # 8 unknown kind
        "合成学生乙\t12/3\t词汇\t四级词汇 Day3 30-60\t\t\n"   # 9 range beyond book
    )

    def test_each_row_reports_its_own_status_and_reason(self):
        preview = self.preview(self.TABLE)
        self.assertEqual(self.statuses(preview), {2: "ok", 3: "ok", 4: "choose", 5: "error", 6: "error",
                                                  7: "error", 8: "error", 9: "error"})
        row2 = preview["rows"][0]
        self.assertEqual((row2["student_name"], row2["date"]), ("合成学生甲", "2026-12-03"))
        self.assertEqual(row2["title"], "Cambridge IELTS 18 Test 2 Reading · Passage 1")
        self.assertEqual(preview["rows"][1]["date"], "2026-12-02")
        self.assertEqual(len(preview["rows"][2]["candidates"]), 3)
        self.assertIn("找不到学生", self.messages(preview, 5))
        self.assertIn("90天", self.messages(preview, 6))
        self.assertIn("与第2行内容重复", self.messages(preview, 7))
        self.assertIn("无法识别", self.messages(preview, 8))
        self.assertTrue(self.messages(preview, 9))
        self.assertEqual(preview["summary"], {"ok": 2, "choose": 1, "error": 5, "done": 0, "total": 8,
                                              "students": 1, "first_date": "2026-12-02",
                                              "last_date": "2026-12-03"})
        self.assertEqual(Task.query.count(), 0)
        public = batch.public_preview(preview)
        self.assertFalse(any(key.startswith("_") for row in public["rows"] for key in row))

    def test_choice_resolves_only_for_unchanged_content(self):
        text = "合成学生乙\t12/3\t阅读\t剑18 T2"
        candidates = self.preview(text)["rows"][0]["candidates"]
        chosen = {"1": {"content": "剑18 T2", "id": candidates[1]["id"]}}
        row = self.preview(text, chosen)["rows"][0]
        self.assertEqual((row["status"], row["chosen_id"]), ("ok", candidates[1]["id"]))
        self.assertIn("Passage 2", row["title"])
        stale = {"1": {"content": "剑18 T1", "id": candidates[1]["id"]}}
        self.assertEqual(self.preview(text, stale)["rows"][0]["status"], "choose")
        forged = {"1": {"content": "剑18 T2", "id": "ielts18_test1_reading:1"}}
        self.assertEqual(self.preview(text, forged)["rows"][0]["status"], "choose")

    def test_existing_tasks_and_pending_auto_push_entries_block_rows(self):
        prepared = resources.prepare_resource("reading_passage", {"test_id": "ielts18_test2_reading", "passage_number": 1})
        resources.create_resource_task(self.alpha, prepared, self.staff_id, "2026-11-28", 20, "", "existing-task")
        db.session.commit()
        entry = planner.save_entry({"student_id": self.beta.id, "target_date": "2026-12-05", "kind": "reading_passage",
                                    "selection": {"test_id": "ielts18_test2_reading", "passage_number": 3},
                                    "planned_minutes": 20}, self.staff_id, now=NOW)
        planner.confirm_entry(entry.id, entry.version, self.staff_id, now=NOW)
        preview = self.preview("合成学生甲\t12/3\t阅读\t剑18 T2 P1\n合成学生乙\t12/3\t阅读\t剑18 T2 P3\n"
                               "合成学生甲\t12/3\t阅读\t剑18 T2 P3")
        self.assertEqual(self.statuses(preview), {1: "error", 2: "error", 3: "ok"})
        self.assertIn("2026-11-28 已布置过", self.messages(preview, 1))
        self.assertIn(f"安排#{entry.id}", self.messages(preview, 2))

    def test_bad_request_key_and_empty_table(self):
        with self.assertRaises(planner.TaskPlannerError):
            self.preview("合成学生甲\t12/3\t阅读\t剑18 T2 P1", key="short")
        with self.assertRaises(planner.TaskPlannerError):
            self.preview("\n# only comments\n")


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

    def test_changed_table_or_state_after_check_is_refused(self):
        preview = self.preview(self.TEXT)
        with self.assertRaises(batch.PreviewChanged) as raised:
            self.commit(self.TEXT.replace("25", "30"), preview["preview_hash"])
        self.assertEqual(raised.exception.status, 409)
        self.assertIn("rows", raised.exception.preview)
        prepared = resources.prepare_resource("reading_passage", {"test_id": "ielts18_test2_reading", "passage_number": 1})
        resources.create_resource_task(self.alpha, prepared, self.staff_id, "2026-12-03", 20, "", "someone-else")
        db.session.commit()
        with self.assertRaises(batch.PreviewChanged):
            self.commit(self.TEXT, preview["preview_hash"])
        self.assertEqual(Task.query.count(), 1)

    def test_publish_rechecks_under_lock(self):
        preview = self.preview("合成学生甲\t12/3\t阅读\t剑18 T2 P1")
        db.session.rollback()
        prepared = resources.prepare_resource("reading_passage", {"test_id": "ielts18_test2_reading", "passage_number": 1})
        resources.create_resource_task(self.alpha, prepared, self.staff_id, "2026-12-02", 20, "", "raced-task")
        db.session.commit()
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
                                    "selection": {"test_id": "ielts18_test2_reading", "passage_number": 1},
                                    "planned_minutes": 20}, self.staff_id, now=NOW)
        with self.assertRaises(planner.TaskPlannerError) as raised:
            planner.confirm_entry(entry.id, entry.version, self.staff_id, now=NOW)
        self.assertEqual(raised.exception.code, "duplicate_assignment")
        self.assertEqual(TaskPlannerEntry.query.one().status, "draft")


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
        response = self.client.post("/api/task-batch/preview", json={"text": "x"})
        self.assertEqual(response.get_json()["error"], "csrf")

    def test_template_and_preview_commit_round_trip(self):
        self.login()
        boot = self.bootstrap()
        self.assertEqual(boot["today"], beijing_now().date().isoformat())
        template = self.client.get("/api/task-batch/template.csv")
        self.assertTrue(template.get_data(as_text=True).startswith("﻿学生,日期,类型,内容"))
        headers = {"X-CSRF-Token": boot["csrf_token"]}
        tomorrow = (beijing_now().date() + timedelta(days=1)).isoformat()
        body = {"text": "合成学生甲\t明天\t阅读\t剑18 T2 P1", "default_date": "", "choices": {},
                "request_key": boot["request_key"]}
        preview = self.client.post("/api/task-batch/preview", json=body, headers=headers).get_json()["preview"]
        self.assertEqual(preview["rows"][0]["status"], "ok")
        self.assertNotIn("_spec", preview["rows"][0])
        stale = self.client.post("/api/task-batch/commit", headers=headers,
                                 json=dict(body, preview_hash="0" * 64))
        self.assertEqual((stale.status_code, stale.get_json()["error"]), (409, "preview_changed"))
        self.assertIn("preview", stale.get_json())
        done = self.client.post("/api/task-batch/commit", headers=headers,
                                json=dict(body, preview_hash=preview["preview_hash"])).get_json()
        self.assertEqual(done["summary"]["published"], 1)
        self.assertEqual(Task.query.one().date, tomorrow)


if __name__ == "__main__":
    unittest.main()
