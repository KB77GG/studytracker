"""A choice identifies one assignment on one authenticated visit, never a passage."""

import secrets
from collections import Counter
from dataclasses import dataclass

from reader.library import Grant, Login
from reader.progress import Conflict, Invalid
from reader.source import Source, Unavailable, require
from retain.lab import Shelf as RetainShelf
from shelf.catalog import Metadata, Review


@dataclass(frozen=True)
class Menu:
    # Deliberately not a shelf Listing. Its passage-indexed collection,
    # marks and retention endpoints must not accept an assignment menu.
    login: Login
    grants: tuple[Grant, ...]
    choices: tuple[str, ...]
    image: Source
    scope = "task"

    @property
    def account(self):
        return self.login.account


class Shelf(RetainShelf):
    def __init__(self, *args):
        super().__init__(*args)
        self.roster = {}

    def _authorize(self, login, grant):
        now = self.now()
        lang, pid = login.language, grant.passage
        require(self._login(lang, "task", now) is login)
        self._validate(grant, login, lang, "task", now)
        permit = self.grants.get((login.account, lang, "task", pid))
        self._validate(permit, login, lang, "task", now)
        require(permit.passage == pid and permit.version == grant.version)
        require(pid in self.directory and pid in self.current and self.source is not None)
        siblings = [g for g, _ in self.roster[login.account, lang] if g.passage == pid]
        # The legacy per-passage permit is a gate, not a task selector.
        require(grant in siblings and permit.task == siblings[0].task)
        return now

    def _read_task(self, login, grant):
        now = self._authorize(login, grant)
        return self.source.read(grant, now, self.current[grant.passage])

    def _entries(self, login):
        entries = []
        for grant, _ in self.roster[login.account, login.language]:
            try:
                view = self._read_task(login, grant)
            except Unavailable:
                continue
            ids = tuple(row["id"] for row in view["sentences"])
            entries.append((grant, Metadata(view["title"], ids, self.current[grant.passage])))
        valid = self.progress.usable(entries)
        # SQLite may have waited. Do not disclose a title after its deadline.
        for grant, _ in valid:
            self._live_task(grant, self._authorize(login, grant))
        require(self._login(login.language, "task", self.now()) is login)
        return valid

    def catalog(self, lang, scope):
        if scope != "task":
            return super().catalog(lang, scope)
        with self.lock:
            return self._menu(lang)

    def _menu(self, lang, returning=None, previous=None):
        login = self._login(lang, "task", self.now())
        rounds = dict(self.roster[login.account, lang])
        entries = self._entries(login)
        # Only count authorized rows. Round two retains its own ordinal
        # even if round one is gone, never infer a sibling from a title.
        copies = Counter(g.passage for g, _ in entries)
        items, selected = [], None
        for grant, meta in entries:
            choice = secrets.token_urlsafe(18)
            if grant == returning:
                selected = choice
            # The old API keys a result by passage. Probe only one complete
            # grant key at a time so two assignments cannot collapse into one.
            positions, _ = self.progress.positions([(grant, meta)])
            items.append(
                dict(
                    choice=choice,
                    title=meta.title,
                    alias=self.directory[grant.passage].alias,
                    round=rounds[grant],
                    repeated=rounds[grant] > 1 or copies[grant.passage] > 1,
                    total=len(meta.ids),
                    position=positions.get(grant.passage, 0),
                )
            )
        if entries != self._entries(login) or (returning and not selected):
            raise Conflict
        require(self._login(lang, "task", self.now()) is login)
        if returning:
            grant, _ = self._resolve(lang, "task", previous)
            require(grant == returning)
        menu = Menu(
            login, tuple(g for g, _ in entries), tuple(i["choice"] for i in items), self.source
        )
        ticket = secrets.token_urlsafe(24)
        self.tickets[lang] = ticket, menu
        return dict(
            lang=lang,
            scope="task",
            ticket=ticket,
            items=items,
            selected=selected,
            retained=self.progress.retained,
            damaged=self.progress.damaged,
            unavailable=len(entries) != len(rounds),
        )

    def study(self, lang, event):
        if event.get("scope") != "task":
            return super().study(lang, event)
        if set(event) != {"scope", "ticket", "choice"} or not isinstance(event["choice"], str):
            raise Invalid
        with self.lock:
            menu = self._active(lang, event["ticket"])
            choice = event["choice"]
            require(isinstance(menu, Menu) and choice in menu.choices)
            grant = menu.grants[menu.choices.index(choice)]
            view = self._read_task(menu.login, grant)
            progress = self.progress.read(grant.key, view["sentences"])
            require(view == self._read_task(menu.login, grant))
            require(self._active(lang, event["ticket"]) is menu)
            origin = Menu(menu.login, (grant,), (choice,), self.source)
            review = Review(grant, origin, None, from_saved=False)
            return self._issue(grant, view, progress, review) | {"choice": choice}

    def _resolve(self, lang, scope, ticket):
        if scope != "task":
            return super()._resolve(lang, scope, ticket)
        # Called again immediately before the inherited edit transaction commits.
        active = self._active(lang, ticket)
        require(isinstance(active, Review) and isinstance(active.listing, Menu))
        require(active.listing.login.language == lang and active.listing.grants == (active.grant,))
        view = self._read_task(active.listing.login, active.grant)
        require(self._active(lang, ticket) is active)
        return active.grant, view

    def _saved_access(self, listing, lang, scope):
        if not isinstance(listing, Menu):
            return super()._saved_access(listing, lang, scope)
        # NotesShelf checks the exact origin before attaching a save receipt.
        require(scope == "task" and listing.login.language == lang)
        (grant,) = listing.grants
        require(self.progress.usable([(grant, None)]))
        self._read_task(listing.login, grant)
        return listing

    def update(self, lang, event, check=False):
        with self.lock:
            active = self._active(lang, event.get("ticket"))
            if isinstance(active, Menu):
                if not check or set(event) != {"scope", "ticket"} or event["scope"] != "task":
                    raise Invalid
                require(self._login(lang, "task", self.now()) is active.login)
                if tuple(g for g, _ in self._entries(active.login)) != active.grants:
                    raise Conflict
                require(self._active(lang, event["ticket"]) is active)
                return {"ok": True}
            result = super().update(lang, event, check)
            if check and isinstance(active, Review) and isinstance(active.listing, Menu):
                result["choice"] = active.listing.choices[0]
            return result

    def back(self, lang, event):
        if event.get("scope") != "task":
            return super().back(lang, event)
        if set(event) != {"scope", "ticket"}:
            raise Invalid
        with self.lock:
            self.update(lang, event, check=True)
            active = self._active(lang, event["ticket"])
            require(isinstance(active, Review) and isinstance(active.listing, Menu))
            return self._menu(lang, active.grant, event["ticket"])
