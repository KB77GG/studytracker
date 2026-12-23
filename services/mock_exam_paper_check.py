"""Whether a mock paper can be sat and marked. Looked at before a clock starts, not after.

A paper which merely loads can still lack its passages, a box to answer in, or an answer which the
marking accepts. The rules follow the exam pages and the marking itself, and every full paper of
the library is held against them in the tests.
"""

import re

from services import ielts_practice_scoring as scoring
from services import mock_exam_paper_controls as page
from services import mock_exam_sources as sources
from services.ielts_exam_payload import build_simulation_payload

UNITS = {"listening": "sections", "reading": "passages"}
NAMES = {"listening": "听力", "reading": "阅读", "writing": "写作"}
# The published papers are full tests. Any other id may name a shorter one.
PUBLISHED = re.compile(r"(?:ielts|jfdr|reading_jijing_|sprint_)\w+")
FULL = {"listening": 4, "reading": 3}
QUESTIONS = 40
# Of a question or a passage. The page joins some with commas, and keeps them in plain objects.
NAME = re.compile(r"(?!(?:__proto__|constructor|prototype)$)[\w.-]{1,128}", re.A)
PICTURE = re.compile(r"https?://[^/\s]+/\S+|/[^:?#]+\.(?:png|jpe?g|webp|gif|svg)", re.I)
LABEL = re.compile(r"\blabel\b[^.]*\b(?:map|plan|diagram)", re.I)
CHART = re.compile(
    r"\b(?:chart|graph|table|diagram|map|plan|picture)s?\b[^.]*"
    r"\b(?:below|shows?|illustrates?|compares?|gives?)\b",
    re.I,
)
SPLIT = re.compile(r"\s*/\s*")
HALVES = re.compile(r"\s*(?:\b(?:and|or|to)\b|[,&/])\s*", re.I)


class Problem(ValueError):
    """What is wrong, as one phrase for a teacher."""


def problem(section, paper, test_id=""):
    """None for a paper which can be shown whole and marked."""
    published = bool(PUBLISHED.fullmatch(test_id or ""))
    try:
        _structure(section, paper, published)
        if section == "writing":
            _charts(paper, published)
        else:
            _names(section, paper)
            _count(section, paper, published)
            _groups(section, paper)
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
        _structure(section, paper)
        return section not in UNITS or bool(build_simulation_payload(paper, section))
    except (AttributeError, LookupError, TypeError, ValueError):
        return False


def differences(section, paper, answers):
    """(the answers which this paper cannot have led to, its questions without one), in words.

    Marking would take such an answer for a wrong or a missing one. The number of a question does
    not say which one it was in another revision, so nothing is matched by it.
    """
    controls, numbers, found = {}, {}, []
    for unit in build_simulation_payload(paper, section)[UNITS[section]]:
        for group in unit["groups"]:
            controls |= page.controls(section, unit, group)
            numbers |= {page.key(section, q): str(q["number"]) for q in group["questions"]}

    def where(names):
        return (
            "第 " + "、".join(numbers[part] for name in names for part in name.split(",")) + " 题"
        )

    unknown = [name for name in answers if name not in controls]
    for name, value in answers.items():
        value = "" if value is None else str(value).strip()
        if name not in unknown:
            if value and not controls[name].sends(value):
                found.append(f"{where([name])}的作答「{value}」不在现行试卷的选项里")
        elif value:
            found.append(f"作答「{value}」存在题目标识「{name}」下，现行试卷没有这个标识")
        else:
            found.append(f"题目标识「{name}」（未作答）在现行试卷里没有")
    silent = [name for name in controls if name not in answers]
    return found, where(silent) if silent else ""


def usable(name):
    """Whether the page can send an answer under this id."""
    return type(name) in (str, int) and bool(NAME.fullmatch(str(name)))


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _rows(value, what):
    if not isinstance(value, list) or not value or not all(isinstance(v, dict) for v in value):
        raise Problem(what)
    return value


def _structure(section, paper, published=False):
    if section == "writing":
        tasks = _rows(paper.get("tasks"), "没有题目")
        # The page has one box for each of the two tasks.
        if sorted(task.get("task") for task in tasks) != [1, 2]:
            raise Problem("应有 Task 1 和 Task 2 各一题")
        for task in tasks:
            if not _text(task.get("prompt")):
                raise Problem(f" Task {task['task']} 没有题目文字")
        return
    units = _rows(
        paper.get(UNITS[section]), "没有" + ("录音部分" if section == "listening" else "文章")
    )
    if published and len(units) != FULL[section]:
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


def _charts(paper, published):
    for task in paper["tasks"]:
        where, image = f" Task {task['task']} ", task.get("image")
        if image and not PICTURE.fullmatch(sources.picture(task)):
            raise Problem(where + "的题图无法识别")
        if task["task"] == 1 and not image and (published or CHART.search(task["prompt"])):
            raise Problem(where + "缺少题图")


def _all(section, paper):
    return [
        q for unit in paper[UNITS[section]] for group in unit["groups"] for q in group["questions"]
    ]


def _number(question):
    number = str(question.get("number"))
    return int(number) if re.fullmatch(r"[1-9]\d{0,2}", number, re.A) else 0


