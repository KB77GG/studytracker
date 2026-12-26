"""The look at a server before the web mock exam release: what stops it, and that it only reads."""

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from models import EntranceTestInvitation, MockExam, ToeflMockAttempt, db
from scripts import check_mock_exam_release as check
from scripts import create_mock_exam_paper_tables as tables
from scripts import mock_exam_release_backup as backup
from services.exam_sprint_papers import save_sprint_paper
from tests.exam_integrity_e2e_support import exam_payload
from tests.test_mock_exam_paper_check import full
from tests.test_mock_exam_paper_copy import WebPaperTest

ROOT = Path(__file__).resolve().parents[1]
STEPS = ROOT / "docs/reviews/web-mock-exam-release-20261223/README.md"
QUIET = "两小时内没有人在考试。"
CLEAN = "没有发现要先处理的问题。"
CODE = ("scripts", "services", "data/cambridge_content_corrections", "practice_tables.py")
CODE += tuple(path.name for path in ROOT.glob("models*.py"))


def git(folder, *command):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    command = ["git", "-C", str(folder), *who, *command]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


class Server(WebPaperTest):
    """A server with a copy of the code: the commit before the release, and the release."""

    check = check

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.model = Path(cls.enterClassContext(tempfile.TemporaryDirectory())) / "server"
        cls.model.mkdir()
        git(cls.model, "init", "-q")
        (cls.model / ".gitignore").write_text("instance/\n.env\n__pycache__/\n")
        for name in CODE:
            source, target = ROOT / name, cls.model / name
            target.parent.mkdir(parents=True, exist_ok=True)
            ignore = shutil.ignore_patterns("__pycache__")
            if source.is_dir():
                shutil.copytree(source, target, ignore=ignore)
            else:
                shutil.copy(source, target)

    def setUp(self):
        super().setUp()
        self.server = self.s.root / "server"
        self.database = self.s.root / "synthetic.db"
        shutil.copytree(self.model, self.server)
        for section, folders in check.FOLDERS.items():
            folder = self.server / "static" / folders[0]
            folder.mkdir(parents=True)
            shutil.copy(self.s.paper(section), folder)
        self.base = self.commit()
        self.release = self.commit("--allow-empty")
        git(self.server, "checkout", "-q", "--detach", self.base)
        self.proc = self.s.root / "proc"
        self.enterContext(patch.object(check, "PROC", self.proc))
        self.running()

    def commit(self, *options):
        git(self.server, "add", "-A")
        git(self.server, "commit", "-q", *options, "-m", "synthetic")
        return git(self.server, "rev-parse", "HEAD")

    def running(self, cwd=None, database=None, environ="SECRET_KEY=never-shown"):
        """The site as Linux shows it: the main process and the one which answers."""
        shutil.rmtree(self.proc, ignore_errors=True)
        main, worker = self.proc / "100", self.proc / "101"
        (main / "task/100").mkdir(parents=True)
        (main / "task/100/children").write_text("101 ")
        (main / "environ").write_text(environ + "\0LANG=C\0")
        (main / "cwd").symlink_to(cwd or self.server)
        for process in (main, worker):
            (process / "fd").mkdir(parents=True)
        (worker / "fd/7").symlink_to(database or self.database)

    def edit(self, section, change):
        """The paper in the folder of the site."""
        folder = self.server / "static" / check.FOLDERS[section][0]
        path = folder / f"synthetic-{section}.json"
        paper = json.loads(path.read_text())
        change((paper.get("sections") or paper.get("passages") or paper["tasks"])[0])
        path.write_text(json.dumps(paper))

    def paper(self, section, change):
        """A paper which the server has, whatever the release does."""
        self.edit(section, change)
        self.base = self.commit()
        self.release = self.commit("--allow-empty")
        git(self.server, "checkout", "-q", "--detach", self.base)

    def released(self, section, change):
        """A paper which only the release changes."""
        git(self.server, "checkout", "-q", "--detach", self.release)
        self.edit(section, change)
        self.release = self.commit()
        git(self.server, "checkout", "-q", "--detach", self.base)

    def sql(self, *statements):
        with closing(sqlite3.connect(self.database)) as connection, connection:
            for statement in statements:
                connection.execute(statement)

    def hours_ago(self, hours):
        with closing(sqlite3.connect(self.database)) as connection, connection:
            found = connection.execute("PRAGMA table_info(mock_exam_session)").fetchall()
            for name in [row[1] for row in found if row[1].endswith("_at")]:
                connection.execute(
                    f"UPDATE mock_exam_session SET {name} ="
                    f" strftime('%Y-%m-%d %H:%M:%f', {name}, '-{hours} hours')"
                )

    def arguments(self):
        return {
            "--app": self.server,
            "--database": self.database,
            "--base": self.base,
            "--release": self.release,
            "--pid": 100,
        }

    def look(self, status, *options, **changed):
        """What it says. The database stays as it was, and nothing personal is printed."""
        before, out = hashlib.sha256(self.database.read_bytes()).digest(), io.StringIO()
        named = self.arguments() | {f"--{name}": value for name, value in changed.items()}
        command = [str(part) for pair in named.items() for part in pair]
        with contextlib.redirect_stdout(out):
            found = self.check.main([*command, *options])
        said = out.getvalue()
        self.assertEqual(hashlib.sha256(self.database.read_bytes()).digest(), before)
        for private in ("Synthetic Student", self.s.token, "TEST1", "never-shown"):
            self.assertNotIn(private, said)
        self.assertEqual(found, status, said)
        self.assertEqual("✗ " in said or "！ " in said, bool(status), said)
        return said

    def taken_along(self, steps, name, *options):
        """It runs before the new code is there: from a folder with the files named in the steps.

        That folder, and what starts the check there.
        """
        named = re.search(r'git archive "\$RELEASE" (.+?) \|', steps.read_text(encoding="utf-8"))
        taken = self.s.root / "taken"
        for path in named[1].split():
            target = taken / path
            target.parent.mkdir(parents=True, exist_ok=True)
            copy = shutil.copytree if (ROOT / path).is_dir() else shutil.copy
            copy(ROOT / path, target)
        reader = taken / "scripts/check_mock_exam_release.py"
        reader.write_text(reader.read_text().replace('Path("/proc")', f'Path("{self.proc}")'))
        git(self.server, "checkout", "-q", "--detach", self.release)
        shutil.copy(reader, self.server / "scripts")
        self.release = self.commit()
        git(self.server, "checkout", "-q", "--detach", self.base)
        arguments = [str(part) for pair in self.arguments().items() for part in pair]
        command = [sys.executable, "-W", "ignore", str(taken / "scripts" / name), *arguments]
        return taken, lambda: subprocess.run(
            [*command, *options], capture_output=True, text=True, check=False
        )


