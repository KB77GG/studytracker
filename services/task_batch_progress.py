"""Continue a student's own progress: the next unassigned item in textbook order.

Used by the daily desk's "建议下一份". For one practice item, find the student's
most recent assignment in that sequence and pick the next item, skipping
anything already assigned or pending in the automatic planner. Nothing is
written here; callers run their normal checks before publishing.
"""

from __future__ import annotations

import json
import re

from models import DictationBook, DictationWord, Task
from models_task_planner import TaskPlannerEntry
from services import task_batch_matching as matching
from services import task_planner as planner
from services import task_planner_resources as resources
from services import task_planner_sequence as sequence
from services.question_type_practice import (
    PRACTICE_TYPE_ORDER,
    broad_practice_type,
    practice_type_members,
    question_type_display_label,
)
from services.task_planner_history import HistoryIndex
from services.task_planner_vocabulary import book_sort_key, natural_key

KIND_LABELS = {"reading_passage": "阅读", "listening_test": "听力",
               "intensive": "精听", "dictation": "词汇", "question_type": "题型"}
_SUBJECT_LABELS = {"reading": "阅读", "listening": "听力"}
UNIT_OPTIONS = {
    "reading_passage": [("all", "按篇往下（P1→P2→P3→下一套）"), ("1", "只做 Passage 1"),
                        ("2", "只做 Passage 2"), ("3", "只做 Passage 3")],
    "listening_test": [("test", "整套往下"), ("section", "按 Section 往下"), ("1", "只做 Section 1"),
                       ("2", "只做 Section 2"), ("3", "只做 Section 3"), ("4", "只做 Section 4")],
    "intensive": [("section", "按 Section 往下"), ("1", "只做 Part 1"), ("2", "只做 Part 2"),
                  ("3", "只做 Part 3"), ("4", "只做 Part 4")],
    "dictation": [("words", "按词序往下")],
    "question_type": [(f"{subject}:{kind}", f"{_SUBJECT_LABELS[subject]} · {question_type_display_label(kind) if kind != 'all' else '全部题型'}")
                      for subject in ("reading", "listening") for kind in PRACTICE_TYPE_ORDER[subject]],
}


def _series(scope):
    return scope if scope.startswith(("test:", "exercise:")) else scope.split(":")[0]


def _json(value):
    try:
        result = json.loads(value or "{}")
        return result if isinstance(result, dict) else {}
    except (TypeError, ValueError):
        return {}


def _task_locators(task):
    """What a historic Task covers, in the same terms as sequence entries."""
    if task.grading_mode == "question_type_practice":
        snapshot = _json(task.question_ids)
        ids = list(snapshot.get("group_ids") or [])
        ids += [ref.get("question_group_id") for ref in snapshot.get("group_refs") or []
                if isinstance(ref, dict)]
        return [("group", value) for value in ids if value]
    if task.reading_test_id:
        return [("reading", task.reading_test_id, task.reading_passage_number)]
    if task.listening_exercise_id and task.listening_resource_type == "cambridge_test":
        return [("listening", task.listening_exercise_id,
                 _json(task.question_ids).get("listening_section_number"))]
    if task.listening_exercise_id and task.listening_resource_type in (None, "", "intensive"):
        return [("intensive", task.listening_exercise_id)]
    return []


def _locator_matches(locator, entry):
    if locator[0] != entry["locator"][0] or locator[1] != entry["locator"][1]:
        return False
    if locator[0] in {"reading", "listening"}:
        return locator[2] in (None, "") or entry["locator"][2] is None or int(locator[2]) == entry["locator"][2]
    return True


