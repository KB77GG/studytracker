"""Trusted host state. No identity, assignment id or edition comes from the DOM."""

import secrets
import threading
import time
from dataclasses import dataclass

from .progress import Conflict, Invalid
from .source import require

CLIENTS = {"zh": "reader-cn", "en": "reader-en"}
SCOPES = ("task", "free")


@dataclass(frozen=True)
class Login:
    account: str
    client: str
    language: str
    expires: int


@dataclass(frozen=True)
class Grant:
    account: str
    client: str
    language: str
    scope: str
    passage: str
    version: str
    expires: int
    task: int | None = None
    active: bool = True

    @property
    def key(self):
        area = f"task:{self.task}" if self.task is not None else "free"
        return self.account, self.client, self.language, area, self.passage, self.version


class Library:
    def __init__(self, progress):
        self.progress = progress
        self.lock = threading.RLock()
        self.now = time.time
        self.sessions = {}
        self.grants = {}
        self.availability = {}
        self.enabled = {}
        self.tickets = {}
        self.source = None
        self.current = None

    def _login(self, lang, scope, now):
        if scope not in SCOPES:
            raise Invalid
        login = self.sessions.get(lang)
        require(login is not None and self.enabled.get(lang) is True)
        require(login.client == CLIENTS[lang] and login.language == lang)
        require(type(login.expires) is int and login.expires > now)
        require(self.availability.get(login.account) == "study")
        return login

    @staticmethod
    def _validate(grant, login, lang, scope, now):
        require(grant is not None and grant.active is True)
        require(grant.account == login.account and grant.scope == scope)
        require(grant.language == lang and grant.client == login.client)
        require(type(grant.expires) is int and grant.expires > now)
        if scope == "task":
            require(type(grant.task) is int and grant.task > 0)
        else:
            require(grant.task is None)

    def _resolve(self, lang, scope, ticket=None):
        now = self.now()
        login = self._login(lang, scope, now)
        grant = self.grants.get((login.account, lang, scope))
        self._validate(grant, login, lang, scope, now)
        if ticket is not None and (
            not isinstance(ticket, str) or self.tickets.get(lang) != (ticket, grant)
        ):
            raise Conflict
        require(self.source is not None)
        return grant, self.source.read(grant, now, self.current)

    def study(self, lang, scope):
        with self.lock:
            grant, book = self._resolve(lang, scope)
            progress = self.progress.read(grant.key, book["sentences"])
            # SQLite reads can wait behind a writer. Recheck before issuing a ticket.
            self._resolve(lang, scope)
            ticket = secrets.token_urlsafe(24)
            # One active reader per host window. Reopen supersedes old edits.
            self.tickets[lang] = (ticket, grant)
            return dict(
                **book, **progress, scope=scope, lang=lang, ticket=ticket, version=grant.version
            )

    def update(self, lang, event, check=False):
        scope = event.get("scope")
        ticket = event.get("ticket")
        if not isinstance(ticket, str) or not ticket:
            raise Invalid
        with self.lock:
            grant, book = self._resolve(lang, scope, ticket)
            if check:
                if set(event) != {"scope", "ticket"}:
                    raise Invalid
                return {"ok": True}
            return self.progress.change(
                grant.key,
                book["sentences"],
                event,
                lambda: self._resolve(lang, scope, ticket),
            )
