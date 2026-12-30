"""Use the existing study host, lock, sample identities and temporary partitions."""

import secrets

from deskentry.lab import Lab as Entry
from reader.progress import Conflict

from .papers import Papers
from .service import create_app


class Lab(Entry):
    def _start(self):
        self.papers = Papers()
        self.visits = {}
        super()._start()

    def app_factory(self, library, lang, *, testing):
        return create_app(self, lang, testing=testing)

    def enter(self, lang, sample, challenge):
        result = super().enter(lang, sample, challenge)
        self.visits[lang] = secrets.token_urlsafe(12)
        return result

    def binding(self, lang, event=None):
        # resume.authorize holds the lock and checks the exact session first.
        account = self.sessions[lang][1].account
        base = dict(
            owner=f"demo-{account}-{lang}",
            revision=f"{self.visits[lang]}.{self.papers.generations[account]}",
        )
        if event is not None and any(event.get(k) != v for k, v in base.items()):
            raise Conflict
        return account, base
