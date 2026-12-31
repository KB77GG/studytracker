#!/usr/bin/env python3
"""What stands in the way of the web practice release on a server. Run it before and after.

    curl -s -o /dev/null "https://studytracker.xin/login?look-123"
    .venv/bin/python scripts/check_practice_release.py --app /root/apps/studytracker \\
        --base a02c31f4 --release COMMIT --log /var/log/nginx/access.log* --mark look-123 \\
        --pid "$(systemctl show studytracker -p MainPID --value)"

First all that scripts/check_mock_exam_release.py looks at, then what only this release changes:
the tables which its start adds, the settings, the students who practise on the web and will have
to sign in, and the homework which a student or a parent would no longer see.

It only reads, and prints ids and numbers: no names, no value of a setting, no line of the log.
Exit status 1 means that something has to be dealt with first, or that nobody can tell from here.
"""

import gzip
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from glob import glob
from pathlib import Path
from typing import NamedTuple
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models import (
    ClassFeedback,
    ClassroomGrant,
    ParentStudentLink,
    PlanItem,
    PracticeQrLogin,
    PracticeRound,
    QuestionTypePracticeAttempt,
    StudentProfile,
    StudyPlan,
    Task,
    User,
    WritingTypingAttempt,
    db,
)
from scripts import audit_practice_task_visibility as visibility
from scripts import check_mock_exam_release as first
from services import classroom_passcode, parent_access, practice_access
from services.task_date_gate import beijing_today

LATELY = timedelta(days=60)
ADDED = (ClassroomGrant, PracticeRound, PracticeQrLogin)  # by the start, see app.py
SETTING = re.compile(r'(?:environ\.get|_env_bool)\(\s*"(\w+)"')
ON_THE_WEB = "网页端自主"  # how the note of free practice on the web begins
# address - user [time] "request" status size "page it came from" "browser"
REQUEST = re.compile(r'(\S+) .*?\[[^]]+\] "([A-Z]+) ([^ "]+)[^"]*" (\d+) \S+ "([^"]*)" "([^"]*)"')
WHEN = re.compile(r"\[(\d\d/[A-Z][a-z]{2}/\d{4}:\d\d:\d\d:\d\d [+-]\d{4})\]")
ANSWERED = {"200", "204", "206", "304"}
OF_PRACTICE = re.compile(r"(?:reading|listening|practice)/")
QUESTION_TYPE = "/practice/question-types/task/"  # the number of the homework follows
PAPER = re.compile(
    rf"(?:/(?:reading|listening)/(?:test|jijing)/|{QUESTION_TYPE}|/practice/sprint/reading/)[^/]+"
)
# Of the pages for homework only these two kinds still open by their link alone.
SIGN_IN = re.compile(
    rf"(?:/listening/(?!jijing/)|/reading/(?!study/)|{QUESTION_TYPE}|/practice/sprint/reading/).+"
)
SENTENCE = re.compile(r"/api/student/listening/task/(\d+)(?:/|$)")
PLAYER = re.compile(r"/listening/(?!tests$|jijing$|upload$)[^/]+")
ONLY_ON_THE_WEB = ("writing_practice", "question_type_practice")  # and the papers of the sprint
APART = timedelta(hours=1)  # at most, between the last line of a log and the first of the next
WEEK = timedelta(days=7)
READY, NO_PASSWORD, NO_ACCOUNT = "能登录", "只有微信登录，没有网页密码", "档案没有绑定账号"
MOST = 50  # pieces of homework to list one by one
HIDDEN = {
    "name shared with a deleted profile": "姓名和一份已经删除的档案相同",
    "plan item deleted": "所在的计划项已经删除",
    "plan link points to a missing plan item": "所在的计划项不存在",
    "study plan missing or deleted": "所在的计划不存在或已经删除",
    "study plan belongs to another or deleted student": "所在的计划是别人的，或学生已经删除",
    "bound to a missing or deleted profile": "绑定的学生档案不存在或已经删除",
    "bound to another student": "绑定的是别的学生",
}


def _ids(numbers):
    return "、".join(map(str, sorted(numbers)))


