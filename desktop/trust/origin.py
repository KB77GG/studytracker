"""Pinned ZIP only. Consume member bytes in memory, never create a filesystem tree."""

import hashlib
import io
import stat
import struct
import zipfile
import zlib

from materials import MAX_BYTES, ZIP_PIN, physical, regular, require, sha

# Exact field bytes on every member of the pinned 45.8.2 darwin-arm64 ZIP.
# 0xffff is not a generally permitted extra field.
_CENTRAL = b"\xff\xff\x05\x00" + b"\xff" * 5 + b"\xff\xff\x0b\x00" + b"\xff" * 11
_LOCAL = b"\xff\xff\x09\x00" + b"\xff" * 9 + b"\xff\xff\x0b\x00" + b"\xff" * 11


def _extras(raw):
    # Info-ZIP timestamps and owner records only. No alternate names or types.
    seen = set()
    while raw:
        tag, size = struct.unpack_from("<HH", raw)
        require(tag in (0x5455, 0x7875) and tag not in seen and len(raw) >= 4 + size, "extra")
        seen.add(tag)
        raw = raw[4 + size :]


def _local(raw, item, offset, release_layout):
    tag, version, flags, method, _, _, crc, packed, size, names, extras = struct.unpack_from(
        "<4s5H3I2H", raw, offset
    )
    start = offset + 30
    data = start + names + extras
    end = data + item.compress_size
    require(
        tag == b"PK\x03\x04"
        and item.header_offset == offset
        and version <= 20
        and method == item.compress_type
        and method in (0, 8)
        and flags == item.flag_bits
        and not flags & ~(0x808 | (6 if method == 8 else 0))
        and raw[start : start + names]
        == item.filename.encode("utf-8" if flags & 0x800 else "ascii")
        and end <= len(raw),
        "local",
    )
    local = raw[start + names : data]
    if release_layout:
        require(item.extra == _CENTRAL and local == _LOCAL, "extra")
    else:
        _extras(item.extra)
        _extras(local)
    values = item.CRC, item.compress_size, item.file_size
    if flags & 8:
        require(
            (crc, packed, size) == (0, 0, 0)
            and struct.unpack_from("<4s3I", raw, end) == (b"PK\x07\x08", *values),
            "descriptor",
        )
        return data, end, end + 16
    require((crc, packed, size) == values, "lengths")
    return data, end, end


def _payload(raw, item, start, end):
    # zipfile can stop exactly at the declared length. Also reject a second
    # stream, trailing data or a deflate stream with a missing end marker.
    decoder = zlib.decompressobj(-15) if item.compress_type == 8 else None
    digest = hashlib.sha256()
    crc = count = 0
    for offset in range(start, end, 16384):
        chunk = raw[offset : min(offset + 16384, end)]
        if decoder:
            chunk = decoder.decompress(chunk, min(20 << 20, item.file_size - count + 1))
            require(not decoder.unused_data and not decoder.unconsumed_tail, "deflate")
        count += len(chunk)
        require(count <= item.file_size, "overflow")
        crc = zlib.crc32(chunk, crc)
        digest.update(chunk)
    require((not decoder or decoder.eof) and count == item.file_size and crc == item.CRC, "payload")
    return digest.hexdigest()


def _compare(raw, records, sizes, *, require_release=False):
    # Only the fixed, small, single-volume Unix layout of this release is eligible.
    tag, disk, first, count, total, size, offset, comment = struct.unpack_from(
        "<4s4H2IH", raw, len(raw) - 22
    )
    require(
        tag == b"PK\x05\x06"
        and disk == first == comment == 0
        and count == total == len(records) <= 600
        and size <= 1 << 20
        and size + offset == len(raw) - 22
        and len(raw) <= MAX_BYTES,
        "central",
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as source:
        items = sorted(source.infolist(), key=lambda item: item.header_offset)
        require(len(items) == total and source.start_dir == offset, "records")
    # Never mix release fields with ordinary Info-ZIP or empty fixture fields.
    release_layout = require_release or any(item.extra == _CENTRAL for item in items)
    pending = set(records)
    cursor = expanded = 0
    for item in items:
        key = item.filename.removesuffix("/")
        require(
            key in pending
            and item.orig_filename == item.filename
            and "\\" not in key
            and all(p not in ("", ".", "..") and ":" not in p for p in key.split("/"))
            and item.create_system == 3
            and not item.volume
            and not item.comment,
            "name",
        )
        pending.remove(key)
        kind, mode, *value = records[key]
        expected = {"link": stat.S_IFLNK, "dir": stat.S_IFDIR, "file": stat.S_IFREG}[kind]
        require(
            item.external_attr >> 16 == expected | mode
            and (kind == "dir") == item.is_dir()
            and item.external_attr & 0xFFFF in ((0, 16) if item.is_dir() else (0, 32)),
            "type",
        )
        length = sizes[key] if kind == "file" else len(value[0].encode()) if kind == "link" else 0
        expanded += length
        require(item.file_size == length and expanded <= MAX_BYTES, "size")
        start, end, cursor = _local(raw, item, cursor, release_layout)
        actual = _payload(raw, item, start, end)
        wanted = (
            value[0] if kind == "file" else sha(value[0].encode()) if kind == "link" else sha(b"")
        )
        require(actual == wanted, "content")
    require(not pending and cursor == offset, "coverage")
    return dict(entries=total, bytesIncludingLinkTargets=expanded)


def inspect(path, records, sizes, result):
    """Hash first. No configurable expected digest, no member reads after a mismatch."""
    if path is None:
        return
    result.update(status="invalid-input")
    physical(path)
    st = path.lstat()
    require(
        path.suffix.lower() == ".zip" and stat.S_IMODE(st.st_mode) in (0o400, 0o444, 0o600, 0o644),
        "zip-file",
    )
    with regular(path, st, MAX_BYTES) as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        result.update(sha256=digest)
        if digest != ZIP_PIN:
            result.update(status="digest-mismatch")
            raise ValueError("zip-pin")
        stream.seek(0)
        raw = stream.read(MAX_BYTES + 1)
        require(sha(raw) == ZIP_PIN, "changed")
    result.update(status="archive-mismatch", digestMatched=True)
    try:
        details = _compare(raw, records, sizes, require_release=True)
    except (zipfile.BadZipFile, struct.error, zlib.error, NotImplementedError, EOFError) as exc:
        raise ValueError("archive") from exc
    result.update(status="matched", treeMatched=True, **details)
