"""Daily follow-up board on synthetic data; no production data or network."""

import base64
import csv
import io
from datetime import date, datetime, timedelta
from unittest.mock import patch

from flask import g

from api.followup import followup_bp
from models import SpeakingSession, Task, User, db
from models_followup import FollowupDay, FollowupLog, FollowupRoutine, FollowupStudent
from services import followup_board as board
from services import followup_import as importer
from services.task_date_gate import beijing_now
from tests.task_progress_support import NOW, ProgressFixture

DAY = NOW.date()  # Tuesday 2026-12-01
SHEET = (
    '学生\t今日任务\t昨日任务完成情况\t盯催状态\t特殊备注\t备注\t学生目标\t"考试\n大概日期"\n'
    "合成学生甲\t每天30个词+一个精听\t完成\t无需\t12.1 本周作文1/2\t周末才来\t6.5\t12月中旬\n"
    "合成学生乙\t听力part1和阅读交替\t未完成\t已提醒\t\t\t\t\n"
    "不存在的人\t随便\t\t\t\t\t\t\n"
    "\t星期天\t\t\t\t\t\t\n"
    "\t1.每天10点提醒合成学生甲来自习\t\t\t\t\t\t\n"
    "\t2.每天17:30左右提醒未完成任务的学生\t\t\t\t\t\t\n"
    "\t3.周五到周末记得给模考电脑充电\t\t\t\t\t\t\n"
    "\t4.精听布置记得选句子范围\t\t\t\t\t\t\n"
    "学习系统\thttps://example.invalid/tasks\t\t\t\t\t\t\n"
)


class FollowupFixture(ProgressFixture):
    def setUp(self):
        super().setUp()
        self.app.register_blueprint(followup_bp)
        self.schedule = patch("services.followup_schedule.lessons", return_value=None)
        self.schedule.start()
        for position, profile in enumerate((self.alpha, self.beta), start=1):
            db.session.add(
                FollowupStudent(student_id=profile.id, position=position, updated_by=self.staff_id)
            )
        self.other_staff = User(
            username="synthetic-staff-2", display_name="助教乙", password_hash="x", role="assistant"
        )
        db.session.add(self.other_staff)
        db.session.commit()

    def tearDown(self):
        self.schedule.stop()
        super().tearDown()

    def task(self, profile, day, status="pending", passage=1, test=2):
        task = self.assign(
            profile,
            "reading_passage",
            self.reading(test, passage),
            day.isoformat(),
            f"t-{profile.id}-{day}-{test}-{passage}",
        )
        task.status = status
        db.session.commit()
        return task

    def row(self, data, profile):
        return next(r for r in data["rows"] if r["student_id"] == profile.id)

    def mark(self, profile, field, value, expected, actor=None, day=DAY):
        return board.update_day(
            profile.id, day.isoformat(), field, value, expected, actor or self.staff_id, now=NOW
        )


