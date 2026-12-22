"""Whether a mock paper can be sat and marked. Looked at before a clock starts, not after.

A paper which merely loads can still lack its passages, a box to answer in, or an answer which the
marking accepts. The rules follow the exam pages and the marking itself, and every full paper of
the library is held against them in the tests.
"""

import re

from services import ielts_practice_scoring as scoring
from services.ielts_exam_payload import build_simulation_payload

UNITS = {"listening": "sections", "reading": "passages"}
NAMES = {"listening": "听力", "reading": "阅读", "writing": "写作"}
FULL = {"listening": 4, "reading": 3}
# The published papers are full tests. Any other id may name a shorter one.
PUBLISHED = re.compile(r"(?:ielts|jfdr|reading_jijing_|sprint_)\w+")
SLOT = re.compile(r"\$([^$\s]+)\$")
IMAGE = re.compile(r"https?://[^/]+/[^/].*|[^:]+\.\w+")
SPLIT = re.compile(r"\s*/\s*")


class Problem(ValueError):
    """What is wrong, as one phrase for a teacher."""


def problem(section, paper, test_id=""):
    """None for a paper which can be shown whole and marked."""
    try:
        _structure(section, paper, test_id)
        if section in UNITS:
            _questions(section, paper)
    except Problem as error:
        return NAMES[section] + str(error)
    except (AttributeError, LookupError, TypeError, ValueError):
        return NAMES[section] + "试卷内容无法识别"
    return None


def opens(section, paper):
    """Whether the page of a section which is under way can be built at all.

    A question without an answer, or an image which got lost, does not close a running exam.
    """
    try:
        _structure(section, paper, "")
        return section not in UNITS or bool(build_simulation_payload(paper, section))
    except (AttributeError, LookupError, TypeError, ValueError):
        return False


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _rows(value, what):
    if not isinstance(value, list) or not value or not all(isinstance(v, dict) for v in value):
        raise Problem(what)
    return value


def _structure(section, paper, test_id):
    if section == "writing":
        tasks = _rows(paper.get("tasks"), "没有题目")
        # The page has one box for each of the two tasks.
        if sorted(task.get("task") for task in tasks) != [1, 2]:
            raise Problem("缺少 Task 1 或 Task 2")
        for task in tasks:
            if not _text(task.get("prompt")):
                raise Problem(f" Task {task['task']} 没有题目文字")
        return
    units = _rows(
        paper.get(UNITS[section]), "没有" + ("录音部分" if section == "listening" else "文章")
    )
    if PUBLISHED.fullmatch(test_id or "") and len(units) != FULL[section]:
        raise Problem(f"应有 {FULL[section]} 个部分，现有 {len(units)} 个")
    for number, unit in enumerate(units, 1):
        if str(unit.get("section" if section == "listening" else "passage", number)) != str(number):
            raise Problem(f"第 {number} 部分的顺序不对")
        if section == "listening" and not _text(unit.get("audio")):
            raise Problem(f"第 {number} 部分没有录音")
        if section == "reading":
            lines = _rows(unit["content"].get("paragraphs"), f"第 {number} 篇没有正文")
            if not any(_text(line.get("text")) for line in lines):
                raise Problem(f"第 {number} 篇没有正文")
        for group in _rows(unit.get("groups"), f"第 {number} 部分没有题目"):
            _rows(group.get("questions"), f"第 {number} 部分有一组没有题目")


def _questions(section, paper):
    seen = set()
    shown = build_simulation_payload(paper, section)  # as the page receives it
    for unit, open_unit in zip(paper[UNITS[section]], shown[UNITS[section]], strict=True):
        for group, open_group in zip(unit["groups"], open_unit["groups"], strict=True):
            for question in group["questions"]:
                key = str(question.get("id") or question.get("number") or "")
                if not key or key in seen or question.get("number") in (None, ""):
                    raise Problem("的题号重复或缺失")
                seen.add(key)
            _group(section, group, open_group)


def _group(section, group, shown):
    questions = group["questions"]
    together = scoring._is_combined_multi(group) if section == "listening" else False
    letters = scoring._reading_shared_expected(group) if section == "reading" else []
    slots = set(SLOT.findall(_layout(group)))
    for question, asked in zip(questions, shown["questions"], strict=True):
        where = f"第 {question['number']} 题"
        answer = question.get("answer")
        if not scoring.split_alternatives(answer):
            raise Problem(where + "没有标准答案")
        if not _visible(section, group, question, slots, together or letters):
            raise Problem(where + "没有题目文字或作答位置")
        offered = _offered(group, question, asked, together)
        if offered is not None and (not all(offered) or len(set(offered)) != len(offered)):
            raise Problem(where + "的选项不完整")
        if together or letters:
            wanted = letters or scoring.split_letters(answer)
            right = len(wanted) == len(questions) and set(wanted) <= set(offered or wanted)
        else:
            right = _markable(section, group, question, offered)
        if not right:
            raise Problem(where + "的标准答案不在选项里")


def _layout(group):
    """The text of the notes or the table in which the answers are filled in."""
    table = group.get("table") or {}
    cells = [cell for row in (table.get("content") or []) for cell in _flat(row)]
    return " ".join([str(group.get("collect") or ""), *cells])


def _flat(cell):
    if isinstance(cell, list):
        return [text for part in cell for text in _flat(part)]
    return [str(cell)]


def _visible(section, group, question, slots, together):
    if together:
        return any(_text(group.get(key)) for key in ("title", "question_title", "desc"))
    if str(question.get("id")) in slots:
        return True
    kind = str(group.get("type") or "")
    image = any(IMAGE.fullmatch(_text(group.get(key)) or "-") for key in ("img_local", "img_url"))
    structured = bool(group.get("collect") or (group.get("table") or {}).get("content"))
    bank = scoring._group_options(group)
    boxes = (
        not structured
        or (kind == "5" and group.get("collect"))
        or (section == "listening" and image and kind in ("6", "7"))
        or (len(bank) >= 3 and (kind == "8" or len(group["questions"]) >= 3))
    )
    return bool(boxes and (_text(question.get("title")) or image))


def _offered(group, question, asked, together):
    """The keys which the student can choose from. None where the answer is typed."""
    if asked["response_kind"] == "text" and not together:
        return None
    bank = together or asked.get("uses_group_options")
    options = scoring._group_options(group) if bank else question.get("options") or []
    return [scoring._option_key(option) for option in options]


def _markable(section, group, question, offered):
    """Whether some answer which the page can send gets the mark."""
    answer = str(question["answer"])
    if offered is None:
        tries = [answer, *(part for part in SPLIT.split(answer) if part)]
    else:
        wanted = scoring.split_letters(answer)
        tries = [*offered, ",".join(key for key in offered if key in wanted)]
    alone = {**group, "questions": [question]}
    key = str(question.get("id") or question.get("number"))
    grade = (
        scoring.grade_listening_test_answers
        if section == "listening"
        else scoring.grade_reading_test_answers
    )
    paper = {UNITS[section]: [{"groups": [alone]}]}
    return any(grade(paper, {key: attempt})["correct"] for attempt in tries)
