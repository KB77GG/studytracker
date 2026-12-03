"""Versioned, reviewed display translations. Never used to build/grade questions."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

from dictation_answers import canonical_vocabulary_word

FIELD = "usage_pattern_glosses_json"
MAX_ITEMS = 20


def _get(word, key, default=None):
    return word.get(key, default) if isinstance(word, dict) else getattr(word, key, default)


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def revision(raw):
    return hashlib.sha256((raw or "").encode()).hexdigest()


def source(word, *, snapshot=False):
    raw_word = _get(word, "word") or ""
    return {
        "word": (
            raw_word
            if snapshot
            else (canonical_vocabulary_word(raw_word, _get(word, "accepted_answers")) or raw_word)
        ),
        "meaning": (
            _get(word, "meaning")
            if snapshot
            else (_get(word, "core_meaning_zh") or _get(word, "translation"))
        )
        or "",
        "usage_pattern": _get(word, "usage_pattern") or "",
    }


def source_hash(word, *, snapshot=False):
    return revision(encode(source(word, snapshot=snapshot)))


def fragments(pattern):
    return [item.strip() for item in re.split(r"[;；\r\n]+", pattern or "") if item.strip()]


def validate_items(pattern, items):
    phrases = fragments(pattern)
    if not phrases or len(phrases) > MAX_ITEMS or not isinstance(items, list):
        raise ValueError("请先确认原英文搭配，再逐条填写中文。")
    if len(items) != len(phrases):
        raise ValueError("中文条数必须与原英文搭配一致。")
    clean = []
    for phrase, item in zip(phrases, items, strict=True):
        if not isinstance(item, dict) or item.get("en") != phrase:
            raise ValueError("英文搭配已变化，请刷新后重新核对。")
        zh = item.get("zh")
        if not isinstance(zh, str) or not re.search(r"[\u3400-\u9fff]", zh):
            raise ValueError("每条搭配都需要中文释义。")
        zh = zh.strip()
        if not zh or len(zh) > 160 or any(ord(c) < 32 for c in zh):
            raise ValueError("每条中文请保持简洁，不超过160字且不换行。")
        clean.append({"en": phrase, "zh": zh})
    return clean


def record(word, items, *, reviewed=False, origin="manual"):
    updated_at = datetime.now(timezone.utc).isoformat()  # noqa: UP017 (Python 3.10)
    return encode(
        {
            "version": 1,
            "source_sha256": source_hash(word),
            "review_status": "reviewed" if reviewed else "pending",
            "items": validate_items(_get(word, "usage_pattern"), items),
            "origin": origin,
            "updated_at": updated_at,
        }
    )


def read_record(raw):
    try:
        value = json.loads(raw or "null")
        return value if isinstance(value, dict) and value.get("version") == 1 else {}
    except (ValueError, TypeError):
        return {}


def display_items(word, *, snapshot=None):
    data = read_record(_get(word, FIELD))
    expected = source_hash(snapshot, snapshot=True) if snapshot is not None else source_hash(word)
    if data.get("review_status") != "reviewed" or data.get("source_sha256") != expected:
        return []
    # Both the frozen material and the current word must still match the record.
    if data.get("source_sha256") != source_hash(word):
        return []
    try:
        return validate_items(_get(word, "usage_pattern"), data.get("items"))
    except ValueError:
        return []


def admin_payload(word):
    raw = _get(word, FIELD)
    data = read_record(raw)
    matches = data.get("source_sha256") == source_hash(word)
    items = []
    if matches:
        try:
            items = validate_items(_get(word, "usage_pattern"), data.get("items"))
        except ValueError:
            pass
    return {
        "source_sha256": source_hash(word),
        "revision": revision(raw),
        "status": (
            data.get("review_status", "missing") if matches else "stale" if raw else "missing"
        ),
        "items": items
        or [{"en": part, "zh": ""} for part in fragments(_get(word, "usage_pattern"))],
    }


def generated_record(word, result):
    """An AI candidate never inherits the existing word's approval."""
    try:
        return record(word, result.get("usage_pattern_glosses"), origin="qwen")
    except ValueError:
        return None


def hydrate_familiarity(items):
    from models import DictationWord

    ids = {item.get("word_id") for item in items if isinstance(item.get("word_id"), int)}
    words = (
        {w.id: w for w in DictationWord.query.filter(DictationWord.id.in_(ids)).all()}
        if ids
        else {}
    )
    result = []
    for item in items:
        copy = {k: v for k, v in item.items() if k != "usage_pattern_glosses"}
        word = words.get(item.get("word_id"))
        copy["usage_pattern_glosses"] = display_items(word, snapshot=item) if word else []
        result.append(copy)
    return result


def replace_record(word, raw, *, expected_source, expected_revision):
    """Compare-and-swap source AND translation; preserve later teacher edits."""
    from models import DictationWord, db

    if expected_source != source_hash(word) or expected_revision != revision(_get(word, FIELD)):
        raise ValueError("内容已被更新，请刷新后重新核对。")
    query = DictationWord.query.filter_by(id=word.id)
    for key in (
        "word",
        "accepted_answers",
        "core_meaning_zh",
        "translation",
        "usage_pattern",
        FIELD,
    ):
        query = query.filter(getattr(DictationWord, key) == getattr(word, key))
    if query.update({FIELD: raw}, synchronize_session=False) != 1:
        raise ValueError("内容已被更新，请刷新后重新核对。")
    db.session.expire(word)