def _names(section, paper):
    if section == "reading":
        # The page opens a passage by its id, which it reads back as text.
        ids = [unit.get("id") for unit in paper["passages"]]
        if not all(isinstance(name, str) and usable(name) for name in ids) or _twice(ids):
            raise Problem("的文章标识缺失、重复或无法使用")
    numbers = [_number(question) for question in _all(section, paper)]
    if not all(numbers) or _twice(numbers):
        raise Problem("的题号重复或缺失")
    seen = set()
    for number, question in zip(numbers, _all(section, paper), strict=True):
        name = question.get("id") or (number if section == "listening" else None)
        if not usable(name) or str(name) in seen:
            raise Problem(f"第 {number} 题的标识缺失、重复或无法使用")
        seen.add(str(name))


def _twice(values):
    return len(set(values)) != len(values)


def _count(section, paper, published):
    numbers = {_number(question) for question in _all(section, paper)}
    stated = paper.get("question_count")
    if published:
        wanted = set(range(1, QUESTIONS + 1))
        for word, odd in (("缺少", wanted - numbers), ("多出", numbers - wanted)):
            if odd:
                named = "、".join(str(number) for number in sorted(odd)[:5])
                rest = f"等 {len(odd)} " if len(odd) > 5 else ""
                raise Problem(f"{word}第 {named} {rest}题")
    if stated is not None and stated != len(numbers):
        raise Problem(f"应有 {stated} 题，现有 {len(numbers)} 题")


def _groups(section, paper):
    shown = build_simulation_payload(paper, section)  # as the page receives it
    for unit, open_unit in zip(paper[UNITS[section]], shown[UNITS[section]], strict=True):
        figures = (unit["content"].get("images") or []) if section == "reading" else []
        if not all(PICTURE.fullmatch(sources.figure(figure)) for figure in figures):
            raise Problem(f"第 {unit.get('passage')} 篇的插图无法识别")
        for group, open_group in zip(unit["groups"], open_unit["groups"], strict=True):
            _image(section, group)
            answerable(section, group, page.controls(section, open_unit, open_group))


def _image(section, group):
    where = f"第 {group['questions'][0]['number']} 题"
    named, image = group.get("img_local") or group.get("img_url"), sources.image(section, group)
    nowhere = section == "listening" and sources.NOWHERE.search(str(named))
    if named and not nowhere and not PICTURE.fullmatch(image):
        raise Problem(where + "的题图无法识别")
    needed = section == "listening" and str(group.get("type")) in ("6", "7")
    if not (group.get("table") or {}).get("content"):  # some diagrams are drawn as a table
        needed = needed or LABEL.search(page.heading(group))
    if needed and not image:
        raise Problem(where + "缺少题图")


def answerable(section, group, controls):
    """Refuse a question which is not asked, or whose answer cannot be sent with its control.

    ``controls`` are those of the page which shows the group: {name of the answer: Control}. The
    name of one for a whole group consists of the ids of its questions.
    """
    named = {
        part: (name, control) for name, control in controls.items() for part in name.split(",")
    }
    letters = scoring._reading_shared_expected(group) if section == "reading" else []
    picture = bool(sources.image(section, group))
    for question in group["questions"]:
        where = f"第 {question['number']} 题"
        if not scoring.split_alternatives(question.get("answer")):
            raise Problem(where + "没有标准答案")
        name, control = named.get(page.key(section, question), ("", None))
        if not control or not (control.asked or (letters and page.heading(group).strip())):
            raise Problem(where + "没有题目文字或作答位置")
        if not _whole(control, picture):
            raise Problem(where + "的选项不完整")
        if letters or control.kind == "together":
            continue
        alone = {**group, "questions": [question]}
        tries = _tries(control, str(question["answer"]))
        if control.kind == "text" and question.get("options"):
            # The reading page hides TRUE, FALSE and NOT GIVEN where nothing asks for them.
            tries = [value for value, _ in page.options(section, question["options"])]
        if not any(_marks(section, alone, {name: attempt}) for attempt in tries):
            raise Problem(where + "的标准答案不在选项里")
    if letters:  # any of them, once each
        rows = zip(letters, named.items(), strict=True)
        sent = {name: _chosen(control, [letter]) for letter, (name, (_, control)) in rows}
    elif control.kind == "together":
        sent = {name: _chosen(control, scoring.split_letters(question["answer"]))}
    else:
        return
    if _marks(section, group, sent) != len(group["questions"]):
        raise Problem(f"第 {group['questions'][0]['number']} 题的标准答案不在选项里")


def _whole(control, picture):
    """A letter alone says something on a map only."""
    values = control.values
    worded = all(words.strip() for value, words in control.options if len(value) == 1)
    return all(values) and not _twice(values) and (picture or worded)


def _chosen(control, letters):
    values = [value for value in control.values if value.strip().upper() in letters]
    return ",".join(values[: control.limit])


def _tries(control, answer):
    """What the page could send for the question: the right answer among it, if it is possible."""
    parts = [answer, *(part for part in SPLIT.split(answer) if part)]
    if control.kind == "text":
        return parts
    if control.kind == "pair":
        halves = [HALVES.split(part) for part in parts]
        return [f" {control.joiner} ".join(half) for half in halves if len(half) == 2]
    return [*control.values, _chosen(control, scoring.split_letters(answer))]


def _marks(section, group, answers):
    grade = (
        scoring.grade_listening_test_answers
        if section == "listening"
        else scoring.grade_reading_test_answers
    )
    return grade({UNITS[section]: [{"groups": [group]}]}, answers)["correct"]
