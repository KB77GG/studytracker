"""Two original miniatures and six named fictional stories. Coordinates are mock data."""

import json

from reader.lab import HERE as READER
from shelf.lab import HERE as SHELF

from .coordinates import directory, parse

ISLAND = "ielts12_test5_p1"
BELL = "ielts12_test6_p2"
PENDING = "ielts18_test2_p2"
NOTICES = {PENDING: parse("reading_test", "ielts18_test2_reading", PENDING)}

# Deliberately shuffled, with test IDs supplied separately from passage IDs.
# Each key names one specific original draft, never its index in a file.
SAMPLES = {
    "radio": (
        "reading_jijing",
        "reading_jijing_18_test_2",
        "reading_jijing_18_test_2_p3",
        "午夜电台",
    ),
    "ielts98_test2_p1": ("reading_test", "ielts18_test2_reading", "ielts18_test2_p3", "雪中来信"),
    "ielts99_test1_p2": ("reading_test", "ielts12_test6_reading", BELL, "雾中钟声"),
    "ielts99_test2_p1": ("reading_test", "ielts12_test7_reading", "ielts12_test7_p3", "末班渡船"),
    "roof": ("reading_test", "ielts18_test2_reading", "ielts18_test2_p1", "屋顶雨量站"),
    "ielts98_test1_p1": ("reading_test", "ielts12_test8_reading", "ielts12_test8_p1", "星夜地图"),
    "ielts99_test1_p1": ("reading_test", "ielts12_test5_reading", ISLAND, "岛上图书馆"),
    "ielts98_test1_p2": ("reading_test", "ielts18_test1_reading", "ielts18_test1_p2", "玻璃花园"),
}
HEADERS = {
    draft: dict(source_kind=kind, test_id=test, passage_id=pid)
    for draft, (kind, test, pid, _) in SAMPLES.items()
}
DIRECTORY = directory(HEADERS.values(), {pid: alias for _, _, pid, alias in SAMPLES.values()})


def line(index, sentence, translation, parts, notes):
    return dict(
        id=f"A{index}",
        paragraph_label="A",
        sentence_index=index,
        sentence=sentence,
        translation=translation,
        structure=[dict(role=role, text=span, level=0) for role, span in parts],
        difficult_points=notes,
        expressions=[],
    )


def originals():
    island = json.loads((READER / "island.json").read_text())
    drafts = [island, *json.loads((SHELF / "stories.json").read_text())]
    stories = {draft["passage_id"]: draft for draft in drafts}
    base = dict(schema_version=1, generation_standard="reading_study_v1", difficulty="medium")
    stories["radio"] = dict(
        **base,
        passage_title="Midnight Radio",
        sentences=[
            line(
                1,
                "At midnight, Nora tuned the radio to the harbour station.",
                "午夜时，诺拉把收音机调到了海港电台。",
                [
                    ("adverbial", "At midnight"),
                    ("subject", "Nora"),
                    ("verb", "tuned"),
                    ("object", "the radio"),
                    ("adverbial", "to the harbour station"),
                ],
                ["At midnight 交代收听时间。", "tune … to … 表示把收音机调到某个电台。"],
            ),
            line(
                2,
                "Between two weather reports, she heard her own song.",
                "两段天气预报之间，她听到了自己的歌。",
                [
                    ("adverbial", "Between two weather reports"),
                    ("subject", "she"),
                    ("verb", "heard"),
                    ("object", "her own song"),
                ],
                ["she 指上一句的 Nora。", "own 强调这首歌正是她自己的作品。"],
            ),
        ],
    )
    title = (
        "A Notebook Above the City: How Three Neighbours Turned a Disused Laundry "
        "Roof into a Rainfall Station for Their Street"
    )
    stories["roof"] = dict(
        **base,
        passage_title=title,
        sentences=[
            line(
                1,
                "Three neighbours placed a glass jar on the laundry roof.",
                "三位邻居把一个玻璃罐放在了洗衣房的屋顶上。",
                [
                    ("subject", "Three neighbours"),
                    ("verb", "placed"),
                    ("object", "a glass jar"),
                    ("adverbial", "on the laundry roof"),
                ],
                ["placed 的宾语说明放的是什么。", "on 引出的短语交代放置地点。"],
            ),
            line(
                2,
                "Every morning before the first tram appeared at the end of their street, "
                "one of them climbed the narrow stairs with a pencil and a notebook to record "
                "the depth of the water in the jar.",
                "每天早晨，在第一辆电车出现在街道尽头之前，他们中的一人都会带上铅笔和笔记本，爬上狭窄的楼梯，记录罐子里的水深。",
                [
                    (
                        "adverbial",
                        "Every morning before the first tram appeared at the end of their street",
                    ),
                    ("subject", "one of them"),
                    ("verb", "climbed"),
                    ("object", "the narrow stairs"),
                    ("adverbial", "with a pencil and a notebook"),
                    ("adverbial", "to record the depth of the water in the jar"),
                ],
                [
                    "句首到逗号处说明记录时间，主句从 one of them 开始。",
                    "to record 引出上楼的目的。",
                ],
            ),
        ],
    )
    return stories
