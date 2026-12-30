"""Resume one committed assignment from a single-use, authenticated home visit."""

import secrets
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from reader.library import Grant
from reader.progress import Invalid
from reader.source import Unavailable, require
from shelf.catalog import Listing, Review
from taskdesk.library import Menu
from taskdesk.library import Shelf as DeskShelf

from .order import History, latest


@dataclass(frozen=True)
class Place:
    epoch: object
    grant: Grant
    generation: int
    seq: int
    revision: int
    title: str
    turn: int
    position: int
    total: int


@dataclass
class Shortcut:
    place: Place | None = None
    choice: str | None = None

    def refresh(self, place):
        if place != self.place:
            self.place = place
            self.choice = secrets.token_urlsafe(18) if place else None
        if place:
            return dict(
                choice=self.choice,
                title=place.title,
                round=place.turn,
                repeated=place.turn > 1,
                position=place.position,
                total=place.total,
            )


@dataclass(frozen=True)
class Home(Listing):
    shortcut: Shortcut = field(default_factory=Shortcut, compare=False)


class Direct(Menu):
    """Taskdesk reader with an authenticated return to the free catalogue."""


class Shelf(DeskShelf):
    def __init__(self, *args):
        super().__init__(*args)
        self.generations = Counter()
        self.history = defaultdict(History)

    def forget_history(self, lang):
        history = self.history.pop(lang, None)
        if history:
            history.close()

    def _latest(self, history, login):
        return latest(self.progress, history)

    def _candidate(self, login):
        try:
            history = self.history[login.language]
            record = self._latest(history, login)
            if not record:
                return None
            key, current, revision, seq = record
            roster = self.roster[login.account, login.language]
            matches = [(g, turn) for g, turn in roster if g.key == key]
            require(len(matches) == 1)
            grant, turn = matches[0]
            generation = self.generations[grant]
            view = self._read_task(login, grant)
            ids = [s["id"] for s in view["sentences"]]
            require(current in ids and generation == self.generations[grant])
            self._live_task(grant, self._authorize(login, grant))
            return Place(
                history.epoch,
                grant,
                generation,
                seq,
                revision,
                view["title"],
                turn,
                ids.index(current) + 1,
                len(ids),
            )
        except sqlite3.Error:
            # A transient storage failure must not pin a failed connection.
            self.forget_history(login.language)
            return None
        except (Unavailable, UnicodeError):
            # An unavailable task must not disable unrelated free reading.
            return None

    def _card(self, home, ticket):
        login = home.login
        place = self._candidate(login)
        require(self._login(login.language, "free", self.now()) is login)
        require(self._active(login.language, ticket) is home)
        return home.shortcut.refresh(place)

    def catalog(self, lang, scope):
        with self.lock:
            data = super().catalog(lang, scope)
            if scope == "free":
                ticket = data["ticket"]
                listing = self._active(lang, ticket)
                home = Home(listing.login, scope, listing.entries, listing.image)
                self.tickets[lang] = ticket, home
                data["taskResume"] = self._card(home, ticket)
            return data

    def _check_listing(self, active, lang, event):
        result = super()._check_listing(active, lang, event)
        if isinstance(active, Home) and active.saved is None and "index" not in event:
            result["taskResume"] = self._card(active, event["ticket"])
        return result

    def _confirm(self, home, place, choice):
        current = self._candidate(home.login)
        require(home.shortcut.choice == choice)
        if current != place:
            # A failed click also retires the choice, even if the original
            # memory image is restored before the next idle check.
            home.shortcut.refresh(None)
            raise Unavailable

    def study(self, lang, event):
        if event.get("scope") != "task":
            return super().study(lang, event)
        with self.lock:
            ticket = event.get("ticket")
            active = self._active(lang, ticket)
            if not isinstance(active, Home):
                return super().study(lang, event)
            if set(event) != {"scope", "ticket", "choice"} or type(event["choice"]) is not str:
                raise Invalid
            choice = event["choice"]
            require(active.saved is None and active.shortcut.choice == choice)
            login, place = active.login, active.shortcut.place
            require(place is not None)
            self._confirm(active, place, choice)
            grant = place.grant
            view = self._read_task(login, grant)
            progress = self.progress.read(grant.key, view["sentences"])
            require(progress["revision"] == place.revision)
            require(progress["state"]["current"] == view["sentences"][place.position - 1]["id"])
            self._confirm(active, place, choice)
            require(self._active(lang, ticket) is active)
            origin = Direct(login, (grant,), (choice,), self.source)
            review = Review(grant, origin, None, from_saved=False)
            return self._issue(grant, view, progress, review) | {"choice": choice}

    def _return_grant(self, home, grant):
        require(home.shortcut.place is not None and home.shortcut.place.grant == grant)

    def back(self, lang, event):
        with self.lock:
            active = self._active(lang, event.get("ticket"))
            if not isinstance(active, Review) or not isinstance(active.listing, Direct):
                return super().back(lang, event)
            if set(event) != {"scope", "ticket"} or event["scope"] != "task":
                raise Invalid
            grant = active.grant
            generation = self.generations[grant]
            self.update(lang, event, check=True)
            data = self.catalog(lang, "free")
            # Recheck this assignment after the free shelf's SQLite reads,
            # even when the same version was restored during that interval.
            home = self._active(lang, data["ticket"])
            require(home.login is active.listing.login and generation == self.generations[grant])
            self._return_grant(home, grant)
            return data
