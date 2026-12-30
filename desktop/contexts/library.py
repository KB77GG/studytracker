"""Single-use transitions bound to an approved, still-marked occurrence."""

from dataclasses import dataclass, replace

from marks.library import MarkedShelf, WordReview, word_list
from marks.occurrences import Occurrence, search_key, spelling
from reader.progress import Invalid
from reader.source import require

from .search import Search, Window


@dataclass(frozen=True, kw_only=True)
class ContextReview(WordReview):
    entered: Occurrence
    start_page: int
    focus: Occurrence
    window: Window | None


def word_at(sentences, focus):
    row = sentences[focus.position - 1]
    tokens = row["sentence"].split()
    require(row["id"] == focus.sid and len(tokens) == focus.size)
    return spelling(tokens[focus.word])


class ContextShelf(MarkedShelf):
    def _query(self, event):
        original = event.copy()
        exact = original.pop("exact", False)
        if type(exact) is not bool:
            raise Invalid
        return Search(super()._query(original), exact)

    def _word_page(self, listing, number, key, lang):
        active = self.tickets[lang][1]
        returning = isinstance(active, ContextReview) and active.start_page == number
        return self.progress.results(listing, number, key, active.entered if returning else None)

    def marks(self, lang, event):
        page = super().marks(lang, event)
        key = search_key(event["query"])
        for item in page["items"]:
            item["exact"] = key == spelling(item["sentence"].split()[item["word"]])
        return page

    def _window(self, listing, focus, sentences, *, transaction=None):
        key = word_at(sentences, focus)
        window = self.progress.neighbors(listing, focus, key, transaction=transaction)
        # A BEGIN IMMEDIATE edit already checked every mark in this same
        # snapshot. A second connection would see pre-edit revisions instead.
        if transaction is None:
            self.progress.confirm([m for m in (focus, window.previous, window.next) if m])
        return window

    def _issue_word(self, view, progress, review):
        focus, grant = review.pending, review.grant
        active = self.tickets[grant.language][1]
        window = self._window(review.listing, focus, view["sentences"])
        if word_list(active):
            entered, start_page = focus, active.saved.number
        else:
            # Verify adjacency in both directions against the new read before
            # consuming the old ticket. A changed neighbor must not silently skip.
            old = active.window
            require(old.total == window.total)
            if focus == old.next:
                require(window.index == old.index + 1 and window.previous == active.focus)
            else:
                require(focus == old.previous and window.index == old.index - 1)
                require(window.next == active.focus)
            entered, start_page = active.entered, active.start_page
        session = ContextReview(
            grant,
            review.listing,
            focus,
            entered=entered,
            start_page=start_page,
            focus=focus,
            window=window,
        )
        volume = self.directory[grant.passage]
        source = dict(
            book=volume.book,
            bookTitle=volume.titles[grant.language],
            number=volume.number,
            test=volume.test,
            part=volume.part,
            position=focus.position,
        )
        metadata = dict(source=source, context=window.project())
        # Do not rotate the ticket until even the neighbor projection has
        # finished and live access to the same immutable edition still holds.
        require(self._saved_access(review.listing, grant.language, grant.scope) is review.listing)
        return super()._issue_word(view, progress, session) | metadata

    def context(self, lang, event):
        if set(event) != {"scope", "ticket", "direction"}:
            raise Invalid
        step = event["direction"]
        if type(step) is not int or step not in (-1, 1):
            raise Invalid
        with self.lock:
            active = self._active(lang, event["ticket"])
            require(isinstance(active, ContextReview) and active.window is not None)
            listing = self._origin(lang, event)
            neighbor = active.window.next if step == 1 else active.window.previous
            require(neighbor is not None)
            self.progress.confirm([active.focus, neighbor])
            return self._open_word(listing, neighbor, lang)

    def _resolve(self, lang, scope, ticket):
        # This also runs inside the existing change transaction before commit.
        active = self._active(lang, ticket)
        if isinstance(active, ContextReview):
            self._saved_access(active.listing, lang, scope)
        return super()._resolve(lang, scope, ticket)

    def update(self, lang, event, check=False):
        with self.lock:
            active = self._active(lang, event.get("ticket"))
            if not isinstance(active, ContextReview):
                return super().update(lang, event, check)
            listing = self._saved_access(active.listing, lang, event.get("scope"))
            if check:
                if set(event) != {"scope", "ticket"}:
                    raise Invalid
                # The approved image is immutable. Recheck grants and positions,
                # without re-parsing any article on a normal idle heartbeat.
                if active.window:
                    self.progress.confirm([active.focus])
                require(self._saved_access(listing, lang, listing.scope) is listing)
                return {"ok": True}
            return self._edit(lang, event, active, listing)

    def _edit(self, lang, event, active, listing):
        def resolve():
            return self._resolve(lang, listing.scope, event["ticket"])

        grant, view = resolve()
        current = None
        projection = None

        def prepare(db, revision, state):
            nonlocal current, projection
            focus = replace(active.focus, revision=revision)
            window = None
            if focus.present(state["pages"][focus.sid]):
                window = self._window(listing, focus, view["sentences"], transaction=db)
                projection = window.project()
            current = replace(active, listing=listing, pending=None, focus=focus, window=window)

        # Keep both the old ticket and the old progress if validation or
        # COMMIT fails. The first edit still authenticates the temporary cursor.
        result = self.progress.change(
            grant.key, view["sentences"], event, resolve, focus=active.pending, prepare=prepare
        )
        self.tickets[lang] = event["ticket"], current
        return result | dict(context=projection)
