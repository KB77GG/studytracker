#!/usr/bin/env python3
"""What stands in the way of the web mock exam release on a server. Run it before and after.

    .venv/bin/python scripts/check_mock_exam_release.py --app /root/apps/studytracker \\
        --base 675e9426 --release COMMIT --pid "$(systemctl show studytracker -p MainPID --value)"

It only reads. The database is opened read only, and app.py and config.py are never imported. (For
a database in WAL mode SQLite may still put its -wal and -shm files beside it.) Papers pass the
very check which the exam makes before it starts a clock, in the library as the release will leave
it: the files which the release changes are taken from the release, all others, such as papers
composed on the server, from the server. Every old sitting is opened by the code of its review.

Prints ids and numbers: no names, tokens or answers. Exit status 1 means that something has to be
dealt with first. It cannot see pages which are still open, nor whether a recording can be played.
"""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import defaultdict
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from functools import lru_cache
from importlib.metadata import version
from math import ceil
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flask import Flask, current_app
from werkzeug.utils import secure_filename

from models import (
    EntranceTestDraft,
    EntranceTestInvitation,
    MockExam,
    MockExamBinding,
    MockExamPaperCopy,
    MockExamReview,
    MockExamSession,
    ToeflMockAttempt,
    db,
)
from practice_tables import normalize_practice_tables
from scripts.create_mock_exam_paper_tables import STATEMENTS
from services import mock_exam_library as library
from services import mock_exam_media as media
from services import mock_exam_paper_copy as papers
from services import mock_exam_review as review
from services import mock_exam_review_papers as reviews
from services.exam_sprint import state_directory
from services.exam_sprint_papers import load_sprint_paper
from services.exam_sprint_store import resolve_ninefen_document_path
from services.mock_exam_paper_check import NAMES

PROC = Path("/proc")
STATE = "EXAM_SPRINT_STATE_DIR"  # where the site keeps the papers composed on the server
QUIET = timedelta(hours=2)  # a sitting without a sign of life for so long is not under way
FOLDERS = {
    "listening": ("listening_tests",),
    "reading": ("reading_tests", "reading_jijing"),
    "writing": ("writing_tests",),
}
TABLES = (MockExamPaperCopy.__tablename__, MockExamBinding.__tablename__)


class Unreadable(Exception):
    """Git does not answer. Then nobody knows which code the site has, or will have."""


class Report:
    def __init__(self):
        self.problems = self.unknown = self.questions = 0

    def head(self, title):
        print(f"\n{title}")

    def say(self, text):
        print(f"  {text}")

    def stop(self, text):
        self.problems += 1
        print(f"  ✗ {text}")

    def unsure(self, text):
        """Nobody can tell from here. That is no reason to go on."""
        self.unknown += 1
        print(f"  ！ 无法确认{text}")

    def ask(self, text):
        self.questions += 1
        print(f"  ？ {text}")

    def end(self):
        found = f"有 {self.problems} 件事要先处理" if self.problems else "没有发现要先处理的问题"
        if self.unknown:
            found += f"，有 {self.unknown} 处无法确认，核实以前不要上线，见标 ！ 的"
        more = f"有 {self.questions} 处要人工确认，见标 ？ 的。" if self.questions else ""
        print(f"\n结论：{found}。{more}")
        return 1 if self.problems or self.unknown else 0


# ---- The code of the site, and the release ----


def git(root, *command):
    command = ["git", "--no-optional-locks", "-C", str(root), *command]
    done = subprocess.run(command, capture_output=True)
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").splitlines()
        raise Unreadable(said[0] if said else f"git {command[4]}")
    return done.stdout


def entries(root, *command):
    return [os.fsdecode(name) for name in git(root, *command).split(b"\0")]


def commit(root, name):
    return git(root, "rev-parse", "--verify", f"{name}^{{commit}}").decode().strip()


def foreign(root, release):
    """The modules at work here which are not those of the release."""
    tree = [entry.split("\t") for entry in entries(root, "ls-tree", "-rz", release) if entry]
    released = {name: about.split()[2] for about, name in tree}
    here, found = Path(__file__).resolve().parents[1], []
    for module in list(sys.modules.values()):
        path = Path(getattr(module, "__file__", None) or "/").resolve()
        name = path.relative_to(here).as_posix() if path.is_relative_to(here) else ""
        if name in released or name.startswith(("scripts/", "services/")):
            data = path.read_bytes()
            if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != released.get(name):
                found.append(name)
    return found


