"""Same private test pipe as the paragraph reader, with a different host."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paragraph.bridge import run

from marks.lab import Lab

if __name__ == "__main__":
    run(Lab)
