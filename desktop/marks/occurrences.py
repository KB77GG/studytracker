"""One result per saved word index, never one result per sentence or spelling."""

import json
import unicodedata
from dataclasses import dataclass
from itertools import batched

from paragraph.source import ParagraphSource
from reader.progress import Conflict, Invalid
from reader.source import require
from shelf.collection import Mark, Page, paginate
from shelf.positions import ShelfProgress

MARKED = """SELECT p.sentence, r.revision, p.marks FROM reading r JOIN page p ON r.id=p.reading_id
            WHERE r.account=? AND r.client=? AND r.language=? AND r.scope=?
              AND r.passage=? AND r.version=? AND r.revision>0 AND p.marks!='[]'"""


def spelling(token):
    # Only remove surrounding punctuation. Preserve inner apostrophes and hyphens.
    token = unicodedata.normalize("NFKC", token).casefold().replace("’", "'")
    start, end = 0, len(token)
    while start < end and unicodedata.category(token[start]).startswith("P"):
        start += 1
    while start < end and unicodedata.category(token[end - 1]).startswith("P"):
        end -= 1
    return token[start:end] or token


def search_key(query):
    if not isinstance(query, str) or len(query) > 120 or not query.strip().isprintable():
        raise Invalid
    return spelling(query.strip())


class MarkedSource(ParagraphSource):
    """Keep counts only from an already verified read of this immutable edition."""

    def __init__(self, *args):
        super().__init__(*args)
        self.sizes = {}

    def read(self, grant, now, current_version):
        view = super().read(grant, now, current_version)
        self.sizes[grant.passage, grant.version] = {
            row["id"]: len(row["sentence"].split()) for row in view["sentences"]
        }
        return view


def indices(values, size):
    if (
        not isinstance(values, list)
        or not all(type(i) is int and 0 <= i < size for i in values)
        or values != sorted(set(values))
    ):
        raise Conflict
    return values


def decode(raw, size):
    try:
        return indices(json.loads(raw), size)
    except (TypeError, ValueError, RecursionError) as exc:
        raise Conflict from exc


@dataclass(frozen=True)
class Occurrence(Mark):
    word: int
    size: int

    def present(self, page):
        return self.word in indices(page["marks"], self.size)


class WordPage(Page):
    """Distinguish these page tickets from sentence collections, even when empty."""


def marked_sentences(db, grant, positions):
    # SQLite reads the JSON once per batch. Select only ID/text pairs of marked
    # sentences. Fewer than 100 arguments also fits older SQLite builds.
    if grant.task is None:
        root = "$"
        sql = """SELECT json_extract(payload_json, {}) FROM reading_passage_analysis
                 WHERE passage_id=? AND status='ready'"""
        args = (grant.passage,)
    else:
        root = "$.payload"
        sql = """SELECT json_extract(question_ids, {}) FROM task
                 WHERE id=? AND owner=? AND cancelled_at IS NULL
                 AND json_extract(question_ids,'$.snapshot_hash')=?"""
        args = (grant.task, grant.account, grant.version)
    for batch in batched(positions, 48, strict=False):
        paths = [
            f"{root}.sentences[{position - 1}].{field}"
            for position, sid in batch
            for field in ("id", "sentence")
        ]
        query = sql.format(",".join("?" for _ in paths))
        row = db.execute(query, (*paths, *args)).fetchone()
        require(row is not None)
        fields = json.loads(row[0])
        for (position, sid), (actual, sentence) in zip(
            batch, batched(fields, 2, strict=True), strict=True
        ):
            require(actual == sid and isinstance(sentence, str))
            yield position, sid, sentence.split()


def marked_words(db, listing, *, with_text):
    for grant, meta in listing.entries:
        records = {}
        counts = listing.image.sizes[grant.passage, grant.version]
        for sid, revision, raw in db.execute(MARKED, grant.key):
            require(sid in counts and type(revision) is int)
            words = decode(raw, counts[sid])
            if words:
                records[sid] = revision, words
        if not records:
            continue
        positions = ((i, sid) for i, sid in enumerate(meta.ids, 1) if sid in records)
        rows = (
            marked_sentences(listing.image.db, grant, positions)
            if with_text
            else ((i, sid, None) for i, sid in positions)
        )
        for position, sid, tokens in rows:
            revision, words = records[sid]
            require(tokens is None or len(tokens) == counts[sid])
            for word in words:
                value = spelling(tokens[word]) if tokens is not None else None
                yield Occurrence(grant, sid, position, revision, word, counts[sid]), value


def ordered(db, listing, key):
    for item, value in marked_words(db, listing, with_text=bool(key)):
        if not key or key == value:
            yield item


class MarkedProgress(ShelfProgress):
    @staticmethod
    def _load(db, key, rows):
        try:
            rid, revision, state = ShelfProgress._load(db, key, rows)
        except (TypeError, ValueError, RecursionError) as exc:
            raise Conflict from exc
        pages = state["pages"]
        require(type(revision) is int and state["current"] in pages and len(pages) == len(rows))
        for row in rows:
            indices(pages[row["id"]]["marks"], len(row["sentence"].split()))
        return rid, revision, state

    def word_page(self, listing, number, key):
        with self.connection(timeout=1) as db, db:
            db.execute("BEGIN")
            matches = ordered(db, listing, key)
            page = paginate(matches, number)
            return WordPage(page.number, page.pages, page.marks)

    def confirm(self, marks):
        if not marks or not isinstance(marks[0], Occurrence):
            return super().confirm(marks)
        with self.connection(timeout=1) as db, db:
            db.execute("BEGIN")
            for item in marks:
                row = db.execute(
                    MARKED + " AND p.sentence=? AND r.revision=?",
                    (*item.grant.key, item.sid, item.revision),
                ).fetchone()
                if not row or item.word not in decode(row[2], item.size):
                    raise Conflict
