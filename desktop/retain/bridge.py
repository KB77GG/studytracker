"""Single host on the QA pipe. EOF releases its exclusive device lock."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resume.bridge import exchange

from retain.lab import Lab

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(2)
    with Lab(sys.argv[1]) as lab:
        for line in sys.stdin:
            print(json.dumps(exchange(lab, json.loads(line))), flush=True)
        for db, before in lab.images:
            assert db.total_changes == 0 and db.serialize() == before
    assert "app" not in sys.modules and "config" not in sys.modules
