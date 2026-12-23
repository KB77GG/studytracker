#!/usr/bin/env python3
"""What stands in the way of the web mock exam release on a server. Run it before and after.

    .venv/bin/python scripts/check_mock_exam_release.py --app /root/apps/studytracker

It only reads. The database is opened read only, and app.py and config.py are never imported.
Papers pass the very check which the exam makes before it starts a clock, and every old sitting is
opened by the code of its review page. Prints ids and numbers: no names, tokens or answers.
Exit status 1 means that something has to be dealt with first.
"""

import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta
from importlib.metadata import version
from math import ceil
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flask import Flask
from werkzeug.utils import secure_filename

from models import (
    MockExam,
    MockExamBinding,
    MockExamPaperCopy,
    MockExamReview,
    MockExamSession,
    db,
)
from practice_tables import normalize_practice_tables
from scripts.create_mock_exam_paper_tables import STATEMENTS
from services import mock_exam_library as library
from services import mock_exam_media as media
from services import mock_exam_paper_copy as papers
from services import mock_exam_review as review
from services import mock_exam_review_papers as reviews
from services.exam_sprint_papers import load_sprint_paper
from services.exam_sprint_store import resolve_ninefen_document_path
from services.mock_exam_paper_check import NAMES

QUIET = timedelta(hours=2)  # a sitting without a sign of life for so long is not under way
FOLDERS = {
    "listening": ("listening_tests",),
    "reading": ("reading_tests", "reading_jijing"),
    "writing": ("writing_tests",),
}
TABLES = (MockExamPaperCopy.__tablename__, MockExamBinding.__tablename__)


class Report:
    def __init__(self):
        self.problems = 0

    def head(self, title):
        print(f"\n{title}")

    def say(self, text):
        print(f"  {text}")

    def stop(self, text):
        self.problems += 1
        print(f"  ✗ {text}")


# ---- The site, without app.py ----


def loaders(root):
    """The library as app.py reads it. A test holds the two against each other, paper by paper."""

    def paths(section, test_id):
        name = secure_filename(test_id)
        if section != "writing" and test_id.startswith("sprint_"):
            found = load_sprint_paper(root, section, test_id)
            return [found[1]] if found else []
        if section == "reading" and name.startswith("ninefen_"):
            return [resolve_ninefen_document_path(root, section, test_id)]
        return [root / "static" / folder / f"{name}.json" for folder in FOLDERS[section]]

    def load(section, test_id):
        path = next((p for p in paths(section, test_id) if p and p.exists()), None)
        try:
            paper = json.loads(path.read_text(encoding="utf-8")) if path else None
        except (OSError, ValueError):
            return None
        return paper if section == "writing" else normalize_practice_tables(paper)

    return {k: lambda test_id, k=k: (load(k, test_id),) for k in FOLDERS}


def site(root, database):
    """The models and the library of the real application on a connection which cannot write."""
    app = Flask(
        "mock_exam_release",
        root_path=str(root),
        static_folder=str(root / "static"),
        instance_path=str(root / "instance"),
    )
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        f"sqlite:///file:{quote(str(database))}?mode=ro&uri=true"
    )
    db.init_app(app)
    app.extensions["mock_exam_library"] = loaders(root)
    return app


# ---- What to look at ----


def environment(report, root, database):
    def git(*command):
        command = ["git", "--no-optional-locks", "-C", str(root), *command]
        return subprocess.run(command, capture_output=True, text=True).stdout.strip()

    names = ("Flask", "Werkzeug", "SQLAlchemy", "Flask-SQLAlchemy")
    size, free = database.stat().st_size, shutil.disk_usage(database.parent).free
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
        journal = connection.execute("PRAGMA journal_mode").fetchone()[0]
    report.head("环境")
    report.say(f"代码 {git('rev-parse', '--short=8', 'HEAD') or '未知'}")
    report.say(f"Python {sys.version.split()[0]} · SQLite {sqlite3.sqlite_version}")
    report.say(" · ".join(f"{name} {version(name)}" for name in names))
    report.say(f"数据库 {size / 1e6:.0f} MB（{journal}）· 磁盘可用 {free / 1e9:.1f} GB")
    if changed := git("status", "--porcelain", "--untracked-files=no").splitlines():
        report.stop(f"服务器上有 {len(changed)} 个已跟踪的文件被改过，部署会覆盖它们")
    if free < 2 * size + 1e9:
        report.stop("磁盘空间不够放一份数据库备份")


def tables(report, database):
    def columns(connection):
        return {t: connection.execute(f"PRAGMA table_info({t})").fetchall() for t in TABLES}

    with closing(sqlite3.connect(":memory:")) as connection:
        for statement in STATEMENTS:
            connection.execute(statement)
        wanted = columns(connection)
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
        found = columns(connection)
    report.head("新表")
    if missing := [t for t in TABLES if not found[t]]:
        report.stop(f"还没有建：{'、'.join(missing)}")
    elif found != wanted:
        report.stop("两张新表的结构和程序需要的不一致")
    else:
        report.say("两张新表已经建好。")


