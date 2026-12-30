"""Optional parent for a non-Python QA driver. EOF ends the rehearsal."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resume.storage import Rehearsal

if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit(2)
    with Rehearsal() as run:
        print(run.key, flush=True)
        sys.stdin.buffer.read(1)
