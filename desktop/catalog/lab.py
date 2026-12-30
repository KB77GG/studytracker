"""Opt-in test host. No import of site routing, live catalogues or student data."""

import json
from copy import deepcopy

from reader.lab import HERE as READER
from reader.lab import analysis_row, snapshot
from reader.source import require
from shelf.lab import HERE as SHELF
from shelf.lab import Lab as ShelfLab

from .coordinates import NumberedSource
from .library import NumberedShelf
from .samples import BELL, DIRECTORY, HEADERS, ISLAND, NOTICES, PENDING, originals

PASSAGES = tuple(DIRECTORY)


class Lab(ShelfLab):
    island = ISLAND
    headers = HEADERS
    directory = DIRECTORY
    shelf_type = NumberedShelf

    def _shelf(self, progress):
        library = self.shelf_type(progress, self.directory.copy(), NOTICES.copy())
        library.notices.update({("a", lang, PENDING) for lang in ("zh", "en")})
        return library

    def _rows(self):
        drafts = originals()
        rows, self.notes = {}, {}
        for key, header in self.headers.items():
            pid = header["passage_id"]
            payload = drafts[key] | header
            if pid == ISLAND:
                self.original = deepcopy(payload)
            rows[pid] = analysis_row(payload)
            if pid in (ISLAND, BELL):
                # Rebind the two reviewed companions only for this exact ID-only
                # remap. Never stamp them with the hash of a published revision.
                path = READER if pid == ISLAND else SHELF
                notes = json.loads((path / "notes.json").read_text())
                require(
                    notes["snapshot_hash"] == snapshot(analysis_row(drafts[key]))["snapshot_hash"]
                )
                version = snapshot(rows[pid])["snapshot_hash"]
                self.notes[version] = dict(notes, snapshot_hash=version)
        return rows

    def _edition(self, name):
        return analysis_row(deepcopy(self.original), name)

    def _source(self, db):
        # A conflicting row, even a paused one, cannot double as an announcement.
        occupied = {row["passage_id"] for row in self.rows.values()}
        allowed = {pid: slot for pid, slot in NOTICES.items() if pid not in occupied}
        changed = allowed.keys() ^ self.library.announcements.keys()
        for account, lang, pid in self.library.notices:
            if pid in changed:
                self._invalidate(pid, account, "free", lang)
        self.library.announcements = allowed
        return self._open_source(db)

    def _open_source(self, db):
        return NumberedSource(db, self.notes)

    def notice(self, account, lang, pid, active):
        with self.library.lock:
            require(pid in self.library.announcements and type(active) is bool)
            notices = self.library.notices
            key = account, lang, pid
            if active == (key in notices):
                return
            if active:
                notices.add(key)
            else:
                notices.discard(key)
            self._invalidate(pid, account, "free", lang)
