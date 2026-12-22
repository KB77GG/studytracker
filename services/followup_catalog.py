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
from typing import NamedTuple

from models import Task
from services import task_daily_desk as desk
from services import task_planner as planner
from services import task_planner_resources as resources
from services.followup_board import DONE
from services.practice_access import owner_filter
from services.task_date_gate import beijing_now
from services.task_planner_history import HistoryIndex, submitted_mock_sections

NEVER_HIDDEN = {"dictation", "speaking"}  # assigned range by range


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
    """Content keys -> marks. Keys: ("reading", test, passage|None), ("listening",
    test, section|None), ("listen", resource type, exercise), ("writing", type, id),
    ("material", id), ("group", question group id). Dictation keeps word ranges per
    book; speaking phrase ranges are not tagged."""

    def __init__(self, profile, now=None):
        self.year = beijing_now(now).date().isoformat()[:4]
        self.canon = HistoryIndex()
        self.profile, self.states = profile, {}
        self.marks = defaultdict(list)
        self.words = defaultdict(list)
        tasks = Task.query.filter(owner_filter(profile)).all()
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

    def _add(self, key, task, whole=True, note=""):
        self.marks[key].append(Mark(task.date, whole, task, note))

    def _listen_key(self, resource_type, exercise_id):
        kind = resource_type or "intensive"
        if kind == "intensive":
            exercise_id = self.canon._canonical_id("intensive", str(exercise_id or ""))
        return ("listen", kind, str(exercise_id or ""))

    def _task(self, task):
        """Same order as task_assignment_history._resource_source."""
        if task.grading_mode == "reading_study":
            self._add(("reading_study", _snapshot(task).get("passage_id")), task)
        elif task.grading_mode == "question_type_practice":
            for row in self.canon._task_coverage(task):
                key = (row["subject"], row["test_id"], row.get("unit_number"))
                self._add(key, task, whole=False, note="题型练习")
                if row.get("group_id"):
                    self._add(("group", str(row["group_id"])), task, note="题型练习")
        elif task.grading_mode == "writing_practice":
            snapshot = _snapshot(task)
            key = (
                "writing",
                snapshot.get("writing_resource_type"),
                snapshot.get("writing_resource_id"),
            )
            self._add(key, task)
        elif task.dictation_book_id:
            if task.dictation_word_end:
                start = task.dictation_word_start or 1
                self.words[task.dictation_book_id].append(
                    (task.date, start, task.dictation_word_end, task)
                )
        elif task.speaking_book_id:
            return
        elif task.material_id:
            self._add(("material", str(task.material_id)), task)
        elif task.listening_exercise_id and task.listening_resource_type == "cambridge_test":
            test = self.canon._canonical_id("listening", task.listening_exercise_id)
            section = _snapshot(task).get("listening_section_number")
            self._add(("listening", test, int(section) if section else None), task)
        elif task.listening_exercise_id:
            key = self._listen_key(task.listening_resource_type, task.listening_exercise_id)
            self._add(key, task)
        elif task.reading_test_id:
            test = self.canon._canonical_id("reading", task.reading_test_id)
            self._add(("reading", test, task.reading_passage_number), task)

    def _mocks(self, profile):
        for subject, test_id, day, _name in submitted_mock_sections(profile):
            key = (subject, self.canon._canonical_id(subject, test_id), None)
            self.marks[key].append(Mark(day, note="模考"))

    def row_marks(self, kind, item):
        """Marks for one picker row, newest first."""
        if kind == "question_type":
            marks = self._group_marks(item)
        else:
            marks = self._form_marks(_row_form(kind, item))
        return sorted(marks, key=lambda mark: mark.day, reverse=True)

    def _form_marks(self, form):
        source = form.get("source")
        resource_type = form.get("listening_resource_type")
        if source == "reading_study":
            return self._get(("reading_study", form.get("passage_id")))
        if source == "reading":
            test = self.canon._canonical_id("reading", str(form.get("reading_test_id") or ""))
            passage = form.get("reading_passage_number")
            return self._get(("reading", test, passage), ("reading", test, None))
        if source == "listening" and resource_type == "cambridge_test":
            test = self.canon._canonical_id(
                "listening", str(form.get("listening_exercise_id") or "")
            )
            section = form.get("listening_section_number")
            marks = self._get(*{("listening", test, section), ("listening", test, None)})
            if section is None:  # a whole test: sections done on their own are partial
                for number in range(1, 5):
                    marks += [
                        mark._replace(whole=False, note=f"Section {number}")
                        for mark in self.marks.get(("listening", test, number), [])
                    ]
            return marks
        if source == "listening":
            return self._get(self._listen_key(resource_type, form.get("listening_exercise_id")))
        if source == "writing":
            return self._get(
                ("writing", form.get("writing_resource_type"), form.get("writing_resource_id"))
            )
        if source == "material" and str(form.get("material_id") or "").isdigit():
            return self._get(("material", str(form["material_id"])))
        return []

    def _group_marks(self, item):
        """A question group is done by practising it, or by doing its whole passage/Section."""
        subject = (item.get("selection") or {}).get("subject") or "reading"
        test = self.canon._canonical_id(subject, str(item.get("test_id") or ""))
        try:
            unit = int(item.get("unit_number")) if item.get("unit_number") else None
        except (TypeError, ValueError):
            unit = None
        marks = self._get(("group", str(item.get("id"))))
        return marks + [
            m for m in self._get((subject, test, unit), (subject, test, None)) if m.whole
        ]

    def _get(self, *keys):
        return [mark for key in dict.fromkeys(keys) for mark in self.marks.get(key, [])]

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