class BoardTest(FollowupFixture):
    def test_auto_columns_from_tasks_speaking_and_schedule(self):
        self.task(self.alpha, DAY - timedelta(days=1), "completed", passage=1)
        self.task(self.alpha, DAY - timedelta(days=1), "pending", passage=2)
        self.task(self.alpha, DAY, "pending", passage=3)
        self.task(self.beta, DAY, "completed", passage=1, test=3)
        db.session.add(
            SpeakingSession(
                student_id=self.beta.id,
                part="part1",
                question="q",
                created_at=datetime(2026, 12, 1, 3, 0),
            )
        )  # 11:00 Beijing
        db.session.commit()
        lessons = [
            {
                "start": "14:00",
                "course": "雅思听力",
                "names": ["合成学生乙"],
                "scheduler_ids": set(),
            }
        ]
        with patch(
            "services.followup_schedule.lessons", side_effect=lambda d: lessons if d == DAY else []
        ):
            data = board.board(DAY.isoformat(), self.staff_id, now=NOW)
        alpha, beta = self.row(data, self.alpha), self.row(data, self.beta)
        self.assertEqual(
            (alpha["yesterday"]["label"], alpha["yesterday"]["done"], alpha["yesterday"]["total"]),
            ("部分完成", 1, 2),
        )
        self.assertEqual(alpha["today"]["label"], "未完成")
        self.assertEqual(alpha["week"], [{"name": "阅读", "done": 1, "total": 3}])
        self.assertEqual((beta["today"]["label"], beta["yesterday"]["label"]), ("完成", "无任务"))
        self.assertTrue(beta["speaking_in_system"])
        self.assertFalse(alpha["speaking_in_system"])
        self.assertEqual(beta["lessons_today"], [{"start": "14:00", "course": "雅思听力"}])
        self.assertTrue(data["schedule_available"])
        self.assertEqual(data["alerts"]["unfinished_not_reminded"], ["合成学生甲"])
        self.assertEqual(
            data["summary"], {"students": 2, "done": 1, "unfinished": 1, "reminded": 0, "came": 0}
        )

    def test_marks_carry_author_time_and_refuse_stale_overwrites(self):
        self.task(self.alpha, DAY, "pending")
        self.mark(self.alpha, "reminded", True, None)
        with self.assertRaises(board.FollowupError) as raised:
            self.mark(self.alpha, "reminded", True, None, actor=self.other_staff.id)
        self.assertEqual(raised.exception.status, 409)
        self.assertEqual(raised.exception.current["by"], "synthetic-0")
        data = board.board(DAY.isoformat(), self.staff_id, now=NOW)
        reminded = self.row(data, self.alpha)["reminded"]
        self.assertEqual((reminded["value"], reminded["by"]), (True, "synthetic-0"))
        self.assertEqual(data["alerts"]["unfinished_not_reminded"], [])
        self.mark(self.alpha, "note", "家长说今晚补", "", actor=self.other_staff.id)
        with self.assertRaises(board.FollowupError):
            self.mark(self.alpha, "note", "另一个人写的", "")
        self.mark(self.alpha, "came", True, None)
        self.mark(self.alpha, "came", None, True)
        record = FollowupDay.query.filter_by(student_id=self.alpha.id, day=DAY).one()
        self.assertEqual(
            (record.note, record.note_by, record.came), ("家长说今晚补", self.other_staff.id, None)
        )
        self.assertEqual(FollowupLog.query.filter_by(student_id=self.alpha.id).count(), 4)
        tomorrow = board.board((DAY + timedelta(days=1)).isoformat(), self.staff_id, now=NOW)
        self.assertEqual(self.row(tomorrow, self.alpha)["previous_note"]["text"], "家长说今晚补")
        self.assertEqual(self.row(tomorrow, self.alpha)["previous_note"]["by"], "助教乙")

    def test_tomorrow_schedule_failure_is_not_no_class(self):
        lessons = [
            {
                "start": "09:00",
                "course": "雅思阅读",
                "names": ["合成学生甲"],
                "scheduler_ids": set(),
            }
        ]
        with patch(
            "services.followup_schedule.lessons",
            side_effect=lambda d: lessons if d == DAY else None,
        ):
            data = board.board(DAY.isoformat(), self.staff_id, now=NOW)
        self.assertTrue(data["schedule_available"])
        self.assertFalse(data["schedule_tomorrow_available"])
        self.assertIsNone(data["alerts"]["classes_tomorrow"])
        self.assertEqual(self.row(data, self.alpha)["lessons_today"][0]["course"], "雅思阅读")

    def test_reminded_but_unfinished_stays_in_follow_up_and_can_be_reminded_again(self):
        self.task(self.alpha, DAY, "pending")
        self.mark(self.alpha, "reminded", True, None)
        alerts = board.board(DAY.isoformat(), self.staff_id, now=NOW)["alerts"]
        self.assertEqual(alerts["unfinished_not_reminded"], [])
        self.assertEqual(
            [(r["name"], r["by"]) for r in alerts["unfinished_reminded"]],
            [("合成学生甲", "synthetic-0")],
        )
        self.mark(self.alpha, "reminded", True, True, actor=self.other_staff.id)
        alerts = board.board(DAY.isoformat(), self.staff_id, now=NOW)["alerts"]
        self.assertEqual(alerts["unfinished_reminded"][0]["by"], "助教乙")
        self.assertEqual(
            [log.new_value for log in FollowupLog.query.filter_by(field="reminded")],
            ["已标记", "再次提醒"],
        )

    def test_past_day_shows_status_as_seen_that_day_and_later_completion(self):
        task = self.task(self.alpha, DAY, "pending")
        board.board(DAY.isoformat(), self.staff_id, now=NOW)  # someone looks at 10:00
        record = FollowupDay.query.filter_by(student_id=self.alpha.id, day=DAY).one()
        first_seen = record.seen_at
        self.assertEqual((record.seen_label, record.seen_done, record.seen_total), ("未完成", 0, 1))
        board.board(DAY.isoformat(), self.staff_id, now=NOW + timedelta(minutes=1))
        db.session.expire_all()
        self.assertEqual(
            FollowupDay.query.filter_by(student_id=self.alpha.id, day=DAY).one().seen_at,
            first_seen,
        )  # unchanged and fresh: no write on every poll
        task.status = "completed"  # student finishes the next morning
        db.session.commit()
        later = NOW + timedelta(days=1)
        data = board.board((DAY + timedelta(days=1)).isoformat(), self.staff_id, now=later)
        yesterday = self.row(data, self.alpha)["yesterday"]
        self.assertEqual(yesterday["seen"]["label"], "未完成")
        self.assertEqual((yesterday["label"], yesterday["later"]), ("完成", "后来补完"))
        beta = self.row(data, self.beta)["yesterday"]
        self.assertEqual((beta["seen"]["label"], beta["later"]), ("无任务", None))
        past = board.board(DAY.isoformat(), self.staff_id, now=later)
        self.assertEqual(self.row(past, self.alpha)["today"]["later"], "后来补完")
        days = board.history(self.alpha.id, self.staff_id, 7, now=later)["days"]
        self.assertEqual(
            (days[1]["tasks"]["seen"]["label"], days[1]["tasks"]["later"]), ("未完成", "后来补完")
        )
        self.assertNotIn("seen", days[0]["tasks"])  # today is live
        self.assertIsNone(days[2]["tasks"]["seen"])  # nobody looked that day

    def _race(self, call):
        """Both requests pass their checks before either writes (forced interleaving)."""
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier, BrokenBarrierError

        barrier, real = Barrier(2), board.utcnow_naive
        db.session.remove()

        def stamp():
            try:
                barrier.wait(timeout=1)
            except BrokenBarrierError:
                pass
            return real()

        def worker(index):
            with self.app.app_context():
                try:
                    call(index)
                    return "ok"
                except board.FollowupError as error:
                    return error.status
                finally:
                    db.session.remove()

        with patch.object(board, "utcnow_naive", stamp):
            with ThreadPoolExecutor(max_workers=2) as pool:
                return sorted(pool.map(worker, range(2)), key=str)

    def test_true_concurrent_same_cell_saves_one_wins(self):
        staff = (self.staff_id, self.other_staff.id)
        alpha_id = self.alpha.id
        results = self._race(
            lambda i: board.update_day(
                alpha_id, DAY.isoformat(), "note", f"版本{i}", "", staff[i], now=NOW
            )
        )
        self.assertEqual(results, [409, "ok"])
        self.assertEqual(FollowupLog.query.filter_by(field="note").count(), 1)
        results = self._race(
            lambda i: board.update_profile(alpha_id, "long_note", f"备注{i}", "", staff[i])
        )
        self.assertEqual(results, [409, "ok"])

    def test_categories_use_resource_fields_before_text(self):
        reading = self.task(self.alpha, DAY)
        self.assertEqual(
            (reading.listening_resource_type, board.category(reading)), ("intensive", "阅读")
        )
        custom = Task(
            date=DAY.isoformat(),
            student_name=self.alpha.full_name,
            category="雅思-听力",
            detail="剑5 精听",
            status="pending",
            created_by=self.staff_id,
        )
        self.assertEqual(board.category(custom), "精听")
        custom.listening_exercise_id, custom.listening_resource_type = (
            "ielts5_test1",
            "cambridge_test",
        )
        self.assertEqual(board.category(custom), "听力")
        self.assertEqual(board.category(Task(category="四级词汇巩固", detail="Day3")), "词汇")
        self.assertEqual(board.category(Task(category="其它", detail="整理错题")), "其他")

    def test_edit_windows_and_validation(self):
        with self.assertRaises(board.FollowupError):
            self.mark(self.alpha, "note", "x", "", day=DAY - timedelta(days=8))
        board.board((DAY - timedelta(days=30)).isoformat(), self.staff_id, now=NOW)
        with self.assertRaises(board.FollowupError):
            board.board((DAY - timedelta(days=61)).isoformat(), self.staff_id, now=NOW)
        for field, value in (("unknown", True), ("reminded", "yes")):
            with self.assertRaises(board.FollowupError):
                self.mark(self.alpha, field, value, None)
        with self.assertRaises(board.FollowupError) as raised:
            board.update_day(
                self.gone.id, DAY.isoformat(), "came", True, None, self.staff_id, now=NOW
            )
        self.assertEqual(raised.exception.status, 404)

    def test_profile_fields_exam_alert_and_history(self):
        board.update_profile(self.alpha.id, "rule_text", "每天50个词", "", self.staff_id)
        with self.assertRaises(board.FollowupError):
            board.update_profile(self.alpha.id, "rule_text", "别人的版本", "", self.other_staff.id)
        board.update_profile(
            self.alpha.id, "exam_date", (DAY + timedelta(days=10)).isoformat(), "", self.staff_id
        )
        with self.assertRaises(board.FollowupError):
            board.update_profile(
                self.alpha.id,
                "exam_date",
                "12/20",
                (DAY + timedelta(days=10)).isoformat(),
                self.staff_id,
            )
        with self.assertRaises(board.FollowupError):
            board.update_profile(self.alpha.id, "goal", "x" * 201, "", self.staff_id)
        data = board.board(DAY.isoformat(), self.staff_id, now=NOW)
        self.assertEqual(self.row(data, self.alpha)["profile"]["rule_text"], "每天50个词")
        self.assertEqual(
            data["alerts"]["exams_soon"],
            [{"name": "合成学生甲", "date": "2026-12-11", "days_left": 10}],
        )
        self.mark(self.alpha, "note", "今天请假", "")
        history = board.history(self.alpha.id, self.staff_id, 7, now=NOW)
        self.assertEqual(len(history["days"]), 7)
        self.assertEqual(history["days"][0]["note"]["text"], "今天请假")
        self.assertEqual(
            {c["label"] for c in history["changes"]}, {"今日任务", "考试日期", "特殊备注"}
        )

    def test_roster_and_routines(self):
        board.roster_change("remove", self.beta.id, self.staff_id)
        self.assertEqual(
            [r["name"] for r in board.board(None, self.staff_id, now=NOW)["rows"]], ["合成学生甲"]
        )
        board.roster_change("add", self.beta.id, self.staff_id)
        self.assertEqual(len(board.board(None, self.staff_id, now=NOW)["rows"]), 2)
        with self.assertRaises(ValueError):
            board.roster_change("add", self.gone.id, self.staff_id)
        daily = board.save_routine(
            {"title": "17:30 提醒未完成", "time_label": "17:30"}, self.staff_id
        )
        weekend = board.save_routine(
            {"title": "给模考电脑充电", "weekdays": [4, 5, 6]}, self.staff_id
        )
        board.save_routine({"title": "精听记得选句子范围", "kind": "guide"}, self.staff_id)
        board.save_routine(
            {"title": "排课系统", "kind": "link", "url": "https://example.invalid"}, self.staff_id
        )
        with self.assertRaises(board.FollowupError):
            board.save_routine(
                {"title": "坏链接", "kind": "link", "url": "javascript:alert(1)"}, self.staff_id
            )
        board.check_routine(daily.id, DAY.isoformat(), True, self.other_staff.id, now=NOW)
        data = board.board(DAY.isoformat(), self.staff_id, now=NOW)
        items = {r["title"]: r for r in data["routines"]}
        self.assertEqual(items["17:30 提醒未完成"]["done"]["by"], "助教乙")
        self.assertFalse(items["给模考电脑充电"]["today"])
        self.assertEqual([g_["title"] for g_ in data["guides"]], ["精听记得选句子范围"])
        self.assertEqual([link["title"] for link in data["links"]], ["排课系统"])
        with self.assertRaises(board.FollowupError):
            board.check_routine(
                weekend.id, (DAY - timedelta(days=9)).isoformat(), True, self.staff_id, now=NOW
            )
        board.check_routine(daily.id, DAY.isoformat(), False, self.staff_id, now=NOW)
        self.assertIsNone(
            {
                r["title"]: r
                for r in board.board(DAY.isoformat(), self.staff_id, now=NOW)["routines"]
            }["17:30 提醒未完成"]["done"]
        )


