"""Supplement trust.native with code page, two-level symbol and fixup evidence."""

import hashlib
from struct import iter_unpack, unpack_from

import ffmpeg
import native
from materials import MAX_BYTES, read, require, sha

BASE = "Contents/Frameworks/Electron Framework.framework/Versions/A/"
FRAMEWORK = BASE + "Electron Framework"
LIB = BASE + "Libraries/libffmpeg.dylib"
REQUEST = "@rpath/libffmpeg.dylib"
SYSTEM = "/usr/lib/libSystem.B.dylib"
FIXUPS = 0x80000034


def commands(raw):
    # Only called after D5.12 parsed these exact bytes. Keep load order for ordinals.
    count, length, flags = unpack_from("<3I", raw, 16)
    require(flags & 0x80, "two-level")
    p = 32
    offsets, loads = {}, []
    for _ in range(count):
        kind, size = unpack_from("<II", raw, p)
        require(size >= 8 and p + size <= 32 + length, "load-size")
        if kind in native.LOAD:
            require(unpack_from("<I", raw, p + 8) == (24,), "load-name")
            loads.append((kind, raw[p + 24 : p + size].rstrip(b"\0").decode("ascii")))
        elif kind in (2, 0xB, 0x1D, FIXUPS):
            require(kind not in offsets, "duplicate")
            offsets[kind] = p + 8
        elif kind == 0x19 and raw[p + 8 : p + 24].rstrip(b"\0") in (b"__TEXT", b"__DATA_CONST"):
            vm, _, fileoff = unpack_from("<3Q", raw, p + 24)
            if unpack_from("<I", raw, 12) == (6,):
                require(vm == fileoff, "mapping")
        p += size
    require(p == 32 + length, "commands")
    return offsets, loads


def pages(raw, offset, info):
    start, size = unpack_from("<II", raw, offset)
    require(native.code_directory(raw, start, size) == info["codeIdentifier"], "signature")
    cd = raw[start + unpack_from(">I", raw, start + 16)[0] :]
    hashes, _, special, count, limit, width, kind, _, shift = unpack_from(">5I4B", cd, 16)
    team = unpack_from(">I", cd, 48)[0]
    exec_flags = unpack_from(">Q", cd, 80)[0]
    require(
        (special, limit, width, kind, shift, team) == (0, start, 32, 2, 12, 0)
        and exec_flags == int(info["executable"])
        and hashes + count * width == len(cd)
        and count == (limit + 4095) // 4096,
        "directory",
    )
    for i in range(count):
        block = raw[i * 4096 : min(limit, (i + 1) * 4096)]
        require(
            hashlib.sha256(block).digest() == cd[hashes + i * 32 : hashes + (i + 1) * 32], "page"
        )
    return dict(
        codeDirectorySha256=sha(cd),
        checkedPages=count,
        execSegmentFlags=exec_flags,
        identifier=info["codeIdentifier"],
        hostStrict=info["hostSignature"],
        bundleStrict=info["bundleSignature"],
    )


def symbols(raw, offsets, ordinal=None):
    sym, count, pool, size = unpack_from("<4I", raw, offsets[2])
    local, locals_, first, defined, undef, imports = unpack_from("<6I", raw, offsets[0xB])
    require(
        local == locals_ == first == 0
        and defined == undef
        and undef + imports == count
        and sym + count * 16 <= pool
        and pool + size <= len(raw),
        "symbols",
    )
    # libffmpeg external definitions, or only the framework's undefined imports
    # for the specific dylib ordinal. Do not match strings from unrelated segments.
    result = {}
    for i in range(defined) if ordinal is None else range(undef, count):
        index, kind, section, desc, value = unpack_from("<IBBHQ", raw, sym + i * 16)
        if ordinal is not None and desc >> 8 != ordinal:
            continue
        if ordinal is None:
            require(kind == 0xF and section and desc == 0, "definition")
        else:
            require((kind, section, desc, value) == (1, 0, ordinal << 8, 0), "undefined")
        name = raw[pool + index : raw.index(b"\0", pool + index, pool + size)].decode("ascii")
        require(name and name not in result, "name")
        result[name] = (section, value)
    return result


