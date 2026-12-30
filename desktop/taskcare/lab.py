"""Opt-in host. Fault controls are for the trusted test parent only."""

import sqlite3
from unittest.mock import patch

from reader.source import require
from taskdesk.lab import ISLAND
from taskresume.lab import Lab as ResumeLab
from taskresume.order import History

from .library import Shelf
from .service import create_app


class Probe(History):
    """Exercise genuine read-error handling without disturbing other hosts."""

    def connection(self, progress):
        if getattr(progress, "blocked", False):
            raise sqlite3.OperationalError("Synthetic order check failure")
        return super().connection(progress)


class Lab(ResumeLab):
    shelf_type = Shelf

    def __init__(self, key):
        self.repairs = {}
        super().__init__(key)
        self.library.history.default_factory = Probe
        for slot in self.stores.values():
            slot.order_issue = None

    def app_factory(self, library, lang, *, testing):
        return create_app(self, lang, testing=testing)

    def fault(self, lang, kind):
        """Inject one reversible, sample-A-only fault. Never exposed via Flask."""
        with self.library.lock:
            if kind == "restore":
                self.repairs.pop(lang)()
                return
            require(lang not in self.repairs)
            slot = self.stores["a", lang]
            if kind in ("busy", "read"):
                if kind == "read":
                    replacement = patch.object(slot, "bind", side_effect=sqlite3.OperationalError)
                else:
                    replacement = patch.object(slot, "blocked", True, create=True)
                replacement.start()
                self.repairs[lang] = replacement.stop
                self.callback(replacement.stop)
                return
            require(kind in ("free", "task", "order"))
            slot.bind()
            with slot.connection() as db, db:
                if kind == "order":
                    sql = "UPDATE sqlite_sequence SET seq=? WHERE name='recent'"
                    (before,) = db.execute(
                        "SELECT seq FROM sqlite_sequence WHERE name='recent'"
                    ).fetchone()
                    damaged = before + 1
                else:
                    scope = "task:102" if kind == "task" else "free"
                    rid, before = db.execute(
                        """SELECT reading_id,digest FROM integrity JOIN reading ON id=reading_id
                           WHERE scope=? AND passage=?""",
                        (scope, ISLAND),
                    ).fetchone()
                    sql = "UPDATE integrity SET digest=? WHERE reading_id=?"
                    damaged = "changed"
                where = () if kind == "order" else (rid,)
                require(db.execute(sql, (damaged, *where)).rowcount == 1)

            def restore():
                with slot.connection() as db, db:
                    require(db.execute(sql, (before, *where)).rowcount == 1)

            self.repairs[lang] = restore
