"""Read-only saved-word projection for the optional installed study desk."""

import re

from sqlalchemy import case, or_

from models import StudentSavedWord

PAGE_SIZE = 20


def saved_word_page(student_id, args):
    """Filter before paging. Only the current account's unarchived words are counted."""
    if any(key not in {"page", "source", "q"} or len(args.getlist(key)) != 1 for key in args):
        return None
    raw_page = args.get("page", "1")
    source = args.get("source", "all")
    query = args.get("q", "")
    if (
        not re.fullmatch(r"[1-9][0-9]{0,8}", raw_page)
        or source not in {"all", "listening", "reading", "other"}
        or len(query) > 80
        or not query.isprintable()
    ):
        return None

    # A single mapping keeps the filter consistent with the label even for old NULLs.
    word = StudentSavedWord
    origin = case(
        (word.source_kind.in_(("listening_test", "listening_jijing")), "listening"),
        (word.source_kind.in_(("reading_test", "reading_jijing")), "reading"),
        else_="other",
    ).label("origin")
    rows = word.query.filter_by(student_id=student_id, archived_at=None).with_entities(
        word.word_display, word.translation, origin
    )
    total = rows.count()
    query = query.strip()
    if source != "all":
        rows = rows.filter(origin == source)
    if query:
        rows = rows.filter(
            or_(
                word.word_display.icontains(query, autoescape=True),
                word.translation.icontains(query, autoescape=True),
            )
        )
    filtered = rows.count() if source != "all" or query else total
    pages = max(1, (filtered + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(int(raw_page), pages)
    batch = (
        rows.order_by(word.updated_at.desc(), word.id.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
        .all()
    )
    return dict(
        words=[dict(word=name, meaning=meaning, source=kind) for name, meaning, kind in batch],
        page=page,
        pages=pages,
        total=total,
        filtered=filtered,
    )
