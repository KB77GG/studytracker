"""Canonical print coordinates. Never fill holes or renumber the filtered view."""

import re
from dataclasses import dataclass

from reader.source import Source, require
from shelf.catalog import Volume

SERIES = {
    "reading_test": ("cambridge", "剑雅", "Cambridge IELTS", r"ielts([1-9][0-9]?)_test([1-9])"),
    "reading_jijing": (
        "jijing",
        "阅读机经",
        "Reading Jijing",
        r"reading_jijing_([1-9][0-9]?)_test_([1-9][0-9]{0,2})",
    ),
}


@dataclass(frozen=True)
class Address:
    kind: str
    number: int
    test: int
    part: int

    @property
    def key(self):
        return tuple(SERIES).index(self.kind), self.number, self.test, self.part

    def volume(self, alias=""):
        series, zh, en, _ = SERIES[self.kind]
        names = dict(zh=f"{zh} {self.number}", en=f"{en} {self.number}")
        return Volume(f"{series}-{self.number}", names, self.test, self.number, self.part, alias)


def parse(source_kind, test_id, passage_id):
    require(isinstance(source_kind, str) and source_kind in SERIES)
    require(isinstance(test_id, str) and isinstance(passage_id, str))
    match = re.fullmatch(SERIES[source_kind][-1] + r"_p([123])", passage_id)
    require(match is not None)
    number, test, part = map(int, match.groups())
    stem = passage_id.rsplit("_p", 1)[0]
    if source_kind == "reading_test":
        require(test_id == stem + "_reading")
        require(test in (range(5, 9) if number == 12 else range(1, 5)))
    else:
        require(test_id == stem)
    return Address(source_kind, number, test, part)


def address(record):
    return parse(record["source_kind"], record["test_id"], record["passage_id"])


def directory(records, aliases):
    numbered = {}
    for record in records:
        pid = record["passage_id"]
        slot = address(record)
        require(pid not in numbered)
        numbered[pid] = slot
    return {
        pid: slot.volume(aliases.get(pid, ""))
        for pid, slot in sorted(numbered.items(), key=lambda pair: pair[1].key)
    }


class NumberedSource(Source):
    """Check both live material and assigned snapshots, even if hashes were recomputed."""

    @staticmethod
    def _checked(snapshot):
        require(address(snapshot) == address(snapshot["payload"]))
        return snapshot

    def _current(self, passage):
        return self._checked(super()._current(passage))

    def _assigned(self, grant, now):
        return self._checked(super()._assigned(grant, now))
