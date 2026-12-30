"""Approved reading order. Issue a single-use selection ticket for a filtered list."""

import secrets
from dataclasses import dataclass, replace

from reader.library import Grant, Library, Login
from reader.progress import Conflict, Invalid
from reader.source import Source, Unavailable, require

from .collection import Mark, Page, excerpt


@dataclass(frozen=True)
class Volume:
    book: str
    titles: dict
    test: int
    number: int = 1
    part: int = 1
    alias: str = ""

    def index(self):
        return dict(number=self.number, part=self.part, alias=self.alias, **self.titles)


@dataclass(frozen=True)
class Metadata:
    title: str
    ids: tuple[str, ...]
    current: str


@dataclass(frozen=True)
class Listing:
    login: Login
    scope: str
    entries: tuple[tuple[Grant, Metadata], ...]
    image: Source
    saved: Page | None = None

    @property
    def grants(self):
        return tuple(grant for grant, _ in self.entries)


@dataclass(frozen=True)
class Review:
    grant: Grant
    listing: Listing
    pending: Mark | None
    from_saved: bool = True


def describe(volume, lang, grant, view, positions):
    return {
        "book": volume.book,
        "bookTitle": volume.titles[lang],
        "test": volume.test,
        "passage": grant.passage,
        "title": view.title,
        "position": positions.get(grant.passage, 0),
        "total": len(view.ids),
    }