class ImportTest(FollowupFixture):
    def setUp(self):
        super().setUp()
        FollowupStudent.query.delete()
        db.session.commit()

    def test_parse_routines_links_and_unmatched(self):
        students, routines, links, ignored = importer.parse(
            importer.read_source({"text": SHEET})[1]
        )
        self.assertEqual([s["name"] for s in students], ["合成学生甲", "合成学生乙", "不存在的人"])
        self.assertEqual(
            [(r["time_label"], r["weekdays"], r["kind"]) for r in routines],
            [
                ("10:00", [], "task"),
                ("17:30", [], "task"),
                ("", [4, 5, 6], "task"),
                ("", [], "guide"),
            ],
        )
        self.assertEqual(
            links, [{"row": 10, "title": "学习系统", "url": "https://example.invalid/tasks"}]
        )
        self.assertEqual(ignored, [{"row": 5, "text": "星期天"}])
        self.assertEqual(students[0]["exam_note"], "12月中旬")

    def test_preview_commit_and_repeat(self):
        preview = importer.preview({"text": SHEET}, self.staff_id, now=NOW)
        self.assertEqual(
            {s["name"]: s["status"] for s in preview["students"]},
            {"合成学生甲": "new", "合成学生乙": "new", "不存在的人": "unmatched"},
        )
        self.assertEqual(FollowupStudent.query.count(), 0)
        with self.assertRaises(board.FollowupError):
            importer.commit({"text": SHEET}, "0" * 64, self.staff_id, now=NOW)
        result = importer.commit({"text": SHEET}, preview["preview_hash"], self.staff_id, now=NOW)
        self.assertEqual(
            result["applied"], {"students": 2, "notes": 1, "routines": 4, "links": 1}
        )  # pasted = today
        alpha = FollowupStudent.query.filter_by(student_id=self.alpha.id).one()
        self.assertEqual(
            (alpha.rule_text, alpha.long_note, alpha.goal, alpha.exam_note),
            ("每天30个词+一个精听", "周末才来", "6.5", "12月中旬"),
        )
        again = importer.preview({"text": SHEET}, self.staff_id, now=NOW)
        self.assertEqual(again["summary"]["update"] + again["summary"]["new"], 0)
        self.assertEqual(again["summary"]["routines_new"], 0)
        board.update_profile(
            self.alpha.id, "rule_text", "老师改过的", "每天30个词+一个精听", self.staff_id
        )
        keep = importer.preview({"text": SHEET, "overwrite": False}, self.staff_id, now=NOW)
        self.assertEqual(
            {s["name"]: s["status"] for s in keep["students"]}["合成学生甲"], "unchanged"
        )
        sync = importer.preview({"text": SHEET}, self.staff_id, now=NOW)
        self.assertEqual(
            {s["name"]: s["changes"] for s in sync["students"] if s["student_id"]}["合成学生甲"],
            ["rule_text"],
        )

    def test_stale_preview_cannot_overwrite_newer_edits(self):
        first = importer.preview({"text": SHEET}, self.staff_id, now=NOW)
        importer.commit({"text": SHEET}, first["preview_hash"], self.staff_id, now=NOW)
        board.update_profile(self.alpha.id, "long_note", "同事刚写的", "周末才来", self.staff_id)
        stale = importer.preview({"text": SHEET}, self.staff_id, now=NOW)
        board.update_profile(
            self.alpha.id, "long_note", "同事又改了", "同事刚写的", self.other_staff.id
        )
        with self.assertRaises(board.FollowupError) as raised:
            importer.commit({"text": SHEET}, stale["preview_hash"], self.staff_id, now=NOW)
        self.assertEqual(raised.exception.code, "preview_changed")
        row = FollowupStudent.query.filter_by(student_id=self.alpha.id).one()
        self.assertEqual(row.long_note, "同事又改了")
        note = importer.preview({"text": SHEET}, self.staff_id, now=NOW)
        self.mark(self.alpha, "note", "今天新情况", "12.1 本周作文1/2", actor=self.other_staff.id)
        with self.assertRaises(board.FollowupError):
            importer.commit({"text": SHEET}, note["preview_hash"], self.staff_id, now=NOW)
        routine = importer.preview({"text": SHEET}, self.staff_id, now=NOW)
        board.save_routine({"title": "同事新加的事项"}, self.other_staff.id)
        with self.assertRaises(board.FollowupError):
            importer.commit({"text": SHEET}, routine["preview_hash"], self.staff_id, now=NOW)

    def test_import_only_selected_trial_students(self):
        preview = importer.preview({"text": SHEET}, self.staff_id, now=NOW)
        none = importer.commit(
            {"text": SHEET, "only": []}, preview["preview_hash"], self.staff_id, now=NOW
        )
        self.assertEqual((none["applied"]["students"], none["applied"]["routines"]), (0, 4))
        self.assertEqual(FollowupStudent.query.count(), 0)
        preview = importer.preview({"text": SHEET}, self.staff_id, now=NOW)
        result = importer.commit(
            {"text": SHEET, "only": [self.beta.id]}, preview["preview_hash"], self.staff_id, now=NOW
        )
        self.assertEqual((result["applied"]["students"], result["applied"]["notes"]), (1, 0))
        self.assertEqual(
            [r.student_id for r in FollowupStudent.query.filter_by(active=True)], [self.beta.id]
        )
        with self.assertRaises(board.FollowupError):
            importer.commit(
                {"text": SHEET, "only": [self.gone.id]},
                importer.preview({"text": SHEET}, self.staff_id, now=NOW)["preview_hash"],
                self.staff_id,
                now=NOW,
            )

    def test_xlsx_newest_sheet_and_day_notes(self):
        from openpyxl import Workbook

        book = Workbook()
        book.active.title = DAY.strftime("%Y-%-m-%-d")
        for line in csv.reader(io.StringIO(SHEET), delimiter="\t"):
            book.active.append(line)
        old = book.create_sheet("2026-11-01")
        old.append(["没有表头"])
        buffer = io.BytesIO()
        book.save(buffer)
        payload = {"file_b64": base64.b64encode(buffer.getvalue()).decode()}
        preview = importer.preview(payload, self.staff_id, now=NOW)
        self.assertEqual(
            (preview["sheet"], preview["sheet_day"], preview["notes_allowed"]),
            ("2026-12-1", "2026-12-01", True),
        )
        importer.commit(payload, preview["preview_hash"], self.staff_id, now=NOW)
        note = FollowupDay.query.filter_by(student_id=self.alpha.id, day=DAY).one()
        self.assertEqual(note.note, "12.1 本周作文1/2")
        with self.assertRaises(board.FollowupError):
            importer.read_source({"file_b64": base64.b64encode(b"not a workbook").decode()})
        with self.assertRaises(board.FollowupError):
            importer.read_source({"file_b64": "%%%"})

    def test_overwrite_mirrors_routine_list(self):
        board.save_routine({"title": "旧的事项"}, self.staff_id)
        preview = importer.preview({"text": SHEET}, self.staff_id, now=NOW)
        importer.commit({"text": SHEET}, preview["preview_hash"], self.staff_id, now=NOW)
        titles = {r.title for r in FollowupRoutine.query.filter_by(active=True)}
        self.assertNotIn("旧的事项", titles)
        self.assertIn("精听布置记得选句子范围", titles)


