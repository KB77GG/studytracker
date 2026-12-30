"""One fresh, signed-out rehearsal. Only the device survives its host."""

import time
from contextlib import ExitStack

from reader.library import CLIENTS
from reader.source import require
from resume.lab import ISLAND, PASSAGES, PENDING
from resume.lab import Lab as SessionLab
from resume.progress import Shelf as SessionShelf

from .device import exclusive
from .progress import Partition
from .service import create_app

__all__ = ["Lab", "ISLAND", "PASSAGES", "PENDING"]


class Shelf(SessionShelf):
    def catalog(self, lang, scope):
        with self.lock:
            result = super().catalog(lang, scope)
            return dict(result, retained=self.progress.retained, damaged=self.progress.damaged)


class Lab(SessionLab):
    shelf_type = Shelf

    def __init__(self, key):
        ExitStack.__init__(self)
        try:
            self.paths, self.verify_files = self.enter_context(exclusive(key))
            self.failures = set()
            self.stores = {}
            for slot, path in self.paths.items():
                store = self.stores[slot] = Partition(path, self.failures, self.verify_files)
                self.callback(store.close)
            self.until = int(time.time()) + 3600
            self.library = self._shelf(None)
            self.rows = self._rows()
            self.challenges = {}
            self.sessions = {}
            self._start()
            self.callback(self.stop)
        except BaseException:
            self.close()
            raise

    def app_factory(self, library, lang, *, testing):
        return create_app(self, lang, testing=testing)

    def fail(self, lang, enabled):
        with self.library.lock:
            require(lang in CLIENTS and type(enabled) is bool)
            (self.failures.add if enabled else self.failures.discard)(lang)
