"""The audio and images of mock papers: whether they are there, and which a sitting started with.

Digests only: the files are not copied. The library may later replace a file under the same path.
A teacher then needs to know it, and the answers stay as they are.
"""

import json
import math
import posixpath
import re
import subprocess
import wave
from functools import lru_cache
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


def _path(url):
    """The file which the site serves here, whether it exists or not. None for other addresses."""
    if url.startswith("/static/"):
        return Path(current_app.static_folder) / url[len("/static/") :]
    if url.startswith(ASSETS):
        return state_directory(current_app.root_path) / "assets" / url[len(ASSETS) :]
    return None


def _digest(url):
    path = _path(url)
    if path is None:
        return None
    if not path.is_file() or (url.startswith(ASSETS) and not ASSET.fullmatch(path.name)):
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


def lost_image(section, paper):
    """What a teacher reads when an image of this paper is gone. Recordings are checked apart."""
    gone = [url for url, digest in fingerprint([paper]).items() if not digest]
    if any(not url.lower().endswith(SOUND) for url in gone):
        return check.NAMES[section] + "有题图缺失"
    return None


@lru_cache(maxsize=128)
def duration(path, size, modified):
    """Seconds of a recording which can be played. Anything else raises an error."""
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wav:
            frames = wav.getnframes()
            if frames * wav.getnchannels() * wav.getsampwidth() > size:
                raise ValueError("incomplete recording")
            seconds = frames / wav.getframerate()
    else:
        # Local media only. Restrict the demuxer as well as the protocol.
        fmt = {".mp3": "mp3", ".ogg": "ogg", ".m4a": "mov"}[path.suffix.lower()]
        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-f",
                fmt,
                "-show_entries",
                "format=duration:stream=codec_type",
                "-of",
                "json",
                str(path),
            ],
            check=True,
            capture_output=True,
            timeout=4,
        )
        info = json.loads(probe.stdout)
        if not any(s.get("codec_type") == "audio" for s in info["streams"]):
            raise ValueError("no sound")
        seconds = float(info["format"]["duration"])
    if not math.isfinite(seconds) or not 0 < seconds <= 7200:
        raise ValueError("no usable length")
    return seconds


def _plays(section):
    value = section.get("audio")
    url = _url("audio", value) if isinstance(value, str) else None
    path = url and _path(url)
    if not path:
        return False
    try:
        stat = path.stat()
        duration(path, stat.st_size, stat.st_mtime_ns)
    except (LookupError, ValueError, OSError, EOFError, wave.Error, subprocess.SubprocessError):
        return False
    return True


def complete(papers):
    """Whether these papers can be sat: every file is there, and every listening section plays."""
    if not all(fingerprint(papers.values()).values()):
        return False
    sections = papers["listening"].get("sections") or [{}] if "listening" in papers else []
    return all(map(_plays, sections))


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