class ReleaseCheckTest(Server):
    def test_students_in_an_exam_stop_the_release(self):
        self.assertIn("听力还没有开始", self.look(1))
        self.begin("reading")
        self.assertIn("阅读还剩 60 分钟", self.look(1))
        self.s.expire("reading")
        self.assertIn("阅读时间已到，还没有收卷", self.look(1))
        self.hours_ago(3)
        said = self.look(0)
        self.assertIn(QUIET, said)
        self.assertIn("另有 1 场旧的没有考完：考试 1 场次 1。", said)
        self.assertIn(CLEAN, said)

    def test_the_new_tables(self):
        self.hours_ago(3)
        self.sql("DROP TABLE mock_exam_binding", "DROP TABLE mock_exam_paper_copy")
        self.assertIn("还没有建：mock_exam_paper_copy、mock_exam_binding", self.look(1))
        self.sql("CREATE TABLE mock_exam_binding (session_id INTEGER)")
        self.assertIn("还没有建：mock_exam_paper_copy\n", self.look(1))
        tables.create_tables(self.database)
        self.assertIn("结构和程序需要的不一致", self.look(1))
        self.sql("DROP TABLE mock_exam_binding")
        tables.create_tables(self.database)
        self.assertIn("两张新表已经建好", self.look(0))

    def test_an_exam_which_would_not_start(self):
        self.hours_ago(3)
        self.assertIn("启用中的有 1 场可以开考", self.look(0))
        self.paper("listening", lambda unit: unit.update(audio="part1.mp3"))
        self.assertIn("正在启用，但不能开考：听力第 1 部分的录音缺失", self.look(1))
        recording = self.server / "static/listening/part1.mp3"
        recording.parent.mkdir()
        recording.write_bytes(b"synthetic")
        self.look(0)
        self.paper("reading", lambda unit: unit["groups"][0].update(questions=[]))
        said = self.look(1)
        self.assertIn("正在启用，但不能开考：阅读第 1 部分有一组没有题目", said)
        self.sql("UPDATE mock_exam SET is_active = 0")
        self.assertIn("已停用，它的试卷不能开考：阅读第 1 部分", self.look(0))
        self.sql("UPDATE mock_exam SET is_active = 1, reading_test_id = 'gone'")
        self.assertIn("正在启用，但不能开考：找不到阅读试卷 gone", self.look(1))

    def test_old_sittings_as_their_review_shows_them(self):
        self.begin("writing")
        self.post("submit-writing", essay_task1="one two", essay_task2="three four")
        self.assertNotIn("写作批改", self.look(0))  # its paper is on record
        self.lose_record()
        said = self.look(0)
        self.assertIn("已交卷 1 场", said)
        self.assertIn("1 份写作批改还没有发布", said)
        self.assertNotIn("对不上", said)

        def other(unit):
            unit["groups"][0]["questions"][0]["answer"] = "FALSE"

        self.paper("reading", other)
        self.assertIn("阅读：1 场对不上现行题库", self.look(0))
        self.assertNotIn("旧误判", said)
        marked_wrong = [{"q": "7", "answer": "NG", "value": "NOT", "marks": 1, "awarded": 0}]
        self.sql(
            f"UPDATE mock_exam_session SET reading_results_json = '{json.dumps(marked_wrong)}'"
        )
        said = self.look(0)
        self.assertIn("阅读：1 场有疑似 NOT GIVEN 旧误判", said)
        self.assertIn("考试 1 场次 1：第 7 题，现在 1/1", said)
        self.sql("UPDATE mock_exam_session SET listening_total = NULL")
        self.assertIn("听力：1 场等老师核对试卷后判分：考试 1 场次 1。", self.look(0))
        with patch.object(check.reviews, "objective", side_effect=KeyError):
            self.assertIn("的复盘打不开：KeyError", self.look(1))

    def test_nobody_else_waits_for_it(self):
        """In this mode of SQLite an open read would keep every commit of the site waiting."""
        self.begin("writing")
        self.post("submit-writing", essay_task1="one two", essay_task2="three four")
        self.lose_record()
        fields = "name, listening_test_id, reading_test_id, writing_test_id, listening_minutes,"
        fields += " reading_minutes, writing_minutes, pincode, is_active, created_at, updated_at"
        more = f"INSERT INTO mock_exam ({fields}) SELECT {fields} FROM mock_exam"
        self.sql(more, more)  # four exams
        load, commits = check.library.load, []

        def while_it_looks(section, test_id):
            with closing(sqlite3.connect(self.database, timeout=0)) as connection, connection:
                connection.execute("UPDATE mock_exam SET pincode = pincode")
            commits.append(section)
            return load(section, test_id)

        with patch.object(check.library, "load", while_it_looks):
            with contextlib.redirect_stdout(io.StringIO()):
                check.main([str(part) for pair in self.arguments().items() for part in pair])
        self.assertGreater(len(commits), 3)  # the exams, then the old sitting

    def test_the_connection_cannot_write(self):
        with check.site(self.server, self.database).app_context():
            self.assertEqual(MockExam.query.count(), 1)
            with self.assertRaisesRegex(OperationalError, "readonly"):
                db.session.execute(text("UPDATE mock_exam SET pincode = 'X'"))

    def test_every_paper_loads_as_in_the_app(self):
        real = {
            "_listening_test_root": "listening_tests",
            "_reading_test_root": "reading_tests",
            "_writing_test_root": "writing_tests",
        }
        for name, folder in real.items():
            where = patch.object(
                self.s.module, name, lambda folder=folder: ROOT / "static" / folder
            )
            where.start()
            self.addCleanup(where.stop)
        own, seen = check.loaders(ROOT), 0
        composed = {**exam_payload("reading"), "subject": "reading", "source": "exam_sprint_paper"}
        composed.pop("id")
        elsewhere = "../reading_tests/ielts10_test1_reading"
        odd = [save_sprint_paper(ROOT, composed), "sprint_reading_" + "0" * 24, "gone", elsewhere]
        for section, folders in check.FOLDERS.items():
            load = getattr(self.s.module, f"_load_{section}_test_payload")
            names = [p.stem for f in folders for p in sorted((ROOT / "static" / f).glob("*.json"))]
            self.assertGreater(len(names), 70)
            for test_id in [*names, *odd, "ninefen_gone"]:
                with self.subTest(section=section, test_id=test_id):
                    self.assertEqual(own[section](test_id)[0], load(test_id)[0])
                    seen += bool(own[section](test_id)[0])
        self.assertGreater(seen, 280)
        self.assertEqual(own["reading"](odd[0])[0]["source"], "exam_sprint_paper")

    def test_the_release_steps_take_along_what_it_needs(self):
        self.hours_ago(3)
        taken, run = self.taken_along(STEPS, "check_mock_exam_release.py")
        done = run()
        self.assertIn(CLEAN, done.stdout, done.stderr)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

        with (taken / "services/mock_exam_media.py").open("a") as module:
            module.write("# another version\n")
        done = run()
        self.assertIn("检查用的代码不是", done.stdout, done.stderr)
        self.assertEqual(done.returncode, 1)

    # ---- The library as it will be after the release ----

    def test_a_paper_which_the_release_puts_right(self):
        """92-58 of the real library: question 30 has the answer C, and NOT GIVEN in the release."""
        name = "reading_jijing_92_test_58"
        text = (ROOT / f"static/reading_jijing/{name}.json").read_text(encoding="utf-8")
        paper = json.loads(text)
        [question] = [
            question
            for passage in paper["passages"]
            for group in passage["groups"]
            for question in group["questions"]
            if question["number"] == 30
        ]
        self.assertEqual(question["answer"], "NOT GIVEN")
        question["answer"] = "C"
        folder = self.server / "static/reading_jijing"
        folder.mkdir()
        (folder / f"{name}.json").write_text(json.dumps(paper), encoding="utf-8")
        self.base = self.commit()
        (folder / f"{name}.json").write_text(text, encoding="utf-8")
        self.release = self.commit()
        git(self.server, "checkout", "-q", "--detach", self.base)
        self.hours_ago(3)
        self.sql(f"UPDATE mock_exam SET reading_test_id = '{name}'")
        said = self.look(0)
        self.assertIn("现在的题库有问题，上线后就好，不用处理：阅读第 30 题", said)
        git(self.server, "checkout", "-q", "--detach", self.release)
        self.assertNotIn("第 30 题", self.look(0))

    def test_a_paper_which_the_release_breaks(self):
        self.hours_ago(3)
        self.released("reading", lambda unit: unit["groups"][0].update(questions=[]))
        said = self.look(1)
        self.assertIn("正在启用，现在能开考，上线后不能：阅读第 1 部分有一组没有题目", said)

    def test_only_what_the_release_changes_is_taken_from_it(self):
        """The papers and files which only the server has stay, and count."""
        self.hours_ago(3)
        self.released("writing", lambda unit: unit.update(prompt="Another prompt."))
        composed = {**full("reading"), "subject": "reading", "source": "exam_sprint_paper"}
        composed.pop("id")
        with patch.dict(os.environ, {"EXAM_SPRINT_STATE_DIR": ""}):
            test_id = save_sprint_paper(self.server, composed)
        self.sql(f"UPDATE mock_exam SET reading_test_id = '{test_id}'")
        self.assertIn("启用中的有 1 场可以开考", self.look(0))
        shutil.move(self.server / "instance/exam_sprint", self.server / "instance/elsewhere")
        self.assertIn(f"找不到阅读试卷 {test_id}", self.look(1))
        for place in (self.server / "instance/elsewhere", "instance/elsewhere"):
            self.running(environ=f"EXAM_SPRINT_STATE_DIR={place}")
            self.look(0)
        self.running()
        (self.server / ".env").write_text("# note\nEXAM_SPRINT_STATE_DIR='instance/elsewhere'\n")
        with patch.dict(os.environ, {"EXAM_SPRINT_STATE_DIR": "/nowhere"}):  # of this shell only
            self.assertIn("instance/elsewhere", self.look(0))
            self.assertEqual(os.environ["EXAM_SPRINT_STATE_DIR"], "/nowhere")

    def test_files_which_come_or_go_with_the_release(self):
        self.hours_ago(3)
        self.paper("listening", lambda unit: unit.update(audio="part1.mp3"))
        recording = self.server / "static/listening/part1.mp3"
        git(self.server, "checkout", "-q", "--detach", self.release)
        recording.parent.mkdir()
        recording.write_bytes(b"synthetic")
        with_it = self.release = self.commit()
        git(self.server, "checkout", "-q", "--detach", self.base)
        self.assertIn("上线后就好，不用处理：听力第 1 部分的录音缺失", self.look(0))
        git(self.server, "checkout", "-q", "--detach", with_it)
        recording.unlink()
        without, self.base = self.commit(), with_it
        git(self.server, "checkout", "-q", "--detach", self.base)
        said = self.look(1, release=without)
        self.assertIn("上线后不能：听力第 1 部分的录音缺失", said)

    # ---- What it cannot tell ----

    def test_a_recording_which_only_a_browser_can_try(self):
        self.hours_ago(3)
        self.paper("listening", lambda unit: unit.update(audio="/assets/absent.mp3"))
        said = self.look(0)
        self.assertIn("？ 考试 1：听力第 1 部分的录音（/assets/absent.mp3）", said)
        self.assertIn("有 1 处要人工确认", said)
        for lost in ("/static/listening/absent.aac", "missing.flac"):
            self.paper("listening", lambda unit, lost=lost: unit.update(audio=lost))
            self.assertIn("听力第 1 部分的录音缺失", self.look(1))

    # ---- The right server ----

    def test_the_code_of_the_site(self):
        self.hours_ago(3)
        self.assertIn(f"上线前的 {self.base[:8]}，准备换成 {self.release[:8]}", self.look(0))
        git(self.server, "checkout", "-q", "--detach", self.release)
        self.assertIn(f"已经是这次上线的 {self.release[:8]}", self.look(0))
        other = self.commit("--allow-empty")
        said = self.look(1)
        self.assertIn(f"服务器上是 {other[:8]}，不是上线前的 {self.base[:8]}", said)
        git(self.server, "checkout", "-q", "--detach", self.base)
        (self.server / "practice_tables.py").write_text("changed on the server")
        self.assertIn("有 1 个已跟踪的文件被改过", self.look(1))

    def test_a_file_in_the_way_of_the_release(self):
        self.hours_ago(3)
        new = self.server / "static/js/new.js"
        git(self.server, "checkout", "-q", "--detach", self.release)
        new.parent.mkdir()
        new.write_text("released")
        self.release = self.commit()
        git(self.server, "checkout", "-q", "--detach", self.base)
        self.look(0)
        new.parent.mkdir(exist_ok=True)
        new.write_text("somebody put it there")
        self.assertIn("会挡住部署：static/js/new.js", self.look(1))

    def test_git_does_not_answer(self):
        """It used to say "code unknown" and to find nothing wrong."""
        self.hours_ago(3)
        for release in ("0" * 40, "no-such-commit"):
            said = self.look(1, release=release)
            self.assertIn("读不到代码版本，后面的都没有检查", said)
            self.assertNotIn(CLEAN, said)
        shutil.rmtree(self.server / ".git")
        said = self.look(1)
        self.assertIn("读不到代码版本，后面的都没有检查", said)
        self.assertNotIn("模考试卷", said)

    def test_the_running_site(self):
        self.hours_ago(3)
        # The check reports real paths. On macOS the default temp directory can start
        # with /var even though the worker's cwd resolves to /private/var.
        site = self.server.resolve()
        self.assertIn(f"正在运行的网站在 {site}", self.look(0))
        self.assertIn("读不到正在运行的网站（进程 0）", self.look(1, pid=0))
        elsewhere = self.s.root / "elsewhere"
        elsewhere.mkdir()
        self.running(cwd=elsewhere)
        self.assertIn(f"正在运行的网站在 {elsewhere.resolve()}，不是 {site}", self.look(1))
        other = elsewhere / "app.db"
        other.write_bytes(b"")
        self.running(database=other)
        self.assertIn(f"正在运行的网站用的数据库是 {other.resolve()}", self.look(1))

    def test_database_must_be_confirmed_in_the_serving_worker(self):
        self.hours_ago(3)
        self.sql("UPDATE mock_exam SET is_active = 0")
        (self.proc / "101/fd/7").unlink()
        for options in ([], ["--window"]):
            self.assertIn("没有打开数据库", self.look(1, *options))
        # A descriptor in the master process is not proof of what serves students.
        (self.proc / "100/fd/7").symlink_to(self.database)
        self.assertIn("没有打开数据库", self.look(1, "--window"))

    def test_ambiguous_database_or_worker_stops_the_check(self):
        self.hours_ago(3)
        self.sql("UPDATE mock_exam SET is_active = 0")
        other = self.s.root / "other.db"
        other.touch()
        (self.proc / "101/fd/8").symlink_to(other)
        self.assertIn("多个数据库", self.look(1, "--window"))
        (self.proc / "101/fd/8").unlink()
        (self.proc / "102/fd").mkdir(parents=True)
        (self.proc / "102/fd/7").symlink_to(self.database)
        for children in ("101 102 ", ""):
            (self.proc / "100/task/100/children").write_text(children)
            self.assertIn("工作进程", self.look(1, "--window"))

    # ---- The window without exams ----

    def test_the_window(self):
        """Nobody may come in between the last look and the restart."""
        ready = self.s.listening_context()["start_url"]
        self.hours_ago(3)
        said = self.look(0)
        self.assertIn("正在启用的考试：1", said)
        self.assertIn("加 --window 再查一次", said)
        self.assertIn("考试 1 还在启用，学生随时可以进场", self.look(1, "--window"))
        self.sql("UPDATE mock_exam SET is_active = 0")
        said = self.look(0, "--window")
        self.assertNotIn("再查一次", said)
        self.assertIn("没有启用中的考试", said)
        self.assertEqual(self.start(ready, status=403)["code"], "exam_inactive")
        self.assertEqual(self.clock(), (None, None))
        self.assertIn(CLEAN, self.look(0, "--window"))

    def test_the_other_exams(self):
        self.hours_ago(3)
        with self.s.app.app_context():
            now = datetime.utcnow()
            attempt = {"actor_key": "a", "exam_id": "x", "sections_json": "[]"}
            db.session.add(ToeflMockAttempt(id="1", **attempt))
            db.session.add(ToeflMockAttempt(id="2", is_preview=True, **attempt))
            db.session.add(ToeflMockAttempt(id="3", status="completed", **attempt))
            test = {"student_name": "Synthetic Student", "created_by": 1}
            for n, status in enumerate(("pending", "in_progress", "submitted")):
                row = EntranceTestInvitation(token=str(n), status=status, started_at=now, **test)
                db.session.add(row)
            db.session.commit()
        said = self.look(1)
        self.assertIn("托福模考：1 人两小时内还在做", said)
        self.assertIn("入学测试：1 人两小时内还在做", said)