def additions(report, database, started):
    """What app.py adds by itself. If that fails, only the log of the service says so."""
    wanted = {model.__tablename__: set(model.__table__.columns.keys()) for model in ADDED}
    wanted["task"], missing = {"practice_student_id"}, []
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
        for table, names in wanted.items():
            there = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
            missing += sorted(f"{table}.{name}" for name in names - there) if there else [table]
        indexes = {row[1] for row in connection.execute("PRAGMA index_list(task)")}
    if practice_access.OWNER_INDEX not in indexes:
        missing.append(practice_access.OWNER_INDEX)
    report.head("启动时自动补的表、列和索引")
    if not missing:
        report.say("都已经在了。")
    elif started:
        report.stop(f"新代码已经在服务器上，但还缺：{'、'.join(missing)}。请看网站的启动日志")
    else:
        report.say(f"现在没有：{'、'.join(missing)}。新代码第一次启动时会自己补上，不用手工建。")


def settings(report, args, root):
    report.head("设置（只看有没有，不显示内容）")
    given = first.settings(root, first.PROC / str(args.pid))
    base, release = (first.git(root, "show", f"{c}:config.py") for c in (args.base, args.release))
    before, after = base.decode(), release.decode()

    def own(name):
        """Not left out, and not the value which anybody can read in the public code."""
        value = given.get(name)
        return value if value and f'"{value}"' not in before + after else ""

    if not given.get("CLASSROOM_PASSCODE"):
        report.stop("没有设置课堂口令 CLASSROOM_PASSCODE，上线后老师开不了课堂")
    elif not own("CLASSROOM_PASSCODE"):
        report.stop("课堂口令还是公开代码里的那个，谁都能看到，请换掉")
    elif classroom_passcode.weak(own("CLASSROOM_PASSCODE")):
        report.stop(f"课堂口令太短，至少要 {classroom_passcode.MIN_LENGTH} 个字符")
    else:
        report.say("课堂口令已经设置。")
    if own("SECRET_KEY"):
        report.say("SECRET_KEY 已经设置。")
    else:
        report.stop("SECRET_KEY 没有设置，或者还是公开代码里的那个。不改，别人可以伪造登录")
    if not (own("WECHAT_SECRET") or own("WECHAT_APP_SECRET")):
        report.ask("微信小程序密钥用的是公开代码里的那个。不影响这次上线，请尽快到微信后台重置")
    fresh = set(SETTING.findall(after)) - set(SETTING.findall(before))
    if opened := sorted(name for name in fresh if given.get(name)):
        report.stop(f"新功能的设置已经写在服务器上：{'、'.join(opened)}。这次先去掉")
    else:
        report.say("学习桌、扫码登录、换卷等新功能都没有打开。")


class Visit(NamedTuple):
    at: datetime
    who: tuple  # (address, browser). Students with the same device in one school share them
    method: str
    asked: str
    status: str
    page: str  # which it came from


class Page(NamedTuple):
    path: str
    part: int  # section or passage: each has answers of its own. 0: the whole paper
    task: int  # homework, or 0


