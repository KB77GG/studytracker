"""The look at a server before the web practice release: who and what the new rules shut out."""

import contextlib
import gzip
import io
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from models import (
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
        self.seen()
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

    def seen(self, *requests, name="access.log"):
        """Requests as nginx writes them down: (hours ago, request, page, browser, status)."""
        lines = []
        for hours, request, page, browser, *status in [(400, "GET /", "-", IPAD), *requests]:
            at = datetime.now(timezone(timedelta(hours=8))) - timedelta(hours=hours)
            lines.append(
                f'192.0.2.7 - - [{at:%d/%b/%Y:%H:%M:%S %z}] "{request} HTTP/2.0" '
                f'{(status or [200])[0]} 5 "{page}" "{browser}"\n'
            )
        text = "".join(lines).encode()
        path = self.log.with_name(name)
        path.write_bytes(gzip.compress(text) if name.endswith(".gz") else text)

    def look(self, status, *options, log=True, **changed):
        more = ("--log", f"{self.log}*") if log else ()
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
        number = self.task(name("e"), when=-3, reading_test_id="x")
        page = f"{SITE}/reading/test/x?task_id={number}&token=t&passage=2"
        self.seen((30, "POST /api/reading/test/x/submit", page, IPAD))
        said = self.look(1)
        self.assertIn("最近 60 天，5 名学生在网页上做过练习，其中 1 名能登录", said)
        for state, where in (
            ("只有微信登录，没有网页密码", f"账号 {wechat}"),
            ("档案没有绑定账号", f"档案 {alone}"),
            ("账号已经停用", f"账号 {stopped}"),
            ("绑定的不是学生账号", f"账号 {teacher}"),
        ):
            self.assertIn(f"✗ 1 名上线后登录不了（{state}）：{where}\n", said)
        self.assertIn("另有 1 个姓名没有对应的学生档案", said)
        self.assertIn("全部 7 份学生档案：", said)  # one of them is that of the exams
        self.assertIn("只有微信登录，没有网页密码 2 名", said)
        self.assertNotIn(f"：账号 {ready}\n", said)

    def profile_of(self, name):
        return StudentProfile.query.filter_by(full_name=name).one().id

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
                self.seen((30, request, page, browser, *status))
                self.assertIn("0 名学生在网页上做过练习", self.look(0))
        segment = f"POST /api/student/listening/task/{number}/segment/1"
        for request, page in (
            (submit, f"{SITE}/reading/test/x{link}&passage=1"),
            (submit, f"{SITE}/reading/jijing/x{link}"),
            (segment, f"{SITE}/listening/x{link}"),
        ):
            with self.subTest(request=request):
                self.seen((30, request, page, IPAD), name="access.log.2.gz")
                self.assertIn(f"没有网页密码）：账号 {wechat}\n", self.look(1))

    # ---- Who is at work ----

    def test_papers_which_are_open(self):
        """An open page keeps the old code. The new server takes nothing from it without a login."""
        page = "/reading/test/x?task_id=1&token=t"
        opened = (1.5, f"GET {page}", "-", IPAD)
        self.seen(opened)
        said = self.look(0)
        self.assertIn("没有交的卷子有 1 份，最近一份在 90 分钟前打开。", said)
        self.sql("UPDATE mock_exam SET is_active = 0")
        self.assertIn("✗ 两小时内打开过、之后没有交的卷子有 1 份", self.look(1, "--window"))
        submit = ("POST /api/reading/test/x/submit", SITE + page, IPAD)
        for others in (
            [(1.5, "GET /reading/tests", "-", IPAD)],
            [(3, *opened[1:])],
            [(1.5, *opened[1:], 403)],
            [opened, (1, *submit)],
        ):
            with self.subTest(others=others):
                self.seen(*others)
                self.assertIn("两小时内没有人打开过卷子", self.look(0, "--window"))
        for others in (
            [opened, (1, *submit), (0.5, *opened[1:])],
            [opened, (1, *submit, 409)],
            # The same kind of tablet in the same school: somebody else handed something in.
            [opened, (1, submit[0], f"{SITE}/reading/test/x?task_id=2&token=t", IPAD)],
            [opened, (1, submit[0], f"{SITE}/reading/test/y", IPAD)],
            [opened, (1, *submit), (1.5, *opened[1:3], PHONE)],
        ):
            with self.subTest(others=others):
                self.seen(*others)
                self.assertIn("没有交的卷子有 1 份", self.look(1, "--window"))

    def test_without_a_log(self):
        said = self.look(0, log=False)
        self.assertEqual(said.count("？ 没有读到访问日志（--log）"), 2)
        self.log.write_text('{"request": "GET /reading/test/x"}\n')  # not the usual format
        self.assertEqual(self.look(0).count("？ 没有读到访问日志（--log）"), 2)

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
        self.assertIn(
            "  有 1 份的姓名和所在计划的学生不是一个人，上线后归计划的学生。\n", self.look(0)
        )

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

    # ---- How it looks ----

    def test_the_release_steps_take_along_what_it_needs(self):
        name = "check_practice_release.py"
        _taken, run = self.taken_along(STEPS, name, "--log", str(self.log))
        done = run()
        self.assertIn(first.CLEAN, done.stdout, done.stderr)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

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
