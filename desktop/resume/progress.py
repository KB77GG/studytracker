"""Reuse D33 transactions. Check a record before using it for *any* projection."""

import hashlib
import json
import sqlite3
from dataclasses import replace

from notes.lab import NotesProgress, NotesShelf
from reader.progress import Conflict, Invalid
from reader.source import require


def fingerprint(db, key):
    row = db.execute(
        """SELECT id,current,revision,seq FROM reading LEFT JOIN recent ON reading_id=reading.id
           WHERE account=? AND client=? AND language=? AND scope=? AND passage=? AND version=?""",
        key,
    ).fetchone()
    if not row:
        return None
    pages = db.execute(
        """SELECT sentence,saved,analysis,translation,marks FROM page
           WHERE reading_id=? ORDER BY sentence""",
        (row[0],),
    ).fetchall()
    # For accidental changes, not authentication. Include the partition, cursor,
    # ordering and raw values before any truthiness/JSON conversion.
    payload = json.dumps([key, row, pages], separators=(",", ":")).encode()
    return row[0], hashlib.sha256(payload).hexdigest()


def intact(db, key):
    # A custom factory reports malformed SQLite TEXT as UnicodeDecodeError.
    # Let genuine SQLite errors (e.g. a locked file) propagate to the host.
    previous = db.text_factory
    db.text_factory = lambda value: value.decode("utf-8", "strict")
    try:
        actual = fingerprint(db, key)
    except (UnicodeDecodeError, TypeError):
        return False
    finally:
        db.text_factory = previous
    return (
        actual is None
        or db.execute("SELECT 1 FROM integrity WHERE reading_id=? AND digest=?", actual).fetchone()
        is not None
    )


class WriteRejected(sqlite3.OperationalError):
    """Raised inside the edit transaction before the final grant check or commit."""


class Progress(NotesProgress):
    def __init__(self, path):
        super().__init__(path)
        self.failures = set()
        with self.connection() as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS integrity(
                reading_id INTEGER PRIMARY KEY REFERENCES reading(id), digest TEXT NOT NULL)""")

    @staticmethod
    def _next_id(db):
        # BEGIN IMMEDIATE is already held. A deleted parent must never cause
        # orphan annotations (or the trigger's recent row) to be adopted.
        highest = db.execute("""
            SELECT max(n) FROM (
                SELECT 0 AS n UNION ALL SELECT max(id) FROM reading
                UNION ALL SELECT max(reading_id) FROM page
                UNION ALL SELECT max(reading_id) FROM recent
                UNION ALL SELECT max(reading_id) FROM integrity
            )""").fetchone()[0]
        if type(highest) is not int or highest >= 2**63 - 1:
            raise Conflict
        return highest + 1

    def usable(self, entries):
        with self.connection(timeout=1) as db, db:
            db.execute("BEGIN")
            return [(grant, meta) for grant, meta in entries if intact(db, grant.key)]

    @staticmethod
    def _load(db, key, rows):
        if not intact(db, key):
            raise Conflict
        return NotesProgress._load(db, key, rows)

    def change(self, key, rows, event, recheck, *, focus=None, prepare=None):
        def finish(db, revision, state):
            if prepare:
                prepare(db, revision, state)
            db.execute("INSERT OR REPLACE INTO integrity VALUES(?,?)", fingerprint(db, key))
            if key[2] in self.failures:
                raise WriteRejected("Synthetic write failure")

        return super().change(key, rows, event, recheck, focus=focus, prepare=finish)


class Tickets(dict):
    """Retire the in-memory receipt with its ticket, including host revocation."""

    def __init__(self, receipts):
        super().__init__()
        self.receipts = receipts

    def __setitem__(self, lang, value):
        if lang in self and self[lang][0] != value[0]:
            self.receipts.pop(lang, None)
        super().__setitem__(lang, value)

    def pop(self, lang, *default):
        self.receipts.pop(lang, None)
        return super().pop(lang, *default)


class Shelf(NotesShelf):
    def __init__(self, *args):
        super().__init__(*args)
        self.receipts = {}
        self.tickets = Tickets(self.receipts)

    def _list(self, lang, scope):
        listing, entries = super()._list(lang, scope)
        valid = self.progress.usable(entries)
        return replace(listing, entries=tuple(valid)), valid

    def _saved_access(self, listing, lang, scope):
        current = super()._saved_access(listing, lang, scope)
        require(len(self.progress.usable(current.entries)) == len(current.entries))
        return current

    def _pending(self, login, scope):
        # In this rehearsal an announcement alone cannot put a withdrawn book
        # back on the shelf.
        pending = super()._pending(login, scope)
        if not pending:
            return []
        listing, _ = self._list(login.language, scope)
        visible = {self.directory[g.passage].book for g in listing.grants}
        return [item for item in pending if item["book"] in visible]

    def update(self, lang, event, check=False):
        with self.lock:
            revision = None
            if check and "revision" in event:
                event = event.copy()
                revision = event.pop("revision")
                if type(revision) is not int or revision < 0:
                    raise Invalid
            response = super().update(lang, event, check)
            # Bind the acknowledgement to one still-live reader ticket. No
            # stored token or retry log, and a duplicate CAS still conflicts.
            if not check:
                receipt = {k: event[k] for k in ("id", "action", "revision", "word") if k in event}
                self.receipts[lang] = event["ticket"], dict(receipt, result=response)
            elif revision is not None and lang in self.receipts and "passage" in response:
                ticket, receipt = self.receipts[lang]
                if event["ticket"] == ticket and receipt["revision"] == revision:
                    return dict(response, receipt=receipt)
            return response