class Visits:
    """What the log of nginx tells. A paper is (who, Page)."""

    def __init__(self):
        self.oldest = None  # None: there is no log which can be read
        self.since = None  # nothing is missing from then on. None: not known to be of this site
        self.opened = Counter()  # {paper: how many are open, that is, not handed in since}
        self.used = {}  # {paper: when it was last in use while it was open}
        self.unseen = {}  # the same, where the log does not show that it was opened
        self.listening = {}  # intensive listening: only the task, not a segment POST, says done
        self.tasks = set()  # homework which was answered on a page that will ask for an account
        self.lost = 0  # answers handed in on such a page, nobody can tell which

    def add(self, visit):
        asked, page = _page(visit.asked), _page(visit.page)
        answers = visit.method == "POST" and asked.path.startswith("/api/")
        handed = answers and asked.path.endswith("/submit")
        if visit.method == "GET" and PLAYER.fullmatch(asked.path):
            self.listening[asked.task] = visit.at
        elif PLAYER.fullmatch(page.path):
            self.listening[page.task] = visit.at
        elif page.path in ("", "-", "/") and (sentence := SENTENCE.match(asked.path)):
            self.listening[int(sentence[1])] = visit.at
        if visit.method == "GET" and PAPER.fullmatch(asked.path):
            paper = visit.who, asked
            # Homework is of one student, who has loaded the page again. Anything else may be open
            # on a second device of the same kind.
            self.opened[paper] = 1 if asked.task else self.opened[paper] + 1
            self.used[paper] = visit.at
            self.unseen.pop(paper, None)  # a picture may be there before the page is complete
        elif PAPER.fullmatch(page.path):
            self._at_work(visit, page, handed)
        if answers and page.task and SIGN_IN.fullmatch(page.path):
            self.tasks.add(page.task)
        elif answers and page.path in ("", "-", "/"):  # the browser keeps the page to itself
            self._without_page(visit, asked.path, handed)

    def _at_work(self, visit, page, handed):
        paper = visit.who, page
        if handed:
            self.used.setdefault(paper, visit.at)
            self.unseen.pop(paper, None)
            self.opened[paper] -= 1
            if self.opened[paper] < 1:
                del self.opened[paper]
        elif paper in self.opened:
            self.used[paper] = visit.at
        elif paper not in self.used:  # else it was handed in, and is only looked at
            self.unseen[paper] = visit.at

    def _without_page(self, visit, path, handed):
        if sentence := SENTENCE.match(path):
            self.tasks.add(int(sentence[1]))
        path = path[len("/api") : -len("/submit")]
        if handed and SIGN_IN.fullmatch(path):
            name = path.rpartition("/")[2]
            own = [page for who, page in self.used if who == visit.who]
            same = [page for page in own if page.path.endswith(f"/{name}")]
            self.tasks.update(page.task for page in same if page.task)
            self.lost += not same


def _page(address):
    """An address on the site, as far as it says whose answers these are."""
    try:
        parts = urlsplit(address)
    except ValueError:
        return Page("", 0, 0)
    given = parse_qs(parts.query)
    numbers = [given.get(name, [""])[0] for name in ("section", "passage", "task_id")]
    if parts.path.startswith(QUESTION_TYPE):
        numbers[2] = parts.path[len(QUESTION_TYPE) :]
    section, passage, task = (int(n) if n.isascii() and n.isdecimal() else 0 for n in numbers)
    return Page(parts.path, section or passage, task)


def _when(line):
    """None: this is no line of a log of nginx."""
    if not (found := WHEN.search(line)):
        return None
    at = datetime.strptime(found[1], "%d/%b/%Y:%H:%M:%S %z").astimezone(timezone.utc)
    return at.replace(tzinfo=None)


def _visit(line):
    """None: it is not in the usual format."""
    at, found = _when(line), REQUEST.match(line)
    if not at or not found:
        return None
    address, method, asked, status, page, browser = found.groups()
    return Visit(at, (address, browser), method, asked, status, page)


def _open(name):
    how = {"mode": "rt", "encoding": "utf-8", "errors": "replace"}
    return gzip.open(name, **how) if name.endswith(".gz") else open(name, **how)


def _begins(name):
    with _open(name) as log:
        return next(filter(None, map(_when, log)), None)


def visits(patterns, mark=None):
    """``mark`` is what a visit made just now had in its address. The log which shows it is that
    of this site, is written now, and has the usual format."""
    seen, ends, marked = Visits(), {}, []
    names = {name for pattern in patterns for name in glob(pattern)}
    begins = {name: at for name in names if (at := _begins(name))}
    for name in sorted(begins, key=begins.get):
        line = ""
        with _open(name) as log:
            for line in log:
                own = bool(mark) and mark in line
                if (own or OF_PRACTICE.search(line)) and (visit := _visit(line)):
                    if own:
                        marked.append(name)
                    if visit.status in ANSWERED:
                        seen.add(visit)
        ends[name] = _when(line) or begins[name]
    seen.opened.update(dict.fromkeys(seen.unseen, 1))
    seen.used.update(seen.unseen)
    seen.oldest = min(begins.values(), default=None)
    if marked:
        current = marked[0]  # access.log. Then come access.log.1 and access.log.2.gz
        own = [name for name in begins if name.startswith(current)]
        seen.oldest, seen.since = min(begins[name] for name in own), begins[current]
        for name in sorted(own, key=ends.get, reverse=True):
            if ends[name] >= seen.since - APART:
                seen.since = min(seen.since, begins[name])
    return seen


