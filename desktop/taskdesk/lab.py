"""A signed-out retention lab with an explicit, synthetic homework roster."""

from catalog.samples import BELL
from reader.lab import _encoded, snapshot
from reader.library import CLIENTS, Grant
from reader.source import require
from retain.lab import ISLAND, PASSAGES
from retain.lab import Lab as RetainLab
from shelf.catalog import Review

from .library import Menu, Shelf
from .service import create_app

__all__ = ["ISLAND", "PASSAGES", "Lab"]

# Order and round belong to the original assignment. Neither changes when
# another row is withdrawn. The first and last use the identical snapshot.
ROSTERS = {
    "a": (
        (101, ISLAND, 1),
        (103, BELL, 1),
        (104, "ielts12_test7_p3", 1),
        (105, "ielts12_test8_p1", 1),
        (106, "ielts18_test2_p1", 1),
        (107, "ielts18_test1_p2", 1),
        (108, "ielts18_test2_p3", 1),
        (109, "reading_jijing_18_test_2_p3", 1),
        (102, ISLAND, 2),
    ),
    "b": ((201, ISLAND, 1), (202, BELL, 1), (203, "ielts12_test7_p3", 1)),
}


class Lab(RetainLab):
    shelf_type = Shelf

    def _start(self):
        self.pins = {
            (owner, number, pid, snapshot(self.rows[pid])["snapshot_hash"])
            for owner, roster in ROSTERS.items()
            for number, pid, _ in roster
        }
        super()._start()
        tasks = {row["id"]: row for row in self.tasks}
        for owner, roster in ROSTERS.items():
            for number, pid, turn in roster:
                frozen = snapshot(self.rows[pid])
                version = frozen["snapshot_hash"]
                require((owner, number, pid, version) in self.pins)
                if number not in tasks:
                    tasks[number] = dict(
                        id=number,
                        owner=owner,
                        status="pending",
                        cancelled_at=None,
                        grading_mode="reading_study",
                        question_ids=_encoded(frozen),
                        expires=self.until,
                    )
                for lang, client in CLIENTS.items():
                    grant = Grant(owner, client, lang, "task", pid, version, self.until, number)
                    # Keep the existing permit/withdraw controls at passage level.
                    self.library.grants.setdefault((owner, lang, "task", pid), grant)
                    self.library.roster.setdefault((owner, lang), []).append((grant, turn))
        self.originals = tasks
        self.tasks = [dict(task) for task in tasks.values()]
        self.refresh()

    def _open_source(self, db):
        source = super()._open_source(db)
        source.assigned = frozenset(self.pins)
        return source

    def app_factory(self, library, lang, *, testing):
        return create_app(self, lang, testing=testing)

    def assignment(self, number, state):
        """Trusted pipe only. Replace the read-only image, never write back to it."""
        with self.library.lock:
            require(type(number) is int and number in self.originals)
            require(state in ("ready", "wrong", "cancelled", "expired"))
            replacement = dict(self.originals[number])
            if state == "wrong":
                # A well-formed replacement is still not the assigned snapshot.
                other = (
                    self._edition("translation")
                    if number in (101, 102, 201)
                    else self._edition("original")
                )
                replacement.update(question_ids=_encoded(snapshot(other)))
            elif state == "cancelled":
                replacement.update(cancelled_at=1)
            elif state == "expired":
                replacement.update(expires=0)
            self.tasks = [replacement if t["id"] == number else t for t in self.tasks]
            self.refresh()

    def _invalidate(self, passage, account=None, scope=None, channel=None, *, number=None):
        if scope != "task":
            super()._invalidate(passage, account, "free", channel)
        if scope == "free":
            return
        for lang, (_, active) in list(self.library.tickets.items()):
            if channel and lang != channel:
                continue
            menu = active.listing if isinstance(active, Review) else active
            if not isinstance(menu, Menu) or (account and menu.account != account):
                continue
            # A reading visit carries one exact assignment. Other changes
            # affect the next menu, never the validity of its sibling reader.
            if isinstance(active, Review):
                if active.grant.passage != passage or (number and active.grant.task != number):
                    continue
            elif not any(pid == passage for _, pid, _ in ROSTERS[menu.account]):
                continue
            self.library.tickets.pop(lang)

    def refresh(self):
        with self.library.lock:
            previous = getattr(self, "_published", {})
            current = {t["id"]: dict(t) for t in self.tasks}
            super().refresh()
            for owner, roster in ROSTERS.items():
                for number, pid, _ in roster:
                    if previous.get(number) != current.get(number):
                        self._invalidate(pid, owner, "task", number=number)
            self._published = current
