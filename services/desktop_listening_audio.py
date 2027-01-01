"""Byte ranges for an already assigned, version-checked desktop listening section."""

import hashlib
import os
import re
import stat
from collections import OrderedDict
from pathlib import Path
from threading import Lock

from flask import current_app, request, send_file
from werkzeug.exceptions import PreconditionFailed, RequestedRangeNotSatisfiable
from werkzeug.wsgi import FileWrapper

from services import desktop_listening, desktop_mp3, practice_versions

CHUNK = 128 * 1024
MAX_ORIGINAL = 256 * 1024 * 1024


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def source_stamp(path):
    root = Path(current_app.static_folder) / "listening"
    if path.parent != root or not desktop_listening.AUDIO.fullmatch(path.name):
        raise ValueError("invalid audio path")
    return _checked_stamp(path)


def _checked_stamp(path):
    if path.resolve(strict=True) != path:
        raise ValueError("invalid audio path")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= MAX_ORIGINAL:
        raise ValueError("invalid audio file")
    return _stamp(info)


def _open(path):
    # Open relative to the checked directory, refusing redirected or blocking inputs.
    if not (
        hasattr(os, "O_NOFOLLOW")
        and hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NONBLOCK")
        and os.open in os.supports_dir_fd
    ):
        raise ValueError("secure directory-relative open unavailable")
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    finally:
        os.close(directory)
    return os.fdopen(fd, "rb")


class _Window:
    """Read-only slices for the MP3 parser, capped independently of file size."""

    def __init__(self, src, length):
        self.src, self.length = src, length

    def __len__(self):
        return self.length

    def __getitem__(self, key):
        if isinstance(key, slice):
            start, end, _ = key.indices(self.length)
        else:
            start, end = key, key + 1
        if start >= end:
            return b""
        if end - start > CHUNK:
            raise ValueError("unbounded audio read")
        self.src.seek(start)
        block = self.src.read(end - start)
        if len(block) != end - start:
            raise ValueError("short audio read")
        return block if isinstance(key, slice) else block[0]


def _verify(src, path, stamp):
    if _stamp(os.fstat(src.fileno())) != stamp or _checked_stamp(path) != stamp:
        raise ValueError("changed audio file")


def _checksum(src, start, end, prefix=b""):
    checksum = hashlib.sha256(prefix)
    src.seek(start)
    while start < end:
        chunk = src.read(min(end - start, CHUNK))
        if not chunk:
            raise ValueError("short read")
        checksum.update(chunk)
        start += len(chunk)
    return checksum.hexdigest()


# Four immutable sets of container metadata only. No file, audio, owner, path,
# access decision, request or decoded samples. Cold builders are serialized.
_INDEXES = OrderedDict()
_LOCK = Lock()


def _index(src, path, stamp, digest):
    key = (stamp, digest, desktop_mp3.MAX_FRAMES, desktop_mp3.MAX_BYTES)
    with _LOCK:
        if key not in _INDEXES:
            plan = desktop_mp3.layout(_Window(src, stamp[2]))
            hashes = (digest,)
            if plan.mode == "indexed-mp4":
                # Preserve the canonical D5.22 tag byte-for-byte. For each
                # alternate, the canonical digest already binds the identical
                # mdat. Bind the different prefix without hashing mdat twice more.
                canonical = _checksum(src, plan.start, plan.end, plan.prefixes[0])
                hashes = (canonical,) + tuple(
                    hashlib.sha256(bytes.fromhex(canonical) + prefix).hexdigest()
                    for prefix in plan.prefixes[1:]
                )
            _verify(src, path, stamp)
            _INDEXES[key] = (plan, hashes)
            if len(_INDEXES) > 4:
                _INDEXES.popitem(last=False)
        _INDEXES.move_to_end(key)
        return _INDEXES[key]


def _verified_digest(src, path, stamp):
    _verify(src, path, stamp)
    _, _, size, modified, _ = stamp
    digest = _checksum(src, 0, size)
    if digest != practice_versions._audio_digest(path, modified, size):
        raise ValueError("stale audio revision")
    return digest


def source_identity(path):
    """Read the digest and bounded tag prefix from the same verified source."""
    stamp = source_stamp(path)
    with _open(path) as src:
        digest = _verified_digest(src, path, stamp)
        src.seek(0)
        prefix = src.read(64 * 1024)
        _verify(src, path, stamp)
        return digest, prefix