def _doubt(seen, now, reach):
    """Why the log does not say everything since then. Empty: it does."""
    if not seen.oldest:
        return "没有读到访问日志（--log）"
    if not seen.since:
        return "访问日志里没有刚才那一次访问（--mark），可能不是这个网站的，或者没有在写"
    start = seen.since  # older rotations before a gap do not establish continuous coverage
    if start > now - reach:
        return f"访问日志只有最近 {_long(now - start)}的"
    return ""


def _long(time):
    minutes, day = time // timedelta(minutes=1), time // timedelta(days=1)
    if day:
        return f"{day} 天"
    return f"{minutes} 分钟" if minutes < 120 else f"{minutes // 60} 小时"


def working(report, seen, now, window):
    """An open page keeps the code it came with. Another version of the site may refuse its answers,
    and does not find those which it has kept in the browser."""
    report.head("正在网页上做题")
    if doubt := _doubt(seen, now, first.QUIET):
        report.unsure(f"现在有没有人在做题：{doubt}")
    active = {task for task, at in seen.listening.items() if at > now - first.QUIET}
    if active:
        finished = db.session.query(Task.id).filter(
            Task.id.in_(active), Task.status == "done", Task.completion_rate >= 100
        )
        pending = active - {task for (task,) in finished}
        if pending:
            text = "两小时内有精听活动，尚未完成或无法确认是否做完"
            if pending - {0}:
                text += f"（{_some(pending - {0})}）"
            report.stop(f"{text}。请等学生做完") if window else report.say(f"{text}。")
    lately = {
        paper: seen.used[paper] for paper in seen.opened if seen.used[paper] > now - first.QUIET
    }
    if not lately:
        return doubt or report.say("两小时内没有人打开过卷子，或者打开以后都交了。")
    text = (
        f"两小时内打开过、之后没有交的卷子有 {sum(seen.opened[paper] for paper in lately)} 份，"
        f"最近一次在 {(now - max(lately.values())) // timedelta(minutes=1)} 分钟前"
    )
    if window:
        return report.stop(f"{text}。请等学生交完")
    return report.say(f"{text}。")


def typing(report, now, window):
    """What is typed on the pages for writing is kept nowhere until it is finished."""
    attempt = WritingTypingAttempt
    count = attempt.query.filter(
        attempt.status == attempt.STATUS_IN_PROGRESS, attempt.started_at > now - first.QUIET
    ).count()
    if count:
        text = f"写作打字：{count} 篇在两小时内开始，还没有完成"
        report.stop(f"{text}。请等学生做完") if window else report.say(f"{text}。")


def _entry(profile):
    """(whether and why not this student can sign in on the web, where an admin finds them)."""
    user = profile.user
    if user is None:
        return NO_ACCOUNT, f"档案 {profile.id}"
    if user.role != User.ROLE_STUDENT:
        return "绑定的不是学生账号", f"账号 {user.id}"
    if not user.is_active:
        return "账号已经停用", f"账号 {user.id}"
    if user.password_hash in ("N/A", "", None):
        return NO_PASSWORD, f"账号 {user.id}"
    return READY, f"账号 {user.id}"


def _practised(seen, now):
    """Task IDs for web use, old attempts with their fallback names, and typing profile IDs."""
    since, day = now - LATELY, (beijing_today() - LATELY).isoformat()
    exam = QuestionTypePracticeAttempt
    tasks = db.session.query(Task.id).filter(
        Task.date >= day, db.or_(Task.note.startswith(ON_THE_WEB), _only_on_the_web())
    )
    attempts = db.session.query(exam.task_id, exam.student_name).filter(
        db.or_(exam.started_at > since, exam.submitted_at > since)
    )
    typed = db.session.query(WritingTypingAttempt.student_profile_id)
    numbers = {n for (n,) in typed.filter(WritingTypingAttempt.started_at > since).distinct()}
    return seen.tasks | {n for (n,) in tasks}, dict(attempts.all()), numbers


