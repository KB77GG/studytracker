#!/usr/bin/env python3
"""What stands in the way of the web practice release on a server. Run it before and after.

    .venv/bin/python scripts/check_practice_release.py --app /root/apps/studytracker \\
        --base f1160de9 --release COMMIT --log /var/log/nginx/access.log* \\
        --pid "$(systemctl show studytracker -p MainPID --value)"

First all that scripts/check_mock_exam_release.py looks at, then what only this release changes:
the tables which its start adds, the settings, the students who practise on the web and will have
to sign in, and the homework which a student or a parent would no longer see.

It only reads, and prints ids and numbers: no names, no value of a setting, no line of the log.
Exit status 1 means that something has to be dealt with first.
"""

import gzip
import re
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from glob import glob
from pathlib import Path
from typing import NamedTuple
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models import (
    ClassroomGrant,
    ParentStudentLink,
    PracticeQrLogin,
    PracticeRound,
    QuestionTypePracticeAttempt,
    StudentProfile,
    Task,
    User,
    WritingTypingAttempt,
    db,
)
from scripts import audit_practice_task_visibility as visibility
from scripts import check_mock_exam_release as first
from services import classroom_passcode, practice_access
from services.task_date_gate import beijing_today

LATELY = timedelta(days=60)
ADDED = (ClassroomGrant, PracticeRound, PracticeQrLogin)  # by the start, see app.py
SETTING = re.compile(r'(?:environ\.get|_env_bool)\(\s*"(\w+)"')
ON_THE_WEB = "网页端自主"  # how the note of free practice on the web begins
# address - user [time] "request" status size "page it came from" "browser"
REQUEST = re.compile(
    r'(\S+) .*?\[([^]]+)\] "(GET|POST) ([^ "]+)[^"]*" (\d+) \S+ "([^"]*)" "([^"]*)"'
)
OF_PRACTICE = re.compile(r"/(?:reading|listening|practice)/")
PAPER = re.compile(
    r"/(?:(?:reading|listening)/(?:test|jijing)|practice/(?:question-types/task|sprint/reading))/"
    r"[^/]+"
)
# Of the pages for homework only these two kinds still open by their link alone.
SIGN_IN = re.compile(r"/(?:listening/(?!jijing/)|reading/(?!study/)).+")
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


class Visits(NamedTuple):
    """What the log of nginx tells. A paper is (address, browser, page, homework).

    Students with the same kind of device in one school have the same address and browser.
    """

    oldest: date | None  # of its days. None: there is no log which can be read
    opened: dict  # {paper: when it was last opened}
    handed: dict  # {paper: when it was last handed in}
    tasks: set  # homework which was answered on a page that will ask for an account


def _page(address):
    """(path, homework) of an address on the site."""
    parts = urlsplit(address)
    number = parse_qs(parts.query).get("task_id", [""])[0]
    return parts.path, int(number) if number.isascii() and number.isdecimal() else None


def visits(patterns):
    oldest, opened, handed, tasks = None, {}, {}, set()
    for name in {name for pattern in patterns for name in glob(pattern)}:
        reader = gzip.open if name.endswith(".gz") else open
        with reader(name, "rt", encoding="utf-8", errors="replace") as log:
            for number, line in enumerate(log):
                if number and not OF_PRACTICE.search(line):
                    continue  # the first line of a file says from when it is
                if not (found := REQUEST.match(line)):
                    continue
                address, at, method, asked, status, page, browser = found.groups()
                at = datetime.strptime(at, "%d/%b/%Y:%H:%M:%S %z").astimezone(timezone.utc)
                at = at.replace(tzinfo=None)
                oldest = min(oldest or at.date(), at.date())
                (path, _), (came, task) = _page(asked), _page(page)
                if status not in {"200", "304"}:
                    continue
                if method == "GET" and PAPER.fullmatch(path):
                    paper = (address, browser, *_page(asked))
                    opened[paper] = max(opened.get(paper, at), at)
                elif method == "POST" and path.startswith("/api/"):
                    if path.endswith("/submit"):
                        paper = (address, browser, came, task)
                        handed[paper] = max(handed.get(paper, at), at)
                    if task and SIGN_IN.fullmatch(came):
                        tasks.add(task)
    return Visits(oldest, opened, handed, tasks)


