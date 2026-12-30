"""Pipe for the offline paragraph lab. Host commands never reach page routes."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shelf.bridge import handle

from paragraph.lab import Lab


def run(host):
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


if __name__ == "__main__":
    run(Lab)
