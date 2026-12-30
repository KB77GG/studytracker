"""Narrow arm64 Mach-O and load graph audit for the frozen application."""

import mmap
import posixpath
import struct

from materials import MAX_BYTES, audit, regular, require, sha

SENTINEL = b"dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX"
FUSES = (
    "RunAsNode",
    "EnableCookieEncryption",
    "EnableNodeOptionsEnvironmentVariable",
    "EnableNodeCliInspectArguments",
    "EnableEmbeddedAsarIntegrityValidation",
    "OnlyLoadAppFromAsar",
    "LoadBrowserProcessSpecificV8Snapshot",
    "GrantFileProtocolExtraPrivileges",
    "EnableWasmTrapHandlers",
)
LOAD = {0xC, 0x80000018, 0x8000001F, 0x20, 0x80000023}
RPATH, ID, DYLINKER = 0x8000001C, 0xD, 0xE
OTHER = {0x19, 0x1B, 0x2, 0xB, 0x80000028, 0x80000033, 0x80000034}


def fuses(raw):
    offset = raw.find(SENTINEL)
    require(offset >= 0 and raw.find(SENTINEL, offset + 1) < 0, "sentinel")
    pos = offset + len(SENTINEL)
    version, length = struct.unpack_from("BB", raw, pos)
    bits = raw[pos + 2 : pos + 2 + length].decode("ascii")
    require(version == 1 and length == len(FUSES) and bits == "101100011", "fuses")
    return dict(
        version=version, bits=bits, settings=dict(zip(FUSES, (v == "1" for v in bits), strict=True))
    )


def markers(name, raw, evidence):
    if name == "Electron Framework":
        evidence["fuses"] = fuses(raw)
        values = {
            "electron": "45.8.2",
            "chromium": "156.0.8078.159",
            "node": "24.24.0",
            "v8": "15.6.75.113-electron.c7ba4130c1049e77",
        }
        require(
            all(
                raw.find(v.encode() + b"\0") >= 0
                for v in (
                    "Electron/" + values["electron"],
                    "Chrome/" + values["chromium"],
                    "v" + values["node"],
                    values["v8"],
                )
            ),
            "version",
        )
        evidence["binaryVersionMarkers"] = values
    if name == "libffmpeg.dylib":
        version = "git-2026-08-25-e5441fe421"
        libraries = ["libavcodec", "libavformat", "libavutil"]
        notice = "LGPL version 2.1 or later"
        require(
            raw.find(("FFmpeg version " + version + "\0").encode()) >= 0
            and all(raw.find((n + " license: " + notice + "\0").encode()) >= 0 for n in libraries),
            "ffmpeg",
        )
        evidence["ffmpegMarkers"] = dict(version=version, libraries=libraries, license=notice)


def code_directory(raw, offset, size):
    # One embedded CodeDirectory only. No CMS, special-slot hashes or entitlements.
    magic, length, count, slot, delta = struct.unpack_from(">5I", raw, offset)
    require(
        offset + size == len(raw)
        and magic == 0xFADE0CC0
        and length == size
        and count == 1
        and slot == 0
        and 20 <= delta <= size - 44,
        "signature",
    )
    start = offset + delta
    magic, length, version, flags, _, name, special = struct.unpack_from(">7I", raw, start)
    require(
        magic == 0xFADE0C02
        and delta + length == size
        and version == 0x20400
        and flags == 0x20002
        and special == 0
        and 44 <= name < length,
        "directory",
    )
    end = raw.find(b"\0", start + name, start + length)
    require(end > start + name, "identifier")
    return raw[start + name : end].decode("ascii")


