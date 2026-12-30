"""Static evidence only. Never start a helper, open a profile or load the credits page."""

import re
import stat
from collections import Counter

from materials import DIST, audit, physical, read, require, sha

SECTIONS = {
    "The Chromium Project": b"Redistribution and use in source and binary forms",
    "V8 JavaScript Engine": b"Redistribution and use in source and binary forms",
    "Node.js": b"Permission is hereby granted",
    "ffmpeg": b"LGPL v2.1+",
    "Mantle": b"Permission is hereby granted",
    "ReactiveObjC": b"Permission is hereby granted",
    "Squirrel": b"The MIT License",
    "Crashpad": b"Apache License",
    "SwiftShader": b"Apache License",
    "Almost Native Graphics Layer Engine": b"Redistribution and use in source and binary forms",
    "Dawn": b"Redistribution and use in source and binary forms",
}
PROFILE = {"appData", "userData", "sessionData", "downloads", "crashDumps", "logs"}


def notices(root, records, installed):
    evidence = {}
    for name in audit.NOTICES:
        dest = "Contents/Resources/Licenses/" + name
        digest = installed[name][2]
        raw = read(DIST / name, digest)
        require(records[dest][2] == digest and read(root / dest, digest) == raw, "notice-copy")
        evidence[name] = dict(bytes=len(raw), sha256=digest)
        if name == "LICENSE":
            require(
                raw == read(DIST.parent / name, digest, modes=(0o644,))
                and b"Copyright (c) Electron contributors" in raw
                and b"Permission is hereby granted" in raw
                and b"shall be" in raw,
                "electron",
            )
        else:
            credits = raw
    blocks = credits.split(b'<div class="product">')[1:]
    require(len(blocks) == 501, "sections")
    index = []
    found = {}
    for number, block in enumerate(blocks, 1):
        title = re.search(rb'<span class="title">([^<]+)</span>', block)[1].decode()
        text = re.search(rb"<pre>(.*?)</pre>", block, re.S)[1]
        require(text.strip(), "empty-notice")
        row = dict(ordinal=number, title=title, preHtmlSha256=sha(text), bytes=len(text))
        index.append(row)
        if title in SECTIONS:
            require(title not in found and SECTIONS[title] in text, "marker")
            found[title] = row
            row["markerCounts"] = {
                signature.decode(): text.count(signature)
                for signature in sorted(
                    set(SECTIONS.values()) | {b"Version 2.0, January 2004", b"--enable-gpl"}
                )
                if signature in text
            }
    counts = Counter(v["title"] for v in index)
    require(len(counts) == 490 and found.keys() == SECTIONS.keys(), "credits")
    return dict(
        copies=evidence,
        sections=len(blocks),
        distinctTitles=len(counts),
        selected=found,
        clearance=False,
        reviewRequired=[
            "exact-sources-build-flags-and-modifications",
            "nested-and-transitive-notices",
            "ffmpeg-codecs-source-and-relinking",
            "brand-and-artwork-rights",
            "distribution-terms-and-approval",
        ],
    ), index


def classify(lines):
    """Counts only, for already obtained and approved diagnostics. No log paths."""
    result = dict(helperResourcesDenied=0, otherSandbox=0, other=0)
    for line in lines:
        if b"sandbox_extension_issue_file" not in line:
            result["other"] += 1
        elif b"Operation not permitted" in line and re.search(
            rb"/(?:Sage Path|Electron) Helper(?: \((?:Renderer|GPU|Plugin)\))?\.app/"
            rb"Contents/Resources(?:[/ '\":]|$)",
            line,
        ):
            result["helperResourcesDenied"] += 1
        else:
            result["otherSandbox"] += 1
    return result


def cache_policy(root):
    """For a fresh, isolated test fixture only. Never follow links or erase anything."""
    physical(root)
    pending = [root]
    count = 0
    while pending:
        path = pending.pop()
        st = audit.metadata(path)
        if stat.S_ISDIR(st.st_mode):
            require(stat.S_IMODE(st.st_mode) == 0o700, "private-dir")
            children = []
            for child in path.iterdir():
                require(len(children) + count + len(pending) < 1024, "limit")
                children.append(child)
            if path == root:
                require({p.name for p in children} == PROFILE, "profile")
            pending.extend(children)
        else:
            require(
                path != root
                and path.parent != root
                and stat.S_ISREG(st.st_mode)
                and st.st_nlink == 1
                and stat.S_IMODE(st.st_mode) == 0o600,
                "private-file",
            )
        count += 1
        require(count <= 1024, "limit")
    return count