class BackupTest(WebPaperTest):
    """The backup which the steps ask for before anything is written."""

    def setUp(self):
        super().setUp()
        self.database = self.s.root / "synthetic.db"
        self.folder = self.s.root / "backups/one"

    def run_it(self, status, command, option, path, database=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            named = ["--database", str(database or self.database), option, str(path)]
            self.assertEqual(backup.main([command, *named]), status, out.getvalue())
        self.assertNotIn("Synthetic Student", out.getvalue())
        return out.getvalue()

    def test_a_copy_which_can_be_relied_on(self):
        before = self.database.read_bytes()
        said = self.run_it(0, "make", "--to", self.folder)
        self.assertEqual(self.database.read_bytes(), before)
        copy = self.folder / "app.db"
        self.assertIn(f"ok  {copy}\n", said)
        self.assertIn("模考场次 1 场", said)
        self.assertIn(hashlib.sha256(copy.read_bytes()).hexdigest(), said)
        self.assertEqual([p.stat().st_mode & 0o777 for p in (self.folder, copy)], [0o700, 0o600])
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_it(1, "make", "--to", self.folder)  # never over another one

    def test_a_copy_of_a_database_in_wal_mode_is_one_file(self):
        with closing(sqlite3.connect(self.database)) as writer:
            [mode] = writer.execute("PRAGMA journal_mode=WAL").fetchone()
            self.assertEqual(mode, "wal")
            with writer:
                writer.execute("UPDATE mock_exam_session SET student_name = 'in the -wal file'")
            self.run_it(0, "make", "--to", self.folder)
        copy = self.folder / "app.db"
        self.run_it(0, "compare", "--with", copy)
        self.assertEqual(list(self.folder.iterdir()), [copy])
        with backup.connect(copy, still=True) as connection:
            names = connection.execute("SELECT student_name FROM mock_exam_session").fetchall()
        self.assertEqual(names, [("in the -wal file",)])

    def test_a_damaged_copy_stops_the_release(self):
        broken, whole = self.s.root / "broken.db", self.database.read_bytes()
        with closing(sqlite3.connect(self.database)) as connection:
            [size] = connection.execute("PRAGMA page_size").fetchone()
            pages = "SELECT name, rootpage FROM sqlite_master WHERE type = 'table'"
            root = dict(connection.execute(pages).fetchall())
        everything = range(2, len(whole) // size + 1, 2)
        for number, damaged in enumerate((everything, [root["student_profile"]])):
            data = bytearray(whole)
            for page in damaged:
                data[(page - 1) * size : (page - 1) * size + 64] = b"\xff" * 64
            broken.write_bytes(data)
            said = self.run_it(1, "make", "--to", self.folder / str(number), database=broken)
            self.assertIn("备份不可用，停下", said)
            self.assertNotIn("sha256", said)

    def test_scores_which_changed_since(self):
        self.begin("writing")
        self.run_it(0, "make", "--to", self.folder)
        copy = self.folder / "app.db"
        self.assertIn("2 个成绩都没有变", self.run_it(0, "compare", "--with", copy))
        self.post("submit-writing", essay_task1="one two", essay_task2="three four")
        self.assertIn("2 个成绩都没有变", self.run_it(0, "compare", "--with", copy))
        with self.s.app.app_context():
            row = self.row()
            row.reading_correct, row.reading_ielts_score = 0, 0
            db.session.commit()
        said = self.run_it(1, "compare", "--with", copy)
        self.assertRegex(said, "考试 1 场次 1 阅读：备份时 1/1，.+ 分，现在 0/1，0.0 分\n")
        self.assertNotIn("听力", said)
