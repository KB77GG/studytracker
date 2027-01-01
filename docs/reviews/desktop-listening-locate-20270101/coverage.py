"""只读：剑桥听力每道题能不能自动定位到答案句。用网页版已有的定位数据，不读音频，不改文件。

在仓库根目录运行（f20094e4 上跑过）：python docs/reviews/desktop-listening-locate-20270101/coverage.py
  单句：答案区间里只有一句，或者填空题的答案只出现在其中一句。
  片段：区间里有几句，不猜是哪一句，播放整个区间。
  手动：区间超过 60 秒，定位太粗，保留手动选段。
"""

import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from services.question_type_review import derive_listening_payload  # noqa: E402

LONGEST = 60
SMALL = "zero one two three four five six seven eight nine ten eleven twelve".split()
NUMBERS = {word: str(number) for number, word in enumerate(SMALL)}
CHECKED = (10, 20, 25, 30, 35, 40, 44, 47, 53, 56)  # 剑桥 18 Test 1 Section 1，人工核过的句子


def plain(text):
    text = re.sub(r"(?<=\d),(?=\d)", "", str(text).lower().replace("’", "'"))
    return " ".join(NUMBERS.get(word, word) for word in re.findall(r"[a-z0-9']+", text))


def answers(question):
    raw = [*(question.get("answers") or []), *re.split(r"\s*/\s*", str(question["answer"]))]
    spelled = {plain(re.sub(r"\([^)]*\)", "", str(a))) for a in raw}
    return (spelled | {plain(re.sub(r"[()]", "", str(a))) for a in raw}) - {""}


def is_choice(question):
    letters = re.fullmatch(r"[A-Z]([,/ ]+[A-Z])*", str(question["answer"]).strip())
    return bool(question.get("options") or letters)


def locate(question, rows):
    """("单句", 行号)、("片段", 行号列表) 或 ("手动", None)。"""
    review = question.get("audio_review") or {}
    if not review.get("available"):
        return "手动", None
    start, end = review["answer_start"], review["answer_end"]
    inside = [
        i for i, r in enumerate(rows) if r["start"] >= start - 0.002 and r["end"] <= end + 0.002
    ]
    if len(inside) == 1:
        return "单句", inside[0]
    if inside and not is_choice(question):
        wanted = answers(question)
        said = [i for i in inside if any(f" {a} " in f" {plain(rows[i]['en'])} " for a in wanted)]
        if len(said) == 1:
            return "单句", said[0]
    return ("片段", inside) if inside and end - start <= LONGEST else ("手动", None)


def main():
    found, lengths, sections, same = Counter(), [], 0, []
    for path in sorted((ROOT / "static/listening_tests").glob("*.json")):
        paper = json.loads(path.read_text(encoding="utf-8"))
        if paper.get("source") != "idictation_xyy":
            continue
        for section in derive_listening_payload(paper, static_root=ROOT / "static")["sections"]:
            sections += 1
            rows = section["transcript"]
            for group in section["groups"]:
                for question in group["questions"]:
                    how, where = locate(question, rows)
                    found["选择" if is_choice(question) else "填空", how] += 1
                    if how == "片段":
                        lengths.append(rows[where[-1]]["end"] - rows[where[0]]["start"])
                    if section["id"] == "ielts18_test1_s1" and how == "单句":
                        same.append(where == CHECKED[question["number"] - 1])
    total = sum(found.values())
    print(f"{sections} 个 Section，{total} 题")
    for how in ("单句", "片段", "手动"):
        count = sum(n for (_, kind), n in found.items() if kind == how)
        split = "，".join(f"{k}题 {found[k, how]}" for k in ("填空", "选择"))
        print(f"  {how}：{count} 题（{count / total:.0%}），{split}")
    print(f"  片段长度：中位 {statistics.median(lengths):.0f} 秒，最长 {max(lengths):.0f} 秒")
    print(f"  和人工核过的 10 题对照：自动到单句 {len(same)} 题，一致 {sum(same)} 题")


main()
