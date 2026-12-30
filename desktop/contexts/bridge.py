"""Private test pipe. No control endpoints in the client."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paragraph.bridge import run

from contexts.lab import Lab

if __name__ == "__main__":
    run(Lab)