class Sequences:
    """Ordered entries per (kind, unit), built once per request."""

    def __init__(self):
        self._cache, self._prepared = {}, {}

    def entries(self, kind, unit):
        if (kind, unit) not in self._cache:
            entries = self._build(kind, unit)
            lookup = {}
            for index, entry in enumerate(entries):
                lookup.setdefault(entry["locator"][:2], []).append(index)
            self._cache[(kind, unit)] = (entries, lookup)
        return self._cache[(kind, unit)][0]

    def hits(self, kind, unit, locator, series=None):
        entries, lookup = self._cache[(kind, unit)]
        return [index for index in lookup.get(tuple(locator[:2]), ())
                if (series is None or entries[index]["series"] == series)
                and _locator_matches(locator, entries[index])]

    def prepared(self, kind, selection):
        key = json.dumps([kind, selection], sort_keys=True)
        if key not in self._prepared:
            self._prepared[key] = resources.prepare_resource(kind, selection)
        return self._prepared[key]

    def _build(self, kind, unit):
        if kind == "question_type":
            return self._groups(unit)
        if kind == "reading_passage":
            batches = [{"passage_number": None if unit == "all" else int(unit)}]
        elif kind == "listening_test":
            numbers = {"test": [None], "section": [1, 2, 3, 4]}.get(unit, [int(unit)])
            batches = [{"section_number": number} for number in numbers]
        else:
            batches = [{"section_number": None if unit == "section" else int(unit), "training_mode": "system"}]
        candidates = sorted((row for options in batches for row in sequence.ordered_candidates(kind, options)),
                            key=lambda row: row[0])
        entries = []
        for _order, scope, _label, item in candidates:
            selection = item["selection"]
            if kind == "reading_passage":
                locator = ("reading", selection["test_id"], selection["passage_number"])
            elif kind == "listening_test":
                locator = ("listening", selection["test_id"], selection["section_number"])
            else:
                locator = ("intensive", selection["exercise_id"])
            entries.append({"id": item["id"], "label": item["label"], "selection": selection,
                            "series": _series(scope), "locator": locator})
        return entries

    @staticmethod
    def _groups(unit):
        subject, practice = unit.split(":", 1)
        members = practice_type_members(subject, practice)
        rows = [row for row in resources._groups()
                if row["subject"] == subject and row["standard_type"] in members
                and row["safety_status"] == "publishable"]
        rows.sort(key=lambda row: (natural_key(row["test_id"]), int(row["unit_number"]), row["group_index"]))
        return [{
            "id": row["question_group_id"],
            "label": (f"{row['test_title']} · {row['unit_label']} {row['unit_number']} · "
                      f"{row['original_question_range']} · {row['standard_type_display_label']}"),
            "selection": {"subject": subject, "standard_type": broad_practice_type(subject, row["standard_type"]),
                          "group_ids": [row["question_group_id"]], "pace": "training"},
            "series": re.sub(r"\d+", "#", str(row["test_id"])),
            "locator": ("group", row["question_group_id"]),
        } for row in rows]


class _Vocabulary:
    def __init__(self):
        self.books = sorted(DictationBook.query.filter_by(is_deleted=False, is_active=True).all(),
                            key=book_sort_key)
        self.by_id = {book.id: book for book in self.books}
        self._words = {}

    @staticmethod
    def family(book):
        return re.sub(r"\d+", "#", re.sub(r"\s+", "", book.title).casefold())

    def family_books(self, book):
        key = self.family(book)
        return [row for row in self.books if self.family(row) == key]

    def words(self, book_id):
        if book_id not in self._words:
            self._words[book_id] = [value for (value,) in DictationWord.query.with_entities(
                DictationWord.sequence).filter_by(book_id=book_id).order_by(DictationWord.sequence).distinct()]
        return self._words[book_id]


