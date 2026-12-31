"""The look at a server before the web practice release: who and what the new rules shut out."""

import contextlib
import gzip
import io
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from models import (
    ClassFeedback,
    ParentStudentLink,
    PlanItem,
    QuestionTypePracticeAttempt,
    StudentProfile,
    StudyPlan,
    User,
    WritingTypingAttempt,
    db,
)
from scripts import check_practice_release as check
from services import practice_access
from services.task_date_gate import beijing_today
from tests import test_check_mock_exam_release as first

ROOT = Path(__file__).resolve().parents[1]
STEPS = ROOT / "docs/reviews/web-practice-release-20261224/README.md"
BEFORE = """\
SECRET_KEY = os.environ.get("SECRET_KEY", "never-shown-public-key")
CLASSROOM_PASSCODE = os.environ.get("CLASSROOM_PASSCODE", "never-shown-public-code")
VOCABULARY = _env_bool("PRACTICE_VOCABULARY_WEB_ENABLED")
"""
AFTER = f"""{BEFORE}
DESK = os.environ.get("PRACTICE_DESK_ENABLED") == "1"
REPLACEMENT = _env_bool("MOCK_EXAM_REPLACEMENT_ENABLED")
"""
SECRET = "SECRET_KEY=never-shown-1\0"
WECHAT = "WECHAT_SECRET=never-shown-2\0"
PASSCODE = "CLASSROOM_PASSCODE=never-shown-3"
IPAD, PHONE = "Mozilla/5.0 (iPad)", "Mozilla/5.0 (iPhone) MicroMessenger miniProgram"
SITE, WECHAT_PAGE = "https://studytracker.xin", "https://servicewechat.com/wx00/105/page-frame.html"
MARK = "look-synthetic"
VISIT = (0, f"GET /login?{MARK}", "-", "curl/8")  # what the steps do right before each look
CURL = """\
#!/bin/sh
for asked; do :; done
at=$(LC_ALL=C date '+%d/%b/%Y:%H:%M:%S %z')
printf '127.0.0.1 - - [%s] "GET %s HTTP/2.0" 200 5 "-" "curl"\\n' "$at" "${{asked#{site}}}" >> {log}
"""
WHO_IS_THERE, WHO_WAS_THERE = "现在有没有人在做题", "在网页上交过作业的学生有没有数全"


def day(days):
    return (beijing_today() + timedelta(days=days)).isoformat()


