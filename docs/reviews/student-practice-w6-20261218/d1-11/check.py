"""Run one Mac lab at a time. Only the service child loads the exported application."""

import os
import signal
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lab import ROOT  # noqa: E402

DESKTOP = ROOT / "desktop"
ELECTRON = DESKTOP / "node_modules/electron/dist/Electron.app/Contents/MacOS/Electron"
HOME = Path(os.environ["HOME"])
LAB = HOME.parent
TICKET = LAB / "approved-origin"


@contextmanager
def process(entry, reduced=False):
    cmd = [
        ELECTRON,
        "--lab-hidden",
        "--no-activate",
        "--use-mock-keychain",
        "--disable-background-networking",
        "--mute-audio",
        f"--user-data-dir={HOME / 'profile'}",
        *(["--force-prefers-reduced-motion"] if reduced else []),
        entry,
    ]
    child = subprocess.Popen(
        cmd,
        cwd=DESKTOP,
        env={k: os.environ[k] for k in ("PATH", "LANG", "HOME", "TMPDIR")},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        yield child
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.communicate(timeout=5)