class _StudentState:
    """One student's history, used ranges and per-item cursors for this run."""

    def __init__(self, profile, taken, seqs, vocab, index):
        self.profile, self.seqs, self.vocab = profile, seqs, vocab
        self.history = HistoryIndex(profile)
        self.history.add_mock_exams(profile)  # suggestions skip tests done in a mock exam
        self.tasks = sorted((task for task in Task.query.filter_by(student_name=profile.full_name).all()
                             if not task.cancelled_at and task.status != Task.STATUS_CANCELLED),
                            key=lambda task: (str(task.date or ""), task.id), reverse=True)
        self.words = {}
        for task in self.tasks:
            if task.dictation_book_id:
                self._use(task.dictation_book_id, task.dictation_word_start or 1, task.dictation_word_end)
        for entry in TaskPlannerEntry.query.filter(
            TaskPlannerEntry.student_id == profile.id,
            TaskPlannerEntry.status.in_(["ready", "blocked", "failed"]),
        ).all():
            selection = _json(entry.prepared_json).get("selection") or {}
            if entry.kind == "dictation" and selection.get("book_id"):
                self._use(selection["book_id"], selection.get("word_start"), selection.get("word_end"))
        for row in taken:
            self._reserve_taken(row, index)
        self.cursors = {}

    def _use(self, book_id, start, end):
        self.words.setdefault(int(book_id), []).append((int(start or 1), int(end) if end else 10**9))

    def _used(self, book_id, value):
        return any(start <= value <= end for start, end in self.words.get(book_id, ()))

    def _reserve_taken(self, row, index):
        kind = str(row.get("kind") or "")
        found = index.by_id(kind, None, row.get("content_id")) if kind in resources.KINDS else None
        if not found:
            return
        selection = dict(found["selection"])
        if kind == "dictation":
            start, end = row.get("word_start"), row.get("word_end")
            selection.update(word_start=int(start or selection["word_start"]), word_end=int(end or selection["word_end"]))
            self._use(selection["book_id"], selection["word_start"], selection["word_end"])
            return
        try:
            self.history.reserve(self.seqs.prepared(kind, selection), "表格中已有")
        except ValueError:
            pass

    def _latest(self, item, series=None):
        for task in self.tasks:
            hits = [index for locator in _task_locators(task)
                    for index in self.seqs.hits(item["kind"], item["unit"], locator, series)]
            if hits:
                return task, max(hits)
        return None, None

    def start(self, item):
        """Cursor (entries, next index, series, basis) or an error message."""
        if item["kind"] == "dictation":
            return self._start_words(item)
        entries = self.seqs.entries(item["kind"], item["unit"])
        series, begin = None, None
        if item["start_id"]:
            begin = next((index for index, entry in enumerate(entries) if entry["id"] == item["start_id"]), None)
            if begin is None:
                return "所选起点不在这个范围里，请重新选择起点"
            series = entries[begin]["series"]
        task, position = self._latest(item, series)
        if position is not None:
            basis = f"接着 {task.date}「{task.detail or entries[position]['label']}」往下"
            return {"entries": entries, "next": position + 1, "series": entries[position]["series"], "basis": basis}
        if begin is None:
            return "没有这类练习的布置记录，请在生成设置里选一个起点"
        return {"entries": entries, "next": begin, "series": series, "basis": "没有记录，从起点开始"}

    def _start_words(self, item):
        start_book = self.vocab.by_id.get(int(item["start_id"])) if str(item["start_id"] or "").isdigit() else None
        if item["start_id"] and not start_book:
            return "所选起始词书不存在或已停用"
        family = self.vocab.family(start_book) if start_book else None
        for task in self.tasks:
            book = self.vocab.by_id.get(task.dictation_book_id)
            if book and (family is None or self.vocab.family(book) == family):
                books = self.vocab.family_books(book)
                end = task.dictation_word_end or (self.vocab.words(book.id) or [0])[-1]
                basis = f"接着 {task.date}「{book.title} 第{task.dictation_word_end or '末'}词」往下"
                return {"books": books, "book": books.index(book), "after": end, "basis": basis}
        if not start_book:
            return "没有词汇布置记录，请在生成设置里选一本起始词书"
        books = self.vocab.family_books(start_book)
        return {"books": books, "book": books.index(start_book), "after": 0, "basis": "没有记录，从起始词书开始"}

    def next(self, key, item):
        cursor = self.cursors.get(key)
        if cursor is None:
            cursor = self.cursors[key] = self.start(item)
        if isinstance(cursor, str):
            return None, cursor
        basis, cursor["basis"] = cursor.get("basis", ""), ""
        pick = self._next_words(cursor, item["count"]) if item["kind"] == "dictation" else self._next_entry(cursor, item)
        if pick is None:
            return None, "这套教材已经排完，请选择新的起点"
        return dict(pick, basis=basis), None

    def _next_entry(self, cursor, item):
        entries = cursor["entries"]
        while cursor["next"] < len(entries):
            entry = entries[cursor["next"]]
            cursor["next"] += 1
            if entry["series"] != cursor["series"]:
                continue
            try:
                prepared = self.seqs.prepared(item["kind"], entry["selection"])
            except ValueError:
                continue
            if self.history.reason(prepared):
                continue
            self.history.reserve(prepared)
            return {"content_id": entry["id"], "content": entry["label"]}
        return None

    def _next_words(self, cursor, count):
        books = cursor["books"]
        while cursor["book"] < len(books):
            book = books[cursor["book"]]
            run = []
            for value in self.vocab.words(book.id):
                if value <= cursor["after"]:
                    continue
                if self._used(book.id, value):
                    if run:
                        break
                    continue
                run.append(value)
                if len(run) == count:
                    break
            if run:
                cursor["after"] = run[-1]
                self._use(book.id, run[0], run[-1])
                return {"content_id": str(book.id), "content": f"{book.title} · 第{run[0]}–{run[-1]}词",
                        "word_start": run[0], "word_end": run[-1]}
            cursor["book"], cursor["after"] = cursor["book"] + 1, 0
        return None


def _item(raw):
    if not isinstance(raw, dict):
        raise planner.TaskPlannerError("练习项格式不正确")
    kind = str(raw.get("kind") or "")
    units = dict(UNIT_OPTIONS.get(kind, ()))
    unit = str(raw.get("unit") or next(iter(units), ""))
    if unit not in units:
        raise planner.TaskPlannerError("请为每个练习项选择类型和范围")
    # A vocabulary task holds at most 1200 words (task_planner_resources._prepare_dictation).
    count = planner._integer(raw.get("count", 1), "每天数量", 1, 1200 if kind == "dictation" else 5)
    minutes = planner._integer(raw.get("minutes", 20), "预计分钟", 1, 180)
    mode = matching.clean(raw.get("mode"))
    if kind in {"dictation", "intensive", "question_type"}:
        matching.apply_mode(kind, {}, mode)
    note = matching.clean(raw.get("note"))
    if len(note) > 200:
        raise planner.TaskPlannerError("说明不能超过200字")
    return {"kind": kind, "unit": unit, "count": count, "minutes": minutes, "mode": mode, "note": note,
            "start_id": matching.clean(raw.get("start_id")) or None,
            "label": f"{KIND_LABELS[kind]} · {units[unit]}"}
