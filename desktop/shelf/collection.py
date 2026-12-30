"""A page ticket binds exact saved sentences. Never keep excerpts in learner state."""

from dataclasses import dataclass

from reader.library import Grant
from reader.source import require, text

PAGE_SIZE = 6


@dataclass(frozen=True)
class Mark:
    grant: Grant
    sid: str
    position: int
    revision: int

    def present(self, page):
        return page["saved"]


@dataclass(frozen=True)
class Page:
    number: int
    pages: int
    marks: tuple[Mark, ...]


def paginate(marks, number):
    # Keep only requested and last pages, even if the last item was just removed.
    selected, tail = [], []
    pages = 1
    for offset, mark in enumerate(marks):
        if offset % PAGE_SIZE == 0:
            pages = offset // PAGE_SIZE + 1
            tail = []
        tail.append(mark)
        if pages == number:
            selected = tail
    return Page(min(number, pages), pages, tuple(selected or tail))


def excerpt(db, mark, volume, title):
    # The host has checked the immutable image and the edition's ordered IDs.
    # Only server-derived offsets enter JSON paths, never an ID from the browser.
    grant = mark.grant
    path = f".sentences[{mark.position - 1}]"
    if grant.task is None:
        root = "$" + path
        row = db.execute(
            """SELECT json_extract(payload_json, ?), json_extract(payload_json, ?)
               FROM reading_passage_analysis WHERE passage_id=? AND status='ready'""",
            (root + ".id", root + ".sentence", grant.passage),
        ).fetchone()
    else:
        root = "$.payload" + path
        row = db.execute(
            """SELECT json_extract(question_ids, ?), json_extract(question_ids, ?)
               FROM task WHERE id=? AND owner=? AND cancelled_at IS NULL
                    AND json_extract(question_ids,'$.snapshot_hash')=?""",
            (root + ".id", root + ".sentence", grant.task, grant.account, grant.version),
        ).fetchone()
    require(row is not None and row[0] == mark.sid)
    return dict(
        passage=grant.passage,
        book=volume.book,
        bookTitle=volume.titles[grant.language],
        number=volume.number,
        test=volume.test,
        part=volume.part,
        title=title,
        id=mark.sid,
        position=mark.position,
        sentence=text(row[1]),
    )
