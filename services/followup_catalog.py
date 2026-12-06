"""Picker rows for the follow-up board, tagged with what this student already did.

"做过" means finished the way the board counts it: completed, or submitted and waiting
for grading (vocabulary: settled), or a submitted mock-exam section. Assigned but not
finished is tagged separately and never hidden. Sources are this system's tasks
(cancelled ones excluded) and mock exams; work done outside the system cannot be known.
Read only. Each row gets one short tag.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import timedelta
from typing import NamedTuple

from models import MockExam, MockExamSession, Task, db
from services import task_daily_desk as desk
from services import task_planner as planner
from services import task_planner_resources as resources
from services.followup_board import DONE
from services.task_date_gate import beijing_now
from services.task_planner_history import HistoryIndex


class Mark(NamedTuple):
    """One past occurrence of a row's content."""

    day: str
    whole: bool = True  # covers the whole row, not only some questions or one Section
    task: Task | None = None  # None: a submitted mock-exam section
    note: str = ""


def _snapshot(task):
    try:
        value = json.loads(task.question_ids or "{}")
        return value if isinstance(value, dict) else {}
    except (ValueError, TypeError):
        return {}


class StudentHistory:
    """Content keys -> marks: ("reading", test, passage|None), ("listening", test,
    section|None), ("intensive", exercise); dictation keeps word ranges per book."""

    def __init__(self, profile, now=None):
        self.year = beijing_now(now).date().isoformat()[:4]
        self.canon = HistoryIndex()
        self.profile, self.states = profile, {}
        self.marks = defaultdict(list)
        self.words = defaultdict(list)
        tasks = Task.query.filter_by(student_name=profile.full_name).all()
        for task in tasks:
            if task.cancelled_at or task.status == Task.STATUS_CANCELLED or not task.date:
                continue
            self._task(task)
        self._mocks(profile)

    def _day(self, iso):
        return iso[5:] if iso[:4] == self.year else iso

    def _state(self, task):
        """(finished, label); looked up lazily, a few queries per task."""
        if task.id not in self.states:
            state, label = desk.workflow(task, self.profile)
            self.states[task.id] = (state in DONE, label)
        return self.states[task.id]

    def _done(self, mark):
        return mark.task is None or self._state(mark.task)[0]

    def _task(self, task):
        if task.grading_mode == "question_type_practice":
            for row in self.canon._task_coverage(task):
                key = (row["subject"], row["test_id"], row.get("unit_number"))
                self.marks[key].append(Mark(task.date, False, task, "题型练习"))
        elif task.reading_test_id:
            test = self.canon._canonical_id("reading", task.reading_test_id)
            self.marks[("reading", test, task.reading_passage_number)].append(
                Mark(task.date, task=task)
            )
        elif task.listening_exercise_id and task.listening_resource_type == "cambridge_test":
            test = self.canon._canonical_id("listening", task.listening_exercise_id)
            section = _snapshot(task).get("listening_section_number")
            key = ("listening", test, int(section) if section else None)
            self.marks[key].append(Mark(task.date, task=task))
        elif task.listening_exercise_id:
            exercise = self.canon._canonical_id("intensive", task.listening_exercise_id)
            self.marks[("intensive", exercise, None)].append(Mark(task.date, task=task))
        elif task.dictation_book_id and task.dictation_word_end:
            start = task.dictation_word_start or 1
            self.words[task.dictation_book_id].append(
                (task.date, start, task.dictation_word_end, task)
            )

    def _mocks(self, profile):
        rows = (
            db.session.query(MockExamSession, MockExam)
            .join(MockExam, MockExam.id == MockExamSession.exam_id)
            .filter(
                db.or_(
                    MockExamSession.student_profile_id == profile.id,
                    MockExamSession.student_name == profile.full_name,
                )
            )
            .all()
        )
        for session, exam in rows:
            for subject, test, submitted in (
                ("listening", exam.listening_test_id, session.listening_submitted_at),
                ("reading", exam.reading_test_id, session.reading_submitted_at),
            ):
                if test and submitted:
                    day = (submitted + timedelta(hours=8)).date().isoformat()
                    key = (subject, self.canon._canonical_id(subject, test), None)
                    self.marks[key].append(Mark(day, note="模考"))

    def row_marks(self, kind, item):
        """Marks for one picker row, newest first."""
        sel = item.get("selection") or {}
        marks = []
        if kind == "reading_passage":
            test = self.canon._canonical_id("reading", str(sel.get("test_id") or ""))
            for key in (("reading", test, sel.get("passage_number")), ("reading", test, None)):
                marks += self.marks.get(key, [])
        elif kind == "listening_test":
            test = self.canon._canonical_id("listening", str(sel.get("test_id") or ""))
            section = sel.get("section_number")
            for key in {("listening", test, section), ("listening", test, None)}:
                marks += self.marks.get(key, [])
            if section is None:  # a whole test: sections done on their own are partial
                for number in range(1, 5):
                    for mark in self.marks.get(("listening", test, number), []):
                        marks.append(mark._replace(whole=False, note=f"Section {number}"))
        elif kind == "intensive":
            exercise = self.canon._canonical_id("intensive", str(sel.get("exercise_id") or ""))
            marks += self.marks.get(("intensive", exercise, None), [])
        return sorted(marks, key=lambda mark: mark.day, reverse=True)

    def finished(self, marks):
        """Whole content finished at least once: hidden by 隐藏已做完的."""
        return any(mark.whole and self._done(mark) for mark in marks)

    def annotate(self, kind, item, marks=None):
        """The item plus one short `mark`, its `mark_tone` and `done_full`."""
        if kind == "dictation":
            return self._words(item)
        marks = self.row_marks(kind, item) if marks is None else marks
        whole_done = [m for m in marks if m.whole and self._done(m)]
        text, tone = "", ""
        if whole_done:
            latest = whole_done[0]
            text, tone = f"做过 · {self._day(latest.day)}", "done"
            if latest.note:
                text += f" {latest.note}"
            if len(whole_done) > 1:
                text += f" 等{len(whole_done)}次"
        else:
            for whole, done in ((True, False), (False, True), (False, False)):
                found = next((m for m in marks if m.whole == whole and self._done(m) == done), None)
                if found:
                    text, tone = self._other(found, done), "part" if done else "open"
                    break
        return dict(item, mark=text, mark_tone=tone, done_full=bool(whole_done))

    def _other(self, mark, done):
        note = f" {mark.note}" if mark.note else ""
        if done:
            return f"做过部分 ·{note} {self._day(mark.day)}"
        return f"布置过{note} · {self._day(mark.day)} {self._state(mark.task)[1]}"

    def _words(self, item):
        ranges = sorted(self.words.get(item.get("id"), []), key=lambda r: r[0], reverse=True)
        last = int(item.get("last_sequence") or 0)
        covered = max((end for _day, _start, end, _task in ranges), default=0)
        text, tone = "", ""
        if ranges:
            text = "整本已布置完" if covered >= last else f"已布置到第{covered}词"
            unfinished = [r for r in ranges if not self._state(r[3])[0]]
            tone = "open" if unfinished else "done"
            if unfinished:
                day, start, end, _task = unfinished[0]
                text += f" · {self._day(day)} 第{start}–{end}词未完成"
        return dict(
            item,
            mark=text,
            mark_tone=tone,
            done_full=bool(ranges) and covered >= last and tone == "done",
            next_word=covered + 1 if ranges and covered < last else None,
        )


def page(data, actor_id, now=None):
    planner._actor(actor_id)
    profile = planner._student(data.get("student_id"))
    kind = str(data.get("kind") or "")
    filters = {"scope": "all"}
    limit = planner._integer(data.get("limit", 30), "每页数量", 1, 100)
    items, _extra = resources.catalog_items(kind, filters)
    query = str(data.get("query") or "").strip().casefold()
    if query:
        items = [
            r
            for r in items
            if query in str(r["label"]).casefold() or query in str(r["id"]).casefold()
        ]
    history = StudentHistory(profile, now)
    if kind == "dictation":  # never hidden: a book is assigned range by range
        return {
            "items": [history.annotate(kind, row) for row in items[:limit]],
            "total": len(items),
            "hidden": 0,
        }
    marked = [(row, history.row_marks(kind, row)) for row in items]
    hidden = 0
    if data.get("hide_done"):
        kept = [(row, marks) for row, marks in marked if not history.finished(marks)]
        hidden, marked = len(marked) - len(kept), kept
    return {
        "items": [history.annotate(kind, row, marks) for row, marks in marked[:limit]],
        "total": len(marked),
        "hidden": hidden,
    }