def working(report, seen, now, window):
    """An open page keeps the code it came with. Another version of the site may refuse its answers,
    and does not find those which it has kept in the browser."""
    report.head("正在网页上做题")
    if not seen.oldest:
        return report.ask("没有读到访问日志（--log），看不出现在有没有人在做，请自己确认")
    lately = [
        at
        for paper, at in seen.opened.items()
        if at > now - first.QUIET and seen.handed.get(paper, at) <= at
    ]
    if not lately:
        return report.say("两小时内没有人打开过卷子，或者打开以后都交了。")
    text = (
        f"两小时内打开过、之后没有交的卷子有 {len(lately)} 份，"
        f"最近一份在 {(now - max(lately)) // timedelta(minutes=1)} 分钟前打开"
    )
    if window:
        return report.stop(f"{text}。请等学生交完")
    return report.say(f"{text}。")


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
    """(names, profile ids) of the students who practised on the web lately."""
    since, day = now - LATELY, (beijing_today() - LATELY).isoformat()
    exam = QuestionTypePracticeAttempt
    rows = [
        db.session.query(Task.student_name).filter(
            Task.note.startswith(ON_THE_WEB), Task.date >= day
        ),
        db.session.query(exam.student_name).filter(
            db.or_(exam.started_at > since, exam.submitted_at > since)
        ),
    ]
    tasks = sorted(seen.tasks)
    for start in range(0, len(tasks), 500):
        some = tasks[start : start + 500]
        rows.append(db.session.query(Task.student_name).filter(Task.id.in_(some)))
    names = {name for query in rows for (name,) in query.distinct().all()}
    typed = db.session.query(WritingTypingAttempt.student_profile_id)
    return names, {n for (n,) in typed.filter(WritingTypingAttempt.started_at > since).distinct()}


def entries(report, seen, now):
    """From this release on, practice on the web needs an account which can sign in there."""
    names, numbers = _practised(seen, now)
    everybody = StudentProfile.query.filter_by(is_deleted=False).all()
    states, all_states = defaultdict(list), defaultdict(int)
    for profile in everybody:
        state, where = _entry(profile)
        all_states[state] += 1
        if profile.full_name in names or profile.id in numbers:
            states[state].append(where)
    report.head("网页登录")
    count, ready = sum(map(len, states.values())), len(states[READY])
    report.say(f"最近 {LATELY.days} 天，{count} 名学生在网页上做过练习，其中 {ready} 名能登录。")
    if seen.oldest:
        report.say(
            f"（在网页上交老师布置的卷子，从访问日志里数，"
            f"最早到 {seen.oldest.month} 月 {seen.oldest.day} 日。）"
        )
    else:
        report.ask("没有读到访问日志（--log），只在网页上交老师布置的卷子的学生没有数进来")
    for state, where in states.items():
        if state != READY:
            report.stop(f"{len(where)} 名上线后登录不了（{state}）：{_grouped(where)}")
    if lost := names - {profile.full_name for profile in everybody}:
        report.say(f"另有 {len(lost)} 个姓名没有对应的学生档案，可能已经改名或删除。")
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
        if other:
            text = f"有 {len(other)} 份的姓名和所在计划的学生不是一个人，上线后归计划的学生。"
            tell(f"{text}先确认是给谁的" if ahead else text)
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
    return f"作业 {_ids(sorted(tasks)[:10])}{' 等' if tasks[10:] else ''}"


def parents(report):
    """A link holds the name of the child. It has to be the name of one profile only."""
    links = ParentStudentLink.query.filter_by(is_active=True).all()
    lost = [k for k in links if not practice_access.parent_visible(k.student_name)]
    names = {k.student_name for k in lost}
    live = StudentProfile.query.filter_by(is_deleted=False)
    children = {p.id: p.full_name for p in live if p.full_name in names}
    report.head("家长")
    report.say(f"{len(links)} 条家长绑定，{len(links) - len(lost)} 条照常可以查看。")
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
    now, seen = datetime.now(timezone.utc).replace(tzinfo=None), visits(args.log)
    head, release = (first.commit(root, name) for name in ("HEAD", args.release))
    additions(report, database, head == release)
    settings(report, args, root)
    working(report, seen, now, args.window)
    entries(report, seen, now)
    homework(report, database)
    parents(report)
    namesakes(report)


def main(arguments=None):
    parser = first.options(__doc__)
    parser.add_argument("--log", nargs="+", default=[], help="the access logs of nginx")
    return first.look(parser, arguments, "网页刷题改版上线检查（只读）", more)


if __name__ == "__main__":
    sys.exit(main())
