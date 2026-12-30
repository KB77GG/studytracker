"""Offline QA pipe. Only the test runner controls the synthetic host."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reader.bridge import exchange

from shelf.lab import Lab


def handle(lab, packet):
    action = packet.get("control")
    if action in ("permit", "withdraw"):
        getattr(lab, action)(*packet["args"])
        return {"ok": True}
    return exchange(lab, packet)


if __name__ == "__main__":
    with Lab() as lab:
        for line in sys.stdin:
            print(json.dumps(handle(lab, json.loads(line))), flush=True)
        for db, before in lab.images:
            assert db.total_changes == 0 and db.serialize() == before
    assert "app" not in sys.modules and "config" not in sys.modules
