"""Static metadata in this one arm64 libffmpeg. Never map code executable or call it."""

from struct import unpack_from

from materials import require

RET = 0xD65F03C0
TABLES = {
    "decoder": ("_av_codec_iterate", 24, 15),
    "parser": ("_av_parser_iterate", 24, 7),
    "demuxer": ("_av_demuxer_iterate", 36, 7),
}


def target(raw, pc, register):
    """This build uses a forward ADRP + unshifted ADD with the same register."""
    page, add = unpack_from("<II", raw, pc)
    require(
        page & 0x9F00001F == 0x90000000 | register
        and add & 0xFFC003FF == 0x91000000 | register << 5 | register,
        "address",
    )
    pages = ((page >> 5 & 0x7FFFF) << 2) | (page >> 29 & 3)
    require(pages < 1 << 20, "forward")
    return (pc & ~4095) + pages * 4096 + (add >> 10 & 4095)


def functions(raw, text, license_text):
    results = {}
    for lib in ("avcodec", "avformat", "avutil"):
        stem = "_" + lib + "_"
        lo, hi, ret = unpack_from("<3I", raw, text[stem + "version"])
        # MOVZ W0, low16 / MOVK W0, high16, LSL #16 / RET
        require(
            lo & 0xFFE0001F == 0x52800000 and hi & 0xFFE0001F == 0x72A00000 and ret == RET,
            "packed-version",
        )
        version = f"{hi >> 5 & 65535}.{lo >> 13 & 255}.{lo >> 5 & 255}"
        pc = text[stem + "license"]
        value = target(raw, pc, 0)
        prefix = ("lib" + lib + " license: ").encode()
        require(
            unpack_from("<I", raw, pc + 8) == (RET,)
            and raw[value - len(prefix) : value] == prefix
            and raw.startswith(license_text.encode() + b"\0", value),
            "license-return",
        )
        config = text[stem + "configuration"]
        require(unpack_from("<II", raw, config) == (0xD2800000, RET), "null-pointer")
        results[lib] = dict(version=version, license=license_text, configuration="null-pointer")
    require(len({text["_" + name + "_configuration"] for name in results}) == 1, "shared")
    return results


def tables(raw, text, objects):
    results = {}
    for kind, (iterator, delta, count) in TABLES.items():
        address = target(raw, text[iterator] + delta, 8)
        if kind == "decoder":
            require(address == target(raw, text["_avcodec_find_decoder"] + 8, 9), "lookup")
        symbols = {
            value: name
            for name, value in objects.items()
            if name.startswith("_ff_") and name.endswith("_" + kind)
        }
        pointers = unpack_from(f"<{count + 1}Q", raw, address)
        require(len(symbols) == count and pointers[-1] == 0, "terminator")
        rows = []
        for i, pointer in enumerate(pointers[:-1]):
            # DYLD_CHAINED_PTR_64 here: non-bind, no high8, next in 4-byte units.
            # Skip the trailing null after the final entry.
            require(pointer >> 36 == (4 if i == count - 1 else 2) << 15, "rebase")
            address_value = pointer & ((1 << 36) - 1)
            require(address_value in symbols, "descriptor")
            rows.append(symbols.pop(address_value))
        results[kind] = dict(iterator=iterator, symbols=rows)
    return results


def inspect(raw, symbols, fixups, markers):
    # D5.12 pins the complete image. Only this image's 1-based text and
    # __DATA_CONST,__const sections and pointer format are supported.
    start = unpack_from("<I", fixups, 4)[0]
    segment = start + unpack_from("<I", fixups, start + 8)[0]
    require(unpack_from("<HHQ", fixups, segment + 4) == (16384, 2, 0x1E8000), "pointer-format")
    text = {name: val for name, (section, val) in symbols.items() if section == 1}
    objects = {name: val for name, (section, val) in symbols.items() if section == 9}
    require(
        all(0x680 <= val < 0x18BE24 for val in text.values())
        and all(0x1E8350 <= val < 0x1E8350 + 151960 for val in objects.values()),
        "sections",
    )
    version_pc = text["_av_version_info"]
    require(
        unpack_from("<I", raw, version_pc + 8) == (RET,)
        and raw.startswith(markers["version"].encode() + b"\0", target(raw, version_pc, 0)),
        "version-info",
    )
    return dict(
        versionInfoConstant=markers["version"],
        markers=markers,
        apiConstants=functions(raw, text, markers["license"]),
        staticTables=tables(raw, text, objects),
        buildOptionsVerified=False,
        codecSupportTested=False,
        exactSourcesVerified=False,
        patentClearance=False,
    )
