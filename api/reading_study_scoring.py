"""Reading Study 精读判分：学生自主标注的句子结构 vs 离线参考结构。

学生在一句话上划出片段并贴 5 种简化标签（主语 / 谓语 / 宾语·表语 / 从句 /
修饰成分），提交后与参考 ``structure[]`` 逐项对照。纯函数、无 Flask 依赖，
前端和老师查看页都直接渲染这里返回的结果。

关键约定：
- 片段用「词序号」表示（闭区间 ``[start, end]``）。分词规则 ``TOKEN_RE`` 必须与
  ``static/js/reading_study_marking.js`` 的 ``TOKEN_RE`` 保持一致。
- 参考答案粒度不一：约 1/3 的句子只给整体 ``main_clause``，没有拆主谓宾。
  这类句子的主干标注无法逐项核对，只检查是否落在参考主句范围内（``unverified``），
  不计分、不判错。
- 计分只看「必做项」：第 1 层的主干成分、前 2 层的从句和修饰成分；
  更深层的成分标对算加分项（``matched_optional``），没标不算漏。
"""

from __future__ import annotations

import re

SCORING_VERSION = 1

TOKEN_RE = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")

# 学生可用的 5 个标签。group 决定在总结里归到「主干 / 从句 / 修饰」哪一栏。
STUDENT_LABELS: dict[str, dict] = {
    "subject": {"zh": "主语", "short": "主", "group": "trunk"},
    "predicate": {"zh": "谓语", "short": "谓", "group": "trunk"},
    "object": {"zh": "宾语/表语", "short": "宾", "group": "trunk"},
    "clause": {"zh": "从句", "short": "从", "group": "clause"},
    "modifier": {"zh": "修饰成分", "short": "修", "group": "modifier"},
}
GROUP_LABELS = {"trunk": "主干", "clause": "从句", "modifier": "修饰"}
TRUNK_LABELS = frozenset(key for key, value in STUDENT_LABELS.items() if value["group"] == "trunk")

# 参考概念 → (主标签, 可接受的学生标签)。名词性从句、动名词/不定式短语在句中常作
# 主语或宾语，学生按句子成分标或按结构类型标都算对。
CONCEPT_LABELS: dict[str, tuple[str, frozenset[str]]] = {
    "subject": ("subject", frozenset({"subject"})),
    "formal_subject": ("subject", frozenset({"subject"})),
    "verb_phrase": ("predicate", frozenset({"predicate"})),
    "passive_predicate": ("predicate", frozenset({"predicate"})),
    "linking_verb": ("predicate", frozenset({"predicate"})),
    "object": ("object", frozenset({"object"})),
    "predicative": ("object", frozenset({"object"})),
    "complement": ("object", frozenset({"object", "modifier"})),
    "object_complement": ("object", frozenset({"object", "modifier"})),
    "relative_clause": ("clause", frozenset({"clause"})),
    "adverbial_clause": ("clause", frozenset({"clause"})),
    "noun_clause": ("clause", frozenset({"clause", "subject", "object"})),
    "prepositional_phrase": ("modifier", frozenset({"modifier"})),
    "adverbial": ("modifier", frozenset({"modifier"})),
    "participial_phrase": ("modifier", frozenset({"modifier"})),
    "apposition": ("modifier", frozenset({"modifier"})),
    "parenthesis": ("modifier", frozenset({"modifier"})),
    "absolute": ("modifier", frozenset({"modifier"})),
    "adjective_phrase": ("modifier", frozenset({"modifier", "object"})),
    "comparative": ("modifier", frozenset({"modifier", "clause"})),
    "infinitive_phrase": ("modifier", frozenset({"modifier", "subject", "object"})),
    "gerund_phrase": ("modifier", frozenset({"modifier", "subject", "object"})),
    "non_finite_clause": ("modifier", frozenset({"modifier", "subject", "object"})),
}

# 这些参考成分是「整句主干」的外壳：学生的主谓宾标注落在它们里面，至少位置是对的。
TRUNK_CONTAINERS = frozenset(
    {
        "main_clause",
        "coordinate_clause",
        "reporting_clause",
        "existential_clause",
        "cleft",
        "inversion",
    }
)

MATCH_IOU = 0.6
PARTIAL_IOU = 0.3
MAX_MARKS = 40


# --------------------------------------------------------------------------- #
# Tokens & spans
# --------------------------------------------------------------------------- #
def tokenize(sentence: str) -> list[tuple[int, int]]:
    """Return ``(start_char, end_char)`` for each word token of the sentence."""
    return [match.span() for match in TOKEN_RE.finditer(sentence or "")]


def span_text(sentence: str, tokens: list[tuple[int, int]], start: int, end: int) -> str:
    return sentence[tokens[start][0] : tokens[end][1]]


def _char_range_to_tokens(
    tokens: list[tuple[int, int]], char_start: int, char_end: int
) -> tuple[int, int] | None:
    inside = [i for i, (a, b) in enumerate(tokens) if a < char_end and b > char_start]
    if not inside:
        return None
    return inside[0], inside[-1]


