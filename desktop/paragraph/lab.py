"""One synthetic long story in the existing numbered library and assigned slot."""

import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from catalog.lab import DIRECTORY, ISLAND, PASSAGES, PENDING
from catalog.lab import Lab as NumberedLab
from reader.lab import analysis_row, snapshot
from reader.source import require, unique_fields

from .source import ParagraphSource, group_rows

__all__ = ["Lab", "PASSAGES", "ISLAND", "PENDING"]
HERE = Path(__file__).resolve().parent


class Lab(NumberedLab):
    directory = DIRECTORY | {ISLAND: replace(DIRECTORY[ISLAND], alias="灯塔码头的钟")}

    def _rows(self):
        rows = super()._rows()
        self.notes.pop(snapshot(rows[ISLAND])["snapshot_hash"])
        raw = (HERE / "clock.json").read_text()
        unique_fields(raw)
        self.original = json.loads(raw)
        rows[ISLAND] = self._edition("original")
        companion = json.loads((HERE / "notes.json").read_text())
        initial = snapshot(rows[ISLAND])
        require(initial["passage_id"] == ISLAND)
        require(initial["snapshot_hash"] == companion["snapshot_hash"])
        require(companion["notes"].keys() <= set(initial["sentence_ids"]))
        self.notes[initial["snapshot_hash"]] = companion
        # Approve the three exact drafts once, never on refresh or task read.
        self.editions = {}
        for row in [*rows.values(), self._edition("translation"), self._edition("points")]:
            edition = snapshot(row)
            key = edition["passage_id"], edition["snapshot_hash"]
            self.editions[key] = group_rows(edition["payload"]["sentences"])
        return rows

    def _edition(self, name):
        item = deepcopy(self.original)
        first = item["sentences"][0]
        if name == "translation":
            first["translation"] = "米娜初到灯塔码头的那天早上，发现一座钟，上面只有一根指针。"
        elif name == "points":
            first["difficult_points"][0] = (
                "On her first morning 把故事的开头限定在她上班的第一天早晨。"
            )
        elif name != "original":
            raise ValueError(name)
        return analysis_row(item)

    def _open_source(self, db):
        return ParagraphSource(db, self.notes, self.editions)