def _moments(row):
    names = [f"{k}_{e}_at" for k in papers.SECTIONS for e in ("started", "deadline", "submitted")]
    return [row.started_at, *filter(None, (getattr(row, name) for name in names))]


def _doing(row, now):
    """What this sitting is at, for somebody who decides whether to wait."""
    section = row.current_section if row.current_section in NAMES else "listening"
    where = f"考试 {row.exam_id} 场次 {row.id}：{NAMES[section]}"
    deadline = getattr(row, f"{section}_deadline_at")
    if not getattr(row, f"{section}_started_at"):
        return f"{where}还没有开始"
    if deadline and deadline > now:
        return f"{where}还剩 {ceil((deadline - now).total_seconds() / 60)} 分钟"
    return f"{where}时间已到，还没有收卷"


def students(report, now):
    """A restart in the middle of an exam is what this release must not do."""
    rows = MockExamSession.query.filter_by(status=MockExamSession.STATUS_IN_PROGRESS).all()
    lately = [row for row in rows if max(_moments(row)) > now - QUIET]
    report.head("学生")
    for row in lately:
        report.stop(_doing(row, now))
    if not lately:
        report.say("两小时内没有人在考试。")
    if left := len(rows) - len(lately):
        report.say(
            f"另有 {left} 场旧的没有考完。学生再打开时，过期的听力、阅读先收卷，"
            "等老师核对试卷后判分。"
        )


def _unfit(exam, section):
    """Why this section would not start, in the words which teachers get. Empty when it would."""
    try:
        paper = papers.current(exam, library.load, [section])[section]
    except papers.Unavailable as refusal:
        test_id = getattr(exam, f"{section}_test_id")
        return refusal.reason or f"找不到{NAMES[section]}试卷 {test_id}"
    part = media.lost_sound(paper) if section == "listening" else None
    return f"听力第 {part} 部分没有录音文件" if part else ""


def exams(report):
    """Every exam as its start will see it."""
    count, resting = Counter(), []
    report.head("模考试卷")
    for exam in MockExam.query.order_by(MockExam.id).all():
        reasons = "；".join(filter(None, (_unfit(exam, k) for k in papers.configured(exam))))
        count[exam.is_active, not reasons] += 1
        if reasons and exam.is_active:
            report.stop(f"考试 {exam.id} 正在启用，但不能开考：{reasons}")
        elif reasons:
            resting.append(f"考试 {exam.id} 已停用，它的试卷不能开考：{reasons}")
    active, idle = count[True, True], count[False, True] + len(resting)
    report.say(f"启用中的有 {active} 场可以开考；另有 {idle} 场已停用。")
    for line in resting:
        report.say(line)


def finished(report):
    """Every old sitting as its review will show it, and what teachers have to do."""
    rows = MockExamSession.query.filter_by(status=MockExamSession.STATUS_SUBMITTED).all()
    states, ticks, misgraded = Counter(), 0, 0
    report.head("旧场次")
    for row in rows:
        results = review.parse_json_list(row.reading_results_json)
        misgraded += bool(review.legacy_not_given_misgrades(results))
        try:
            for section, (paper, _units) in reviews.objective(row, library.load).items():
                states[section, paper.state] += 1
            if row.exam.writing_test_id:
                states["writing", reviews.load(row, "writing", library.load).state] += 1
            draft = row.review and row.review.status == MockExamReview.STATUS_DRAFT
            ticks += bool(draft and reviews.prompts(row, library.load).check)
        except Exception as error:  # whatever it is, the review page would fail as well
            report.stop(f"场次 {row.id} 的复盘打不开：{type(error).__name__}")
    report.say(f"已交卷 {len(rows)} 场。")
    for section, name in NAMES.items():
        shown = {state: n for (k, state), n in states.items() if k == section}
        if hidden := sum(shown.get(state, 0) for state in ("changed", "missing", "no_prompt")):
            report.say(f"{name}：{hidden} 场对不上现行题库，复盘只显示作答和结果，成绩不变。")
        if waiting := shown.get("waiting"):
            report.say(f"{name}：{waiting} 场等老师核对试卷后判分。")
    if misgraded:
        report.say(f"阅读：{misgraded} 场有疑似 NOT GIVEN 旧误判。上线后只提示，不再自动更正。")
    if ticks:
        report.say(f"{ticks} 份写作批改还没有发布。发布前要先核对题目并勾选。")


def main(arguments=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--app", required=True, type=Path, help="the folder which the site runs from"
    )
    parser.add_argument("--database", type=Path, help="app.db of that folder when left out")
    args = parser.parse_args(arguments)
    root = args.app.resolve()
    database = (args.database or root / "app.db").resolve()
    if not (root / "static").is_dir() or not database.is_file():
        parser.error("no site or no database there")
    report = Report()
    print("网页模考上线检查（只读）")
    environment(report, root, database)
    tables(report, database)
    # Whether a file is there is all that matters here. Reading every recording would be a load.
    there = patch.object(media, "_asset_digest", lambda *_file: "there")
    with site(root, database).app_context(), there:
        students(report, datetime.utcnow())
        exams(report)
        finished(report)
    found = report.problems
    print(f"\n结论：有 {found} 件事要先处理。" if found else "\n结论：没有发现要先处理的问题。")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
