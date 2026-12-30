"""Short-lived matching coordinates only. Never index or cache the source text."""

from dataclasses import dataclass

from marks.occurrences import MarkedProgress, Occurrence, WordPage, marked_words, ordered
from reader.source import require
from shelf.collection import PAGE_SIZE, paginate


@dataclass(frozen=True)
class Search:
    key: str
    exact: bool


@dataclass(frozen=True)
class Window:
    index: int
    total: int
    previous: Occurrence | None
    next: Occurrence | None

    def project(self):
        def ref(item):
            if item is None:
                return None
            return dict(
                passage=item.grant.passage,
                id=item.sid,
                position=item.position,
                word=item.word,
                version=item.grant.version,
                revision=item.revision,
            )

        return dict(
            index=self.index, total=self.total, previous=ref(self.previous), next=ref(self.next)
        )


def ranked(db, listing, search):
    if not search.key or search.exact:
        yield from ordered(db, listing, search.key)
        return
    # Keep only the coordinates of partial hits until all exact matches have
    # passed. A single batched read supplies both groups in catalog order.
    partial = []
    for item, value in marked_words(db, listing, with_text=True):
        if search.key == value:
            yield item
        elif search.key in value:
            partial.append(item)
    yield from partial


def same_place(a, b):
    return a.grant == b.grant and a.sid == b.sid and a.word == b.word


def restored_page(matches, requested, anchor):
    if anchor is None:
        return paginate(matches, requested)
    # Deleting a *different* hit can move the entry row across a page edge.
    # Keep the requested page, a possible relocated entry page and the tail.
    page = []
    selected = entry = None
    number = 1
    for offset, item in enumerate(matches):
        if offset % PAGE_SIZE == 0:
            number = offset // PAGE_SIZE + 1
            page = []
            if number == requested:
                selected = page
        page.append(item)
        if same_place(anchor, item):
            entry = number, page
    index, rows = entry or (min(requested, number), selected or page)
    return WordPage(index, number, tuple(rows))


class ContextProgress(MarkedProgress):
    def results(self, listing, number, search, anchor):
        with self.connection(timeout=1) as db, db:
            db.execute("BEGIN")
            page = restored_page(ranked(db, listing, search), number, anchor)
            return WordPage(page.number, page.pages, page.marks)

    def neighbors(self, listing, focus, key, *, transaction=None):
        # Recompute against the entire eligible set, independent of the list
        # query and its page. Keep only the two adjacent locations on the ticket.
        if transaction is not None:
            return self._neighbors(transaction, listing, focus, key)
        with self.connection(timeout=1) as db, db:
            db.execute("BEGIN")
            return self._neighbors(db, listing, focus, key)

    @staticmethod
    def _neighbors(db, listing, focus, key):
        index = total = 0
        previous = following = last = None
        for total, item in enumerate(ordered(db, listing, key), 1):
            if item == focus:
                index, previous = total, last
            elif index and total == index + 1:
                following = item
            last = item
        require(index > 0)
        return Window(index, total, previous, following)
