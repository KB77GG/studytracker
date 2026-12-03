"""Catalog lookup by stable id, and mode labels, for the daily desk's suggestions."""

from __future__ import annotations

import re
import unicodedata

from services import task_planner_resources as resources
from services.question_type_practice import broad_practice_type

_DICTATION_MODES = {
    "听音写词": ("dictation_mode", "audio_to_en"), "听写": ("dictation_mode", "audio_to_en"),
    "看中写英": ("dictation_mode", "zh_to_en"), "中译英": ("dictation_mode", "zh_to_en"),
    "看英写中": ("dictation_mode", "en_to_zh"), "英译中": ("dictation_mode", "en_to_zh"),
    "拼写": ("dictation_mode", "spelling_drill"), "拼写训练": ("dictation_mode", "spelling_drill"),
    "乱序": ("dictation_order", "random"), "顺序": ("dictation_order", "sequence"),
}
_INTENSIVE_MODES = {
    "系统推荐": "system", "跟随系统": "system", "听辨核对": "review", "复习": "review",
    "关键词听写": "basic", "基础": "basic", "标准辨音": "standard", "标准": "standard",
    "整句听写": "challenge", "挑战": "challenge",
}
_QUESTION_PACES = {"训练节奏": "training", "训练": "training", "考试节奏": "exam", "考试": "exam"}


def clean(value):
    return unicodedata.normalize("NFKC", str(value or "")).strip()


def _public(row):
    return {"id": str(row["id"]), "label": row["label"], "selection": dict(row["selection"])}


class CatalogIndex:
    """Per-request cache: each kind's catalog is read once and looked up by id."""

    def __init__(self):
        self._cache = {}
        self._ids = {}

    def items(self, kind, subject=None):
        key = (kind, subject)
        if key not in self._cache:
            self._cache[key] = list(self._load(kind, subject))
        return self._cache[key]

    def by_id(self, kind, subject, content_id):
        key = (kind, subject)
        if key not in self._ids:
            self._ids[key] = {str(row["id"]): row for row in self.items(kind, subject)}
        row = self._ids[key].get(str(content_id))
        return _public(row) if row else None

    @staticmethod
    def _load(kind, subject):
        if kind != "question_type":
            items, _extra = resources.catalog_items(kind, {"scope": "all"})
            return items
        rows = []
        for name in ([subject] if subject else ["reading", "listening"]):
            items, _extra = resources.catalog_items(kind, {"subject": name, "standard_type": "all"})
            for row in items:
                selection = dict(row["selection"], standard_type=broad_practice_type(name, row["standard_type"]))
                rows.append(dict(row, selection=selection))
        return rows


def apply_mode(kind, selection, mode_text):
    """Apply an optional mode label (方式); raise ValueError on unknown words."""
    mode = clean(mode_text)
    if not mode:
        return selection
    selection = dict(selection)
    if kind == "dictation":
        for word in re.split(r"[\s,，、/+]+", mode):
            if word and word not in _DICTATION_MODES:
                raise ValueError(f"词汇方式「{word}」无法识别，可填：听音写词、看中写英、看英写中、拼写、乱序")
            if word:
                field, value = _DICTATION_MODES[word]
                selection[field] = value
        return selection
    if kind == "intensive":
        if mode not in _INTENSIVE_MODES:
            raise ValueError("精听方式无法识别，可填：系统推荐、听辨核对、关键词听写、标准辨音、整句听写")
        selection["training_mode"] = _INTENSIVE_MODES[mode]
        return selection
    if kind == "question_type":
        if mode not in _QUESTION_PACES:
            raise ValueError("题型方式无法识别，可填：训练节奏、考试节奏")
        selection["pace"] = _QUESTION_PACES[mode]
        return selection
    raise ValueError("阅读和听力整篇不需要填写方式，请清空该列")
