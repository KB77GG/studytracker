"""Only explicit storage evidence may be used for the learner-facing guidance."""

import sqlite3

from reader.progress import Conflict
from reader.source import Unavailable, require
from shelf.catalog import Listing, Review
from taskdesk.library import Menu
from taskresume.library import Home
from taskresume.library import Shelf as ResumeShelf
from taskresume.order import latest


class RecordsChanged(Conflict):
    """A listing or reading visit no longer matches the checked records."""


def session_probe(event):
    return len(event) == 1 and event.get("sessionOnly") is True


class Shelf(ResumeShelf):
    # Partition.bind resets damaged on every request. Like the existing
    # damaged flag, these observations belong to the bound slot, not the host.
    def _latest(self, history, login):
        slot = self.progress
        slot.order_issue = None

        failed = []
        try:
            record = latest(slot, history, on_invalid=failed.append)
        except (sqlite3.Error, UnicodeError):
            slot.order_issue = "busy"
            raise
        if failed:
            # Never reveal that an inaccessible assignment has a local
            # record. Validate only the candidate, never a fallback.
            roster = self.roster[login.account, login.language]
            matches = [g for g, _ in roster if g.key == failed[0]]
            require(len(matches) == 1)
            self._recheck(login, matches[0])
            slot.order_issue = "order"
        return record

    def _recheck(self, login, grant):
        generation = self.generations[grant]
        self._read_task(login, grant)
        self._live_task(grant, self._authorize(login, grant))
        require(generation == self.generations[grant])

    def _return_grant(self, home, grant):
        if home.shortcut.place is None and self.progress.order_issue:
            # A failed shortcut check must not block the original shelf.
            # The exact original grant is still mandatory.
            self._recheck(home.login, grant)
            return
        super()._return_grant(home, grant)

    def _state(self, scope):
        if self.progress.damaged:
            return "local"
        if scope == "free":
            return self.progress.order_issue or "ok"
        return "ok"

    def catalog(self, lang, scope):
        with self.lock:
            result = super().catalog(lang, scope)
            return dict(result, care=self._state(scope))

    def _menu(self, lang, returning=None, previous=None):
        result = super()._menu(lang, returning, previous)
        return dict(result, care=self._state("task"))

    def study(self, lang, event):
        with self.lock:
            active = self._active(lang, event.get("ticket"))
            self.progress.order_issue = None
            try:
                return super().study(lang, event)
            except (Conflict, Unavailable) as error:
                # A record can change between a heartbeat and the click. A
                # hidden/expired grant by itself is never a storage diagnosis.
                if isinstance(active, Home) and self.progress.order_issue == "busy":
                    raise sqlite3.OperationalError from error
                if self.progress.order_issue or isinstance(error, Conflict):
                    self.tickets.pop(lang, None)
                    raise RecordsChanged from error
                raise

    def _revision(self, grant):
        # This query is only for a receipt check, never the idle monitor.
        # Read *before* checking the live grant and integrity, under the same
        # host lock. The original write still requires a transactional CAS.
        with self.progress.connection(timeout=1) as db:
            row = db.execute(
                """SELECT revision FROM reading WHERE account=? AND client=?
                   AND language=? AND scope=? AND passage=? AND version=?""",
                grant.key,
            ).fetchone()
        return row[0] if row else 0

    def update(self, lang, event, check=False):
        with self.lock:
            # A paused screen has no valid ticket. Check only the session
            # behind the normal request guard, never grant reading access.
            if check and session_probe(event):
                self._login(lang, "free", self.now())
                return {"signedIn": True}
            active = self._active(lang, event.get("ticket"))
            listing = isinstance(active, Menu) or (
                isinstance(active, Listing) and active.saved is None
            )
            confirm = check and isinstance(active, Review) and "revision" in event
            if confirm:
                revision = self._revision(active.grant)
            try:
                result = super().update(lang, event, check)
            except (Conflict, Unavailable) as error:
                if self.progress.damaged or (check and listing and isinstance(error, Conflict)):
                    self.tickets.pop(lang, None)
                    raise RecordsChanged from error
                raise
            if confirm:
                result["currentRevision"] = revision
                if revision != event["revision"] + 1:
                    result.pop("receipt", None)
            if check and listing and "index" not in event:
                result["care"] = self._state(active.scope)
            return result