def _fragment_pattern(text: str) -> re.Pattern:
    """Verbatim fragment, any whitespace run, never starting/ending inside a word."""
    body = r"\s+".join(re.escape(piece) for piece in text.split())
    left = r"(?<![^\W_])" if text[:1].isalnum() else ""
    right = r"(?![^\W_])" if text[-1:].isalnum() else ""
    return re.compile(left + body + right)


def _find_fragment(sentence: str, text: str, start_from: int = 0) -> tuple[int, int] | None:
    """Locate ``text`` in ``sentence`` ("it" never matches inside "Immortality")."""
    if not text.strip():
        return None
    match = _fragment_pattern(text).search(sentence, start_from)
    return match.span() if match else None


def locate_reference_spans(sentence: str, structure: list[dict]) -> list[tuple[int, int] | None]:
    """Map each reference fragment to a token span.

    Fragments are verbatim substrings of the sentence. When the same text occurs
    more than once, later items with identical text take the next occurrence.
    """
    tokens = tokenize(sentence)
    used_starts: dict[str, int] = {}
    spans: list[tuple[int, int] | None] = []
    for part in structure:
        text = str(part.get("text") or "")
        if not text:
            spans.append(None)
            continue
        found = _find_fragment(sentence, text, used_starts.get(text, 0)) or _find_fragment(
            sentence, text
        )
        if found is None:
            spans.append(None)
            continue
        used_starts[text] = found[0] + 1
        spans.append(_char_range_to_tokens(tokens, *found))
    return spans


def _iou(a: tuple[int, int], b: tuple[int, int]) -> float:
    inter = min(a[1], b[1]) - max(a[0], b[0]) + 1
    if inter <= 0:
        return 0.0
    union = max(a[1], b[1]) - min(a[0], b[0]) + 1
    return inter / union


def _contains(outer: tuple[int, int], inner: tuple[int, int]) -> bool:
    return outer[0] <= inner[0] and inner[1] <= outer[1]


# --------------------------------------------------------------------------- #
# Input cleaning
# --------------------------------------------------------------------------- #
def clean_marks(raw_marks, token_count: int) -> list[dict]:
    """Validate client marks: known label, in-range token span, no duplicates."""
    cleaned: list[dict] = []
    seen: set[tuple[str, int, int]] = set()
    for raw in raw_marks if isinstance(raw_marks, list) else []:
        if not isinstance(raw, dict):
            continue
        label = str(raw.get("label") or "")
        try:
            start, end = int(raw.get("start")), int(raw.get("end"))
        except (TypeError, ValueError):
            continue
        if start > end:
            start, end = end, start
        if label not in STUDENT_LABELS or start < 0 or end >= token_count:
            continue
        key = (label, start, end)
        if key in seen:
            continue
        seen.add(key)
        cleaned.append({"label": label, "start": start, "end": end})
        if len(cleaned) >= MAX_MARKS:
            break
    return cleaned


# --------------------------------------------------------------------------- #
# Scoring
# --------------------------------------------------------------------------- #
def _reference_items(sentence: dict) -> list[dict]:
    text = str(sentence.get("sentence") or "")
    structure = [part for part in sentence.get("structure") or [] if isinstance(part, dict)]
    spans = locate_reference_spans(text, structure)
    items: list[dict] = []
    for index, (part, span) in enumerate(zip(structure, spans, strict=True)):
        if span is None:
            continue
        concept = str(part.get("concept") or part.get("role") or "")
        level = int(part.get("level") or 1)
        label, accepted = CONCEPT_LABELS.get(concept, (None, frozenset()))
        if label is None:
            required = False
        elif label in TRUNK_LABELS:
            required = level == 1
        else:
            required = level <= 2
        items.append(
            {
                "index": index,
                "text": part.get("text") or "",
                "concept": concept,
                "concept_zh": part.get("label_zh") or "",
                "level": level,
                "start": span[0],
                "end": span[1],
                "label": label,
                "accepted": accepted,
                "required": required,
                "container": concept in TRUNK_CONTAINERS,
            }
        )
    return items


def _assign_matches(refs: list[dict], marks: list[dict]) -> None:
    """Greedy one-to-one pairing, best overlap first, compatible labels only."""
    pairs = []
    for r_i, ref in enumerate(refs):
        if ref["label"] is None:
            continue
        for m_i, mark in enumerate(marks):
            if mark["label"] not in ref["accepted"]:
                continue
            score = _iou((ref["start"], ref["end"]), (mark["start"], mark["end"]))
            if score >= MATCH_IOU:
                pairs.append((score, -ref["level"], r_i, m_i))
    for _score, _level, r_i, m_i in sorted(pairs, reverse=True):
        if refs[r_i].get("status") or marks[m_i].get("status"):
            continue
        refs[r_i].update(status="matched", mark=m_i)
        marks[m_i].update(status="matched", ref=r_i)


