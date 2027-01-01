"""Read-only inventory. Pipe to python -IB - at the library root. No application or database."""

import hashlib
import json
import re
import subprocess
from fractions import Fraction
from pathlib import Path


def digest(path):
    with path.open("rb") as source:
        h = hashlib.sha256()
        for chunk in iter(lambda: source.read(262144), b""):
            h.update(chunk)
        return h.hexdigest()


def probe(path):
    # Do not trust an estimated MP3 bitrate. Inspect audio packet durations and gapless trim.
    entry = "packet=duration:side_data=skip_samples,discard_padding:stream=codec_name,sample_rate,time_base,duration:format=duration"
    report = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            entry,
            "-of",
            "compact",
            str(path),
        ],
        timeout=25,
    )
    ticks = sum(map(int, re.findall(rb"^packet\|duration=(\d+)", report, re.M)))
    trim = sum(map(int, re.findall(rb"(?:discard_padding|skip_samples)=(\d+)", report)))
    stream = re.search(rb"^stream\|(.+)", report, re.M)[1].decode()
    meta = dict(kv.split("=", 1) for kv in stream.split("|") if "=" in kv)
    if not ticks or meta["codec_name"] != "mp3":
        raise ValueError("unsupported media")
    seconds = ticks * Fraction(meta["time_base"]) - Fraction(trim, int(meta["sample_rate"]))
    return round(float(seconds), 6), float(
        re.search(rb"^format\|duration=([0-9.]+)", report, re.M)[1]
    )


def main():
    root = Path("static/listening")
    for paper in sorted(Path("static/listening_tests").glob("ielts*_test*.json")):
        if not re.fullmatch(r"ielts\d+_test[1-8]", paper.stem):
            continue
        source = json.loads(paper.read_bytes())
        if source["source"] != "idictation_xyy":
            continue
        for section in source["sections"]:
            name = section["audio"]
            if not re.fullmatch(r"ielts\d+_test[1-8]_s[1-4]\.mp3", name):
                raise ValueError("unexpected filename")
            path = root / name
            result = dict(audio=name)
            try:
                if path.is_symlink() or not path.is_file():
                    raise ValueError("missing file")
                before = path.stat()
                length, container = probe(path)
                result.update(
                    duration=length,
                    container=container,
                    size=before.st_size,
                    sha256=digest(path),
                    timeline=digest(path.with_suffix(".json")),
                    paper=digest(paper),
                )
                if before.st_mtime_ns != path.stat().st_mtime_ns:
                    raise ValueError("file changed")
            except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError) as exc:
                result["error"] = type(exc).__name__
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