def code(report, root, base, release, folder):
    """{file of the site: what the release puts in its place} for the papers and their files."""
    head, base, release = (commit(root, name) for name in ("HEAD", base, release))
    report.head("代码")
    if head == release:
        report.say(f"服务器上已经是这次上线的 {release[:8]}。")
    elif head == base:
        report.say(f"服务器上是上线前的 {base[:8]}，准备换成 {release[:8]}。")
    else:
        report.stop(
            f"服务器上是 {head[:8]}，不是上线前的 {base[:8]}，也不是这次上线的 {release[:8]}"
        )
    if changed := git(root, "status", "--porcelain", "--untracked-files=no").splitlines():
        report.stop(f"服务器上有 {len(changed)} 个已跟踪的文件被改过，部署会覆盖它们")
    if foreign(root, release):
        report.stop(f"检查用的代码不是 {release[:8]} 里的，请重新取一份")
    listed = entries(root, "diff", "--no-renames", "--name-status", "-z", head, release)
    steps = dict(zip(listed[1::2], listed[::2], strict=False))  # {name: A, M or D}
    if there := [name for name, how in steps.items() if how == "A" and (root / name).exists()]:
        report.stop(f"服务器上有同名的文件，会挡住部署：{'、'.join(there[:3])}")
    changed = {}
    for name in [name for name in steps if name.startswith("static/")]:
        target = changed[root / name] = folder / name
        if steps[name] != "D":
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(git(root, "show", f"{release}:{name}"))
    return changed


# ---- The site, without app.py ----


def settings(root, main):
    """{name: value} as config.py finds them when the site starts. ``main`` is its process."""
    file, found = root / ".env", {}
    lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
    environment = (main / "environ").read_bytes().decode("utf-8", "replace").split("\0")
    for line in [*environment, *lines]:
        name, _sign, value = line.partition("=")
        found.setdefault(name.strip(), value.strip().strip("'").strip('"'))
    return found


def running(report, pid, root, database):
    """The serving worker's composed papers folder, or None if the site cannot be confirmed."""
    report.head("正在运行的网站")
    main = PROC / str(pid)
    try:
        where = (main / "cwd").resolve(strict=True)
        folder = settings(root, main).get(STATE)
        workers = [n for file in main.glob("task/*/children") for n in file.read_text().split()]
        if len(workers) != 1:
            report.stop(f"应有 1 个工作进程，实际发现 {len(workers)} 个。请核对服务状态")
            return None
        files = [link.resolve() for link in (PROC / workers[0] / "fd").iterdir()]
    except OSError as error:
        report.stop(f"读不到正在运行的网站（进程 {pid}）：{type(error).__name__}")
        return None
    if where == root:
        report.say(f"正在运行的网站在 {where}。")
    else:
        report.stop(f"正在运行的网站在 {where}，不是 {root}")
        return None
    opened = {
        file for file in files if file == database or file.suffix in {".db", ".sqlite", ".sqlite3"}
    }
    if not opened:
        report.stop("工作进程现在没有打开数据库，无法确认。请等网站正常访问数据库后重查")
        return None
    if len(opened) > 1:
        report.stop("工作进程打开了多个数据库，无法确认。请先核对数据库路径")
        return None
    if database not in opened:
        report.stop(f"正在运行的网站用的数据库是 {next(iter(opened))}，不是 {database}")
        return None
    report.say(f"它用的数据库就是 {database}。")
    return str(where / folder) if folder else ""


def loaders(root, changed=()):
    """The library as app.py reads it. A test holds the two against each other, paper by paper.

    ``changed`` says which files the release puts in the place of those of the site.
    """
    changed = dict(changed)

    def paths(section, test_id):
        name = secure_filename(test_id)
        if section != "writing" and test_id.startswith("sprint_"):
            found = load_sprint_paper(root, section, test_id)
            return [found[1]] if found else []
        if section == "reading" and name.startswith("ninefen_"):
            return [resolve_ninefen_document_path(root, section, test_id)]
        own = [root / "static" / folder / f"{name}.json" for folder in FOLDERS[section]]
        return [changed.get(path, path) for path in own]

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
    return app


