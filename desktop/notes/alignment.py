"""Align against the same whitespace tokens that the reader can mark."""

from marks.occurrences import spelling


def tokens(text):
    return tuple(spelling(word) for word in text.split())


def locate(words, phrases, backwards):
    # For fixed-width phrases the earliest feasible match always leaves
    # at least as much room for later phrases as any other choice. Running
    # from the other end bounds every valid solution, without backtracking.
    cursor = len(words) if backwards else 0
    spans = []
    for phrase in reversed(phrases) if backwards else phrases:
        width = len(phrase)
        if not width or not all(any(c.isalnum() for c in token) for token in phrase):
            return None
        starts = (
            range(cursor - width, -1, -1) if backwards else range(cursor, len(words) - width + 1)
        )
        for start in starts:
            end = start + width
            if words[start:end] == phrase:
                spans.append((start, end))
                cursor = start if backwards else end
                break
        else:
            return None
    return spans[::-1] if backwards else spans


def aligned(words, parts):
    """Keep only an unambiguous ordered sequence. Do not guess from a prefix."""
    phrases = [tokens(part["text"]) for part in parts]
    spans = locate(words, phrases, False)
    if not spans or spans != locate(words, phrases, True):
        return []
    return [
        dict(part, start=start, end=end) for part, (start, end) in zip(parts, spans, strict=True)
    ]


def annotate(row, missing):
    for field in missing:
        row[field] = None if field == "translation" else []
    words = tokens(row["sentence"])
    row["structure"] = aligned(words, row["structure"])
    # Expressions are independent highlights, not an ordered parse. One
    # unrelated or ambiguous expression must not suppress the remaining ones.
    row["expressions"] = [
        match for expression in row["expressions"] for match in aligned(words, [expression])
    ]