def _row_form(kind, item):
    """The daily-desk form a picker row stands for (mirrors formFromCatalog in JS)."""
    sel = item.get("selection") or {}
    if isinstance(sel.get("form"), dict):
        return sel["form"]
    if kind == "reading_passage":
        return {
            "source": "reading",
            "reading_test_id": sel.get("test_id"),
            "reading_passage_number": sel.get("passage_number"),
        }
    if kind == "listening_test":
        return {
            "source": "listening",
            "listening_resource_type": "cambridge_test",
            "listening_exercise_id": sel.get("test_id"),
            "listening_section_number": sel.get("section_number"),
        }
    if kind == "intensive":
        return {
            "source": "listening",
            "listening_resource_type": "intensive",
            "listening_exercise_id": sel.get("exercise_id"),
        }
    return {}


def page(data, actor_id, now=None):
    """Same filters and paging as task_planner_resources.catalog, plus per-student tags."""
    planner._actor(actor_id)
    profile = planner._student(data.get("student_id"))
    kind = str(data.get("kind") or "")
    filters = {key: str(data[key]) for key in ("subject", "standard_type") if data.get(key)}
    filters["scope"] = "all"
    limit = planner._integer(data.get("limit", 30), "每页数量", 1, 100)
    offset = planner._integer(data.get("offset", 0), "偏移量", 0)
    items, extra = resources.catalog_items(kind, filters)
    query = str(data.get("query") or "").strip().casefold()
    if query:
        items = [row for row in items if query in _haystack(row)]
    history = StudentHistory(profile, now)
    marked = [(row, history.row_marks(kind, row)) for row in items]
    hidden = 0
    if data.get("hide_done") and kind not in NEVER_HIDDEN:
        kept = [(row, marks) for row, marks in marked if not history.finished(marks)]
        hidden, marked = len(marked) - len(kept), kept
    rows = [history.annotate(kind, row, marks) for row, marks in marked[offset : offset + limit]]
    return {
        "types": [],
        **extra,
        "items": rows,
        "total": len(marked),
        "limit": limit,
        "offset": offset,
        "hidden": hidden,
    }


def _haystack(row):
    return " ".join(str(row.get(key, "")) for key in ("label", "id", "search_terms")).casefold()
