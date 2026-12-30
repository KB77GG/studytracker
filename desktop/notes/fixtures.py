"""Reviewed synthetic input only. Keep the inherited eight stories byte-for-byte."""

from copy import deepcopy

from reader.lab import analysis_row

# A separate version models optional fields omitted *after* legacy validation.
# Including this map in the snapshot prevents aliasing progress with the original.
OMIT = {
    "s01": ["translation"],
    "s02": ["structure"],
    "s03": ["translation", "structure", "points", "expressions"],
    "s04": ["structure", "points", "expressions"],
}


def gaps(original):
    draft = deepcopy(original)
    draft["omitted_notes"] = OMIT
    # A substring of Mina passes the old substring test. Neither a subject
    # nor an expression consisting of "in" is actually present in this line.
    fifth = draft["sentences"][4]
    fifth["structure"][0]["text"] = "in"
    fifth["expressions"] = [{"text": "in", "meaning_zh": "在……里"}]
    return analysis_row(draft)


# Check the full (passage, snapshot) inventory including the translation
# and points revisions, independently of the replaceable SQLite images.
INHERITED = "d9a3e00f9be9ae928cd0ade24f604590fdc7ac17ae00ac1264daf132bf872bfd"
GAPS = "96d645a45e275acc174395a1648565ae287d0b37e1835259bee928150ab58df5"
CLOCK = "bdb45b7c1e1c93a4de7feee169e3ddc4612f0e13ec5920c01549867013e247d0"
BELL = "f6ffd1b54f12400a98f4db80992b0c574159352b34ef88af3c2fa35ffa5cf843"
COMPANIONS = {
    CLOCK: "667c291e217dc71e2307d6a4b47737f5a51312349fc1208b50ffe8e516030666",
    BELL: "1b26c593e74cd4f55874851f481c92a6108fec48f32f964c2ac88ceac91b6a42",
}
