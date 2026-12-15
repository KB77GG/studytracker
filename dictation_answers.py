"""Answer normalization and accepted variants for vocabulary practice."""

import json
import re
import unicodedata

_PART_OF_SPEECH_TAG = r"(?:n|v|vt|vi|adj|adv|prep|conj|pron|phr|num|det|art|aux|int|interj|modal)"
_PART_OF_SPEECH_PREFIX_RE = re.compile(
    rf"^(?:{_PART_OF_SPEECH_TAG}\.\s*" r"(?:(?:[/／,，;；、&])|\bor\b)?\s*)+",
    re.IGNORECASE,
)
_VARIANT_SPLIT_RE = re.compile(r"\s*(?:[/≈；;]|,(?=\s*[a-zA-Z]))\s*")
_VOCAB_VARIANT_SPLIT_RE = re.compile(
    r"\s*(?:≈|；|;|(?<=\s)/(?=\S)|(?<=\S)/(?=\s)|,(?=\s*[a-zA-Z]))\s*"
)
_VOCAB_POS_MARKER_RE = re.compile(
    rf"(?<![A-Za-z]){_PART_OF_SPEECH_TAG}\.\s*",
    re.IGNORECASE,
)
_CJK_RE = re.compile(r"[\u3400-\u9fff]")
_SAFE_VOCAB_TOKEN_RE = re.compile(r"[^\W_]+(?:['-][^\W_]+)*'?$", re.UNICODE)


def strip_part_of_speech_prefix(value):
    text = str(value or "").strip()
    cleaned = _PART_OF_SPEECH_PREFIX_RE.sub("", text).strip()
    cleaned = re.sub(r"^(?:[/／,，;；、-]\s*)+", "", cleaned).strip()
    return cleaned


