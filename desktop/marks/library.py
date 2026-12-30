"""A single-use page selection bound to an exact word on an approved edition."""

import secrets
from dataclasses import dataclass, replace

from catalog.library import NumberedShelf
from reader.progress import Invalid
from reader.source import require
from shelf.catalog import Listing, Review
from shelf.collection import excerpt

from .occurrences import WordPage, search_key


@dataclass(frozen=True)
class WordReview(Review):
    from_saved: bool = False


def word_list(active):
    return isinstance(active, Listing) and isinstance(active.saved, WordPage)


def target(event):
    strings = {"scope", "ticket", "passage", "id", "version"}
    if set(event) != strings | {"revision", "word"}:
        raise Invalid
    if not all(isinstance(event[k], str) and event[k] for k in strings):
        raise Invalid
    if any(type(event[k]) is not int or event[k] < 0 for k in ("revision", "word")):
        raise Invalid
    return tuple(event[k] for k in ("passage", "id", "word", "version", "revision"))


def identity(item):
    return item.grant.passage, item.sid, item.word, item.grant.version, item.revision


class MarkedShelf(NumberedShelf):
    # Both page types reuse Listing, heartbeat, return and auth checks. Never let
    # a word ticket select or page through the sentence collection (or vice versa).
    def saved(self, lang, event):
        with self.lock:
            require(not word_list(self._active(lang, event.get("ticket"))))
            return super().saved(lang, event)

    def review(self, lang, event):
        with self.lock:
            require(not word_list(self._active(lang, event.get("ticket"))))
            return super().review(lang, event)

    def _origin(self, lang, event):
        scope, ticket = event["scope"], event["ticket"]
        active = self._active(lang, ticket)
        if isinstance(active, WordReview):
            self.update(lang, dict(scope=scope, ticket=ticket), check=True)
            listing = active.listing
        else:
            require(isinstance(active, Listing) and (not active.saved or word_list(active)))
            if active.saved:
                self.progress.confirm(active.saved.marks)
            listing = active
        return self._saved_access(listing, lang, scope)

    def _query(self, event):
        if set(event) != {"ticket", "scope", "page", "query"}:
            raise Invalid
        return search_key(event["query"])

    def marks(self, lang, event):
        key = self._query(event)
        number, scope = event["page"], event["scope"]
        if type(number) is not int or not 1 <= number <= 2**31 - 1:
            raise Invalid
        with self.lock:
            listing = self._origin(lang, event)
            titles = {grant: meta.title for grant, meta in listing.entries}

            def extract(item):
                return excerpt(
                    listing.image.db, item, self.directory[item.grant.passage], titles[item.grant]
                )

            page = self._word_page(listing, number, key, lang)
            items = []
            for item in page.marks:
                row = extract(item)
                require(len(row["sentence"].split()) == item.size)
                items.append(
                    dict(**row, word=item.word, revision=item.revision, version=item.grant.version)
                )
            self.progress.confirm(page.marks)
            require(self._saved_access(listing, lang, scope) is listing)
            ticket = secrets.token_urlsafe(24)
            self.tickets[lang] = ticket, replace(listing, saved=page)
            return dict(
                lang=lang,
                scope=scope,
                ticket=ticket,
                page=page.number,
                pages=page.pages,
                items=items,
            )

    def _word_page(self, listing, number, key, lang):
        return self.progress.word_page(listing, number, key)

    def locate(self, lang, event):
        requested = target(event)
        with self.lock:
            active = self._active(lang, event["ticket"])
            require(word_list(active) and active.scope == event["scope"])
            item = next((m for m in active.saved.marks if identity(m) == requested), None)
            require(item is not None)
            listing = self._origin(lang, event)
            return self._open_word(listing, item, lang)

    def _open_word(self, listing, item, lang):
        grant, view = self._resolve_mark(listing, item, lang)
        require(len(view["sentences"][item.position - 1]["sentence"].split()) == item.size)
        progress = self.progress.read(grant.key, view["sentences"])
        state = progress["state"]
        require(progress["revision"] == item.revision and item.present(state["pages"][item.sid]))
        state["current"] = item.sid
        self.progress.confirm([item])
        require(self._saved_access(listing, lang, listing.scope) is listing)
        review = WordReview(grant, replace(listing, saved=None), item)
        return self._issue_word(view, progress, review)

    def _issue_word(self, view, progress, review):
        return self._issue(review.grant, view, progress, review) | {"word": review.pending.word}
