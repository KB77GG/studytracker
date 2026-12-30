"""A closed set of private synthetic devices. No filename from a user or page."""

import json
import os
import secrets
import stat
import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resume.storage import directory as temporary
from resume.storage import lock, private

SLOTS = {(s, lang): f"{s}-{lang}.sqlite" for s in ("a", "b") for lang in ("zh", "en")}
FILES = (*SLOTS.values(), "device")
JOURNALS = {name + "-journal" for name in SLOTS.values()}


def directory(key):
    # Apply the same fixed tree, private root and handle validation as D5.34.
    return temporary(key).with_name("retain-" + key)


def identity(folder):
    return [private(folder, stat.S_ISDIR), *(private(folder / n, stat.S_ISREG) for n in FILES)]


def create():
    from retain.progress import initialize

    key = secrets.token_hex(16)
    folder = directory(key)
    folder.mkdir(mode=0o700)
    made = []
    try:
        with (folder / "device").open("xb") as owner:
            made.append("device")
            lock(owner)
            os.fchmod(owner.fileno(), 0o600)
            for name in SLOTS.values():
                with (folder / name).open("xb") as db:
                    made.append(name)
                    os.fchmod(db.fileno(), 0o600)
                initialize(folder / name)
            owner.write(json.dumps([folder.name, identity(folder)]).encode())
        return key
    except BaseException:
        for name in reversed(made):
            (folder / name).unlink(missing_ok=True)
        folder.rmdir()
        raise


@contextmanager
def exclusive(key):
    folder = directory(key)
    expected = identity(folder)
    with (folder / "device").open("rb") as owner:
        lock(owner)
        if os.fstat(owner.fileno()).st_ino != expected[-1]:
            raise ValueError("Replaced device lock")
        if owner.read(1024) != json.dumps([folder.name, expected]).encode():
            raise ValueError("Unrecognized device")

        def verify():
            if owner.closed or directory(key) != folder or identity(folder) != expected:
                raise ValueError("Device changed")
            extra = set(os.listdir(folder)).difference(FILES)
            if extra - JOURNALS:
                raise ValueError("Unexpected device files")
            for name in extra:
                private(folder / name, stat.S_ISREG)

        verify()
        yield {slot: folder / name for slot, name in SLOTS.items()}, verify


def destroy(key):
    with exclusive(key):
        folder = directory(key)
        for name in (*JOURNALS, *FILES):
            (folder / name).unlink(missing_ok=True)
        folder.rmdir()


if __name__ == "__main__":
    if sys.argv[1:] == ["create"]:
        print(create())
    elif len(sys.argv) == 3 and sys.argv[1] == "destroy":
        destroy(sys.argv[2])
    else:
        raise SystemExit(2)
