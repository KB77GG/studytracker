"""Offline test driver only. Controls are never accepted over HTTP."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reader.lab import analysis_row
from shelf.bridge import handle

from catalog.coordinates import directory
from catalog.lab import Lab
from catalog.samples import originals


class WideLab(Lab):
    # Same originals under two alternate synthetic test IDs for sorting & display.
    headers = Lab.headers | {
        key: dict(
            source_kind="reading_jijing",
            test_id=f"reading_jijing_11_test_{number}",
            passage_id=f"reading_jijing_11_test_{number}_p3",
        )
        for key, number in (("radio", 103), ("roof", 78))
    }
    directory = directory(headers.values(), {})


def extra_headers():
    for number in range(19, 75):
        for test in (78, 103):
            for part in (1, 2, 3):
                if number >= 48 and test == 103 and part == 3:
                    continue
                tid = f"reading_jijing_{number}_test_{test}"
                yield dict(source_kind="reading_jijing", test_id=tid, passage_id=f"{tid}_p{part}")


class LargeLab(Lab):
    # 317 synthetic rows across 59 books. No site filenames or text needed.
    directory = directory([*Lab.headers.values(), *extra_headers()], {})

    def _rows(self):
        rows = super()._rows()
        radio = originals()["radio"]
        for header in extra_headers():
            item = radio | header
            rows[header["passage_id"]] = analysis_row(item)
        assert len(rows) == 317
        return rows


if __name__ == "__main__":
    host = {"--wide": WideLab, "--large": LargeLab, "": Lab}["".join(sys.argv[1:])]
    with host() as lab:
        for line in sys.stdin:
            packet = json.loads(line)
            if packet.get("control") == "notice":
                lab.notice(*packet["args"])
                reply = {"ok": True}
            else:
                reply = handle(lab, packet)
            print(json.dumps(reply), flush=True)
        for db, before in lab.images:
            assert db.total_changes == 0 and db.serialize() == before
    assert "app" not in sys.modules and "config" not in sys.modules
