"""Synthetic shelf host. All source updates replace an immutable in-memory image."""

import json
import tempfile
import time
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from reader.lab import HERE as READER
from reader.lab import Host, _encoded, analysis_row, edition, readonly, seed_many, snapshot
from reader.library import CLIENTS, Grant
from reader.source import Source

from .catalog import Listing, Review, Shelf, Volume
from .positions import ShelfProgress
from .service import create_app

HERE = Path(__file__).resolve().parent
COAST = dict(zh="潮汐来信", en="Letters from the Coast")
HILLS = dict(zh="山间夜记", en="Nights in the Hills")
DIRECTORY = {
    "ielts99_test1_p1": Volume("coast", COAST, 1, 1, 1, "岛上图书馆"),
    "ielts99_test1_p2": Volume("coast", COAST, 1, 1, 2, "雾中钟声"),
    "ielts99_test2_p1": Volume("coast", COAST, 2, 1, 1, "末班渡船"),
    "ielts98_test1_p1": Volume("hills", HILLS, 1, 2, 1, "星夜地图"),
    "ielts98_test1_p2": Volume("hills", HILLS, 1, 2, 2, "玻璃花园"),
    "ielts98_test2_p1": Volume("hills", HILLS, 2, 2, 1, "雪中来信"),
}
PASSAGES = tuple(DIRECTORY)
ISLAND = PASSAGES[0]


def assignments(row, until):
    return [
        dict(
            id=number,
            owner=owner,
            status="pending",
            cancelled_at=None,
            grading_mode="reading_study",
            question_ids=_encoded(snapshot(row)),
            expires=until,
        )
        for number, owner in ((101, "a"), (102, "a"), (201, "b"))
    ]


class Lab(Host):
    island = ISLAND
    progress_type = ShelfProgress
    app_factory = staticmethod(create_app)

    def __init__(self):
        super().__init__()
        self.path = Path(self.enter_context(tempfile.TemporaryDirectory())) / "desk.sqlite"
        self.until = int(time.time()) + 3600
        self.library = self._shelf(self.progress_type(self.path))
        self.rows = self._rows()
        self._start()

    def _shelf(self, progress):
        return Shelf(progress, DIRECTORY)

    def _edition(self, name):
        return edition(name)

    def _rows(self):
        rows = {ISLAND: self._edition("original")}
        for item in json.loads((HERE / "stories.json").read_text()):
            rows[item["passage_id"]] = analysis_row(item)
        assert tuple(rows) == PASSAGES
        return rows

    def _start(self):
        self.library.current = {k: snapshot(v)["snapshot_hash"] for k, v in self.rows.items()}
        self.tasks = assignments(self.rows[self.island], self.until)
        self.images = []
        self.refresh()
        for account, number in (("a", 101), ("b", 201)):
            self.library.availability[account] = "study"
            for lang, client in CLIENTS.items():
                for passage, version in self.library.current.items():
                    for scope, task in (("free", None), ("task", number)):
                        if scope == "task" and passage != self.island:
                            continue
                        self.library.grants[account, lang, scope, passage] = Grant(
                            account, client, lang, scope, passage, version, self.until, task
                        )
        self.apps = {}
        for lang in CLIENTS:
            self.allow(lang, True)
            self.login(lang, "a")
            self.apps[lang] = self.app_factory(self.library, lang, testing=True)

    def refresh(self):
        with self.library.lock:
            image = seed_many(self.rows.values(), self.tasks)
            db = self.enter_context(closing(readonly(image, excerpts=True)))
            self.images.append((db, db.serialize()))
            self.library.source = self._source(db)

    def _source(self, db):
        notes = [json.loads((path / "notes.json").read_text()) for path in (READER, HERE)]
        return Source(db, {item["snapshot_hash"]: item for item in notes})

    def _invalidate(self, passage, account=None, scope=None, channel=None):
        for lang, (_, active) in list(self.library.tickets.items()):
            if isinstance(active, Review):
                active = active.listing
            owner = active.login.account if isinstance(active, Listing) else active.account
            if channel and lang != channel or account and owner != account:
                continue
            if scope and active.scope != scope:
                continue
            if account is None and (owner, lang, active.scope, passage) not in self.library.grants:
                continue
            # A reader may carry a search from a different passage in this
            # scope. Revoking that passage must discard the return path too.
            self.library.tickets.pop(lang)

    def grant(self, account, lang, scope, passage, **fields):
        with self.library.lock:
            key = (account, lang, scope, passage)
            self.library.grants[key] = replace(self.library.grants[key], **fields)
            self._invalidate(passage, account, scope, lang)

    def permit(self, account, lang, scope, passage, active):
        self.grant(account, lang, scope, passage, active=active)

    def withdraw(self, passage, withdrawn):
        with self.library.lock:
            self.rows[passage]["status"] = "paused" if withdrawn else "ready"
            self.refresh()
            self._invalidate(passage)

    def publish(self, name):
        with self.library.lock:
            row = self._edition(name)
            row["status"] = self.rows[self.island]["status"]
            self.rows[self.island] = row
            self.refresh()
            version = snapshot(row)["snapshot_hash"]
            self.library.current[self.island] = version
            for key in self.library.grants:
                if key[2:] == ("free", self.island):
                    self.grant(*key, version=version)