@contextmanager
def view(app, root, changed):
    """The papers, recordings and images as they are, or with ``changed`` as they will be."""
    app.extensions["mock_exam_library"] = loaders(root, changed)
    found = media.local

    def local(address):
        path = found(address)
        return changed.get(path, path)

    with patch.object(media, "local", local):
        yield


# ---- What to look at ----


def environment(report, database):
    packages = ("Flask", "Werkzeug", "SQLAlchemy", "Flask-SQLAlchemy")
    size, free = database.stat().st_size, shutil.disk_usage(database.parent).free
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
        journal = connection.execute("PRAGMA journal_mode").fetchone()[0]
    report.head("环境")
    report.say(f"Python {sys.version.split()[0]} · SQLite {sqlite3.sqlite_version}")
    report.say(" · ".join(f"{name} {version(name)}" for name in packages))
    report.say(f"数据库 {size / 1e6:.0f} MB（{journal}）· 磁盘可用 {free / 1e9:.1f} GB")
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
        report.say("两张新表已经建好，结构一致。")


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


def _where(rows):
    """Which sittings these are, for teachers. Never whose."""
    exams = {}
    for row in rows:
        exams.setdefault(row.exam_id, []).append(str(row.id))
    return "；".join(f"考试 {exam} 场次 {'、'.join(ids)}" for exam, ids in sorted(exams.items()))


def _others(since):
    """How many are at exams of other kinds. A restart interrupts them as well."""
    attempts = ToeflMockAttempt.query.filter_by(status="in_progress", is_preview=False)
    yield "托福模考", attempts.filter(ToeflMockAttempt.updated_at > since).count()
    tests = EntranceTestInvitation.query.filter_by(status="in_progress")
    seen = db.or_(EntranceTestInvitation.started_at > since, EntranceTestDraft.last_seen_at > since)
    yield "入学测试", tests.outerjoin(EntranceTestDraft).filter(seen).count()


def students(report, now):
    """A restart in the middle of an exam is what this release must not do."""
    rows = MockExamSession.query.filter_by(status=MockExamSession.STATUS_IN_PROGRESS).all()
    lately = [row for row in rows if max(_moments(row)) > now - QUIET]
    others = [(name, count) for name, count in _others(now - QUIET) if count]
    report.head("学生")
    for row in lately:
        report.stop(_doing(row, now))
    for name, count in others:
        report.stop(f"{name}：{count} 人两小时内还在做")
    if not lately and not others:
        report.say("两小时内没有人在考试。页面开着不动的看不出来。")
    if left := [row for row in rows if row not in lately]:
        report.say(
            f"另有 {len(left)} 场旧的没有考完：{_where(left)}。学生再打开时，过期的听力、阅读"
            "先收卷，等老师核对试卷后判分。"
        )


def _states(app, root, changed):
    """{exam: (why it would not start, what a person has to look at)}, each paper checked once."""
    rows, once = MockExam.query.order_by(MockExam.id).all(), lru_cache(None)(papers.readiness)
    with view(app, root, changed):
        return {exam: papers.obstacles(exam, library.load, once) for exam in rows}


def exams(report, app, root, changed, window):
    """Every exam as its start will see it once the release is there, and as it is now."""
    after = _states(app, root, changed)
    now = _states(app, root, {}) if changed else after
    active = [exam for exam in after if exam.is_active]
    ready = [exam for exam in active if not after[exam][0]]
    report.head("模考试卷")
    if active:
        report.say(f"正在启用的考试：{'、'.join(str(exam.id) for exam in active)}")
    else:
        report.say("没有启用中的考试。")
    report.say(f"启用中的有 {len(ready)} 场可以开考；另有 {len(after) - len(active)} 场已停用。")
    for exam, (reasons, unknown) in after.items():
        why, before = "；".join(reasons), "；".join(now[exam][0])
        if window and exam.is_active:
            report.stop(f"考试 {exam.id} 还在启用，学生随时可以进场。先停用，上线后再启用")
        if why and exam.is_active:
            how = "但不能开考" if before or not changed else "现在能开考，上线后不能"
            report.stop(f"考试 {exam.id} 正在启用，{how}：{why}")
        elif why:
            report.say(f"考试 {exam.id} 已停用，它的试卷不能开考：{why}")
        elif before:
            report.say(f"考试 {exam.id} 现在的题库有问题，上线后就好，不用处理：{before}")
        for what in unknown if exam.is_active else ():
            report.ask(f"考试 {exam.id}：{what}无法由系统核对，请在浏览器里打开试一下")


