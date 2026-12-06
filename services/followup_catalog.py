"""Picker rows for the follow-up board, marked with what this student already did.

Sources are the student's own records in this system: assigned tasks (any status but
cancelled, with their current state) and submitted mock-exam sections. Work done
outside the system cannot be known. Read only.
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
from services.task_date_gate import beijing_now
from services.task_planner_history import HistoryIndex

MAX_MARKS = 3


class Mark(NamedTuple):
    """One past occurrence. For an assigned task `text` is empty and the status is looked
    up only for rows actually shown (a few queries per task)."""

    day: str
    text: str
    full: bool = True
    task: Task | None = None
    prefix: str = ""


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
        self.profile, self.labels = profile, {}
        self.marks = defaultdict(list)
        self.words = defaultdict(list)
        tasks = Task.query.filter_by(student_name=profile.full_name).all()
        for task in tasks:
            if task.cancelled_at or task.status == Task.STATUS_CANCELLED or not task.date:
                continue
            self._task(task)
        self._mocks(profile)
        for rows in self.marks.values():
            rows.sort(key=lambda row: row[0], reverse=True)

    def _day(self, iso):
        return iso[5:] if iso[:4] == self.year else iso

    def _add(self, key, day, text, full=True, task=None):
        self.marks[key].append(Mark(day, text, full, task))

    def _task(self, task):
        day = task.date
        if task.grading_mode == "question_type_practice":
            for row in self.canon._task_coverage(task):
                key = (row["subject"], row["test_id"], row.get("unit_number"))
                self._add(key, day, f"{self._day(day)} 题型练习做过其中部分题", full=False)
        elif task.reading_test_id:
            test = self.canon._canonical_id("reading", task.reading_test_id)
            self._add(("reading", test, task.reading_passage_number), day, "", task=task)
        elif task.listening_exercise_id and task.listening_resource_type == "cambridge_test":
            test = self.canon._canonical_id("listening", task.listening_exercise_id)
            section = _snapshot(task).get("listening_section_number")
            key = ("listening", test, int(section) if section else None)
            self._add(key, day, "", task=task)
        elif task.listening_exercise_id:
            exercise = self.canon._canonical_id("intensive", task.listening_exercise_id)
            self._add(("intensive", exercise, None), day, "", task=task)
        elif task.dictation_book_id and task.dictation_word_end:
            start = task.dictation_word_start or 1
            self.words[task.dictation_book_id].append((day, start, task.dictation_word_end))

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
                    self._add(key, day, f"{self._day(day)} 模考做过（{exam.name}）")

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
                        marks.append(mark._replace(full=False, prefix=f"Section {number}："))
        elif kind == "intensive":
            exercise = self.canon._canonical_id("intensive", str(sel.get("exercise_id") or ""))
            marks += self.marks.get(("intensive", exercise, None), [])
        return sorted(marks, key=lambda mark: mark.day, reverse=True)

    def annotate(self, kind, item, marks=None):
        """The item plus `done` (texts, newest first) and `done_full` (whole content)."""
        if kind == "dictation":
            return self._words(item)
        marks = self.row_marks(kind, item) if marks is None else marks
        return dict(item, done=_texts(map(self._text, marks)), done_full=_full(marks))

    def _text(self, mark):
        if mark.task is None:
            return mark.prefix + mark.text
        if mark.task.id not in self.labels:
            self.labels[mark.task.id] = desk.workflow(mark.task, self.profile)[1]
        return f"{mark.prefix}{self._day(mark.day)} 布置过 · {self.labels[mark.task.id]}"

    def _words(self, item):
        ranges = sorted(self.words.get(item.get("id"), []), reverse=True)
        last = int(item.get("last_sequence") or 0)
        covered = max((end for _day, _start, end in ranges), default=0)
        texts = [f"{self._day(day)} 布置过第{start}–{end}词" for day, start, end in ranges]
        return dict(
            item,
            done=_texts(texts),
            done_full=bool(ranges) and covered >= last,
            next_word=covered + 1 if ranges and covered < last else None,
        )


def _full(marks):
    return any(mark.full for mark in marks)


def _texts(texts):
    texts = list(dict.fromkeys(texts))
    if len(texts) > MAX_MARKS:
        return texts[:MAX_MARKS] + [f"等共 {len(texts)} 次"]
    return texts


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
        kept = [(row, marks) for row, marks in marked if not _full(marks)]
        hidden, marked = len(marked) - len(kept), kept
    return {
        "items": [history.annotate(kind, row, marks) for row, marks in marked[:limit]],
        "total": len(marked),
        "hidden": hidden,
    }
