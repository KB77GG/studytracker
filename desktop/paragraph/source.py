"""An ordered, reviewed map for both the live passage and each pinned assignment."""

import re
from copy import deepcopy

from catalog.coordinates import NumberedSource
from reader.source import require, text


def group_rows(rows):
    """Never sort to repair broken IDs, displaced rows or missing boundaries."""
    require(isinstance(rows, list) and 1 <= len(rows) <= 1000)
    groups = []
    seen = set()
    for index, row in enumerate(rows, 1):
        require(isinstance(row, dict))
        label = text(row.get("paragraph_label"), 2)
        require(re.fullmatch(r"[A-Z]|[1-9][0-9]?", label))
        sid = text(row.get("id"), 64)
        require(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]*", sid) and sid not in seen)
        require(type(row.get("sentence_index")) is int and row["sentence_index"] == index)
        seen.add(sid)
        if not groups or label != groups[-1]["label"]:
            if groups:
                prior = groups[-1]["label"]
                require(label.isdigit() == prior.isdigit())
                require(int(label) > int(prior) if label.isdigit() else label > prior)
            groups.append(dict(label=label, ids=[]))
        groups[-1]["ids"].append(sid)
    return groups


class ParagraphSource(NumberedSource):
    def __init__(self, db, notes, editions):
        super().__init__(db, notes)
        self.editions = editions

    def _checked(self, snapshot):
        super()._checked(snapshot)
        groups = group_rows(snapshot["payload"]["sentences"])
        # The host keeps its reviewed versions outside the replaceable source
        # image. A new hash on a moved boundary alone cannot approve a layout.
        key = snapshot["passage_id"], snapshot["snapshot_hash"]
        require(self.editions.get(key) == groups)
        return snapshot

    def read(self, grant, now, current_version):
        result = super().read(grant, now, current_version)
        groups = self.editions[grant.passage, grant.version]
        if len(groups) > 1:
            result["paragraphs"] = deepcopy(groups)
        return result