def _only_on_the_web():
    sprint = Task.reading_test_id.startswith("ninefen_")
    return db.func.coalesce(db.or_(Task.grading_mode.in_(ONLY_ON_THE_WEB), sprint), False)


def _on_either():
    """Tasks that may be done on the web or in the mini program."""
    paper = db.or_(
        db.func.coalesce(Task.reading_test_id, "") != "",
        db.and_(
            db.func.coalesce(Task.listening_exercise_id, "") != "",
            db.func.coalesce(Task.listening_resource_type, "") != "jijing",
        ),
    )
    ahead = db.session.query(Task.id).filter(
        Task.date >= beijing_today().isoformat(),
        db.func.coalesce(Task.grading_mode, "") != "reading_study",
        paper,
    )
    return {number for (number,) in ahead}


def _owners(report, wanted, legacy, profiles):
    """A plan or a binding survives a rename. Read only columns present before rollout."""
    live = {p.id for p in profiles if not p.is_deleted}
    names = defaultdict(list)
    for profile in profiles:  # a deleted namesake still leaves two possible owners
        names[profile.full_name].append(profile.id)
    columns = {c["name"] for c in db.inspect(db.engine).get_columns("task")}
    bound = Task.practice_student_id if "practice_student_id" in columns else db.null()
    query = (
        db.session.query(
            Task.id,
            Task.student_name,
            bound,
            Task.plan_item_id,
            PlanItem.is_deleted,
            StudyPlan.student_id,
            StudyPlan.is_deleted,
        )
        .outerjoin(PlanItem, Task.plan_item_id == PlanItem.id)
        .outerjoin(StudyPlan, PlanItem.plan_id == StudyPlan.id)
    )
    tasks = sorted(wanted | legacy.keys())
    owners, by_name = {}, dict(legacy)
    for start in range(0, len(tasks), 500):
        rows = query.filter(Task.id.in_(tasks[start : start + 500])).all()
        for task, name, binding, item, item_gone, student, plan_gone in rows:
            by_name.pop(task, None)
            if item is not None:
                if not item_gone and not plan_gone and binding in (None, student):
                    owners[task] = student
            elif binding is not None:
                owners[task] = binding
            else:
                by_name[task] = name
    for task, name in by_name.items():
        if len(names[name]) == 1:
            owners[task] = names[name][0]
    if lost := {name for name in by_name.values() if not names[name]}:
        report.say(f"另有 {len(lost)} 个姓名没有对应的学生档案，可能已经改名或删除。")
    if missing := [task for task in tasks if owners.get(task) not in live]:
        report.unsure(f"需要网页登录的作业归属：{_some(missing)}，请核对计划和学生档案")
    return owners


def entries(report, seen, now):
    """From this release on, practice on the web needs an account which can sign in there."""
    report.head("网页登录")
    tasks, legacy, numbers = _practised(seen, now)
    optional = _on_either()
    profiles = StudentProfile.query.all()
    everybody = [profile for profile in profiles if not profile.is_deleted]
    owners = _owners(report, tasks | optional, legacy, profiles)
    numbers.update(owners.get(task) for task in tasks | legacy.keys())
    either = {owners.get(task) for task in optional}
    states, perhaps, all_states = defaultdict(list), defaultdict(list), defaultdict(int)
    for profile in everybody:
        state, where = _entry(profile)
        all_states[state] += 1
        if profile.id in numbers:
            states[state].append(where)
        elif profile.id in either:
            perhaps[state].append(where)
    count, ready = sum(map(len, states.values())), len(states[READY])
    report.say(
        f"最近 {LATELY.days} 天，{count} 名学生在网页上做过练习，或者有只能在网页上做的作业"
        f"（写作、题型专项、7 天冲刺阅读），其中 {ready} 名能登录。"
    )
    if doubt := _doubt(seen, now, WEEK):
        report.unsure(f"在网页上交过作业的学生有没有数全：{doubt}")
    else:
        when = seen.since + timedelta(hours=8)
        report.say(
            "（在网页上交老师布置的剑桥、机经和精听，从访问日志里数，"
            f"最早到 {when.month} 月 {when.day} 日。）"
        )
    if seen.lost:
        report.unsure(f"是谁在网页上交的作业：有 {seen.lost} 次，日志里看不出是哪一份")
    for state, where in states.items():
        if state != READY:
            report.stop(f"{len(where)} 名上线后登录不了（{state}）：{_grouped(where)}")
    for state, where in perhaps.items():
        if state != READY:
            report.ask(
                f"另有 {len(where)} 名今天和以后有剑桥、阅读机经或精听作业，现在登录不了网页"
                f"（{state}）：{_grouped(where)}。在小程序里做的不受影响，在网页上做的要先能登录"
            )
    listed = "；".join(f"{state} {n} 名" for state, n in all_states.items())
    report.say(f"全部 {len(everybody)} 份学生档案：{listed}。")


