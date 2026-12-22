"""The audio and images of mock papers: whether they are there, and which a sitting started with.

Digests only: the files are not copied. The library may later replace a file under the same path.
A teacher then needs to know it, and the answers stay as they are.
"""

import json
import posixpath
import re
from pathlib import Path
from urllib.parse import urlsplit

from flask import current_app

from services import mock_exam_paper_check as check
from services.exam_sprint import _asset_digest, state_directory

KEYS = {"audio", "img_url", "img_local", "local_path", "image", "image_src", "url"}
SOUND = (".mp3", ".wav", ".m4a", ".ogg")
TYPES = (*SOUND, ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")
ASSETS = "/practice/sprint/assets/"
ASSET = re.compile(r"[a-f0-9]{64}\.(mp3|png|jpg|jpeg|webp|gif)")  # like its route


def address(key, value):
    """The path on this site which a paper means by this value. None for everything else."""
    parts = urlsplit(value)
    path = parts.path
    if parts.scheme or parts.netloc or not path.lower().endswith(TYPES):
        return None
    if key == "audio":
        base = "/static/listening/"
    elif key == "image" and path.startswith("images/"):
        base = "/static/writing_tests/"
    else:
        base = "/static/"
    return posixpath.normpath(posixpath.join(base, path))


def _collect(node, found):
    if isinstance(node, list):
        for item in node:
            _collect(item, found)
    elif isinstance(node, dict):
        for key, value in node.items():
            if key in KEYS and isinstance(value, str):
                found.add(address(key, value))
            else:
                _collect(value, found)


def local(url):
    """The file which the site serves here, whether it exists or not. None for other addresses."""
    if url.startswith("/static/"):
        return Path(current_app.static_folder) / url[len("/static/") :]
    if url.startswith(ASSETS):
        return state_directory(current_app.root_path) / "assets" / url[len(ASSETS) :]
    return None


def _digest(url):
    path = local(url)
    if path is None:
        return None
    if not path.is_file() or (url.startswith(ASSETS) and not ASSET.fullmatch(path.name)):
        return ""
    stat = path.stat()
    if not stat.st_size:
        return ""
    return _asset_digest(str(path), stat.st_size, stat.st_mtime_ns, stat.st_ino)


def fingerprint(papers):
    """{url: sha256} for every local file these papers name; empty for a missing or empty file."""
    urls = set()
    _collect(list(papers), urls)
    found = {}
    for url in sorted(filter(None, urls)):
        try:
            digest = _digest(url)
        except OSError:
            digest = ""
        if digest is not None:
            found[url] = digest
    return found


def lost_image(section, paper):
    """What a teacher reads when an image of this paper is gone. Recordings are checked apart."""
    gone = [url for url, digest in fingerprint([paper]).items() if not digest]
    if any(not url.lower().endswith(SOUND) for url in gone):
        return check.NAMES[section] + "有题图缺失"
    return None


def sound(part):
    """(whether its address is one of this site, the file when it is there and not empty)."""
    value = part.get("audio")
    url = address("audio", value) if isinstance(value, str) else None
    path = url and local(url)
    return bool(path), path if path and path.is_file() and path.stat().st_size else None


def lost_sound(paper):
    """The number of the first part whose recording is gone from here, or None."""
    for number, part in enumerate(paper.get("sections") or [], 1):
        here, path = sound(part)
        if here and not path:
            return number
    return None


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
