"""Same private pipe as deskentry, plus a parent-only change of assignment."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from taskcare.bridge import exchange

from deskroutes.lab import Lab


def handle(lab, packet):
    if packet.get("control") == "paper":
        with lab.library.lock:
            lab.papers.change(*packet["args"])
        return {"ok": True}
    return exchange(lab, packet)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(2)
    with Lab(sys.argv[1]) as lab:
        for line in sys.stdin:
            print(json.dumps(handle(lab, json.loads(line))), flush=True)
        for db, before in lab.images:
            assert db.total_changes == 0 and db.serialize() == before
    assert "app" not in sys.modules and "config" not in sys.modules
