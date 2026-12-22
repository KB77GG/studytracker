"""Which audio and images a sitting started with. Digests only: the files are not copied.

The library may later replace a file under the same path. A teacher then needs to know it, and
the answers stay as they are.
"""

import json
import posixpath
from pathlib import Path
from urllib.parse import urlsplit

from flask import current_app

from services.exam_sprint import _asset_digest, state_directory

KEYS = {"audio", "img_url", "img_local", "local_path", "image", "image_src", "url"}
TYPES = (".mp3", ".wav", ".m4a", ".ogg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")
ASSETS = "/practice/sprint/assets/"


def _url(key, value):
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
                found.add(_url(key, value))
            else:
                _collect(value, found)


def _digest(url):
    if url.startswith(ASSETS):
        root, name = state_directory(current_app.root_path) / "assets", url[len(ASSETS) :]
    elif url.startswith("/static/"):
        root, name = Path(current_app.static_folder), url[len("/static/") :]
    else:
        return None
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        return ""
    stat = path.stat()
    return _asset_digest(str(path), stat.st_size, stat.st_mtime_ns, stat.st_ino)


def fingerprint(papers):
    """{url: sha256} for every local file these papers name; empty for a missing file."""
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