def finished(report):
    """Every old sitting as its review will show it, and what teachers have to do."""
    rows = MockExamSession.query.filter_by(status=MockExamSession.STATUS_SUBMITTED).all()
    states, ticks, doubtful = defaultdict(list), 0, []
    report.head("旧场次")
    for row in rows:
        results = review.parse_json_list(row.reading_results_json)
        if numbers := review.legacy_not_given_misgrades(results):
            score = f"现在 {row.reading_correct}/{row.reading_total}"
            doubtful.append(
                f"考试 {row.exam_id} 场次 {row.id}：第 {'、'.join(numbers)} 题，{score}"
            )
        try:
            for section, (paper, _units) in reviews.objective(row, library.load).items():
                states[section, paper.state].append(row)
            if row.exam.writing_test_id:
                states["writing", reviews.load(row, "writing", library.load).state].append(row)
            draft = row.review and row.review.status == MockExamReview.STATUS_DRAFT
            ticks += bool(draft and reviews.prompts(row, library.load).check)
        except Exception as error:  # whatever it is, the review page would fail as well
            report.stop(f"场次 {row.id} 的复盘打不开：{type(error).__name__}")
    report.say(f"已交卷 {len(rows)} 场。")
    for section, name in NAMES.items():
        if hidden := sum(len(states[section, k]) for k in ("changed", "missing", "no_prompt")):
            report.say(f"{name}：{hidden} 场对不上现行题库，复盘只显示作答和结果，成绩不变。")
        if waiting := states[section, "waiting"]:
            report.say(f"{name}：{len(waiting)} 场等老师核对试卷后判分：{_where(waiting)}。")
    if doubtful:
        report.say(
            f"阅读：{len(doubtful)} 场有疑似 NOT GIVEN 旧误判，上线后不自动更正，请老师核对："
        )
        for line in doubtful:
            report.say(f"  {line}")
    if ticks:
        report.say(f"{ticks} 份写作批改还没有发布。发布前要先核对题目并勾选。")


def options(about):
    parser = argparse.ArgumentParser(
        description=about, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--app", required=True, type=Path, help="the folder which the site runs from"
    )
    parser.add_argument("--database", type=Path, help="app.db of that folder when left out")
    parser.add_argument("--base", required=True, help="the commit which the site has before")
    parser.add_argument("--release", required=True, help="the reviewed commit")
    parser.add_argument("--pid", required=True, type=int, help="the main process of the site")
    parser.add_argument(
        "--window", action="store_true", help="right before the restart: no exam may be open"
    )
    return parser


def main(arguments=None):
    return look(options(__doc__), arguments, "网页模考上线检查（只读）")


def look(parser, arguments, title, more=lambda *_: None):
    """``more`` is what another release has to look at besides. See check_practice_release.py."""
    args = parser.parse_args(arguments)
    root = args.app.resolve()
    database = (args.database or root / "app.db").resolve()
    if not (root / "static").is_dir() or not database.is_file():
        parser.error("no site or no database there")
    report = Report()
    print(title)
    with tempfile.TemporaryDirectory() as folder:
        try:
            changed = code(report, root, args.base, args.release, Path(folder))
            here = commit(root, "HEAD") == commit(root, args.release)
        except Unreadable as error:
            report.stop(f"读不到代码版本，后面的都没有检查：{error}")
            return report.end()
        composed = running(report, args.pid, root, database)
        if composed is None:
            return report.end()
        with patch.dict(os.environ, {STATE: composed}), site(root, database).app_context():
            everything(report, root, database, changed, args.window)
            more(report, args, root, database)
    if not args.window and not here:
        print("\n上线前，还要在没有人考试的时候加 --window 再查一次。")
    return report.end()


def everything(report, root, database, changed, window):
    report.say(f"组卷目录是 {state_directory(root)}。")
    environment(report, database)
    tables(report, database)
    students(report, datetime.utcnow())
    exams(report, current_app, root, changed, window)
    with view(current_app, root, changed):
        finished(report)


if __name__ == "__main__":
    sys.exit(main())