def _assign_partials(refs: list[dict], marks: list[dict]) -> None:
    """Same label, overlapping, but the boundaries are off (too short / too long)."""
    for r_i, ref in enumerate(refs):
        if ref.get("status") or not ref["required"]:
            continue
        ref_span = (ref["start"], ref["end"])
        best = None
        for m_i, mark in enumerate(marks):
            if mark.get("status") or mark["label"] not in ref["accepted"]:
                continue
            mark_span = (mark["start"], mark["end"])
            score = _iou(ref_span, mark_span)
            if score <= 0:
                continue
            if (
                score >= PARTIAL_IOU
                or _contains(ref_span, mark_span)
                or _contains(mark_span, ref_span)
            ):
                if best is None or score > best[0]:
                    best = (score, m_i)
        if best is not None:
            m_i = best[1]
            ref.update(status="partial", mark=m_i)
            marks[m_i].update(status="partial", ref=r_i)


def _assign_mislabels(refs: list[dict], marks: list[dict]) -> None:
    """The span is right but the student picked another label."""
    for r_i, ref in enumerate(refs):
        if ref.get("status") or not ref["required"]:
            continue
        ref_span = (ref["start"], ref["end"])
        for m_i, mark in enumerate(marks):
            if mark.get("status"):
                continue
            if _iou(ref_span, (mark["start"], mark["end"])) >= MATCH_IOU:
                ref.update(status="mislabeled", mark=m_i, student_label=mark["label"])
                marks[m_i].update(status="mislabeled", ref=r_i)
                break


def _finish_statuses(refs: list[dict], marks: list[dict], trunk_verifiable: bool) -> None:
    containers = [(ref["start"], ref["end"]) for ref in refs if ref["container"]]
    for ref in refs:
        if ref.get("status"):
            if ref["status"] == "matched" and not ref["required"]:
                ref["status"] = "matched_optional"
            continue
        if ref["label"] is None:
            ref["status"] = "context"
        elif ref["required"]:
            ref["status"] = "missed"
        else:
            ref["status"] = "optional"
    for mark in marks:
        if mark.get("status"):
            if mark["status"] == "matched" and not refs[mark["ref"]]["required"]:
                mark["status"] = "matched_optional"
            continue
        span = (mark["start"], mark["end"])
        if (
            mark["label"] in TRUNK_LABELS
            and not trunk_verifiable
            and any(_contains(container, span) for container in containers)
        ):
            mark["status"] = "unverified"
        else:
            mark["status"] = "extra"


def _summary(refs: list[dict], marks: list[dict], trunk_verifiable: bool) -> dict:
    groups = {key: {"required": 0, "matched": 0, "partial": 0} for key in GROUP_LABELS}
    counts = {"required": 0, "matched": 0, "partial": 0, "mislabeled": 0, "missed": 0}
    for ref in refs:
        if not ref["required"]:
            continue
        group = groups[STUDENT_LABELS[ref["label"]]["group"]]
        counts["required"] += 1
        group["required"] += 1
        if ref["status"] in ("matched", "partial", "mislabeled", "missed"):
            counts[ref["status"]] += 1
        if ref["status"] in ("matched", "partial"):
            group[ref["status"]] += 1
    required = counts["required"]
    score = (
        round((counts["matched"] + 0.5 * counts["partial"]) / required * 100) if required else None
    )
    return {
        **counts,
        "bonus": sum(1 for mark in marks if mark["status"] == "matched_optional"),
        "extra": sum(1 for mark in marks if mark["status"] == "extra"),
        "unverified": sum(1 for mark in marks if mark["status"] == "unverified"),
        "score": score,
        "trunk_verifiable": trunk_verifiable,
        "groups": groups,
    }


def score_sentence(sentence: dict, raw_marks) -> dict:
    """Compare a student's marks on one sentence with its reference structure."""
    text = str(sentence.get("sentence") or "")
    tokens = tokenize(text)
    marks = clean_marks(raw_marks, len(tokens))
    refs = _reference_items(sentence)
    trunk_verifiable = any(ref["label"] in TRUNK_LABELS and ref["required"] for ref in refs)

    _assign_matches(refs, marks)
    _assign_partials(refs, marks)
    _assign_mislabels(refs, marks)
    _finish_statuses(refs, marks, trunk_verifiable)

    for mark in marks:
        mark["text"] = span_text(text, tokens, mark["start"], mark["end"])
        mark.setdefault("ref", None)
    reference = []
    for ref in refs:
        item = {key: value for key, value in ref.items() if key not in ("accepted", "container")}
        item.setdefault("mark", None)
        reference.append(item)
    return {
        "version": SCORING_VERSION,
        "token_count": len(tokens),
        "reference": reference,
        "marks": marks,
        "summary": _summary(refs, marks, trunk_verifiable),
    }


def labels_payload() -> dict:
    """Front-end config: label order, names and group names."""
    return {
        "labels": [{"key": key, **value} for key, value in STUDENT_LABELS.items()],
        "groups": dict(GROUP_LABELS),
    }
