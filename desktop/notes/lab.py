"""A separate, opt-in host. Initial data and assignments are unchanged."""

from dataclasses import replace

from contexts.lab import ISLAND, PASSAGES, PENDING
from contexts.lab import Lab as ContextLab
from contexts.library import ContextReview, ContextShelf
from contexts.search import ContextProgress
from paragraph.source import group_rows
from reader.lab import snapshot
from reader.progress import Invalid
from reader.source import require
from shelf.catalog import Review

from services.reading_study_task_resources import _digest

from .fixtures import GAPS, INHERITED, gaps
from .service import create_app
from .source import NotesSource

__all__ = ["Lab", "ISLAND", "PASSAGES", "PENDING"]


class NotesProgress(ContextProgress):
    def change(self, key, rows, event, recheck, **kwargs):
        action = event.get("action")
        if action in ("translation", "analysis"):
            row = next((item for item in rows if item["id"] == event.get("id")), None)
            fields = (
                ("translation",)
                if action == "translation"
                else ("structure", "points", "expressions")
            )
            if not row or not any(row[field] for field in fields):
                raise Invalid
        return super().change(key, rows, event, recheck, **kwargs)


class NotesShelf(ContextShelf):
    def update(self, lang, event, check=False):
        with self.lock:
            active = self._active(lang, event.get("ticket"))
            if not check or not isinstance(active, Review):
                return super().update(lang, event, check)
            if isinstance(active, ContextReview):
                super().update(lang, event, check=True)
            else:
                if set(event) != {"scope", "ticket"}:
                    raise Invalid
                if active.pending:
                    self.progress.confirm([active.pending])
                # Re-use only an immutable, previously validated image. A new
                # image forces a fresh listing, including task snapshot checks.
                listing = self._saved_access(active.listing, lang, event["scope"])
                require(self._active(lang, event["ticket"]) is active)
                require(active.grant in listing.grants)
                if listing is not active.listing:
                    self.tickets[lang] = event["ticket"], replace(active, listing=listing)
            grant = active.grant
            return dict(ok=True, lang=lang, version=grant.version, passage=grant.passage)


class Lab(ContextLab):
    app_factory = staticmethod(create_app)
    progress_type = NotesProgress
    shelf_type = NotesShelf

    def _rows(self):
        rows = super()._rows()
        require(_digest(sorted(self.editions)) == INHERITED)
        extra = snapshot(self._edition("gaps"))
        require(extra["passage_id"] == ISLAND and extra["snapshot_hash"] == GAPS)
        self.editions[ISLAND, GAPS] = group_rows(extra["payload"]["sentences"])
        self.approved = frozenset(self.editions)
        return rows

    def _edition(self, name):
        if name == "gaps":
            return gaps(self.original)
        return super()._edition(name)

    def _open_source(self, db):
        source = NotesSource(db, self.notes, self.editions, self.approved)
        # Changing even an optional companion can invalidate the displayed
        # sentence or a destination on an already open saved/marked page.
        # Retire the affected English ticket under the host's refresh lock,
        # not on a later heartbeat (removal and restoration can be rapid).
        if "en" in self.library.tickets:
            _, active = self.library.tickets["en"]
            listing = active.listing if isinstance(active, Review) else active
            previous = listing.image.companions
            if any(
                previous.get(g.version) != source.companions.get(g.version) for g in listing.grants
            ):
                self.library.tickets.pop("en")
        return source
