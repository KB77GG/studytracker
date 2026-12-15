"""Catalog comparisons for building choices only. Never relax answer grading."""

from functools import lru_cache

from dictation_answers import canonical_vocabulary_word, chinese_meaning_keys


def meaning_cue(word):
    raw = getattr(word, "word", None)
    canonical = canonical_vocabulary_word(raw, getattr(word, "accepted_answers", None))
    return " ".join(str(canonical or raw or "").lower().split())


@lru_cache(maxsize=8192)
def meaning_keys(value):
    # A line break in the source separates senses, but renders as a space.
    label = " ".join(str(value or "").split())
    keys = chinese_meaning_keys(value)
    if label != value:
        keys.update(chinese_meaning_keys(label))
    return frozenset(keys)


def ambiguous_meanings(left, right):
    if not left.isdisjoint(right):
        return True
    for first in left:
        for second in right:
            short, long = (first, second) if len(first) < len(second) else (second, first)
            if len(short) < 2 or short not in long:
                continue
            # A negation is a valid contrast (可见 / 不可见), not a synonym.
            if long.removeprefix("不") == short or long.removeprefix("非") == short:
                continue
            if all("\u4e00" <= char <= "\u9fff" for char in short):
                return True
    return False
