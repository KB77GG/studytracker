"""Review cues in selected bundled Chromium notices, never executable content."""

import html
import re

from materials import read, require, sha

BINARY = ("Redistributions in binary form", "copyright notice", "disclaimer")
NO_ENDORSEMENT = (*BINARY, "endorse")
WEBM = (
    *NO_ENDORSEMENT,
    "Additional IP Rights Grant (Patents)",
    "further modification",
    "patent litigation",
)
MPL = (
    "Mozilla Public License Version 2.0",
    "3.2. Distribution of Executable Form",
    "available in Source Code Form",
    "inform recipients",
)
FFMPEG = (
    "LGPL v2.1+",
    "Version 2.1, February 1999",
    "IJG",
    "libx264",
    "FDK AAC",
    "unredistributable",
    "reverse engineering",
    "prominent notice",
    "suitable shared library",
    "written offer",
)
FLAGS = {"--enable-gpl": 3, "--enable-version3": 4, "--enable-nonfree": 1}

# Ordinals are one-based. Never merge equal texts or infer actual linkage from titles.
CUES = {
    9: (
        *BINARY,
        "Alliance for Open Media Patent License 1.0",
        "make its Necessary Claims available",
        "must reproduce this License",
        "patent litigation",
    ),
    80: BINARY,
    108: FFMPEG,
    113: NO_ENDORSEMENT,
    220: ("Apache License", "Version 2.0, January 2004", "Grant of Patent License", "NOTICE"),
    227: NO_ENDORSEMENT,
    233: WEBM,
    238: NO_ENDORSEMENT,
    299: (*BINARY, "Cisco Systems"),
    301: (
        *NO_ENDORSEMENT,
        "royalty-free patent licenses",
        "/ipr/1524/",
        "/ipr/1914/",
        "/ipr/1526/",
    ),
    **dict.fromkeys(range(398, 410), MPL),
    424: ("own contributions", "public domain", "CMU 1993"),
    461: WEBM,
    463: NO_ENDORSEMENT,
}


def selected(raw, index):
    blocks = raw.split(b'<div class="product">')
    require(len(blocks) == len(index) + 1 == 502, "credits")
    rows = []
    for number, cues in CUES.items():
        row = index[number - 1]
        (title,) = re.findall(rb'<span class="title">([^<]+)</span>', blocks[number])
        (body,) = re.findall(rb"<pre>(.*?)</pre>", blocks[number], re.S)
        require(
            row["ordinal"] == number
            and row["title"] == title.decode()
            and row["preHtmlSha256"] == sha(body),
            "notice",
        )
        text = " ".join(html.unescape(body.decode()).split())
        require(all(cue in text for cue in cues), "terms")
        item = dict(row, textCues=cues)
        if number == 108:
            counts = {flag: text.count(flag) for flag in FLAGS}
            require(counts == FLAGS, "conditions")
            item["conditionalMentionsOnly"] = counts
        rows.append(item)
    return rows


def inspect(root, data):
    copies = data["licenses"]["copies"]
    name = "LICENSES.chromium.html"
    raw = read(root / "Contents/Resources/Licenses" / name, copies[name]["sha256"])
    return dict(
        copies=copies,
        total=data["licenses"]["sections"],
        selected=selected(raw, data["inventory"]["notices"]),
        scope="bundled-text-only",
        clearance=False,
        pending=data["licenses"]["reviewRequired"]
        + [
            "per-platform-codec-selection",
            "patents-and-territories",
            "recipient-source-access-and-replacement-under-signing-policy",
        ],
    )
