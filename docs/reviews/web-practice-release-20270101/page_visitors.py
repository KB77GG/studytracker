"""只读：两小时内打开卷子或精听、没有交卷的来源，是真浏览器还是只抓网页的程序。

在服务器 /root/apps/studytracker 目录运行，CHECK 是上线手册第 1 步准备的检查目录：
    .venv/bin/python page_visitors.py "$CHECK" "/var/log/nginx/access.log*"
只读 nginx 访问日志，不连数据库，不显示 IP、姓名、网址参数和口令。
线上脚本是 no-cache，真浏览器每次打开卷子都会再请求脚本。
24 小时内脚本、录音、接口都没有的，不是人在做题。
"""

import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from glob import glob

sys.path.insert(0, sys.argv[1])
from scripts import check_practice_release as check  # noqa: E402

BOT = re.compile(r"bot|spider|crawl|curl|wget|python|go-http|headless|^-?$", re.I)
ASSET = re.compile(r"/static/.+\.(?:js|css)$")
SOUND = re.compile(r"\.(?:mp3|m4a|wav|ogg)$|/audio(?:/|$)")


def main():
    now = datetime.now(timezone.utc).replace(tzinfo=None)  # noqa: UP017  服务器是 Python 3.10
    since = now - timedelta(hours=2)
    seen = check.visits(sys.argv[2:])
    last, pages, tasks = {}, Counter(), defaultdict(set)
    for (who, page), at in seen.used.items():
        if (who, page) in seen.opened and at > since:
            last[who] = max(at, last.get(who, at))
            pages[who] += seen.opened[(who, page)]
            tasks[who].add(page.task)
    traits, static = defaultdict(Counter), 0
    for name in sorted({n for pattern in sys.argv[2:] for n in glob(pattern)}):
        with check._open(name) as log:
            for visit in filter(None, map(check._visit, log)):
                if visit.at <= now - timedelta(hours=24):
                    continue
                asked = check._page(visit.asked)
                if visit.status not in check.ANSWERED:
                    continue
                if (
                    visit.at > since
                    and visit.method == "GET"
                    and check.PLAYER.fullmatch(asked.path)
                ):
                    last[visit.who] = max(visit.at, last.get(visit.who, visit.at))
                    pages[visit.who] += 1
                    tasks[visit.who].add(asked.task)
                kind = (
                    "脚本"
                    if ASSET.search(asked.path)
                    else (
                        "录音"
                        if SOUND.search(asked.path)
                        else "接口" if asked.path.startswith("/api/") else None
                    )
                )
                static += kind == "脚本" and visit.at > since
                if kind:
                    traits[visit.who][kind] += 1
    if not static:
        return print("日志里没有任何脚本请求，可能没有记录静态文件。这个办法判断不了，停下。")
    people = [who for who in last if traits[who]]
    print(f"两小时内全站有 {static} 次脚本请求，日志可以用来判断。")
    print(
        f"未交或精听的来源 {len(last)} 个：真浏览器 {len(people)} 个，只抓网页 {len(last) - len(people)} 个。"
    )
    for number, who in enumerate(sorted(last, key=last.get, reverse=True), 1):
        found = "、".join(f"{k}{n}次" for k, n in traits[who].items()) or "什么都没有加载"
        told = "自报是程序，" if BOT.search(who[1]) else ""
        homework = "有作业编号" if tasks[who] - {0} else "没有作业编号"
        minutes = (now - last[who]) // timedelta(minutes=1)
        print(f"  {number}. {told}{found}，{homework}，{pages[who]} 页，{minutes} 分钟前")
    print("结论：" + ("有真浏览器，先不要上线。" if people else "没有真浏览器在做题。"))


main()
