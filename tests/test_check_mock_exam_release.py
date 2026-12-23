"""The look at a server before the web mock exam release: what stops it, and that it only reads."""

import contextlib
import hashlib
import io
import json
import re
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from models import MockExam, db
from scripts import check_mock_exam_release as check
from scripts import create_mock_exam_paper_tables as tables
from services.exam_sprint_papers import save_sprint_paper
from tests.exam_integrity_e2e_support import exam_payload
from tests.test_mock_exam_paper_copy import WebPaperTest

ROOT = Path(__file__).resolve().parents[1]
STEPS = ROOT / "docs/reviews/web-mock-exam-release-20261223/README.md"
QUIET = "两小时内没有人在考试。"
CLEAN = "没有发现要先处理的问题。"


class ReleaseCheckTest(WebPaperTest):
    def setUp(self):
        super().setUp()
        self.server = self.s.root / "server"
        self.database = self.s.root / "synthetic.db"
        for section, folders in check.FOLDERS.items():
            folder = self.server / "static" / folders[0]
            folder.mkdir(parents=True)
            shutil.copy(self.s.paper(section), folder)

    def paper(self, section, change):
        """Changes the paper on the server."""
        folder = self.server / "static" / check.FOLDERS[section][0]
        path = folder / f"synthetic-{section}.json"
        paper = json.loads(path.read_text())
        change((paper.get("sections") or paper.get("passages") or paper["tasks"])[0])
        path.write_text(json.dumps(paper))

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

    def look(self, status):
        """What it says. The database stays as it was, and nothing personal is printed."""
        before, out = hashlib.sha256(self.database.read_bytes()).digest(), io.StringIO()
        with contextlib.redirect_stdout(out):
            found = check.main(["--app", str(self.server), "--database", str(self.database)])
        said = out.getvalue()
        self.assertEqual(hashlib.sha256(self.database.read_bytes()).digest(), before)
        for private in ("Synthetic Student", self.s.token, "TEST1"):
            self.assertNotIn(private, said)
        self.assertEqual(found, status, said)
        self.assertEqual("✗" in said, bool(status), said)
        return said

    def test_students_in_an_exam_stop_the_release(self):
        self.assertIn("听力还没有开始", self.look(1))
        self.begin("reading")
        self.assertIn("阅读还剩 60 分钟", self.look(1))
        self.s.expire("reading")
        self.assertIn("阅读时间已到，还没有收卷", self.look(1))
        self.hours_ago(3)
        said = self.look(0)
        self.assertIn(QUIET, said)
        self.assertIn("另有 1 场旧的没有考完", said)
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
        self.assertIn("正在启用，但不能开考：听力第 1 部分没有录音文件", self.look(1))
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
        marked_wrong = [{"answer": "NG", "value": "NOT", "marks": 1, "awarded": 0}]
        self.sql(
            f"UPDATE mock_exam_session SET reading_results_json = '{json.dumps(marked_wrong)}'"
        )
        self.assertIn("阅读：1 场有疑似 NOT GIVEN 旧误判", self.look(0))
        self.sql("UPDATE mock_exam_session SET listening_total = NULL")
        self.assertIn("听力：1 场等老师核对试卷后判分", self.look(0))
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
                check.main(["--app", str(self.server), "--database", str(self.database)])
        self.assertGreater(len(commits), 4 * 3)  # the exams, then the old sitting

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
        """It runs before the new code is there: from a folder with the files named in the steps."""
        self.hours_ago(3)
        named = re.search(r"git archive FETCH_HEAD (.+?) \|", STEPS.read_text(encoding="utf-8"))
        taken = self.s.root / "taken"
        for name in named[1].split():
            target = taken / name
            target.parent.mkdir(parents=True, exist_ok=True)
            copy = shutil.copytree if (ROOT / name).is_dir() else shutil.copy
            copy(ROOT / name, target)
        script = taken / "scripts/check_mock_exam_release.py"
        command = [sys.executable, "-W", "ignore", str(script), "--app", str(self.server)]
        done = subprocess.run(
            [*command, "--database", str(self.database)], capture_output=True, text=True
        )
        self.assertIn(CLEAN, done.stdout, done.stderr)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