def _grouped(where):
    """["账号 3", "账号 5"] → 账号 3、5"""
    [kind] = {text.split()[0] for text in where}
    return f"{kind} {_ids(int(text.split()[1]) for text in where)}"


def _one_by_one(report, tasks):
    """What it takes to find out for whom a piece of homework was meant."""
    for task in sorted(tasks, key=lambda task: (task.date, task.task))[:MOST]:
        by = f"账号 {task.creator} 布置" if task.creator else "没有记下谁布置的"
        plan = f"（计划 {task.plan}）" if task.plan else ""
        whose = f"归档案 {task.owner}{plan}" if task.owner else "谁也看不到"
        report.say(
            f"  作业 {task.task}，{task.date}，{by}。"
            f"上线后{whose}，作业上的姓名对应档案 {_ids(task.named)}"
        )
    if len(tasks) > MOST:
        report.say(f"  还有 {len(tasks) - MOST} 份没有列出来。")


def _older_moves(database, before):
    """Find transfers before the normal audit window, including finished work.

    Read short pages of ownership columns. Do not build a second in-memory copy of
    the task history, or hold a read lock while processing a page.
    """
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as conn:
        live = dict(conn.execute("SELECT id, full_name FROM student_profile WHERE is_deleted=0"))
        names = set(live.values())
        columns = {c[1] for c in conn.execute("PRAGMA table_info(task)")}
        bound = "t.practice_student_id" if "practice_student_id" in columns else "NULL"
        rounds = bool(conn.execute("PRAGMA table_info(practice_round)").fetchone())
        query = f"""
            SELECT t.rowid, t.id, t.date, t.student_name, t.plan_item_id, p.student_id,
                   {bound}, t.listening_resource_type
              FROM task t
              LEFT JOIN plan_item i ON i.id=t.plan_item_id AND i.is_deleted=0
              LEFT JOIN study_plan p ON p.id=i.plan_id AND p.is_deleted=0
             WHERE t.rowid > ? AND t.rowid <= ? ORDER BY t.rowid LIMIT 500
        """
        last = conn.execute("SELECT max(rowid) FROM task").fetchone()[0]
        cursor = 0
        while rows := conn.execute(query, (cursor, last)).fetchall():
            cursor = rows[-1][0]
            for _, number, date, name, item, student, binding, kind in rows:
                if date and date >= before:
                    continue
                owner = student if item is not None else binding
                if owner not in live or binding not in (None, owner):
                    continue  # No valid owner, not a transfer to someone else.
                if name not in names or name == live[owner]:
                    continue  # A rename with no other live match, or no ownership change.
                if kind == "jijing":
                    # A contradictory recording of the submitter hides the task.
                    if rounds and "practice_student_id" in columns:
                        if db.session.scalar(practice_access._jijing_conflicts([number], owner)):
                            continue
                    elif binding is None and conn.execute(
                        "SELECT 1 FROM listening_test_submission WHERE task_id=? "
                        "AND student_name!='' AND student_name!=?", (number, name)
                    ).fetchone():
                        continue
                yield number