class RouteTest(FollowupFixture):
    def login(self, user_id=None):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user_id or self.staff_id)
            session["_fresh"] = True
        g.pop("_login_user", None)

    def test_staff_only_csrf_and_round_trip(self):
        self.assertEqual(self.client.get("/api/followup/board").status_code, 401)
        page = self.client.get("/followup")
        self.assertEqual(
            (page.status_code, page.headers["Location"]), (302, "/login?next=/followup")
        )
        self.login(self.student_user_id)
        self.assertEqual(self.client.get("/api/followup/board").status_code, 403)
        self.login()
        response = self.client.get("/api/followup/board")
        data = response.get_json()
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")
        self.assertEqual(data["date"], beijing_now().date().isoformat())
        self.assertEqual(self.client.post("/api/followup/day", json={}).get_json()["error"], "csrf")
        headers = {"X-CSRF-Token": data["csrf_token"]}
        body = {
            "student_id": self.alpha.id,
            "date": data["date"],
            "field": "came",
            "value": True,
            "expected": None,
        }
        self.assertTrue(
            self.client.post("/api/followup/day", json=body, headers=headers).get_json()["ok"]
        )
        conflict = self.client.post("/api/followup/day", json=body, headers=headers)
        self.assertEqual((conflict.status_code, conflict.get_json()["error"]), (409, "conflict"))
        self.assertEqual(conflict.get_json()["current"]["value"], True)
        students = self.client.get("/api/followup/students").get_json()["students"]
        self.assertIn("合成学生甲", [s["name"] for s in students])
        preview = self.client.post(
            "/api/followup/import/preview", json={"text": SHEET}, headers=headers
        ).get_json()
        self.assertEqual(preview["preview"]["summary"]["matched"], 2)
        history = self.client.get(f"/api/followup/history/{self.alpha.id}").get_json()
        self.assertEqual(history["name"], "合成学生甲")
        self.assertEqual(Task.query.count(), 0)
        self.assertIsInstance(date.fromisoformat(data["today"]), date)
