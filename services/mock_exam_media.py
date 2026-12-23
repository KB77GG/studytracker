"""The audio and images of mock papers: whether they are there, and which a sitting started with.

Digests only: the files are not copied. The library may later replace a file under the same path.
A teacher then needs to know it, and the answers stay as they are.
"""

import json
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from flask import current_app

from services import mock_exam_paper_check as check
from services import mock_exam_sources as sources
from services import practice_materials as materials
from services.exam_sprint import _asset_digest, state_directory

ASSETS = "/practice/sprint/assets/"
ASSET = re.compile(r"[a-f0-9]{64}\.(mp3|png|jpg|jpeg|webp|gif)")  # like its route


def asked(address):
    """The path for which a browser asks this site. None when it asks another one."""
    try:
        parts = urlsplit(address)
    except ValueError:
        return ""
    if parts.scheme or address.startswith("//"):
        return None
    return posixpath.normpath(unquote(parts.path))


def local(address):
    """The file which a page gets from this address, whether it exists or not.

    None when only a browser can tell, because another site or another program serves it. An
    empty path, which is no file, for an address at which this site never serves one.
    """
    path = asked(address)
    if not path:
        return None if path is None else Path()
    if path.startswith("/static/"):
        name = path[len("/static/") :]
        return Path() if materials.raw(name) else Path(current_app.static_folder) / name
    if path.startswith(ASSETS):
        name = path[len(ASSETS) :]
        found = state_directory(current_app.root_path) / "assets" / name
        return found if ASSET.fullmatch(name) else Path()
    return None


def _file(address):
    """(whether it would be here, the file when it is there and not empty)."""
    path = local(address)
    if path is None:
        return False, None
    try:
        return True, path if path.is_file() and path.stat().st_size else None
    except OSError:  # a name which no file can have
        return True, None


def _digest(address):
    """None for a file which is not from here, empty for a missing or empty one."""
    here, path = _file(address)
    if not path:
        return "" if here else None
    stat = path.stat()
    return _asset_digest(str(path), stat.st_size, stat.st_mtime_ns, stat.st_ino)


def fingerprint(papers):
    """{address: sha256} for every file from here in ``papers``, {section: paper}."""
    found = {}
    for section, paper in papers.items():
        for _what, address in sources.files(section, paper):
            try:
                digest = _digest(address)
            except OSError:
                digest = ""
            if digest is not None:
                found[address] = digest
    return found


def _first(section, places):
    lost = (what for what, address in places if (found := _file(address))[0] and not found[1])
    return next((f"{check.NAMES[section]}{what}缺失" for what in lost), None)


def lost_image(section, paper):
    """What a teacher reads when an image of this paper is gone. Recordings are checked apart."""
    return _first(section, sources.images(section, paper))


def lost_sound(paper):
    """The same for the recordings of a listening paper."""
    return _first("listening", sources.recordings(paper))


def unknown(section, paper):
    """What nobody can look up here. Somebody has to open it in a browser before the exam."""
    return [
        f"{check.NAMES[section]}{what}（{address}）"
        for what, address in sources.files(section, paper)
        if local(address) is None
    ]


def sound(part):
    """(whether its address is one of this site, the file when it is there and not empty)."""
    return _file(sources.recording(part))


def differences(recorded):
    """(replaced, missing) files since the sitting started, as sorted urls."""
    try:
        known = json.loads(recorded or "{}")
    except ValueError:
        return [], []
    replaced, missing = [], []
    for url, digest in sorted(known.items()):
        try:
            now = _digest(url)
        except OSError:
            now = ""
        if not now:
            missing.append(url)
        elif now != digest:
            replaced.append(url)
    return replaced, missing
