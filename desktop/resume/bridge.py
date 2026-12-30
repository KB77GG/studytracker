"""One trusted QA pipe. The browser adapter only forwards the request fields."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shelf.bridge import handle

from resume.lab import Lab


def exchange(lab, packet):
    action = packet.get("control")
    if action in ("notice", "fail", "expire"):
        getattr(lab, action)(*packet["args"])
        return {"ok": True}
    if "control" in packet:
        return handle(lab, packet)
    method = packet["method"]
    assert method in ("GET", "POST")
    with lab.client(packet["lang"]).open(
        packet["path"], method=method, json=packet.get("body"), headers=packet.get("headers", {})
    ) as reply:
        assert reply.cache_control.no_store and "Set-Cookie" not in reply.headers
        return dict(
            status=reply.status_code,
            body=reply.get_data(as_text=True),
            headers={k.lower(): v for k, v in reply.headers if k.lower() != "content-length"},
        )


if __name__ == "__main__":
    if len(sys.argv) > 2:
        raise SystemExit(2)
    with Lab(*sys.argv[1:]) as lab:
        for line in sys.stdin:
            print(json.dumps(exchange(lab, json.loads(line))), flush=True)
        for db, before in lab.images:
            assert db.total_changes == 0 and db.serialize() == before
    assert "app" not in sys.modules and "config" not in sys.modules
