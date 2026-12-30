"""An invitation can expire independently of the free shelf that carries it."""

from taskreview.lab import Lab as ReviewLab

from .library import Shelf
from .service import create_app


class Lab(ReviewLab):
    shelf_type = Shelf

    def login(self, lang, account):
        # The parent calls login(lang, None) on switch, logout and host exit.
        with self.library.lock:
            self.library.forget_history(lang)
            super().login(lang, account)

    def app_factory(self, library, lang, *, testing):
        return create_app(self, lang, testing=testing)

    def _invalidate(self, passage, account=None, scope=None, channel=None, *, number=None):
        super()._invalidate(passage, account, scope, channel, number=number)
        if scope == "free":
            return
        # Also retire a shortcut if withdrawal AND restoration happen between
        # two polls. A sibling task never changes this grant's generation.
        for (owner, lang), roster in self.library.roster.items():
            if (channel and channel != lang) or (account and account != owner):
                continue
            for grant, _ in roster:
                if grant.passage == passage and (number is None or number == grant.task):
                    self.library.generations[grant] += 1

    def _open_source(self, db):
        previous = self.library.source
        source = super()._open_source(db)
        if previous:
            # A task may have no corresponding free grant on this shelf.
            for (_, lang), roster in self.library.roster.items():
                if lang == "en":
                    for grant, _ in roster:
                        version = grant.version
                        if previous.companions.get(version) != source.companions.get(version):
                            self.library.generations[grant] += 1
        return source
