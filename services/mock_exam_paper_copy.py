"""The papers a mock sitting started with. Later library edits are for later sittings.

Files only, beside the sprint papers: the live web exam must not depend on a new table. A small
record per sitting names its revisions, and sittings with equal revisions share one copy.
"""

import hashlib
import json
import os
import tempfile

from flask import current_app

from services.exam_sprint import state_directory

SECTIONS = ("listening", "reading", "writing")


def digest(paper):
    return hashlib.sha256(json.dumps(paper, sort_keys=True).encode()).hexdigest()


def _folder():
    return state_directory(current_app.root_path) / "started"


def _copy(version):
    return _folder() / f"{version}.json"


def _record(row):
    name = hashlib.sha256(row.access_token.encode()).hexdigest()
    return _folder() / "sittings" / f"{name}.json"


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def _read(path):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None


def read(version):
    """The copy of this revision, or None when it is missing or damaged."""
    paper = _read(_copy(version))
    return paper if paper and digest(paper) == version else None


def versions(row):
    return _read(_record(row)) or {}


def fix(row, papers):
    """Bind the sitting to these papers. Raises OSError when they cannot be stored."""
    known = versions(row)
    fixed = dict(known)
    for section, paper in papers.items():
        fixed[section] = version = digest(paper)
        if read(version) is None:
            _write(_copy(version), paper)
    if fixed != known:
        _write(_record(row), fixed)


def load(row, section, current):
    """The bound paper, or ``current()`` for a sitting without a record.

    Without its copy the library paper serves only while it is still the same revision: answers
    are never marked against another one.
    """
    version = versions(row).get(section)
    paper = read(version) if version else None
    if paper:
        return paper
    paper = current()
    return paper if not version or (paper and digest(paper) == version) else None


def _begun(row, section):
    return getattr(row, f"{section}_started_at") or getattr(row, f"{section}_submitted_at")


def opening(row, section, current):
    """The paper for a web exam page; ``current(section)`` reads the library.

    Until the sitting begins each opening takes the newest papers, then all of them stay. A
    sitting which began before copies existed gets one for each section it has yet to open.
    """
    if not any(_begun(row, k) for k in SECTIONS):
        wanted = SECTIONS
    elif _begun(row, section) or section in versions(row):
        wanted = ()
    else:
        wanted = (section,)
    try:
        fix(row, {k: paper for k in wanted if (paper := current(k))})
    except (OSError, ValueError):
        # A live exam must open even then. It keeps its earlier record or, without one,
        # reads the library as it did before.
        current_app.logger.exception("Mock exam papers were not copied")
    return load(row, section, lambda: current(section))
