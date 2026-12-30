"""D5.34 synthetic host. Accounts and authorizations exist only in memory."""

import secrets
import time
from contextlib import ExitStack
from dataclasses import replace

from notes.lab import ISLAND, PASSAGES, PENDING
from notes.lab import Lab as NotesLab
from reader.library import CLIENTS, Login
from reader.source import require

from .progress import Progress, Shelf
from .service import create_app
from .storage import Rehearsal, exclusive

__all__ = ["Lab", "Rehearsal", "ISLAND", "PASSAGES", "PENDING"]


class Lab(NotesLab):
    shelf_type = Shelf

    def __init__(self, key=None):
        ExitStack.__init__(self)
        try:
            if key is None:
                key = self.enter_context(Rehearsal()).key
            self.path, self.verify_files = self.enter_context(exclusive(key))
            self.until = int(time.time()) + 3600
            self.library = self._shelf(Progress(self.path))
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

    def stop(self):
        with self.library.lock:
            for lang in CLIENTS:
                self.login(lang, None)
                self.library.enabled[lang] = False

    def login(self, lang, account):
        # Suppress the inherited host's boot login. Even a trusted QA "switch"
        # cannot sign the browser in or recycle a previous session.
        require(lang in CLIENTS and account in ("a", "b", None))
        with self.library.lock:
            self.sessions.pop(lang, None)
            self.challenges.pop(lang, None)
            super().login(lang, None)

    def enter(self, lang, sample, challenge):
        with self.library.lock:
            require(sample in ("a", "b"))
            require(isinstance(challenge, str) and self.challenges.get(lang) == challenge)
            self.challenges.pop(lang)
            require(self.library.enabled[lang] is True and self.until > self.library.now())
            require(self.library.availability.get(sample) == "study")
            self.login(lang, None)
            identity = Login(sample, CLIENTS[lang], lang, self.until)
            token = secrets.token_urlsafe(32)
            self.library.sessions[lang] = identity
            self.sessions[lang] = (token, identity)
            return dict(lang=lang, sample=sample, session=token)

    def allow(self, lang, allowed):
        with self.library.lock:
            super().allow(lang, allowed)
            if allowed is not True:
                self.login(lang, None)

    def exam(self, account, running):
        with self.library.lock:
            super().exam(account, running)
            if running:
                for lang, login in self.library.sessions.items():
                    if login and login.account == account:
                        self.login(lang, None)

    def expire(self, lang):
        with self.library.lock:
            current = self.library.sessions[lang]
            if current:
                self.library.sessions[lang] = replace(current, expires=0)
            self.library.tickets.pop(lang, None)

    def fail(self, lang, enabled):
        with self.library.lock:
            require(lang in CLIENTS and type(enabled) is bool)
            flags = self.library.progress.failures
            (flags.add if enabled else flags.discard)(lang)