class Shelf(Library):
    def __init__(self, progress, directory):
        super().__init__(progress)
        self.directory = directory
        self.current = {}

        self._source_image = None
        self._metadata = {}

    def _summary_key(self, grant, current, now):
        if grant.scope == "free":
            require(grant.version == current)
            return grant.language, grant.passage, current
        return None

    def _read(self, login, scope, passage, now, *, summary=False):
        lang = login.language
        grant = self.grants.get((login.account, lang, scope, passage))
        self._validate(grant, login, lang, scope, now)
        require(passage in self.directory and grant.passage == passage)
        require(self.source is not None and passage in self.current)
        current = self.current[passage]
        # Only an immutable source image can share validated title/ID order.
        # Never reuse a projection, a grant or learner state.
        if not summary:
            return grant, self.source.read(grant, now, current)
        key = self._summary_key(grant, current, now)
        if key is not None and key in self._metadata:
            require(self._metadata[key] is not None)
            return grant, self._metadata[key]
        try:
            view = self.source.read(grant, now, current)
        except Unavailable:
            # A paused or malformed immutable edition should not be parsed on
            # every heartbeat. Live access checks always precede this cache.
            if key is not None:
                self._metadata[key] = None
            raise
        meta = Metadata(view["title"], tuple(row["id"] for row in view["sentences"]), current)
        if key is not None:
            self._metadata[key] = meta
        return grant, meta

    def _list(self, lang, scope):
        now = self.now()
        login = self._login(lang, scope, now)
        if self.source is not self._source_image:
            self._metadata.clear()
            self._source_image = self.source
        entries = []
        for passage in self.directory:
            try:
                entries.append(self._read(login, scope, passage, now, summary=True))
            except Unavailable:
                # A missing grant, expired assignment or damaged edition hides only this work.
                continue
        return Listing(login, scope, tuple(entries), self.source), entries

    def catalog(self, lang, scope):
        with self.lock:
            listing, entries = self._list(lang, scope)
            positions, resume = self.progress.positions(entries)
            if listing != self._list(lang, scope)[0]:
                raise Conflict
            items = [
                describe(self.directory[g.passage], lang, g, view, positions) for g, view in entries
            ]
            ticket = secrets.token_urlsafe(24)
            self.tickets[lang] = ticket, listing
            return dict(lang=lang, scope=scope, ticket=ticket, items=items, resume=resume)

    def _active(self, lang, ticket):
        if not isinstance(ticket, str) or not ticket:
            raise Invalid
        active = self.tickets.get(lang)
        if not active or ticket != active[0]:
            raise Conflict
        return active[1]

    def _selection(self, lang, event):
        scope, passage = event["scope"], event["passage"]
        listing = self._active(lang, event["ticket"])
        require(isinstance(listing, Listing) and not listing.saved and listing.scope == scope)
        now = self.now()
        login = self._login(lang, scope, now)
        require(listing.login == login and any(g.passage == passage for g in listing.grants))
        grant, view = self._read(login, scope, passage, now)
        require(grant in listing.grants)
        return grant, view

    def study(self, lang, event):
        if set(event) != {"scope", "ticket", "passage"} or not isinstance(event["passage"], str):
            raise Invalid
        with self.lock:
            grant, view = self._selection(lang, event)
            progress = self.progress.read(grant.key, view["sentences"])
            self._selection(lang, event)
            origin = self._active(lang, event["ticket"])
            return self._issue(grant, view, progress, Review(grant, origin, None, from_saved=False))

    def _issue(self, grant, view, progress, review):
        ticket = secrets.token_urlsafe(24)
        self.tickets[grant.language] = ticket, review
        return dict(
            **view,
            **progress,
            lang=grant.language,
            scope=grant.scope,
            ticket=ticket,
            passage=grant.passage,
            version=grant.version,
        )

    def back(self, lang, event):
        # Restoring a search must be an authenticated transition, not a fresh
        # catalog GET that could already belong to another account.
        if set(event) != {"scope", "ticket"}:
            raise Invalid
        with self.lock:
            self.update(lang, event, check=True)
            active = self._active(lang, event["ticket"])
            if isinstance(active, Review):
                self._saved_access(active.listing, lang, event["scope"])
            return self.catalog(lang, event["scope"])

    def _saved_access(self, listing, lang, scope):
        # A ticket may reuse its own title/ID order on the *same* immutable
        # image. Grants and the live task deadline are never cached decisions.
        now = self.now()
        login = self._login(lang, scope, now)
        require(listing.login == login and listing.scope == scope)
        if self.source is not listing.image:
            fresh, _ = self._list(lang, scope)
            require(fresh.grants == listing.grants)
            return fresh
        for grant, meta in listing.entries:
            pid = grant.passage
            self._validate(grant, login, lang, scope, now)
            require(self.grants.get((login.account, lang, scope, pid)) == grant)
            require(pid in self.directory and self.current.get(pid) == meta.current)
            if grant.task is not None:
                self._live_task(grant, now)
        return listing

    def _live_task(self, grant, now):
        live = self.source.db.execute(
            """SELECT expires FROM task WHERE id=? AND owner=?
               AND status IN ('pending','progress') AND cancelled_at IS NULL""",
            (grant.task, grant.account),
        ).fetchone()
        require(live is not None and type(live[0]) is int and live[0] > now)

    def saved(self, lang, event):
        if set(event) != {"scope", "ticket", "page"}:
            raise Invalid
        if type(event["page"]) is not int or not 1 <= event["page"] <= 2**31 - 1:
            raise Invalid
        scope = event["scope"]
        with self.lock:
            active = self._active(lang, event["ticket"])
            require(isinstance(active, (Listing, Review)))
            if isinstance(active, Review):
                require(active.from_saved)
            origin = active.listing if isinstance(active, Review) else active
            listing = self._saved_access(origin, lang, scope)
            page = self.progress.saved_page(listing.entries, event["page"])
            titles = {g: meta.title for g, meta in listing.entries}
            items = [
                excerpt(self.source.db, m, self.directory[m.grant.passage], titles[m.grant])
                for m in page.marks
            ]
            self.progress.confirm(page.marks)
            self._saved_access(listing, lang, scope)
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

    def review(self, lang, event):
        if set(event) != {"scope", "ticket", "passage", "id"}:
            raise Invalid
        if not all(isinstance(value, str) for value in event.values()):
            raise Invalid
        scope, pid, sid = event["scope"], event["passage"], event["id"]
        with self.lock:
            active = self._active(lang, event["ticket"])
            require(isinstance(active, Listing) and active.saved and active.scope == scope)
            mark = next(
                (m for m in active.saved.marks if (m.grant.passage, m.sid) == (pid, sid)), None
            )
            require(mark is not None)
            self.progress.confirm([mark])
            grant, view = self._resolve_mark(active, mark, lang)
            progress = self.progress.read(grant.key, view["sentences"])
            state = progress["state"]
            require(progress["revision"] == mark.revision and state["pages"][sid]["saved"])
            state["current"] = sid
            self._resolve_mark(active, mark, lang)
            review = Review(grant, replace(active, saved=None), mark)
            return self._issue(grant, view, progress, review)

    def _resolve_mark(self, active, mark, lang):
        now = self.now()
        login = self._login(lang, active.scope, now)
        require(login == active.login)
        grant, view = self._read(login, active.scope, mark.grant.passage, now)
        require(grant == mark.grant and view["sentences"][mark.position - 1]["id"] == mark.sid)
        return grant, view

    def _resolve(self, lang, scope, ticket):
        # Also called by Library.update inside the edit transaction before commit.
        active = self._active(lang, ticket)
        if isinstance(active, Review):
            active = active.grant
        require(isinstance(active, Grant) and active.scope == scope)
        now = self.now()
        login = self._login(lang, scope, now)
        grant, view = self._read(login, scope, active.passage, now)
        require(grant == active)
        return grant, view

    def _check_listing(self, active, lang, event):
        index = active.saved is None and event.get("index") is True
        keys = {"scope", "ticket", "index"} if index else {"scope", "ticket"}
        if set(event) != keys:
            raise Invalid
        if active.saved:
            self.progress.confirm(active.saved.marks)
            fresh = self._saved_access(active, lang, event["scope"])
            if fresh is not active:
                self.tickets[lang] = event["ticket"], replace(fresh, saved=active.saved)
            return {"ok": True}
        fresh, _ = self._list(lang, event["scope"])
        if (fresh.login, fresh.scope, fresh.grants) != (active.login, active.scope, active.grants):
            raise Conflict
        if index:
            return {
                "ok": True,
                "index": {g.passage: self.directory[g.passage].index() for g in fresh.grants},
            }
        return {"ok": True}

    def _first_edit(self, active, lang, event):
        def resolve():
            return self._resolve(lang, event.get("scope"), event["ticket"])

        mark = active.pending
        grant, view = resolve()
        result = self.progress.change(grant.key, view["sentences"], event, resolve, focus=mark)
        self.tickets[lang] = event["ticket"], replace(active, pending=None)
        return result

    def update(self, lang, event, check=False):
        with self.lock:
            active = self._active(lang, event.get("ticket"))
            if isinstance(active, Listing):
                if not check:
                    raise Invalid
                return self._check_listing(active, lang, event)
            if isinstance(active, Review) and active.pending:
                if not check:
                    return self._first_edit(active, lang, event)
                self.progress.confirm([active.pending])
            return super().update(lang, event, check)