class PracticeReleaseTest(first.Server):
    """A server as it is after the mock exam release, without what the practice release adds."""

    check = check

    def setUp(self):
        super().setUp()
        for text, name in ((BEFORE, "base"), (AFTER, "release")):
            (self.server / "config.py").write_text(text)
            setattr(self, name, self.commit())
        first.git(self.server, "checkout", "-q", "--detach", self.base)
        self.running(environ=SECRET + WECHAT + PASSCODE)
        self.hours_ago(3)
        self.log = self.s.root / "log" / "access.log"
        self.log.parent.mkdir()
        self.seen(VISIT)
        self.sql("DROP TABLE practice_round", "DROP TABLE practice_qr_login")
        self.sql("DROP TABLE classroom_grant")
        with closing(sqlite3.connect(self.database)) as connection, connection:
            columns = [row[1] for row in connection.execute("PRAGMA table_info(task)")]
            columns.remove("practice_student_id")
            connection.execute("ALTER TABLE task RENAME TO task_after")
            connection.execute(f"CREATE TABLE task AS SELECT {', '.join(columns)} FROM task_after")
            connection.execute("DROP TABLE task_after")

    def start(self):
        """What the first start of the new code does to the database, and nothing else."""
        self.sql(
            "ALTER TABLE task ADD COLUMN practice_student_id INTEGER",
            f"CREATE INDEX {practice_access.OWNER_INDEX} ON task (practice_student_id)"
            " WHERE practice_student_id IS NOT NULL",
        )
        with self.s.app.app_context():
            for model in check.ADDED:
                model.__table__.create(db.engine)
        first.git(self.server, "checkout", "-q", "--detach", self.release)

    def seen(self, *requests, name="access.log", since=400):
        """Requests as nginx writes them down: (hours ago, request, page, browser, status)."""
        lines = []
        for hours, request, page, browser, *status in [(since, "GET /", "-", IPAD), *requests]:
            at = datetime.now(timezone(timedelta(hours=8))) - timedelta(hours=hours)
            lines.append(
                f'192.0.2.7 - - [{at:%d/%b/%Y:%H:%M:%S %z}] "{request} HTTP/2.0" '
                f'{(status or [200])[0]} 5 "{page}" "{browser}"\n'
            )
        text = "".join(lines).encode()
        path = self.log.with_name(name)
        path.write_bytes(gzip.compress(text) if name.endswith(".gz") else text)

    def look(self, status, *options, log=True, **changed):
        more = ("--log", f"{self.log}*", "--mark", MARK) if log else ()
        said = super().look(status, *options, *more, **changed)
        self.assertNotIn("192.0.2.7", said)
        self.assertNotIn("token", said)
        return said

    def student(self, name, password="hash", role=User.ROLE_STUDENT, active=True, **more):
        """(profile id, account id). No account at all with ``password=None``."""
        with self.s.app.app_context():
            user = None
            if password is not None:
                user = User(username=name, password_hash=password, role=role, is_active=active)
                db.session.add(user)
                db.session.flush()
            profile = StudentProfile(full_name=name, user_id=user and user.id, **more)
            db.session.add(profile)
            db.session.commit()
            return profile.id, user and user.id

    def task(self, name, when=0, item=None, **fields):
        """The columns of the old table, so without the ORM."""
        fields = {"student_name": name, "date": day(when), "plan_item_id": item, **fields}
        with closing(sqlite3.connect(self.database)) as connection, connection:
            [number] = connection.execute("SELECT coalesce(max(id), 0) + 1 FROM task").fetchone()
            names = ", ".join(["id", *fields])
            marks = ", ".join("?" * (len(fields) + 1))
            connection.execute(
                f"INSERT INTO task ({names}) VALUES ({marks})", [number, *fields.values()]
            )
        return number

    # ---- The server ----

    def test_a_server_which_is_ready(self):
        said = self.look(0)
        self.assertIn(first.CLEAN, said)
        self.assertIn("两张新表已经建好", said)  # those of the mock exam release
        self.assertIn(
            "现在没有：classroom_grant、practice_round、practice_qr_login、"
            "task.practice_student_id、ix_task_practice_student_id。",
            said,
        )
        self.assertIn("新功能都没有打开", said)
        self.assertIn("两小时内没有人打开过卷子", said)
        self.assertIn("最近 60 天，0 名学生在网页上做过练习", said)
        self.assertIn("今天和以后的作业一共 0 份", said)

    def test_what_the_start_should_have_added(self):
        self.start()
        self.assertIn("都已经在了", self.look(0))
        self.sql(f"DROP INDEX {practice_access.OWNER_INDEX}", "DROP TABLE practice_qr_login")
        self.sql("ALTER TABLE practice_round DROP COLUMN material_version")
        said = self.look(1)
        self.assertIn(
            "还缺：practice_round.material_version、practice_qr_login、"
            "ix_task_practice_student_id。",
            said,
        )

    def test_the_mock_exam_release_comes_first(self):
        """The numbers are of use all the same."""
        self.sql("DROP TABLE mock_exam_binding", "DROP TABLE mock_exam_paper_copy")
        first.git(self.server, "checkout", "-q", "--detach", f"{self.base}~1")
        said = self.look(1)
        self.assertIn(f"不是上线前的 {self.base[:8]}", said)
        self.assertIn("还没有建：mock_exam_paper_copy、mock_exam_binding", said)
        self.assertIn("0 条家长绑定", said)

    def test_settings(self):
        for given, text in (
            (SECRET + WECHAT, "没有设置课堂口令"),
            (
                SECRET + WECHAT + "CLASSROOM_PASSCODE=never-shown-public-code",
                "还是公开代码里的那个",
            ),
            (SECRET + WECHAT + "CLASSROOM_PASSCODE=short", "至少要 8 个字符"),
            (WECHAT + PASSCODE, "SECRET_KEY 没有设置"),
            (WECHAT + "SECRET_KEY=never-shown-public-key\0" + PASSCODE, "SECRET_KEY 没有设置"),
            (SECRET + WECHAT + "PRACTICE_DESK_ENABLED=1\0" + PASSCODE, "：PRACTICE_DESK_ENABLED。"),
        ):
            with self.subTest(given=given):
                self.running(environ=given)
                self.assertIn(text, self.look(1))
        self.running(environ=SECRET + "PRACTICE_VOCABULARY_WEB_ENABLED=1\0" + PASSCODE)
        self.assertIn("？ 微信小程序密钥用的是公开代码里的那个", self.look(0))
        said = self.look(1, pid=0)  # where the site cannot be confirmed, nothing else is said
        self.assertIn("读不到正在运行的网站（进程 0）", said)
        self.assertNotIn("设置", said)

    def test_settings_in_the_file_of_the_site(self):
        """See config.py: what the service is started with counts first, then this file."""
        self.running(environ=SECRET + "CLASSROOM_PASSCODE=never-shown-public-code")
        (self.server / ".env").write_text(f"# note\nWECHAT_SECRET='never-shown-2'\n{PASSCODE}\n")
        said = self.look(1)
        self.assertIn("课堂口令还是公开代码里的那个", said)
        self.assertNotIn("微信小程序密钥", said)
        self.running(environ=SECRET)
        self.assertIn("课堂口令已经设置", self.look(0))

    def test_the_new_settings_of_the_real_code(self):
        names = set(check.SETTING.findall((ROOT / "config.py").read_text(encoding="utf-8")))
        for name in ("DESK", "INSTALL", "QR_LOGIN", "APP_UI_V2", "APP_READING_V2"):
            self.assertIn(f"PRACTICE_{name}_ENABLED", names)
        self.assertIn("MOCK_EXAM_REPLACEMENT_ENABLED", names)

    # ---- Who will have to sign in ----

    def test_students_who_cannot_sign_in(self):
        name = "Synthetic Student {}".format
        _, ready = self.student(name("a"))
        _, wechat = self.student(name("b"), password="N/A")
        alone, _ = self.student(name("c"), password=None)
        _, stopped = self.student(name("d"), active=False)
        _, teacher = self.student(name("e"), role=User.ROLE_TEACHER)
        self.student(name("f"), password="N/A")  # only in the mini program
        self.task(name("f"), note="老师布置")
        self.task(name("a"), when=-3, note="网页端自主阅读整套练习")
        self.task(name("b"), when=-3, note="网页端自主听力机经练习")
        self.task(name("b"), when=-90, note="网页端自主听力机经练习")
        self.task(name("gone"), when=-3, note="网页端自主听力整套练习")
        with self.s.app.app_context():
            now = datetime.utcnow()
            exam = {"subject": "reading", "standard_type": "x", "pace": "x", "snapshot_hash": "x"}
            for number, letter, days in ((901, "d", 3), (902, "f", 90)):
                row = QuestionTypePracticeAttempt(task_id=number, student_name=name(letter), **exam)
                row.started_at = now - timedelta(days=days)
                db.session.add(row)
            for profile, days in ((alone, 3), (self.profile_of(name("f")), 90)):
                row = WritingTypingAttempt(student_profile_id=profile, exercise_id="x", band="7")
                row.status, row.started_at = "completed", now - timedelta(days=days)
                db.session.add(row)
            db.session.commit()
        self.task(name("b"), reading_test_id="x")
        number = self.task(name("e"), when=-3, reading_test_id="x")
        page = f"{SITE}/reading/test/x?task_id={number}&token=t&passage=2"
        self.seen((30, "POST /api/reading/test/x/submit", page, IPAD), VISIT)
        said = self.look(1)
        self.assertIn("最近 60 天，5 名学生在网页上做过练习，", said)
        self.assertIn("其中 1 名能登录。", said)
        for state, where in (
            ("只有微信登录，没有网页密码", f"账号 {wechat}"),
            ("档案没有绑定账号", f"档案 {alone}"),
            ("账号已经停用", f"账号 {stopped}"),
            ("绑定的不是学生账号", f"账号 {teacher}"),
        ):
            self.assertIn(f"✗ 1 名上线后登录不了（{state}）：{where}\n", said)
        self.assertNotIn("？ 另有", said)
        self.assertIn("另有 1 个姓名没有对应的学生档案", said)
        self.assertIn("全部 7 份学生档案：", said)  # one of them is that of the exams
        self.assertIn("只有微信登录，没有网页密码 2 名", said)
        self.assertNotIn(f"：账号 {ready}\n", said)

    def profile_of(self, name):
        return StudentProfile.query.filter_by(full_name=name).one().id

    def test_homework_which_can_only_be_done_on_the_web(self):
        """Who has not been there yet will have to sign in all the same."""
        account = self.student("Synthetic Student a", password="N/A")[1]
        for fields in (
            {"grading_mode": "writing_practice"},
            {"grading_mode": "question_type_practice", "listening_resource_type": "jijing"},
            {"grading_mode": "reading_test", "reading_test_id": "ninefen_x"},
        ):
            for when, status in ((3, 1), (0, 1), (-59, 1), (-61, 0)):
                with self.subTest(fields=fields, when=when):
                    number = self.task("Synthetic Student a", when=when, **fields)
                    said = self.look(status)
                    self.assertIn(f"最近 60 天，{status} 名学生在网页上做过练习，或者有只能", said)
                    self.assertEqual(f"没有网页密码）：账号 {account}\n" in said, bool(status))
                    self.sql(f"DELETE FROM task WHERE id = {number}")

    def test_homework_which_the_mini_program_can_do_too(self):
        """Nobody knows where these students will do it. That does not stop the release."""
        account = self.student("Synthetic Student a", password="N/A")[1]
        self.student("Synthetic Student b")
        alone = self.student("Synthetic Student c", password=None)[0]
        test, sentences = {"reading_test_id": "x"}, {"listening_exercise_id": "x"}
        for fields, when, asked in (
            (test, 0, True),
            (test, 3, True),
            (sentences, 0, True),
            (test, -1, False),
            ({**test, "grading_mode": "reading_study"}, 0, False),
            ({**sentences, "listening_resource_type": "jijing"}, 0, False),
            ({"note": "x"}, 0, False),
        ):
            with self.subTest(fields=fields, when=when):
                for letter in "abc":
                    self.task(f"Synthetic Student {letter}", when=when, **fields)
                said = self.look(0)
                self.assertIn("最近 60 天，0 名学生", said)
                for text in (
                    f"没有网页密码）：账号 {account}。",
                    f"没有绑定账号）：档案 {alone}。",
                ):
                    self.assertEqual(text in said, asked)
                self.assertEqual(
                    said.count("  ？ 另有 1 名今天和以后有剑桥、阅读机经或精听作业"), 2 * asked
                )
                self.sql("DELETE FROM task")

    def test_homework_which_was_answered_on_the_web(self):
        """The mini program sends to the same address. Its students have an account already."""
        _, wechat = self.student("Synthetic Student b", password="N/A")
        number = self.task("Synthetic Student b", when=-3)
        submit = "POST /api/reading/test/x/submit"
        link = f"?task_id={number}&token=t"
        for request, page, browser, *status in (
            (submit, WECHAT_PAGE, PHONE),
            ("GET /api/reading/test/x", f"{SITE}/reading/test/x{link}", IPAD),
            (submit, f"{SITE}/reading/test/x{link}", IPAD, 403),
            (submit, f"{SITE}/reading/test/x", IPAD),
            # These two open by their link, with or without an account.
            ("POST /api/listening/jijing/x/submit", f"{SITE}/listening/jijing/x{link}", PHONE),
            ("POST /api/reading-study/attempts", f"{SITE}/reading/study/x{link}", PHONE),
        ):
            with self.subTest(request=request, page=page, status=status):
                self.seen((30, request, page, browser, *status), VISIT)
                self.assertIn("0 名学生在网页上做过练习", self.look(0))
        segment = f"POST /api/student/listening/task/{number}/segment/1"
        for request, page in (
            (submit, f"{SITE}/reading/test/x{link}&passage=1"),
            (submit, f"{SITE}/reading/jijing/x{link}"),
            (segment, f"{SITE}/listening/x{link}"),
            (submit, f"{SITE}/practice/sprint/reading/x{link}"),
            (
                f"POST /api/question-type-practice/task/{number}/submit",
                f"{SITE}/practice/question-types/task/{number}",
            ),
        ):
            with self.subTest(request=request):
                self.seen(VISIT)
                self.seen((30, request, page, IPAD), name="access.log.2.gz")
                self.assertIn(f"没有网页密码）：账号 {wechat}\n", self.look(1))

    # ---- Who is at work ----

    def test_papers_which_are_open(self):
        """An open page keeps the old code. The new server takes nothing from it without a login."""
        self.student("Synthetic Student a")
        self.assertEqual(self.task("Synthetic Student a"), 1)
        page = "/reading/test/x?task_id=1&token=t"
        opened = (1.5, f"GET {page}", "-", IPAD)
        self.seen(opened, VISIT)
        said = self.look(0)
        self.assertIn("没有交的卷子有 1 份，最近一次在 90 分钟前。", said)
        self.sql("UPDATE mock_exam SET is_active = 0")
        self.assertIn("✗ 两小时内打开过、之后没有交的卷子有 1 份", self.look(1, "--window"))
        submit = ("POST /api/reading/test/x/submit", SITE + page, IPAD)
        sound = ("GET /static/x.mp3", SITE + page, IPAD, 206)
        for others in (
            [(1.5, "GET /reading/tests", "-", IPAD)],
            [(3, *opened[1:])],
            [(1.5, *opened[1:], 403)],
            [opened, (1, *submit)],
            # Homework is of one student: this one has loaded the page again.
            [opened, (1.4, *opened[1:]), (1, *submit)],
            # Looking at the results, and listening once more.
            [opened, (1, *submit), (0.5, *sound)],
            # It was opened before the log begins.
            [(1.4, *sound), (1, *submit)],
            [(1, *submit), (0.5, *sound)],
        ):
            with self.subTest(others=others):
                self.seen(*others, VISIT)
                self.assertIn("两小时内没有人打开过卷子", self.look(0, "--window"))
        for others in (
            [(1.5, *opened[1:], 304)],
            [(1.5, *sound), opened],  # a picture was there before the page was complete
            [opened, (1, *submit), (0.5, *opened[1:])],
            [opened, (1, *submit, 409)],
            # The same kind of tablet in the same school: somebody else handed something in.
            [opened, (1, submit[0], f"{SITE}/reading/test/x?task_id=2&token=t", IPAD)],
            [opened, (1, submit[0], f"{SITE}/reading/test/y", IPAD)],
            [opened, (1, *submit), (1.5, *opened[1:3], PHONE)],
            # Nobody can say which paper this was.
            [opened, (1, submit[0], "-", IPAD)],
        ):
            with self.subTest(others=others):
                self.seen(*others, VISIT)
                self.assertIn("没有交的卷子有 1 份", self.look(1, "--window"))

    def test_the_answers_of_each_part_are_kept_by_themselves(self):
        self.sql("UPDATE mock_exam SET is_active = 0")
        self.student("Synthetic Student a")
        self.assertEqual(self.task("Synthetic Student a"), 1)
        for paper, api in (
            ("/listening/test/x?{}", "listening/test/x"),
            ("/listening/test/x?task_id=1&token=t&{}", "listening/test/x"),
            ("/reading/test/x?{}", "reading/test/x"),
            ("/reading/test/x?task_id=1&token=t&{}", "reading/test/x"),
            ("/practice/sprint/reading/ninefen_x?task_id=1&token=t&{}", "reading/test/ninefen_x"),
        ):
            part = "section={}" if "listening" in paper else "passage={}"
            one, two, whole = (paper.format(part.format(n)) for n in (1, 2, ""))
            submit = (0.2, f"POST /api/{api}/submit", SITE + two, IPAD)
            for still_open in (one, whole):
                with self.subTest(still_open=still_open):
                    opened = [(0.7, f"GET {page}", "-", IPAD) for page in (still_open, two)]
                    self.seen(*opened, submit, VISIT)
                    self.assertIn("没有交的卷子有 1 份", self.look(1, "--window"))
                    self.seen(*opened, submit, (0.1, submit[1], SITE + still_open, IPAD), VISIT)
                    self.assertIn("两小时内没有人打开过卷子", self.look(0, "--window"))

    def test_question_types_are_homework_too(self):
        self.sql("UPDATE mock_exam SET is_active = 0")
        self.student("Synthetic Student a")
        task = self.task("Synthetic Student a")
        page = f"/practice/question-types/task/{task}"
        opened = (5, f"GET {page}", "-", IPAD)
        draft = (0.5, f"PUT /api{page.replace('types', 'type-practice')}/draft", SITE + page, IPAD)
        submit = (0.4, f"POST /api/question-type-practice/task/{task}/submit", SITE + page, IPAD)
        self.seen(opened, draft, VISIT)
        self.assertIn("有 1 份，最近一次在 30 分钟前", self.look(1, "--window"))
        result = (0.3, f"GET {page}/result", "-", IPAD)
        self.seen(opened, (1, *opened[1:]), draft, submit, result, VISIT)
        self.look(0, "--window")

    def test_a_class_with_one_kind_of_tablet(self):
        """Free practice has no number of its own. As many as were opened have to come back."""
        self.sql("UPDATE mock_exam SET is_active = 0")
        opened = (1.5, "GET /listening/test/x?section=1", "-", IPAD)
        submit = "POST /api/listening/test/x/submit", f"{SITE}/listening/test/x?section=1", IPAD
        self.seen(opened, opened, opened, (1, *submit), VISIT)
        self.assertIn("没有交的卷子有 2 份", self.look(1, "--window"))
        self.seen(opened, opened, opened, (1, *submit), (1, *submit), (0.5, *submit), VISIT)
        self.look(0, "--window")

    def test_a_paper_which_is_open_for_hours(self):
        self.sql("UPDATE mock_exam SET is_active = 0")
        page = "/listening/test/x?section=1"
        opened = (5, f"GET {page}", "-", IPAD)
        sound = ("GET /static/listening/x.mp3", SITE + page, IPAD, 206)
        self.seen(opened, (0.5, *sound), VISIT)
        self.assertIn("有 1 份，最近一次在 30 分钟前", self.look(1, "--window"))
        self.seen((0.5, *sound), VISIT)  # it was opened before the log begins
        self.assertIn("有 1 份，最近一次在 30 分钟前", self.look(1, "--window"))
        self.seen(opened, (4, *sound), VISIT)
        self.look(0, "--window")
        self.seen(opened, (0.5, *sound[:3], 403), VISIT)
        self.look(0, "--window")

    def test_intensive_listening_counts_until_the_last_segment(self):
        self.sql("UPDATE mock_exam SET is_active = 0")
        self.student("Synthetic Student a")
        task = self.task("Synthetic Student a", listening_exercise_id="x", status="progress")
        page = f"/listening/x?task_id={task}"
        segment = f"POST /api/student/listening/task/{task}/segment/1"
        sound = (0.1, "GET /static/listening/x.mp3", SITE + page, IPAD, 206)
        self.seen((5, f"GET {page}", "-", IPAD), (4, segment, SITE + page, IPAD), sound, VISIT)
        self.assertIn("有精听活动", self.look(0))
        self.assertIn("✗ 两小时内有精听活动", self.look(1, "--window"))
        self.seen((0.5, segment, "-", IPAD), VISIT)
        self.assertIn("✗ 两小时内有精听活动", self.look(1, "--window"))
        self.sql(f"UPDATE task SET status = 'done', completion_rate = 100 WHERE id = {task}")
        self.look(0, "--window")
        self.seen((0.5, segment, WECHAT_PAGE, PHONE), VISIT)
        self.look(0, "--window")

    def test_writing_which_is_not_finished(self):
        self.sql("UPDATE mock_exam SET is_active = 0")
        profile, _ = self.student("Synthetic Student a")
        with self.s.app.app_context():
            for status, minutes in (("in_progress", 30), ("completed", 30), ("in_progress", 150)):
                row = WritingTypingAttempt(student_profile_id=profile, exercise_id="x", band="7")
                row.status = status
                row.started_at = datetime.utcnow() - timedelta(minutes=minutes)
                db.session.add(row)
            db.session.commit()
        self.assertIn("  写作打字：1 篇在两小时内开始，还没有完成。", self.look(0))
        self.assertIn("✗ 写作打字：1 篇在两小时内开始", self.look(1, "--window"))

    # ---- What the log does not tell ----

    def test_a_log_which_does_not_tell(self):
        """No visit in it does not mean that nobody is there."""
        self.sql("UPDATE mock_exam SET is_active = 0")
        why = "访问日志里没有刚才那一次访问（--mark），可能不是这个网站的，或者没有在写"
        for requests in ([], [(0, "GET /login", "-", IPAD)]):
            with self.subTest(requests=requests):
                self.seen(*requests)
                for options in ((), ("--window",)):
                    said = self.look(1, *options)
                    self.assertIn(f"  ！ 无法确认{WHO_IS_THERE}：{why}\n", said)
                    self.assertIn(f"  ！ 无法确认{WHO_WAS_THERE}：{why}\n", said)
                    self.assertIn(f"{first.CLEAN[:-1]}，有 2 处无法确认，核实以前不要上线", said)
                    self.assertNotIn("两小时内没有人打开过卷子", said)
        self.seen(VISIT)
        self.look(0, "--window")

    def test_without_a_log(self):
        self.sql("UPDATE mock_exam SET is_active = 0")
        for options in ((), ("--window",)):
            said = self.look(1, *options, log=False)
            self.assertIn(f"无法确认{WHO_IS_THERE}：没有读到访问日志（--log）\n", said)
            self.assertIn(f"无法确认{WHO_WAS_THERE}：没有读到访问日志（--log）\n", said)
        for text in ("", '{"request": "GET /reading/test/x"}\n'):  # not the usual format
            self.log.write_text(text)
            self.assertEqual(self.look(1).count("：没有读到访问日志（--log）\n"), 2)

    def test_a_log_which_begins_too_late(self):
        """The log of today is new every day. What was before is in the one next to it."""
        self.sql("UPDATE mock_exam SET is_active = 0")
        page = "/reading/test/x?passage=1"
        opened = (1.5, f"GET {page}", "-", IPAD)
        new, old = (0.5, "GET /", "-", IPAD), (0.6, "GET /", "-", IPAD)
        self.seen(new, VISIT, since=0.5)
        said = self.look(1, "--window")
        self.assertIn(f"无法确认{WHO_IS_THERE}：访问日志只有最近 30 分钟的\n", said)
        self.assertIn(f"无法确认{WHO_WAS_THERE}：访问日志只有最近 30 分钟的\n", said)
        self.seen(opened, old, name="access.log.1")
        self.assertIn("没有交的卷子有 1 份", self.look(1, "--window"))
        submit = (0.4, "POST /api/reading/test/x/submit", SITE + page, IPAD)
        self.seen(new, submit, VISIT, since=0.5)
        with self.log.open("a") as log:
            log.write("192.0.2.7 - - [26/De")  # is being written
        self.look(0, "--window")
        self.seen(old, name="access.log.1")
        self.look(0, "--window")
        for name in ("access.log.1", "access.log.2.gz"):  # each reaches to the next one
            self.seen(old, name="access.log.1", since=1.55)
            self.seen((1.6, "GET /", "-", IPAD), name="access.log.2.gz")
            self.look(0, "--window")
            self.log.with_name(name).unlink()
            self.assertIn(f"无法确认{WHO_IS_THERE}：访问日志只有最近", self.look(1, "--window"))
        self.log.with_name("access.log.1").unlink()
        self.seen(old, name="other.log")  # that of another site
        options = ("--window", "--log", str(self.log), f"{self.log.parent}/other*")
        said = super().look(1, *options, "--mark", MARK)
        self.assertEqual(said.count("：访问日志只有最近 30 分钟的\n"), 2)

    def test_a_log_of_a_few_days(self):
        """Then it does not say who has practised on the web."""
        self.seen(VISIT, since=5)
        said = self.look(1)
        self.assertIn(f"  ！ 无法确认{WHO_WAS_THERE}：访问日志只有最近 5 小时的\n", said)
        self.assertNotIn(WHO_IS_THERE, said)
        self.seen(VISIT, since=80)
        self.assertIn(f"{WHO_WAS_THERE}：访问日志只有最近 3 天的\n", self.look(1))
        self.seen(VISIT, since=7 * 24 + 1)
        self.look(0)
        self.seen(VISIT, since=5)
        self.seen((9, "GET /", "-", IPAD), name="access.log.1")  # nothing for four hours
        self.assertIn(f"{WHO_WAS_THERE}：访问日志只有最近 5 小时的", self.look(1))

    def test_homework_where_the_browser_keeps_the_page_to_itself(self):
        """Some browsers send no address of the page, or only that of the site."""
        self.sql("UPDATE mock_exam SET is_active = 0")
        _, wechat = self.student("Synthetic Student b", password="N/A")
        number = self.task("Synthetic Student b", when=-3)
        page = f"/reading/test/x?task_id={number}&token=t"
        opened, submit = (30, f"GET {page}", "-", IPAD), "POST /api/reading/test/x/submit"
        cannot = f"没有网页密码）：账号 {wechat}\n"
        for came in ("-", "", f"{SITE}/", SITE, "https://["):
            with self.subTest(came=came):
                self.seen(opened, (29, submit, came, IPAD), VISIT)
                self.assertIn(cannot, self.look(1))
                # Free practice, or somebody else's: the student of the homework is not in it.
                free = (30, "GET /reading/test/x?passage=1", "-", IPAD)
                self.seen(free, (29, submit, came, IPAD), VISIT)
                self.assertIn("0 名学生在网页上做过练习", self.look(0))
                # Neither the paper nor the tablet is that of the homework.
                for other in ((submit.replace("x", "y"), came, IPAD), (submit, came, PHONE)):
                    self.seen(opened, (29, *other), VISIT)
                    said = self.look(1)
                    self.assertIn("  ！ 无法确认是谁在网页上交的作业：有 1 次，", said)
                    self.assertNotIn(cannot, said)
                # What is wrong with the link, and what opens without an account, does not count.
                self.seen((29, submit, came, IPAD, 403), VISIT)
                self.look(0)
                self.seen((29, "POST /api/listening/jijing/x/submit", came, IPAD), VISIT)
                self.look(0)
        segment = f"POST /api/student/listening/task/{number}/segment/1"
        self.seen((30, segment, "-", IPAD), VISIT)
        self.assertIn(cannot, self.look(1))
        self.seen((30, segment, WECHAT_PAGE, PHONE), VISIT)
        self.look(0)

    # ---- Homework which would no longer be seen ----

    def plan(self, profile, deleted=False):
        with self.s.app.app_context():
            plan = StudyPlan(student_id=profile, plan_date=beijing_today(), created_by=1)
            db.session.add(plan)
            db.session.flush()
            item = PlanItem(
                plan_id=plan.id, exam_system="x", module="x", task_name="x", is_deleted=deleted
            )
            db.session.add(item)
            db.session.commit()
            return item.id

    def test_renaming_a_student_does_not_remove_their_login_requirement(self):
        student, _ = self.student("Synthetic Student a", password=None)
        task = self.task("old name", item=self.plan(student), reading_test_id="ninefen_x")
        required = f"没有绑定账号）：档案 {student}"
        self.assertIn(required, self.look(1))  # pre-release schema: plan only
        self.start()
        self.sql(
            f"UPDATE task SET plan_item_id=NULL, practice_student_id={student} WHERE id={task}"
        )
        self.assertIn(required, self.look(1))
        other, _ = self.student("old name")
        self.sql(f"UPDATE task SET plan_item_id={self.plan(other)} WHERE id={task}")
        self.assertIn("无法确认需要网页登录的作业归属", self.look(1))

    def test_homework_of_a_student_with_a_namesake(self):
        name = "Synthetic Student {}".format
        deleted, _ = self.student(name("deleted before"), is_deleted=True, password=None)
        live, _ = self.student(name("deleted before"))
        plain, _ = self.student(name("a"))
        self.task(name("a"), listening_resource_type="jijing")
        self.assertIn("今天和以后的作业一共 1 份", self.look(0))
        past = self.task(name("deleted before"), when=-5)
        said = self.look(0)
        reason = "姓名和一份已经删除的档案相同"
        self.assertIn(f"  有 1 份上线后学生看不到（{reason}）：作业 {past}，", said)
        ahead = self.task(name("deleted before"), when=2)
        said = self.look(1)
        self.assertIn(f"✗ 有 1 份上线后学生看不到（{reason}）：作业 {ahead}，档案 {live}\n", said)
        self.assertIn(f"档案 {deleted}、{live} 同名，其中 {deleted} 已经删除。", said)

        self.sql(f"DELETE FROM task WHERE id = {ahead}")
        own = self.task(name("deleted before"), when=2, item=self.plan(live))
        self.look(0)  # its plan says whose it is
        gone = self.task(name("a"), item=self.plan(plain, deleted=True))
        self.assertIn(
            f"✗ 有 1 份上线后学生看不到（所在的计划项已经删除）：作业 {gone}，", self.look(1)
        )
        self.sql(f"DELETE FROM task WHERE id = {gone}")
        self.sql(f"UPDATE task SET student_name = '{name('before')}' WHERE id = {own}")
        self.assertIn(f"有 1 份以后归所在计划的学生，不看作业上的姓名：作业 {own}", self.look(0))
        self.sql(f"UPDATE task SET student_name = '{name('a')}', created_by = 7 WHERE id = {own}")
        said = self.look(1)
        self.assertIn("✗ 有 1 份的姓名和所在计划的学生不是一个人，上线后归计划的学生。先确认", said)
        self.assertIn(f"作业 {own}，{day(2)}，账号 7 布置。上线后归档案 {live}（计划 1）", said)
        self.assertIn(f"作业上的姓名对应档案 {plain}\n", said)
        self.sql(f"UPDATE task SET date = '{day(-2)}' WHERE id = {own}")
        self.assertIn(f"✗ 有 1 份历史作业的归属需要核对：作业 {own}。", self.look(1))

    def test_historical_moves_before_and_after_upgrade(self):
        named, _ = self.student("Synthetic Student a")
        owner, _ = self.student("Synthetic Student b")
        plan = self.plan(owner)
        for days, state in ((-2, "done"), (-60, "pending"), (-61, "done"), (-95, "pending")):
            with self.subTest(days=days):
                number = self.task("Synthetic Student a", when=days, status=state, item=plan)
                self.assertIn(f"✗ 有 1 份历史作业的归属需要核对：作业 {number}。", self.look(1))
                self.sql(f"DELETE FROM task WHERE id={number}")
        self.start()
        for days, state in ((-2, "pending"), (-95, "done")):
            self.task("Synthetic Student a", when=days, status=state, practice_student_id=owner)
        self.assertIn("✗ 有 2 份历史作业的归属需要核对：作业 1、2。", self.look(1))
        self.sql(f"UPDATE task SET practice_student_id={named}")
        self.look(0)

    def test_history_excludes_renames_and_hidden_tasks(self):
        named, _ = self.student("Synthetic Student a")
        owner, _ = self.student("Synthetic Student b")
        self.student("Synthetic Student gone", is_deleted=True)
        plan = self.plan(owner)
        third, _ = self.student("Synthetic Student c")
        deleted = self.plan(third, deleted=True)
        for days in (-2, -95):
            self.task("Synthetic Student previous", when=days, item=plan)
            self.task("Synthetic Student gone", when=days, item=plan)
            self.task("Synthetic Student a", when=days, item=deleted)
            self.task("Synthetic Student a", when=days, item=99999)
        self.look(0)
        self.start()
        for days in (-2, -95):
            self.task("Synthetic Student a", when=days, item=plan, practice_student_id=named)
        self.look(0)

    def test_older_jijing_uses_submission_evidence_on_both_schemas(self):
        self.student("Synthetic Student a")
        owner, _ = self.student("Synthetic Student b")
        number = self.task(
            "Synthetic Student a", when=-95, item=self.plan(owner), listening_resource_type="jijing"
        )
        self.sql(
            "INSERT INTO listening_test_submission "
            "(task_id,student_name,test_id,correct_count,total_count,accuracy,completion_rate,"
            "duration_seconds,attempt_count,submitted_at,created_at,updated_at) "
            f"VALUES ({number},'Synthetic Student b','sample',1,2,50,100,10,1,"
            "CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"
        )
        self.look(0)  # A conflicting legacy summary already hides this task.
        self.start()
        self.look(0)
        self.sql(f"UPDATE task SET practice_student_id={owner} WHERE id={number}")
        self.assertIn(f"✗ 有 1 份历史作业的归属需要核对：作业 {number}。", self.look(1))

    def test_older_history_reports_bounded_ids_across_batches(self):
        self.student("Synthetic Student a")
        owner, _ = self.student("Synthetic Student b")
        plan = self.plan(owner)
        with closing(sqlite3.connect(self.database)) as conn, conn:
            conn.executemany(
                "INSERT INTO task(id, student_name, date, plan_item_id) VALUES (?,?,?,?)",
                ((i, "Synthetic Student a", day(-95), plan) for i in range(1, 1102)),
            )
        said = self.look(1)
        self.assertIn("✗ 有 1101 份历史作业的归属需要核对：作业 1、2、3、4、5、6、7、8、9、10 等。", said)

    def test_two_students_in_use_with_the_same_name(self):
        """One owner by the new rule is no proof. The old pages file whatever is saved with the
        first of them, so that saving it again only hides who it was for."""
        name = "Synthetic Student twice"
        first_one, _ = self.student(name)
        intended, _ = self.student(name + " ")
        self.sql(f"UPDATE student_profile SET full_name = '{name}' WHERE id = {intended}")
        self.assertIn(
            f"  档案 {first_one}、{intended} 同名，都在用，最近 60 天没有作业。", self.look(0)
        )
        both = f"作业上的姓名对应档案 {first_one}、{intended}\n"
        ahead = self.task(name, when=1, created_by=7)
        said = self.look(1)
        shared = "✗ 有 1 份的姓名有几份档案在用，上线后最多一份看得到。先确认是给谁的，不要重新保存"
        self.assertIn(shared, said)
        self.assertIn(f"  作业 {ahead}，{day(1)}，账号 7 布置。上线后谁也看不到，{both}", said)
        self.assertIn(f"✗ 档案 {first_one}、{intended} 同名，都在用，最近 60 天有作业。", said)
        self.assertIn(f"上线后新布置的只会到档案 {first_one}", said)

        self.sql(f"UPDATE task SET plan_item_id = {self.plan(first_one)} WHERE id = {ahead}")
        said = self.look(1)
        self.assertIn(shared, said)
        self.assertIn(f"上线后归档案 {first_one}（计划 1），{both}", said)
        later = self.task(name, when=2)
        with patch.object(check, "MOST", 1):
            said = self.look(1)
        self.assertIn(f"  作业 {ahead}，", said)
        self.assertNotIn(f"  作业 {later}，", said)
        self.assertIn("  还有 1 份没有列出来。", said)
        self.sql(f"DELETE FROM task WHERE id = {later}")

        self.sql(f"UPDATE task SET date = '{day(-5)}', created_by = NULL WHERE id = {ahead}")
        said = self.look(1)  # what the second of them gets from now on is still at stake
        self.assertIn("  有 1 份的姓名有几份档案在用，上线后最多一份看得到。\n", said)
        self.assertNotIn("先确认", said)
        self.assertNotIn(f"  作业 {ahead}，", said)
        self.assertIn("✗ 档案", said)
        self.sql(f"UPDATE student_profile SET is_deleted = 1 WHERE id = {intended}")
        self.assertIn(
            f"档案 {first_one}、{intended} 同名，其中 {intended} 已经删除。", self.look(0)
        )

    def test_parents_of_a_student_with_a_namesake(self):
        name = "Synthetic Student {}".format
        child, _ = self.student(name("a"))
        gone, _ = self.student(name("b"))
        with self.s.app.app_context():
            for number, letter, active in ((51, "a", 1), (52, "a", 0), (53, "b", 1), (54, "c", 1)):
                db.session.add(User(
                    id=number, username=f"family-{number}", role=User.ROLE_PARENT, password_hash="hash"
                ))
                row = ParentStudentLink(parent_id=number, student_name=name(letter))
                row.is_active = bool(active)
                db.session.add(row)
            db.session.commit()
        said = self.look(0)
        self.assertIn("3 条家长绑定，3 条照常可以查看。", said)
        self.assertIn("同名的学生档案\n  没有。", said)
        self.sql(f"UPDATE student_profile SET is_deleted = 1 WHERE id = {gone}")
        self.assertIn("有 1 条绑定的孩子档案已经删除", self.look(0))
        other, _ = self.student(name("a"), password=None)
        said = self.look(1)
        self.assertIn("3 条家长绑定，1 条照常可以查看。", said)
        self.assertIn("✗ 1 位家长上线后看不到孩子的记录", said)
        self.assertIn(f"：账号 51，孩子的档案 {child}、{other}\n", said)
        self.assertIn(f"档案 {child}、{other} 同名，都在用，最近 60 天没有作业。", said)

    def test_feedback_assignment_is_checked_independently_of_homework(self):
        names = ["Synthetic Student child " + str(i) for i in range(5)]
        profile, teacher = self.student(names[0])
        self.student(names[2], scheduler_student_id=20)
        self.student(names[3], scheduler_student_id=31)
        with self.s.app.app_context():
            parents = [User(username=f"never-shown-family-{i}", role=User.ROLE_PARENT,
                            is_active=i != 2, password_hash="hash") for i in range(3)]
            db.session.add_all(parents)
            db.session.flush()
            for parent, child, active in (
                (0, 0, True), (1, 0, True), (2, 0, True), (0, 1, True),
                (1, 1, False), (0, 2, True), (1, 4, True),
            ):
                db.session.add(ParentStudentLink(
                    parent_id=parents[parent].id, student_name=names[child], is_active=active
                ))
            # A direct mapping, or a number claimed elsewhere, is not ambiguity.
            for i, numbers in enumerate(((1, 2, None), (11, 12), (20, 21), (), (30, 31))):
                for number in numbers:
                    db.session.add(ClassFeedback(
                        student_name=names[i], teacher_id=teacher,
                        scheduler_student_id=number, schedule_uid=f"never-shown-{i}-{number}",
                        feedback_text="never-shown-feedback",
                    ))
            db.session.commit()
        said = self.look(1)
        self.assertIn("✗ 2 位家长的 3 条绑定存在排课归属不明，5 条课堂反馈将不可见", said)
        self.assertIn("1 条绑定没有对应的在用家长账号", said)
        self.assertIn("5 条家长绑定，2 条照常可以查看", said)
        self.assertNotIn("never-shown", said)
        self.assertNotIn(names[0], said)
        self.sql(f"UPDATE student_profile SET scheduler_student_id=1 WHERE id={profile}")
        self.assertIn("✗ 1 位家长的 1 条绑定存在排课归属不明，2 条课堂反馈将不可见", self.look(1))
        self.student(names[1], scheduler_student_id=11)
        self.assertNotIn("排课归属不明", self.look(0))

    def test_only_deleted_profile_with_feedback_is_not_a_silent_loss(self):
        label = "Synthetic Student previous"
        child, teacher = self.student(label)
        self.sql(f"UPDATE student_profile SET is_deleted = 1 WHERE id = {child}")
        with self.s.app.app_context():
            for number in range(4):
                parent = User(
                    username=f"never-shown-{number}", password_hash="hash",
                    role=User.ROLE_PARENT if number != 3 else User.ROLE_TEACHER, is_active=number != 2,
                )
                db.session.add(ParentStudentLink(parent=parent, student_name=label))
            db.session.commit()
        self.assertIn("2 条绑定没有对应的在用家长账号", self.look(0))
        with self.s.app.app_context():
            db.session.add(ClassFeedback(
                student_name=label, teacher_id=teacher, schedule_uid="never-shown-uid",
                feedback_text="never-shown-feedback",
            ))
            db.session.commit()
        said = self.look(1)
        self.assertIn("✗ 2 位家长的绑定只对应已删除档案，1 条历史课堂反馈将不可见", said)
        self.assertNotIn("never-shown", said)
        self.assertNotIn(label, said)
        self.sql("UPDATE parent_student_link SET is_active=0")
        self.assertNotIn("历史课堂反馈将不可见", self.look(0))

    def test_missing_feedback_schema_cannot_report_families_as_verified(self):
        with self.s.app.app_context():
            parent = User(username="family", role=User.ROLE_PARENT, password_hash="hash")
            db.session.add(ParentStudentLink(parent=parent, student_name="Synthetic Student unknown"))
            db.session.commit()
        self.sql("DROP TABLE class_feedback")
        said = self.look(1)
        self.assertIn("课堂反馈可见性尚未核实", said)
        self.assertNotIn("条照常可以查看", said)

    # ---- How it looks ----

    def test_the_first_step_as_it_is_written(self):
        """It runs before the new code is there. Made up is only what the commands ask outside."""
        tools = self.s.root / "tools"
        tools.mkdir()
        (tools / "systemctl").write_text("#!/bin/sh\necho 100\n")
        (tools / "curl").write_text(CURL.format(site=SITE, log=self.log))
        for tool in tools.iterdir():
            tool.chmod(0o755)
        reader = self.server / "scripts/check_mock_exam_release.py"
        first.git(self.server, "checkout", "-q", "--detach", self.release)
        reader.write_text(reader.read_text().replace('Path("/proc")', f'Path("{self.proc}")'))
        release = self.commit()
        steps = STEPS.read_text(encoding="utf-8")
        branch = re.search(r"^BRANCH=(.+)$", steps, re.M)[1]
        first.git(self.server, "branch", branch)
        first.git(self.server, "remote", "add", "origin", str(self.server))
        first.git(self.server, "checkout", "-q", "--detach", self.base)
        database = shutil.copy(self.database, self.server / "app.db")
        self.running(environ=SECRET + WECHAT + PASSCODE, database=database)
        commands = re.search(r"### 1\. .*?```sh\n(.+?)```", steps, re.S)[1]
        for written, here in (
            ("BASE=a02c31f4", f"BASE={self.base}"),
            ("RELEASE=审阅通过的完整提交号", f"RELEASE={release}"),
            ("/root/apps/studytracker", str(self.server)),
            ("/root/web-practice-release.", f"{self.s.root}/look."),
            (".venv/bin/python", f"{sys.executable} -W ignore"),
            ("/var/log/nginx/access.log", str(self.log)),
        ):
            self.assertIn(written, commands)
            commands = commands.replace(written, here)
        self.seen()
        done = subprocess.run(
            ["bash", "-c", f"{commands}\nstatus=$?; look --window; exit $((status * 10 + $?))"],
            env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.stderr, "")
        self.assertIn(first.CLEAN, done.stdout)
        self.assertEqual(done.stdout.count("✗"), 1)
        self.assertIn("还在启用，学生随时可以进场", done.stdout)
        self.assertNotIn("！", done.stdout)
        self.assertEqual(done.returncode, 1)  # nothing in the way but the exam, in the window

    def test_nobody_waits_for_it(self):
        """In this mode of SQLite an open read would keep every commit of the site waiting."""
        self.student("Synthetic Student a")
        for when in (0, 0, -1, -1):
            self.task("Synthetic Student a", when=when)
        owns, commits = practice_access.owns, []

        def while_it_looks(task, profile):
            with closing(sqlite3.connect(self.database, timeout=0)) as connection, connection:
                connection.execute("UPDATE task SET note = 'x'")
            commits.append(task.id)
            return owns(task, profile)

        command = [str(part) for pair in self.arguments().items() for part in pair]
        with patch.object(practice_access, "owns", while_it_looks):
            with contextlib.redirect_stdout(io.StringIO()):
                check.main(command)
        self.assertEqual(len(commits), 4)


if __name__ == "__main__":
    unittest.main()
