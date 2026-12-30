"""只在本机隔离目录内按描述符核对，绝不跟随链接。"""

import hashlib
import os
import stat
from contextlib import contextmanager

MAX_INDEX = 64 * 1024
MAX_FILES = 64
MAX_FILE = 8 * 1024**3
MAX_TOTAL = 16 * 1024**3
READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY
DIRECTORY = READ | os.O_DIRECTORY
DRILL = b"SAGE-PATH-D5.18-SYNTHETIC"
OLD = b"SAGE-PATH-DEMO-ONLY"


class Rejected(ValueError):
    """仅携带程序内部的错误代号。"""


def require(ok, reason="schema"):
    if not ok:
        raise Rejected(reason)


def components(path):
    parts = path.split("/")
    require(
        path.startswith("/")
        and all(p and p not in (".", "..") and p.isprintable() for p in parts[1:])
        and "\\" not in path
        and ":" not in path
        and parts[1].lower() not in ("net", "network", "volumes", "dev", "proc"),
        "directory",
    )
    return parts[1:]


@contextmanager
def directory(path):
    parts = components(path)
    fd = os.open("/", DIRECTORY)
    try:
        for part in parts:
            child = os.open(part, DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def stamp(info):
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def inspect(fd, name, limit):
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "file")
    require(0 < info.st_size <= limit, "size")
    return info


def snapshot(fd):
    entries = {}
    with os.scandir(fd) as listing:
        for entry in listing:
            require(len(entries) < MAX_FILES + 1, "extra")
            limit = MAX_INDEX if entry.name == "index.json" else MAX_FILE
            entries[entry.name] = inspect(fd, entry.name, limit)
    return entries


@contextmanager
def batch(path):
    with directory(path) as fd:
        before = stamp(os.fstat(fd))
        entries = snapshot(fd)
        require("index.json" in entries, "index")
        yield fd, entries
        # 同时复查已读文件、目录成员和调用者给出的路径是否仍指向这批对象。
        with directory(path) as again:
            after = snapshot(again)
            require(entries.keys() == after.keys(), "changed")
            require(all(stamp(v) == stamp(after[k]) for k, v in entries.items()), "changed")
            require(before == stamp(os.fstat(again)), "changed")


@contextmanager
def opened(fd, name, info):
    handle = os.open(name, READ, dir_fd=fd)
    try:
        require(stamp(os.fstat(handle)) == stamp(info), "changed")
        yield handle
        require(stamp(os.fstat(handle)) == stamp(info), "changed")
    finally:
        os.close(handle)


def small(fd, name, info):
    require(info.st_size <= MAX_INDEX, "size")
    with opened(fd, name, info) as handle:
        data = os.read(handle, info.st_size + 1)
        require(len(data) == info.st_size, "changed")
        return data


def synthetic_bytes(group, name, roles):
    return DRILL + b"\n" + f"{group} {name} {' '.join(roles)}\n".encode("ascii")


def verify_bytes(fd, info, group, item, synthetic):
    name = item["name"]
    require(info.st_size == item["bytes"], "size")
    expected = synthetic_bytes(group, name, item["roles"]) if synthetic else None
    markers = (
        (OLD, b"SIM-A / TRY-07 / PAPER") if synthetic else (OLD, DRILL, b"SIM-A / TRY-07 / PAPER")
    )
    overlap = max(map(len, markers)) - 1
    digest = hashlib.sha256()
    with opened(fd, name, info) as handle:
        remaining = info.st_size
        tail = b""
        if synthetic:
            require(info.st_size == len(expected), "drill")
        while remaining:
            block = os.read(handle, min(1024 * 1024, remaining))
            require(block, "changed")
            remaining -= len(block)
            digest.update(block)
            window = tail + block
            require(not any(marker in window for marker in markers), "drill")
            tail = window[-overlap:]
        require(not os.read(handle, 1), "changed")
    require(digest.hexdigest() == item["sha256"], "digest")
    if synthetic:
        require(digest.digest() == hashlib.sha256(expected).digest(), "drill")
