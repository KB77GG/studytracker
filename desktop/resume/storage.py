"""A parent owns the lifetime. A single child at a time may open the learning DB."""

import fcntl
import os
import pwd
import re
import secrets
import stat
from contextlib import contextmanager
from pathlib import Path

# Independent of cwd, HOME, TMPDIR, packet data and caller-provided filenames.
ROOT = (
    Path(pwd.getpwuid(os.getuid()).pw_dir)
    / ".local/share/studytracker/sage-deskpriority-20261230/work/tmp"
)
DB = "reading.sqlite"


def private(path, kind):
    info = path.lstat()
    if (
        info.st_uid != os.getuid()
        or not kind(info.st_mode)
        or info.st_mode & 0o077
        or (kind is stat.S_ISREG and info.st_nlink != 1)
    ):
        raise ValueError("Expected a private rehearsal")
    return info.st_ino


def directory(key):
    if type(key) is not str or not re.fullmatch("[0-9a-f]{32}", key):
        raise ValueError("Invalid rehearsal identifier")
    expected = Path(pwd.getpwuid(os.getuid()).pw_dir) / "Desktop/sage-path-deskpriority-20261230"
    if Path(__file__).resolve().parents[2] != expected or ROOT.resolve(strict=True) != ROOT:
        raise ValueError("Invalid private root")
    private(ROOT, stat.S_ISDIR)
    return ROOT / ("reading-" + key)


def lock(file):
    fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


class Rehearsal:
    """Only QA owns this object. Never send its random handle to a page."""

    def __enter__(self):
        self.key = secrets.token_hex(16)
        self.folder = directory(self.key)
        self.folder.mkdir(mode=0o700)
        self.owner = (self.folder / "owner").open("xb")
        os.chmod(self.owner.fileno(), 0o600)
        lock(self.owner)
        for name in ("host", DB):
            with (self.folder / name).open("xb") as file:
                os.chmod(file.fileno(), 0o600)
        return self

    def __exit__(self, *exc):
        self.owner.close()
        private(self.folder, stat.S_ISDIR)
        # Never recursively remove a caller-controlled tree. The child must
        # have exited before ending a rehearsal.
        with (self.folder / "host").open("rb") as host:
            lock(host)
            for name in (DB + "-journal", DB, "host", "owner"):
                (self.folder / name).unlink(missing_ok=True)
            self.folder.rmdir()


@contextmanager
def exclusive(key):
    folder = directory(key)
    inode = private(folder, stat.S_ISDIR)
    path = folder / DB
    files = {name: private(folder / name, stat.S_ISREG) for name in ("owner", "host", DB)}
    with (folder / "owner").open("rb") as owner, (folder / "host").open("rb") as host:
        lock(host)

        def verify():
            if (
                directory(key) != folder
                or private(folder, stat.S_ISDIR) != inode
                or set(os.listdir(folder)) - files.keys() - {DB + "-journal"}
            ):
                raise ValueError("Unexpected rehearsal directory")
            for name, number in files.items():
                if private(folder / name, stat.S_ISREG) != number:
                    raise ValueError("Replaced rehearsal file")
            if os.path.lexists(str(path) + "-journal"):
                private(folder / (DB + "-journal"), stat.S_ISREG)
            try:
                lock(owner)
            except BlockingIOError:
                return
            raise ValueError("Rehearsal ended")

        verify()
        yield path, verify