def _history(report, database, before, recent):
    total = len(recent)
    sample = [task.task for task in recent[:10]]
    for number in _older_moves(database, before):
        total += 1
        if len(sample) < 10:
            sample.append(number)
    if total:
        suffix = " 等" if total > len(sample) else ""
        report.stop(
            f"有 {total} 份历史作业的归属需要核对：作业 {_ids(sample)}{suffix}。"
            "作业上的姓名对应其他在用档案，请先核对计划或绑定和已有成绩。"
        )


def homework(report, database):
    """Whose a task is no longer goes by the name alone.

    That the new rule finds one student does not make it theirs. The old pages gave whatever has a
    name to the first profile with it, so a person has to say for whom it was meant.
    """
    today, before = beijing_today().isoformat(), (beijing_today() - LATELY).isoformat()
    report.head("作业归属")
    for when, days, ahead in (
        ("今天和以后的作业", {"since": today}, True),
        (f"之前 {LATELY.days} 天的作业", {"since": before, "until": today}, False),
    ):
        tell = report.stop if ahead else report.say
        found = visibility.audit(database, ids=sys.maxsize, **days)
        tasks = defaultdict(list, found["examples"])
        shared = tasks[visibility.NARROWED] + tasks[visibility.SHARED]
        other = [task for task in tasks[visibility.MOVED] if task.named]
        report.say(f"{when}一共 {found['tasks']} 份。")
        if shared:
            text = f"有 {len(shared)} 份的姓名有几份档案在用，上线后最多一份看得到。"
            tell(f"{text}先确认是给谁的，不要重新保存" if ahead else text)
        if not ahead:
            _history(report, database, before, other)
        elif other:
            text = f"有 {len(other)} 份的姓名和所在计划的学生不是一个人，上线后归计划的学生。"
            report.stop(f"{text}先确认是给谁的")
        if ahead:
            _one_by_one(report, shared + other)
        if renamed := [task.task for task in tasks[visibility.MOVED] if not task.named]:
            report.say(
                f"有 {len(renamed)} 份以后归所在计划的学生，不看作业上的姓名：{_some(renamed)}"
            )
        for kind, reason in HIDDEN.items():
            if some := [task.task for task in tasks[visibility.HIDDEN + kind]]:
                profiles = _ids(found["profiles"][visibility.HIDDEN + kind])
                tell(
                    f"有 {len(some)} 份上线后学生看不到（{reason}）：{_some(some)}，档案 {profiles}"
                )


def _some(tasks):
    return f"作业 {_ids(sorted(tasks)[:10])}{' 等' if len(tasks) > 10 else ''}"


def _feedback_losses(report, links, excluded, retired):
    """Report lost history once per child and return newly ambiguous bindings only."""
    if not links:
        return 0
    inspector = db.inspect(db.session.connection())
    table = ClassFeedback.__tablename__
    if not inspector.has_table(table) or not {"student_name", "scheduler_student_id"} <= {
        column["name"] for column in inspector.get_columns(table)
    }:
        report.unsure("排课编号与课堂反馈归属，请核对课堂反馈表")
        return None

    # A parent link identifies homework by name. The feedback API must also
    # identify the scheduler student. Read only aggregate counts, no feedback text.
    families = defaultdict(set)
    for link in links:
        families[link.student_name].add(link.parent_id)
    name = ClassFeedback.student_name
    number = ClassFeedback.scheduler_student_id
    groups = (
        db.session.query(name, db.func.count(), db.func.count(db.distinct(number)))
        .group_by(name)
    )
    archived, former = 0, set()
    affected, hidden, parents = 0, 0, set()
    for label, count, identifiers in groups:
        if label in retired:
            archived += count
            former.update(families[label])
        if label in excluded or label not in families or identifiers < 2:
            continue
        child = parent_access.Child(label, practice_access.unique_profile(label))
        # A different known owner is normal filtering. An ambiguous name
        # suppresses the child's entire feedback list, including unnumbered rows.
        if child.feedback() is False:
            affected += len(families[label])
            hidden += count
            parents.update(families[label])
    if archived:
        report.stop(
            f"{len(former)} 位家长的绑定只对应已删除档案，{archived} 条历史课堂反馈将不可见。"
            "请先核对原档案和家长关联。"
        )
    if affected:
        report.stop(
            f"{len(parents)} 位家长的 {affected} 条绑定存在排课归属不明，"
            f"{hidden} 条课堂反馈将不可见。请先核对学生档案和排课编号。"
        )
    return affected


