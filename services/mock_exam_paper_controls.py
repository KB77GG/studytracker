"""Which control the web exam page shows for a question, and what a student can send with it.

This follows ``renderGroup`` in templates/listening/test_practice.html and in
templates/reading/test_practice.html. PageTest in tests/test_mock_exam_paper_check.py runs the
pages themselves against it, so a change there without one here fails.
"""

import re
from dataclasses import dataclass

SLOT = re.compile(r"\$([^$\s]+)\$")
TWICE = re.compile(r"\$(\d+)\$([^$\n]{1,80})\$\1\$")  # one answer in two gaps: $5$ and $5$
JOINER = re.compile(r"\b(and|or|to)\s*$", re.I)
GAP = r"(?:【\s*】|\[\s*\])"
PAIR = re.compile(rf"{GAP}\s*(and|or|to)\s*{GAP}", re.I)
NOWHERE = re.compile(r"https?://[^/\s]*aliyuncs\.com/?")  # the source has this for "no image"
PARAGRAPHS = re.compile(r"which\s+(?:paragraph|section)\s+contains")
JUDGMENTS = {"Y", "YES", "N", "NO", "NG", "NOT", "NOT GIVEN", "T", "TRUE", "F", "FALSE"}
STATEMENTS = re.compile(
    r"\b(?:TRUE|FALSE|YES|NO|NOT\s+GIVEN)\s+IF\b|\bWRITE\s+(?:TRUE|FALSE|YES|NO|NOT\s+GIVEN)"
    r"|DO THE FOLLOWING STATEMENTS AGREE|STATEMENTS AGREE WITH|(?:CLAIMS|VIEWS) OF THE WRITER"
)


@dataclass
class Control:
    """``kind``: text, pair (two gaps for one answer), one, many, or together for a whole group.

    ``options`` are pairs of what is sent and the words which the student reads. ``asked`` tells
    whether anything on the page says what the question is.
    """

    kind: str
    options: list = ()
    limit: int = 0
    joiner: str = ""
    asked: bool = True

    @property
    def values(self):
        return [value for value, _words in self.options]

    def sends(self, answer):
        """Whether a student can have given this answer with it. Words may be any."""
        if not self.options:
            return True
        chosen = [answer] if self.kind == "one" else answer.split(",")
        return set(chosen) <= set(self.values) and len(chosen) <= max(self.limit, 1)


def _string(value):
    return "" if value is None else str(value)


def key(section, question):
    """The name under which the page sends the answer."""
    name = question.get("id")
    return _string(name or question.get("number")) if section == "listening" else _string(name)


def image(section, group):
    """The address of the image of a group as the page uses it."""
    if group.get("img_local"):
        return _string(group["img_local"])
    address = _string(group.get("img_url"))
    return "" if section == "listening" and NOWHERE.fullmatch(address) else address


def heading(group):
    return " ".join(_string(group.get(name)) for name in ("title", "question_title", "desc"))


def controls(section, unit, group):
    """{name of the answer: Control} for a group of the payload which the page receives."""
    questions, picture = group.get("questions") or [], bool(image(section, group))
    if section == "listening" and group.get("response_layout") == "combined_multi":
        name = ",".join(key(section, question) for question in questions)
        limit = int(group.get("max_selections") or len(questions))
        asked = picture or bool(heading(group).strip())
        return {name: Control("together", options(section, _bank(group)), limit, asked=asked)}
    text = _layout(group)
    gaps, pairs = set(SLOT.findall(text)), {}
    for number, between in TWICE.findall(text):
        if found := JOINER.search(between):
            pairs[number] = found[1].lower()
    renderer, shown = _renderer(section, group, gaps), {}
    for question in questions:
        name, joiner = key(section, question), ""
        if renderer in ("form", "notes"):
            joiner = pairs.get(name, "")
            if renderer == "form":
                joiner = _title_joiner(group, question) or joiner
            elif name not in gaps:
                continue
            asked = name in gaps
        else:
            asked = picture and renderer != "matching"
        pair = Control("pair", joiner=joiner)
        shown[name] = pair if joiner else _control(section, unit, group, question)
        shown[name].asked = asked or bool(_string(question.get("title")).strip())
    return shown


def _bank(group):
    return (group.get("collect_option") or {}).get("list") or []


def options(section, rows):
    value, words = ("title", "content") if section == "listening" else ("key", "text")
    return [(_string(row.get(value)), _string(row.get(words))) for row in rows]


def _layout(group):
    """The text of the notes or the table in which the answers are filled in."""
    table = group.get("table") or {}
    cells = (table.get("render") or {}).get("rows") or table.get("content") or []
    return "\n".join([_string(group.get("collect")), *_flat(cells)])


def _flat(cell):
    if isinstance(cell, list):
        return [text for part in cell for text in _flat(part)]
    return [_string(cell.get("text") if isinstance(cell, dict) else cell)]


def _title_joiner(group, question):
    title = _string(question.get("title"))
    found = PAIR.search(title)
    same = sum(other.get("title") == question.get("title") for other in group["questions"])
    # Questions which share one sentence have one gap in it each.
    return found[1].lower() if found and (same == 1 or same != len(re.findall(GAP, title))) else ""


def _renderer(section, group, gaps):
    """How the page lays the group out. Only notes and forms show the text with the gaps."""
    kind, questions = _string(group.get("type")), group["questions"]
    if kind == "5" and group.get("collect"):
        return "form"
    if section == "listening" and kind in ("6", "7") and image(section, group):
        return "map"
    whole = all(_string(q.get("id") or q.get("number")) in gaps for q in questions)
    if not whole and len(_bank(group)) >= 3 and (kind == "8" or len(questions) >= 3):
        return "matching"
    table = group.get("table")
    if section == "reading":
        table = (table or {}).get("content")
    return "notes" if group.get("collect") or table not in (None, "") else "rows"


def _control(section, unit, group, question):
    own, shared = question.get("options") or [], options(section, _bank(group))
    if section == "reading":
        if not shared and PARAGRAPHS.search(heading(group).lower()):
            labels = (
                _string(p.get("label")).strip().upper() for p in unit["content"]["paragraphs"]
            )
            letters = dict.fromkeys(k for k in labels if re.fullmatch("[A-Z]", k))
            shared = [(letter, "Paragraph " + letter) for letter in letters]
        if question.get("response_kind") == "group_select":
            return Control("one", shared, 1)
        if own and all(map(_judgment, own)) and not STATEMENTS.search(heading(group).upper()):
            own = []
    elif group.get("type") == 2:
        shared = []
    if own:
        many = question.get("response_kind") == "multiple_choice_multiple"
        limit = int(question.get("max_selections") or 1) if many else 1
        return Control("many" if many else "one", options(section, own), limit)
    return Control("one", shared, 1) if shared else Control("text")


def _judgment(option):
    name, words = (
        re.sub(r"[\s_-]+", " ", _string(option.get(part)).strip().upper())
        for part in ("key", "text")
    )
    return any(value in JUDGMENTS or value == "NOTGIVEN" for value in (words, name[1:] and name))