def _snapshot(path, stamp):
    src = _open(path)
    try:
        size = stamp[2]
        digest = _verified_digest(src, path, stamp)
        if path.suffix == ".mp3" and size <= desktop_mp3.MAX_BYTES:
            plan, hashes = _index(src, path, stamp, digest)
        else:
            mode = "original-unindexed" if path.suffix == ".mp3" else "original"
            plan, hashes = desktop_mp3.Layout(mode, 0, size), (digest,)
        _verify(src, path, stamp)
        return src, plan, hashes
    except Exception:
        src.close()
        raise


def versions(version):
    return (
        version,
        *(hashlib.sha256(f"desktop-preroll-v1:{i}:{version}".encode()).hexdigest() for i in (1, 2)),
    )


def player_options(path, version):
    """Offer alternate representations only for verified, supported long tracks."""
    if not path or path.suffix != ".mp3":
        return None
    stamp = source_stamp(path)
    if stamp[2] <= desktop_mp3.MAX_BYTES:
        src, plan, _ = _snapshot(path, stamp)
        src.close()
        if len(plan.prefixes) == 3:
            return dict(versions=versions(version), period=desktop_mp3.PERIOD)
    return None


class _Stream:
    """Virtual prefix + verified source extent, seekable by Werkzeug's Range wrapper."""

    def __init__(self, src, path, stamp, plan, prefix):
        self.src, self.path, self.stamp = src, path, stamp
        self.prefix, self.start = prefix, plan.start
        self.size = len(prefix) + plan.end - plan.start
        self.pos = 0

    def seekable(self):
        return True

    def seek(self, offset):
        if not 0 <= offset <= self.size:
            raise ValueError("invalid audio offset")
        self.pos = offset

    def tell(self):
        return self.pos

    def close(self):
        self.src.close()

    def read(self, amount):
        try:
            if self.pos == self.size:
                self.close()
                return b""
            _verify(self.src, self.path, self.stamp)
            stop = min(self.size, self.pos + amount)
            block = self.prefix[self.pos : stop]
            remaining = stop - self.pos - len(block)
            if remaining:
                self.src.seek(self.start + stop - remaining - len(self.prefix))
                block += self.src.read(remaining)
                if len(block) != stop - self.pos:
                    raise ValueError("short audio stream")
                _verify(self.src, self.path, self.stamp)
            self.pos = stop
            return block
        except Exception:
            self.close()
            raise


def _conditional(response, size, tag):
    # The desktop protocol permits 304 only for static assets. No media cache
    # revalidation. Preserve preconditions and only honor an exact strong If-Range.
    if "If-Match" in request.headers and not request.if_match.contains(tag):
        raise PreconditionFailed()
    environ = {"REQUEST_METHOD": request.method}
    span = request.headers.get("Range")
    if span is not None and request.headers.get("If-Range", f'"{tag}"') == f'"{tag}"':
        if not re.fullmatch(r"(?i:bytes)=(?:[0-9]{1,16}-[0-9]{0,16}|-[0-9]{1,16})", span):
            raise RequestedRangeNotSatisfiable(size)
        if re.fullmatch(r"(?i:bytes)=-0+", span):
            raise RequestedRangeNotSatisfiable(size)
        environ["HTTP_RANGE"] = span
    return response.make_conditional(environ, accept_ranges=True, complete_length=size)


def response(path, stamp, version, requested):
    variant = versions(version).index(requested)
    src, plan, hashes = _snapshot(path, stamp)
    try:
        if variant >= len(plan.prefixes):
            raise ValueError("unsupported audio representation")
        stream = _Stream(src, path, stamp, plan, plan.prefixes[variant])
        size, mode, digest = stream.size, plan.mode, hashes[variant]
        suffix, tag = path.suffix, version
        if mode == "indexed-mp4":
            suffix = ".mp4"
            tag = hashlib.sha256(f"desktop-mp4:{version}:{digest}".encode()).hexdigest()
        result = send_file(
            stream,
            mimetype="audio/mp4" if mode == "indexed-mp4" else None,
            download_name="section" + suffix,
            conditional=False,
            etag=tag,
        )
        result.response = FileWrapper(stream, CHUNK)
        result.content_length = size
        result.headers["Accept-Ranges"] = "bytes"
        result.headers["Cache-Control"] = "private, no-store, max-age=0"
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["X-StudyTracker-Audio"] = mode
        return _conditional(result, size, tag)
    except Exception:
        src.close()
        raise
