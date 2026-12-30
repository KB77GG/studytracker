"""Optional synthetic shared-device study rehearsal."""

import sys
from pathlib import Path

# Isolated (-IB) QA entry points. Synthetic source helpers import api.*.
ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
