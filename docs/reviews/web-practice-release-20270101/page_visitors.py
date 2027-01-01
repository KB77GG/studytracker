"""只读：两小时内打开卷子或精听、没有交卷的来源，有没有像人的。

在服务器 /root/apps/studytracker 目录运行，CHECK 是上线手册第 1 步准备的检查目录：
    .venv/bin/python page_visitors.py "$CHECK" "/var/log/nginx/access.log*"
只读 nginx 访问日志，不连数据库，不显示 IP、姓名、网址参数和口令。

线上脚本是 no-cache，真人的浏览器每次打开页面都会把脚本和样式全部请求一遍。
在 a02c31f4 上用真浏览器量过：阅读卷子 12 个，听力卷子 11 个，精听 7 个。
只取了一部分的，页面没有完整打开过，多半是换着地址抓网页的程序。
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
DOOR = re.compile(
    r"/(?:practices?|login|classroom|listening|(?:reading|listening)/(?:tests|jijing)|student/.*)"
)
NEED = {"精听": 6, "卷子": 9}  # 比量到的少一到三个，宁可多算成人


def main():
    now = datetime.now(timezone.utc).replace(tzinfo=None)  # noqa: UP017  服务器是 Python 3.10
    since = now - timedelta(hours=2)
    seen = check.visits(sys.argv[2:])
    last, kinds, homework = {}, defaultdict(Counter), set()

    def opened(who, page, at, kind, count=1):
        last[who] = max(at, last.get(who, at))
        kinds[who][kind] += count
        if page.task:
            homework.add(who)

    for (who, page), at in seen.used.items():
        if (who, page) in seen.opened and at > since:
            opened(who, page, at, "卷子", seen.opened[(who, page)])
    assets, sounds, sent, doors, everywhere = defaultdict(set), Counter(), Counter(), set(), 0
    for name in sorted({n for pattern in sys.argv[2:] for n in glob(pattern)}):
        with check._open(name) as log:
            for visit in filter(None, map(check._visit, log)):
                if visit.at <= now - timedelta(hours=24) or visit.status not in check.ANSWERED:
                    continue
                asked = check._page(visit.asked)
                if visit.method == "POST":
                    sent[visit.who] += 1
                elif ASSET.search(asked.path):
                    assets[visit.who].add(asked.path)
                    everywhere += visit.at > since
                elif SOUND.search(asked.path):
                    sounds[visit.who] += 1
                elif DOOR.fullmatch(asked.path):
                    doors.add(visit.who)
                elif visit.at > since and check.PLAYER.fullmatch(asked.path):
                    opened(visit.who, asked, visit.at, "精听")
    if not everywhere:
        return print("日志里没有任何脚本请求，这个办法判断不了，停下。")

    def why(who):
        need = min(NEED[kind] for kind in kinds[who])
        return [
            told
            for told, true in (
                ("有作业编号", who in homework),
                (f"完整打开过（脚本 {len(assets[who])} 个）", len(assets[who]) >= need),
                (f"放过录音 {sounds[who]} 次", sounds[who]),
                (f"提交过 {sent[who]} 次", sent[who]),
            )
            if true
        ]

    people = [who for who in last if why(who)]
    print(
        f"来源 {len(last)} 个：像人的 {len(people)} 个，没有完整打开的 {len(last) - len(people)} 个。"
    )
    for number, who in enumerate(sorted(last, key=last.get, reverse=True), 1):
        page = "、".join(f"{kind}{count}页" for kind, count in kinds[who].items())
        told = "；".join(why(who)) or f"没有完整打开，只取了脚本 {len(assets[who])} 个"
        told += "；自报是程序" if BOT.search(who[1]) else ""
        told += "；进过练习列表或登录页" if who in doors else ""
        mark = "像人" if why(who) else "不像"
        print(
            f"  {number}. {mark}：{page}，{(now - last[who]) // timedelta(minutes=1)} 分钟前，{told}"
        )
    print("结论：" + ("有像人的来源，先不要上线。" if people else "没有像人的来源。"))


main()