def imports(fixups, ordinal):
    version, _, offset, strings, count, fmt, compressed = unpack_from("<7I", fixups)
    require(
        (version, fmt, compressed) == (0, 1, 0) and offset + count * 4 == strings < len(fixups),
        "format",
    )
    names = []
    for (item,) in iter_unpack("<I", fixups[offset:strings]):
        if item & 255 == ordinal:
            require(not item & 256, "weak")
            pos = strings + (item >> 9)
            names.append(fixups[pos : fixups.index(b"\0", pos)].decode("ascii"))
    return sorted(names)


def framework(raw, offsets, loads):
    require(loads.count((0xC, REQUEST)) == 1, "load")
    ordinal = loads.index((0xC, REQUEST)) + 1
    names = sorted(symbols(raw, offsets, ordinal))
    start, size = unpack_from("<II", raw, offsets[FIXUPS])
    require(
        ordinal == 63 and len(names) == 45 and names == imports(raw[start : start + size], ordinal),
        "import-agreement",
    )
    return dict(
        loadCommand="LC_LOAD_DYLIB",
        request=REQUEST,
        ordinal=ordinal,
        matchingUndefinedAndChainedImports=names,
        selectedSystemLoads=[
            name
            for _, name in loads
            if name.rsplit("/", 1)[-1]
            in ("AVFoundation", "VideoToolbox", "AudioToolbox", "CoreMedia", "CoreAudio")
        ],
    )


def paths(native_data):
    components = native_data["components"]
    roots = sorted(a for a, b in native_data["loadEdges"] if b == FRAMEWORK)
    lib = components[LIB]
    search = components[FRAMEWORK]["rpaths"]
    require(
        len(roots) == 5
        and search == ["@loader_path/Libraries", "@loader_path/../../.."]
        and [a for a, b in native_data["loadEdges"] if b == LIB] == [FRAMEWORK]
        and lib["installName"] == "@loader_path/libffmpeg.dylib"
        and not lib["rpaths"]
        and not lib["loads"],
        "chain",
    )
    return dict(
        entryRpaths={k: components[k]["rpaths"] for k in roots},
        framework=FRAMEWORK,
        frameworkInstallName=components[FRAMEWORK]["installName"],
        frameworkRpaths=search,
        resolved=LIB,
        installName=lib["installName"],
        zipMember="Electron.app/" + lib["hostPath"],
        sha256=lib["sha256"],
        directDependencies=[SYSTEM],
        runtimeResolutionVerified=False,
    )


def inspect(root, data):
    evidence = data["native"]
    chain = paths(evidence)
    signatures = {}
    for name, info in sorted(evidence["components"].items()):
        raw = read(root / name, info["sha256"], limit=MAX_BYTES, modes=(0o700,))
        offsets, loads = commands(raw)
        signatures[name] = pages(raw, offsets[0x1D], info)
        if name == FRAMEWORK:
            chain.update(framework(raw, offsets, loads))
        if name == LIB:
            require(loads == [(0xC, SYSTEM)], "system")
            defined = symbols(raw, offsets)
            start, size = unpack_from("<II", raw, offsets[FIXUPS])
            codec = ffmpeg.inspect(
                raw, defined, raw[start : start + size], evidence["ffmpegMarkers"]
            )
        del raw
    names = chain["matchingUndefinedAndChainedImports"]
    require(all(key in defined and defined[key][0] == 1 for key in names), "definitions")
    chain["matchedLibraryTextDefinitions"] = len(names)
    return dict(
        chain=chain,
        ffmpeg=codec,
        components=signatures,
        checkedPages=sum(v["checkedPages"] for v in signatures.values()),
        architecture=evidence["architecture"],
        nativeCount=evidence["count"],
        allMatchHost=evidence["allMatchHost"],
        codeDirectoryFlags="0x20002",
        specialSlots=evidence["specialSlots"],
        hardenedRuntime=evidence["hardenedRuntime"],
        embeddedEntitlements=False,
        cmsSignature=False,
        teamId=False,
        libraryValidationEnforcedVerified=False,
    )
