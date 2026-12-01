"""Resolve a staff member's free-text content cell to one catalog resource.

Matching is deliberately literal: every token typed must appear, in order, in
the resource name ("剑18 T2 P1" -> "Cambridge IELTS 18 Test 2 Reading ·
Passage 1"). When several resources fit equally well the candidates are
returned for an explicit choice; nothing is guessed.
"""

from __future__ import annotations

import re
import unicodedata

from services import task_planner_resources as resources
from services.question_type_practice import broad_practice_type

MAX_CANDIDATES = 30

_QUERY_REWRITES = (
    (re.compile(r"第\s*(\d+)\s*(?:篇|部分|节)"), r" § \1 "),
    (re.compile(r"剑桥雅思|剑雅|剑桥|剑"), " cambridge "),
    (re.compile(r"九分达人|9分达人"), " 9分达人 "),
    (re.compile(r"阅读机经|机经"), " 机经 "),
)
_LABEL_ONLY = re.compile(r"[（(][^（()）]*[）)]")
_TOKEN = re.compile(r"[a-z]+|\d+|[㐀-鿿]+|§")
_STOP = frozenset({
    "reading", "listening", "ielts", "full", "阅读", "听力", "雅思", "精听",
    "整套", "全套", "套题", "整篇", "第",
})
_CANONICAL = {
    **dict.fromkeys(("passage", "part", "section", "sec", "p", "s", "篇"), "§"),
    **dict.fromkeys(("test", "t"), "t"),
    **dict.fromkeys(("c", "cam", "cambridge"), "cambridge"),
}
_EXACT_TOKENS = frozenset(_CANONICAL.values())
_RANGE = re.compile(
    r"(?:第\s*)?(\d+)\s*(?:-|–|—|~|～|至|到)\s*(\d+)\s*(?:个词|词|个)?\s*$"
)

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
MODE_OPTIONS = {
    "dictation": ["听音写词", "看中写英", "看英写中", "拼写"],
    "intensive": ["系统推荐", "听辨核对", "关键词听写", "标准辨音", "整句听写"],
    "question_type": ["训练节奏", "考试节奏"],
}


def clean(value):
    return unicodedata.normalize("NFKC", str(value or "")).strip()


def tokens(text, *, label=False):
    value = clean(text).casefold()
    if label:
        value = _LABEL_ONLY.sub(" ", value)
    for pattern, replacement in _QUERY_REWRITES:
        value = pattern.sub(replacement, value)
    result = []
    for token in _TOKEN.findall(value):
        token = _CANONICAL.get(token, token)
        if token not in _STOP:
            result.append(token)
    return tuple(result)


def _same(query, item):
    if query.isdigit():
        return item.isdigit() and int(query) == int(item)
    if query in _EXACT_TOKENS:
        return query == item
    if query.isascii():
        return item.isascii() and not item.isdigit() and item.startswith(query)
    return query in item


def match_score(query, item):
    """Unmatched digit count when query is an ordered subsequence, else None.

    A number typed right after Test/Passage/剑 must also directly follow that
    marker in the resource name, so "T2" never borrows Passage 2's number.
    """
    position, used, anchored = 0, set(), False
    for token in query:
        if anchored and token.isdigit():
            if position >= len(item) or not _same(token, item[position]):
                return None
        else:
            while position < len(item) and not _same(token, item[position]):
                position += 1
            if position == len(item):
                return None
        anchored = token in _EXACT_TOKENS
        used.add(position)
        position += 1
    return sum(1 for index, token in enumerate(item) if token.isdigit() and index not in used)


def _public(row):
    return {"id": str(row["id"]), "label": row["label"], "selection": dict(row["selection"])}


class CatalogIndex:
    """Per-request cache: each kind's catalog is read and tokenized once."""

    def __init__(self):
        self._cache = {}
        self._ids = {}

    def items(self, kind, subject=None):
        key = (kind, subject)
        if key not in self._cache:
            self._cache[key] = [dict(row, _tokens=tokens(row["label"], label=True))
                                for row in self._load(kind, subject)]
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


def resolve(items, text):
    """Return {"status": ok|choose|error, "candidates": [...], "message"}."""
    raw = clean(text)
    if not raw:
        return {"status": "error", "candidates": [], "message": "请填写练习内容"}
    exact = [row for row in items
             if str(row["id"]) == raw or clean(row["label"]).casefold() == raw.casefold()]
    if len(exact) == 1:
        return {"status": "ok", "candidates": [_public(exact[0])], "message": ""}
    query = tokens(raw)
    if not query:
        return {"status": "error", "candidates": [], "message": "练习内容需要包含教材、Test 或篇章等关键词"}
    scored = [(score, row) for row in items
              if (score := match_score(query, row["_tokens"])) is not None]
    if not scored:
        return {"status": "error", "candidates": [],
                "message": f"题库里找不到「{raw}」，请核对教材名称、Test 和 Passage/Section 编号"}
    best = min(score for score, _row in scored)
    top = [_public(row) for score, row in scored if score == best]
    if len(top) == 1:
        return {"status": "ok", "candidates": top, "message": ""}
    return {"status": "choose", "candidates": top[:MAX_CANDIDATES],
            "message": f"「{raw}」对应 {len(top)} 项内容，请选择一项"
                       + ("（只列出前30项，可写得更具体）" if len(top) > MAX_CANDIDATES else "")}


def search(items, text, limit=20):
    """Type-ahead: best matches first (catalog order breaks ties)."""
    query = tokens(text)
    if not query:
        return [_public(row) for row in items[:limit]]
    scored = [(score, index, row) for index, row in enumerate(items)
              if (score := match_score(query, row["_tokens"])) is not None]
    scored.sort(key=lambda item: (item[0], item[1]))
    return [_public(row) for _score, _index, row in scored[:limit]]


def with_range(result, start, end):
    candidates = []
    for row in result["candidates"]:
        selection = dict(row["selection"], word_start=start, word_end=end)
        candidates.append(dict(row, selection=selection, label=f"{row['label']} · 第{start}–{end}词"))
    return dict(result, candidates=candidates)


def resolve_dictation(items, text):
    """Book name with an optional trailing word range: "四级 Day3 1-30"."""
    raw = clean(text)
    whole = resolve(items, raw)
    found = _RANGE.search(raw)
    if not found:
        return whole
    explicit = bool(re.search(r"第|词|个", found.group(0)))
    whole_is_title = whole["status"] == "ok" and clean(whole["candidates"][0]["label"]).casefold() == raw.casefold()
    name = raw[: found.start()].strip()
    if not name or (whole_is_title and not explicit):
        return whole
    start, end = int(found.group(1)), int(found.group(2))
    if start > end:
        return {"status": "error", "candidates": [], "message": "词序范围起点不能大于终点"}
    ranged = resolve(items, name)
    return with_range(ranged, start, end) if ranged["status"] != "error" else whole


def apply_mode(kind, selection, mode_text):
    """Apply the optional 方式 column; raise ValueError on unknown words."""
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