def parse(raw):
    magic, cpu, _, kind, count, length, _, _ = struct.unpack_from("<8I", raw)
    require(
        magic == 0xFEEDFACF
        and cpu == 0x100000C
        and kind in (2, 6)
        and 0 < count <= 512
        and 32 + length <= len(raw),
        "mach-o",
    )
    p = 32
    versions, identities, loads, paths, ids = [], [], [], [], []
    systems = 0
    for _ in range(count):
        cmd, size = struct.unpack_from("<II", raw, p)
        end = p + size
        require(size >= 8 and size % 8 == 0 and end <= 32 + length, "command")
        if cmd == 0x32:
            versions.append(struct.unpack_from("<2I", raw, p + 8))
        elif cmd == 0x1D:
            identities.append(code_directory(raw, *struct.unpack_from("<2I", raw, p + 8)))
        elif cmd in LOAD or cmd in (RPATH, ID, DYLINKER):
            off = struct.unpack_from("<I", raw, p + 8)[0]
            stop = raw.find(b"\0", p + off, end)
            require(12 <= off < size and stop > p + off, "string")
            text = raw[p + off : stop].decode("ascii")
            if cmd == RPATH:
                paths.append(text)
            elif cmd == ID:
                ids.append(text)
            elif cmd == DYLINKER:
                require(text == "/usr/lib/dyld", "dyld")
            elif text.startswith(("/System/Library/", "/usr/lib/")):
                require(posixpath.normpath(text) == text, "system")
                systems += 1
            else:
                require(text.startswith("@rpath/") and ".." not in text.split("/"), "dependency")
                loads.append(text[7:])
        else:
            require(cmd in OTHER, "unsupported")
        p = end
    require(
        p == 32 + length
        and versions == [(1, 13 << 16)]
        and len(identities) == 1
        and len(ids) == int(kind == 6),
        "architecture",
    )
    return dict(
        codeIdentifier=identities[0],
        executable=kind == 2,
        loads=loads,
        rpaths=paths,
        systemLoads=systems,
        installName=ids[0] if ids else None,
    )


def _resolve(path, records):
    # Resolve only already-pinned internal links, entirely in memory.
    parts = []
    todo = path.split("/")
    limit = 16
    while todo:
        parts.append(todo.pop(0))
        item = records.get("/".join(parts))
        if not item:
            return None
        if item[0] == "link":
            limit -= 1
            require(limit >= 0, "link-cycle")
            parts.pop()
            todo = item[2].split("/") + todo
    return "/".join(parts)


def graph(binaries, records):
    edges = set()

    def visit(name, inherited, stack):
        require(name not in stack, "cycle")
        item = binaries[name]
        paths = []
        for spec in item["rpaths"]:
            anchor, _, tail = spec.partition("/")
            require(
                anchor == "@loader_path" or (item["executable"] and anchor == "@executable_path"),
                "search",
            )
            folder = posixpath.normpath(posixpath.join(posixpath.dirname(name), tail))
            require(folder.startswith("Contents/") and records[folder][0] == "dir", "rpath")
            paths.append(folder)
        for dep in item["loads"]:
            matches = {t for p in paths + inherited if (t := _resolve(p + "/" + dep, records))}
            require(len(matches) == 1, "resolution")
            target = matches.pop()
            require(target in binaries and not binaries[target]["executable"], "target")
            edges.add((name, target))
            visit(target, paths + inherited, stack | {name})

    for name, item in binaries.items():
        if item["executable"]:
            visit(name, [], set())
    require(
        all(
            not item["loads"] or any(k == name for k, _ in edges) for name, item in binaries.items()
        ),
        "coverage",
    )
    return sorted(edges)


def inspect(root, records, host):
    evidence = {}
    binaries = {}
    for name, (kind, mode, *details) in sorted(records.items()):
        if kind != "file" or not mode & 0o111:
            continue
        path = root / name
        original = (
            "Contents/MacOS/Electron"
            if name == "Contents/MacOS/Sage Path"
            else name.replace("Sage Path Helper", "Electron Helper")
        )
        require(host["Electron.app/" + original] == ["file", 0o755, *details], "runtime-byte-match")
        with (
            regular(path, audit.metadata(path), MAX_BYTES) as stream,
            mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw,
        ):
            require(sha(raw) == details[0], "native-digest")
            parsed = parse(raw)
            require(parsed["codeIdentifier"] == posixpath.basename(original), "native-id")
            markers(path.name, raw, evidence)
        binaries[name] = dict(parsed, hostPath=original, sha256=details[0])
    require(
        len(binaries) == 14
        and len({v["hostPath"] for v in binaries.values()}) == 14
        and set(evidence) == {"binaryVersionMarkers", "ffmpegMarkers", "fuses"},
        "native-set",
    )
    return dict(
        evidence,
        count=len(binaries),
        architecture="arm64",
        minimumMacOS="13.0",
        allMatchHost=True,
        allLinkerAdhoc=True,
        hardenedRuntime=False,
        specialSlots=0,
        loadEdges=graph(binaries, records),
        components=binaries,
    )
