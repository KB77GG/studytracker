"""Trusted QA pipe only. Never route browser input to the host control channel."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reader.lab import Lab


def exchange(lab, packet):
    if "control" in packet:
        action = packet["control"]
        handlers = {
            "login": lab.login,
            "allow": lab.allow,
            "exam": lab.exam,
            "publish": lab.publish,
        }
        handlers[action](*packet["args"])
        return {"ok": True}
    method = packet["method"]
    assert method in ("GET", "POST")
    body = packet.get("body")
    with lab.client(packet["lang"]).open(packet["path"], method=method, json=body) as response:
        assert response.cache_control.no_store and "Set-Cookie" not in response.headers
        return {
            "status": response.status_code,
            "headers": {k.lower(): v for k, v in response.headers if k.lower() != "content-length"},
            "body": response.get_data(as_text=True),
        }


if __name__ == "__main__":
    with Lab() as lab:
        for line in sys.stdin:
            print(json.dumps(exchange(lab, json.loads(line))), flush=True)
    assert "app" not in sys.modules and "config" not in sys.modules
