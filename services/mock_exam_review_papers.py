"""The paper behind a sitting's review, editor, marking and export.

A sitting with a record shows that revision. Older sittings have none: the library paper is then
shown only while it still explains every saved result, and always says so. Otherwise the review
keeps to the saved results. Saved scores are never recomputed for display.
"""

import json
from typing import NamedTuple

from models import db
from services import mock_exam_paper_check as check
from services import mock_exam_paper_copy as papers
from services import mock_exam_review as review
from services import mock_exam_runtime as runtime
from services import mock_exam_sitting as sitting

NOTES = {
    "recorded": "",
    "library": "本场没有开考时的试卷记录。下面的题目取自现行题库，与已保存的结果相符，但文字可能和考试时不同。成绩以已保存的结果为准。",
    "changed": "本场没有开考时的试卷记录，现行题库也和已保存的结果不符。这里只显示已保存的作答和结果。",
    "missing": "开考时的试卷暂时无法读取。这里只显示已保存的作答和结果。",
    "prompt": "本场没有开考时的写作题目记录。下面的题目取自现行题库，可能和考试时不同。",
    "partial": "本场没有开考时的写作题目记录，现行题库里的题目也不完整，可能和考试时不同。",
    "no_prompt": "找不到本场的写作题目。这里只显示已提交的作文。",
    "vouched": "找不到本场的写作题目，老师已核实题目后批改。这里只显示已提交的作文。",
    "waiting": "已交卷。开考时的试卷暂时无法证实，等老师核对后判分。",
}


MISSING = "missing"


class ReviewPaper(NamedTuple):
    content: dict | None
    state: str  # a key of NOTES

    @property
    def note(self):
        return NOTES[self.state]


def _explains(row, section, paper):
    """The same questions with the same expected answers as in the saved results."""
    saved = review.parse_json_list(getattr(row, f"{section}_results_json"))
    answers = review.parse_json_dict(getattr(row, f"{section}_answers_json"))
    try:
        graded = runtime.grade_objective_section(paper, answers, section)["results"]
    except (KeyError, TypeError, ValueError, AttributeError):
        return False

    def key(result):
        ids = [str(i) for i in result.get("ids") or []]
        return ids, " ".join(str(result.get("answer") or "").split()).casefold()

    return [key(r) for r in saved if isinstance(r, dict)] == [key(r) for r in graded]


def _library_prompts(paper):
    """An essay is marked against its prompt. A paper which lacks one must not pass for whole."""
    tasks = (paper or {}).get("tasks")
    shown = [
        isinstance(task, dict) and bool(str(task.get("prompt") or "").strip())
        for task in (tasks[:2] if isinstance(tasks, list) else [])
    ]
    if not any(shown):
        return ReviewPaper(None, "no_prompt")
    return ReviewPaper(paper, "prompt" if shown == [True, True] else "partial")


def load(row, section, library):
    version = papers.versions(row).get(section)
    paper = papers.load(row, section, library)
    if version and paper.content:
        return ReviewPaper(paper.content, "recorded")
    if section == "writing" and papers.confirmed(row, section):
        return ReviewPaper(None, "vouched")  # what the library finds later was not marked
    if version:
        return ReviewPaper(None, "missing")
    if section == "writing":
        return _library_prompts(paper.content)
    if runtime.awaits_check(row, section):
        return ReviewPaper(None, "waiting")
    if paper.content and _explains(row, section, paper.content):
        return ReviewPaper(paper.content, "library")
    return ReviewPaper(None, "changed")


def objective(row, library):
    """{section: (paper, units)} for the two marked sections."""
    result = {}
    for section in runtime.OBJECTIVE_SECTIONS:
        paper = load(row, section, library)
        index = review.build_question_index(paper.content, section)
        saved = review.parse_json_list(getattr(row, f"{section}_results_json"))
        result[section] = paper, review.build_review_units(saved, index)
    return result


# ---- A teacher vouches for a paper ----


def candidate(row, section, library):
    """What a teacher is asked to confirm: (paper, version). A known other revision never counts.

    Neither does a paper which cannot mark every question: right answers would count as wrong.
    """
    paper = papers.load(row, section, library).content
    if not paper or check.problem(section, paper, getattr(row.exam, f"{section}_test_id")):
        return None, None
    return paper, papers.digest(paper)


def confirm_objective(row, section, version, who, library):
    """Mark kept answers with the paper which the teacher looked at. None when it changed."""
    row = sitting.locked(row)
    paper, current = candidate(row, section, library)
    if not runtime.awaits_check(row, section) or not paper or current != version:
        db.session.rollback()
        return None
    papers.confirm(row, section, paper, who)
    answers = runtime.parse_draft(row, section)
    grade = runtime.grade_objective_section(paper, answers, section)
    for name in ("correct", "total", "accuracy", "ielts_score"):
        setattr(row, f"{section}_{name}", grade.get(name))
    for name in ("results", "wrong_numbers"):
        setattr(row, f"{section}_{name}_json", json.dumps(grade[name], ensure_ascii=False))
    return grade


class Prompts(NamedTuple):
    """The writing paper, read once: what is shown, checked and kept is this very object."""

    content: dict | None
    check: str | None  # the version a teacher must confirm before publishing, or MISSING

    @property
    def tasks(self):
        return (self.content or {}).get("tasks") or []

    def hint(self, confirmed):
        """What is left to do before publishing."""
        if confirmed:
            return "写作题目刚刚有变化。请刷新页面，重新核对后再发布。已保存的批改不会丢。"
        if self.check == MISSING:
            return "找不到本场完整的写作题目。请先向学生核实题目并勾选确认，再发布。"
        return "请先核对学生考试时的写作题目并勾选确认，再发布。"


def prompts(row, library):
    paper = load(row, "writing", library)
    if not row.exam.writing_test_id or paper.state in ("recorded", "vouched"):
        return Prompts(paper.content, None)
    whole = paper.state == "prompt"
    return Prompts(paper.content, papers.digest(paper.content) if whole else MISSING)


def confirm_prompts(row, who, found):
    """Only what the teacher saw whole is kept as the paper of this sitting."""
    papers.confirm(row, "writing", None if found.check == MISSING else found.content, who)