def parents(report):
    """A link holds the name of the child. It has to be the name of one profile only."""
    report.head("家长")
    enabled = ParentStudentLink.query.filter_by(is_active=True)
    links = enabled.join(User, User.id == ParentStudentLink.parent_id).filter(
        User.role == User.ROLE_PARENT, User.is_active
    ).all()
    if inactive := enabled.count() - len(links):
        report.say(f"{inactive} 条绑定没有对应的在用家长账号，未计入下面的可见性检查。")
    lost = [k for k in links if not practice_access.parent_visible(k.student_name)]
    names = {k.student_name for k in lost}
    live = StudentProfile.query.filter_by(is_deleted=False)
    children = {p.id: p.full_name for p in live if p.full_name in names}
    affected = _feedback_losses(report, links, names, names.difference(children.values()))
    if affected is None:
        report.say(f"{len(links)} 条家长绑定，课堂反馈可见性尚未核实。")
    else:
        report.say(f"{len(links)} 条家长绑定，{len(links) - len(lost) - affected} 条照常可以查看。")
    if there := {k.parent_id for k in lost if k.student_name in children.values()}:
        report.stop(
            f"{len(there)} 位家长上线后看不到孩子的记录（孩子的姓名和另一份档案相同）："
            f"账号 {_ids(there)}，孩子的档案 {_ids(children)}"
        )
    if gone := sum(k.student_name not in children.values() for k in lost):
        report.say(f"有 {gone} 条绑定的孩子档案已经删除，以后不再显示。")


def namesakes(report):
    """Where the last two come from. Pages do not list the profiles which are deleted.

    Homework is still assigned by name. Of two profiles in use the second would get none.
    """
    since = (beijing_today() - LATELY).isoformat()
    names = db.session.query(Task.student_name).filter(Task.date >= since).distinct()
    busy, sharing = {name for (name,) in names}, defaultdict(list)
    for profile in StudentProfile.query.order_by(StudentProfile.id):
        sharing[profile.full_name].append(profile)
    groups = [g for g in sharing.values() if len(g) > 1 and not all(p.is_deleted for p in g)]
    report.head("同名的学生档案")
    for group in groups:
        gone = [profile.id for profile in group if profile.is_deleted]
        live = [profile.id for profile in group if not profile.is_deleted]
        text = f"档案 {_ids(profile.id for profile in group)} 同名"
        if gone:
            text += f"，其中 {_ids(gone)} 已经删除"
        if len(live) > 1:
            text += f"，{_ids(live)} 都在用，" if gone else "，都在用，"
            if group[0].full_name in busy:
                report.stop(
                    f"{text}最近 {LATELY.days} 天有作业。"
                    f"作业按姓名布置，上线后新布置的只会到档案 {min(live)}"
                )
                continue
            text += f"最近 {LATELY.days} 天没有作业"
        report.say(f"{text}。")
    if not groups:
        report.say("没有。")


def more(report, args, root, database):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    seen = visits(args.log, args.mark)
    head, release = (first.commit(root, name) for name in ("HEAD", args.release))
    additions(report, database, head == release)
    settings(report, args, root)
    working(report, seen, now, args.window)
    typing(report, now, args.window)
    entries(report, seen, now)
    homework(report, database)
    parents(report)
    namesakes(report)


def main(arguments=None):
    parser = first.options(__doc__)
    parser.add_argument("--log", nargs="+", default=[], help="the access logs of nginx")
    parser.add_argument("--mark", help="what a visit made to the site just now had in its address")
    return first.look(parser, arguments, "网页刷题改版上线检查（只读）", more)


if __name__ == "__main__":
    sys.exit(main())
