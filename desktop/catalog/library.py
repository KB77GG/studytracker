"""The host grants disclosure of a pending coordinate independently of reading."""

from reader.source import require
from shelf.catalog import Shelf


class NumberedShelf(Shelf):
    def __init__(self, progress, directory, announcements):
        super().__init__(progress, directory)
        require(not directory.keys() & announcements.keys())
        self.announcements = announcements
        self.notices = set()

    def _check_listing(self, active, lang, event):
        result = super()._check_listing(active, lang, event)
        if "index" in result:
            result["pending"] = self._pending(active.login, active.scope)
        return result

    def _pending(self, login, scope):
        if scope != "free":
            return []
        result = []
        for pid, slot in self.announcements.items():
            if (login.account, login.language, pid) not in self.notices:
                continue
            if pid in self.directory or pid in self.current:
                continue
            volume = slot.volume()
            result.append(
                dict(
                    book=volume.book,
                    bookTitle=volume.titles[login.language],
                    number=slot.number,
                    test=slot.test,
                    part=slot.part,
                )
            )
        return result

    def _summary_key(self, grant, current, now):
        # The source is immutable. Recheck owner, status and deadline on every
        # list, but don't parse a frozen assignment for each idle heartbeat.
        if grant.scope == "task":
            self._live_task(grant, now)
            return grant.key, current
        return super()._summary_key(grant, current, now)
