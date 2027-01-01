"""Build the private-server-side media index from a complete read-only inventory on stdin."""

import json
import math
import re
import sys


def build(lines):
    index = {}
    for line in lines:
        row = json.loads(line)
        name = row["audio"]
        if name in index or not re.fullmatch(r"ielts\d+_test[1-8]_s[1-4]\.mp3", name):
            raise ValueError("unexpected or duplicate recording")
        if not all(re.fullmatch("[0-9a-f]{64}", row[k]) for k in ("sha256", "timeline", "paper")):
            raise ValueError("unverified inventory")
        duration = row["duration"]
        if not math.isfinite(duration) or duration <= 0 or abs(row["container"] - duration) > 0.1:
            raise ValueError("unverified duration")
        index[name] = {k: row[k] for k in ("sha256", "timeline", "duration")}
    if len(index) < 288 or len(set(r["sha256"] for r in index.values())) != len(index):
        raise ValueError("incomplete or duplicate audio")
    return index


if __name__ == "__main__":
    print(json.dumps(build(sys.stdin), sort_keys=True, indent=2))