def normalize_english_answer(value):
    text = str(value or "").strip().lower()
    text = text.replace("’", "'").replace("‘", "'")
    text = re.sub(r"\.{3,}|…+", " ", text)
    text = re.sub(r"[，,。.!！？?；;：:()（）]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_answer_variants(value):
    """Parse a JSON list or a delimiter-separated answer string."""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        raw_items = list(value)
    else:
        source = str(value).strip()
        if not source:
            return []
        raw_items = None
        if source.startswith("["):
            try:
                decoded = json.loads(source)
                if isinstance(decoded, list):
                    raw_items = decoded
            except (TypeError, ValueError):
                pass
        raw_items = raw_items if raw_items is not None else _VARIANT_SPLIT_RE.split(source)

    variants = []
    seen = set()
    for raw in raw_items:
        without_part_of_speech = strip_part_of_speech_prefix(raw)
        normalized = normalize_english_answer(without_part_of_speech)
        if normalized and normalized not in seen:
            variants.append(normalized)
            seen.add(normalized)
    return variants


def _vocabulary_raw_items(value, *, allow_approved_delimiters=False):
    if isinstance(value, (list, tuple, set)):
        return list(value)
    source = str(value or "").strip()
    if not source:
        return []
    if source.startswith("["):
        try:
            decoded = json.loads(source)
            if isinstance(decoded, list):
                return decoded
        except (TypeError, ValueError):
            pass
    if not allow_approved_delimiters and re.search(r"[/／；;]", source):
        return []
    splitter = _VOCAB_VARIANT_SPLIT_RE if not allow_approved_delimiters else _VARIANT_SPLIT_RE
    return splitter.split(source)


def _clean_vocabulary_variant(value):
    """Extract one safe English target from a noisy catalog display string."""

    text = str(value or "").strip()
    if not text:
        return ""
    if re.search(r"[/／；;≈]", text):
        return ""
    cjk_match = _CJK_RE.search(text)
    if cjk_match:
        suffix_markers = [
            match
            for match in _VOCAB_POS_MARKER_RE.finditer(text)
            if match.start() > cjk_match.start()
        ]
        text = text[suffix_markers[-1].end() :] if suffix_markers else text[: cjk_match.start()]
    text = strip_part_of_speech_prefix(text)
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(
        rf"(?:^|\s){_PART_OF_SPEECH_TAG}\.\s*$",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = text.replace("‐", "-").replace("‑", "-").replace("–", "-").replace("—", "-")
    text = re.sub(r"\s*-\s*", "-", text)
    text = re.sub(r"-{2,}", "-", text)
    normalized = normalize_english_answer(text)
    if (
        not normalized
        or _CJK_RE.search(normalized)
        or not any(character.isalpha() for character in normalized)
    ):
        return ""
    if normalized.endswith("-"):
        return ""
    if not all(
        _SAFE_VOCAB_TOKEN_RE.fullmatch(token) and any(character.isalpha() for character in token)
        for token in normalized.split()
    ):
        return ""
    return normalized


def parse_vocabulary_word_variants(value, *, allow_approved_delimiters=False):
    """Return conservative English answer variants from a catalog word field.

    Raw catalog display strings containing slash/semicolon structure are not
    split automatically.  Callers may opt into delimiter parsing only for a
    teacher-approved answer field.
    """

    variants = []
    seen = set()
    for raw in _vocabulary_raw_items(
        value,
        allow_approved_delimiters=allow_approved_delimiters,
    ):
        cleaned = _clean_vocabulary_variant(raw)
        if cleaned and cleaned not in seen:
            variants.append(cleaned)
            seen.add(cleaned)
    return variants


def canonical_vocabulary_word(value, accepted_answers=None):
    """Return the first safe catalog variant, or an empty string if unusable."""

    variants = parse_vocabulary_word_variants(value)
    for variant in parse_vocabulary_word_variants(
        accepted_answers,
        allow_approved_delimiters=True,
    ):
        if variant not in variants:
            variants.append(variant)
    return variants[0] if variants else ""


def accepted_english_answers(canonical, accepted_answers=None):
    variants = set(parse_answer_variants(canonical))
    variants.update(parse_answer_variants(accepted_answers))
    return sorted(variants)


def is_english_answer_correct(answer, canonical, accepted_answers=None):
    normalized = normalize_english_answer(answer)
    return bool(normalized) and normalized in accepted_english_answers(
        canonical,
        accepted_answers=accepted_answers,
    )


def normalize_chinese_answer(value):
    text = unicodedata.normalize("NFKC", str(value or "")).strip().lower()
    text = strip_part_of_speech_prefix(text)
    text = re.sub(r"[()（）【】\[\]「」『』\"'`]", "", text)
    # Explicit meaning separators remain boundaries, including when a keyboard
    # supplies half-width punctuation. Never erase them into a substring match.
    text = re.sub(r"[，,；;、/\r\n]+", ";", text)
    text = re.sub(r"[。.!！？?：:\s]", "", text)
    return text


def _chinese_meanings(value, *, reference=False):
    source = unicodedata.normalize("NFKC", str(value or ""))
    source = strip_part_of_speech_prefix(source.strip())
    # Commas/slashes inside explanations are not independent accepted meanings.
    closes = {"(": ")", "[": "]", "【": "】", "「": "」", "『": "』"}
    stack, parts, start = [], [], 0
    for index, char in enumerate(source):
        if char in closes:
            stack.append(closes[char])
        elif stack and char == stack[-1]:
            stack.pop()
        elif not stack and char in ",，;；、/\r\n":
            parts.append(source[start:index])
            start = index + 1
    parts.append(source[start:])
    variants = set()
    for part in parts:
        normalized = normalize_chinese_answer(part)
        if normalized:
            variants.add(normalized)
        if reference:
            # A catalog's explicit example is optional; semantic qualifiers
            # such as (不) remain. Do not strip students' arbitrary additions.
            main = re.sub(r"\(\s*(?:例如|比如|譬如|如|例\s*[:：])[^()]*\)", "", part)
            normalized = normalize_chinese_answer(main)
            if normalized:
                variants.add(normalized)
    return variants


def chinese_meaning_keys(value):
    """Complete listed senses for comparing catalog entries, never substrings."""
    return _chinese_meanings(value, reference=True)


def _chinese_choice_label(value):
    # The choice builder collapses catalog whitespace before freezing labels.
    # Match that display contract without weakening free-text meaning borders.
    return normalize_chinese_answer(" ".join(str(value or "").split()))


def is_chinese_answer_correct(answer, translation, *, options=None, choice=False):
    """Match explicit complete meanings, or one frozen multiple-choice label.

    Free text may supply any listed meaning or a list of listed meanings. Extra
    prose, negation, and unlisted meanings are not inferred from containment.
    Old clients submit choice labels; newer callers may submit the frozen ID.
    Neither is allowed to select a wrong label that merely contains the answer.
    Old snapshots with no choices retain the explicit-meaning text contract.
    """
    if options:
        raw = str(answer or "").strip()
        selected = next(
            (row for row in options if row.get("id") is not None and str(row["id"]) == raw),
            None,
        )
        if selected is None:
            selected = next(
                (row for row in options
                 if _chinese_choice_label(row.get("label")) == _chinese_choice_label(raw)),
                None,
            )
        if selected is None:
            return False
        normalized = _chinese_choice_label(selected.get("label"))
        return bool(normalized) and normalized == _chinese_choice_label(translation)
    if choice:
        # Older listening snapshots have no frozen options. Their presenters
        # synthesize labels using the same whitespace folding as the builder.
        # Accept only that whole-label alias, never a contained substring.
        normalized = _chinese_choice_label(answer)
        if normalized and normalized == _chinese_choice_label(translation):
            return True
    supplied = _chinese_meanings(answer)
    expected = _chinese_meanings(translation, reference=True)
    return bool(supplied) and supplied.issubset(expected)


def serialize_answer_variants(value):
    variants = parse_answer_variants(value)
    return json.dumps(variants, ensure_ascii=True) if variants else None
